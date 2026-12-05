"""Storm-disjoint image experiments. Only offline training imports scikit-learn."""
import hashlib
import io
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image
import model
from model import ROOT, STAGES

TRAIN={"Fani","Nivar","Hudhud","Phailin","Gaja","Vardah","Biparjoy","Michaung"}
VALID={"Tauktae","Ockhi","Dana"}
TEST={"Yaas","Nisarga","Remal"}
EXTERNAL={"Akvan","Murasu","Arnab"}


def split(storm):
    for label,names in [("train",TRAIN),("validation",VALID),("test",TEST),("external",EXTERNAL)]:
        if storm in names:return label
    return "presentation"


def image_folders():
    folders=["training/incyde","training/hudhud","training/historical"]
    if (ROOT/"training/mosdac/manifest.json").is_file():folders.append("training/mosdac")
    return folders


def read(path):
    return json.loads((ROOT/path).read_text(encoding="utf-8-sig"))


def tracks():
    return read("tracks.json")+read("datasets/hudhud_track.json")+read("datasets/historical_tracks.json")+[
        r for name in sorted(EXTERNAL) for r in read("datasets/"+name.lower()+"_2026/cyclone_track.json")]


def windows(rows):
    groups=defaultdict(list)
    for r in rows:groups[r["storm"]].append(r)
    labels={}
    for storm,series in groups.items():
        series.sort(key=lambda r:r["time"])
        events=[datetime.fromisoformat(b["time"]) for a,b in zip(series,series[1:]) if a["stage"]!=b["stage"]]
        for row in series:
            t=datetime.fromisoformat(row["time"])
            labels[storm,row["time"]]=any(abs((t-e).total_seconds())<=21600 for e in events)
    return labels


def softmax(logits):
    exp=np.exp(logits-np.max(logits,axis=-1,keepdims=True))
    return exp/exp.sum(axis=-1,keepdims=True)


def predict(paths,artifact):
    x=np.stack([model._features(p) for p in paths])
    z=(x-artifact["mean"])/artifact["scale"]
    p=softmax((z@np.array(artifact["weights"])+artifact["bias"])/artifact["temperature"])
    return [dict(zip(artifact["classes"],v.tolist())) for v in p]


def fit(x,y,val,vy,transition,classes,balance,ordinal,transition_weight):
    # Expected absolute rank distance is differentiable through the softmax.
    rank=np.array([STAGES.index(s) for s in classes])
    cost=abs(rank[y,None]-rank[None,:])
    weight=np.ones(len(y))
    if balance:weight/=np.bincount(y)[y]
    if transition_weight:weight*=1+np.asarray(transition,dtype=float)
    weight/=weight.sum()
    target=np.eye(len(classes))[y]
    w=np.zeros((x.shape[1],len(classes)));b=np.zeros(len(classes))
    best=np.inf
    for epoch in range(1,501):
        p=softmax(x@w+b)
        gradient=p-target
        if ordinal:gradient+=0.3*p*(cost-(p*cost).sum(axis=1,keepdims=True))
        gradient*=weight[:,None]
        w-=0.04*(x.T@gradient+0.015*w)
        b-=0.04*gradient.sum(axis=0)
        validation=softmax(val@w+b)
        loss=-np.log(validation[np.arange(len(vy)),vy].clip(1e-12)).mean()
        if loss < best-1e-6:
            best=loss;selected=(w.copy(),b.copy(),epoch)
        if epoch-selected[2]>=35:break
    return selected


def scores(rows):
    from research import _metrics
    if not rows:return None
    result=_metrics("image classification",rows,[r["predicted"] for r in rows])
    classes=[c for c in result["per_class"] if c["support"]]
    err=np.array([r["distance"] for r in rows])
    result.update(count=len(rows), balanced_accuracy=float(np.mean([c["recall"] for c in classes])),
                  weighted_f1=sum(c["support"]*c["f1"] for c in classes)/len(rows),
                  within_one=float(np.mean(err<=1)),neighbouring=int(sum(err==1)),distant=int(sum(err>1)))
    return result


def train():
    labels=windows(tracks())
    manifest=[]
    for folder in image_folders():
        for row in read(folder+"/manifest.json"):
            manifest.append(dict(row,image=folder+"/"+row["image"]))
    for name in sorted(EXTERNAL):
        manifest.extend(r for r in read("datasets/"+name.lower()+"_2026/cyclone_track.json") if r["image"])
    groups=defaultdict(list);seen=set()
    for r in manifest:
        path=ROOT/r["image"]
        with Image.open(path) as im:
            pixels=im.convert("L");digest=hashlib.sha256(pixels.tobytes()).digest()
        if digest in seen:raise ValueError(f"Duplicate decoded image {path}")
        seen.add(digest)
        r["window"]=labels[r["storm"],r["time"]]
        groups[split(r["storm"])].append(r)
    training=groups["train"];classes=[s for s in STAGES if any(r["stage"]==s for r in training)]
    def features(rows):return np.stack([model._features(ROOT/r["image"]) for r in rows])
    x=features(training);mean=x.mean(axis=0);scale=x.std(axis=0);scale[scale<1e-8]=1
    rotated=[]
    for r in training:
        buf=io.BytesIO()
        with Image.open(ROOT/r["image"]) as img:img.transpose(Image.Transpose.ROTATE_180).save(buf,"PNG")
        buf.seek(0);rotated.append(model._features(buf))
    x=(np.vstack([x,rotated])-mean)/scale
    y=np.tile([classes.index(r["stage"]) for r in training],2)
    flags=np.tile([r["window"] for r in training],2)
    val=(features(groups["validation"])-mean)/scale
    vy=np.array([classes.index(r["stage"]) for r in groups["validation"]])
    report=dict(counts={k:len(v) for k,v in groups.items()},ablations={},partitions={k:sorted({r["storm"] for r in v}) for k,v in groups.items()})
    for name,balance,ordinal,transition in [("Cross-entropy",0,0,0),("Without balance",0,1,1),("Without ordinal loss",1,0,1),("Without transition weights",1,1,0),("Full objective",1,1,1)]:
        w,b,epoch=fit(x,y,val,vy,flags,classes,balance,ordinal,transition)
        logits=val@w+b
        def nll(t):return float(-np.log(softmax(logits/t)[np.arange(len(vy)),vy].clip(1e-12)).mean())
        temp=min([0.5,0.75,1.,1.5,2.,3.,5.],key=nll)
        artifact=dict(classes=classes,mean=mean.tolist(),scale=scale.tolist(),weights=w.tolist(),bias=b.tolist(),temperature=temp)
        def evaluate(rows):
            probs=predict([ROOT/r["image"] for r in rows],artifact)
            output=[]
            for r,p in zip(rows,probs):
                pred=max(p,key=p.get)
                output.append(dict(storm=r["storm"],time=r["time"],image=r["image"],stage=r["stage"],predicted=pred,score=p[pred],
                                   distance=abs(STAGES.index(pred)-STAGES.index(r["stage"])),window=r["window"]))
            return output
        test=evaluate(groups["test"]);report["ablations"][name]=scores(test)
        if name=="Full objective":
            model._save("hybrid.json",artifact)
            report.update(epoch=epoch,temperature=temp,validation_nll_before=nll(1),validation_nll_after=nll(temp),classes=classes)
            report["evaluation"]={}
            for group,rows in [("test",test),("external",evaluate(groups["external"]))]:
                report["evaluation"][group]=dict(overall=scores(rows),transition=scores([r for r in rows if r["window"]]),
                    stable=scores([r for r in rows if not r["window"]]),per_storm={s:scores([r for r in rows if r["storm"]==s]) for s in sorted({r["storm"] for r in rows})},rows=rows)
    model._save("study.json",report)
    paths=sorted({r["image"] for r in manifest+read("samples.json")})
    model._save("map_estimates.json",dict(artifact=hashlib.sha256((ROOT/"models/image.json").read_bytes()).hexdigest(),
                stages=dict(zip(paths,model.predict_images([ROOT/p for p in paths]),strict=True))))


if __name__=="__main__":train()
