"""Frozen ImageNet ResNet-18 benchmark on the same expanded historical split."""
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from PIL import Image
import model
from resnet_experiment import backbone,input_tensor,gradcam
from stage_study import ROOT,read,split,scores,STAGES,image_folders


def train():
    import torch
    net,transform=backbone()
    groups={"train":[],"test":[]}
    for folder in ("training/incyde","training/historical","training/hudhud",*[p for p in image_folders() if p=="training/mosdac"]):
        for r in read(folder+"/manifest.json"):
            cohort=split(r["storm"])
            if cohort in groups:groups[cohort].append(dict(r,image=folder+"/"+r["image"]))
    def embed(rows):
        output=[]
        with torch.inference_mode():
            for i in range(0,len(rows),8):
                batch=torch.stack([input_tensor(ROOT/r["image"],transform) for r in rows[i:i+8]])
                output.append(net(batch).numpy())
        return np.vstack(output)
    rows=groups["train"]
    train_x=embed(rows)
    scaler=StandardScaler().fit(train_x)
    head=LogisticRegression(C=.2,class_weight="balanced",max_iter=1000).fit(scaler.transform(train_x),[r["stage"] for r in rows])
    a=dict(model._parameters(scaler,head),classes=head.classes_.tolist())
    model._save("expanded_resnet_head.json",a)
    test=groups["test"]
    preds=head.predict(scaler.transform(embed(test)))
    result=scores([dict(r,predicted=p,distance=abs(STAGES.index(r["stage"])-STAGES.index(p))) for r,p in zip(test,preds)])
    targets=[]
    for storm in sorted({r["storm"] for r in test}):
        r=next(r for r in test if r["storm"]==storm)
        overlay="models/gradcam/study-"+storm+".jpg"
        details=gradcam(ROOT/r["image"],ROOT/overlay,net,transform,a)
        targets.append(dict(image=r["image"],overlay=overlay,storm=storm,time=r["time"],actual=r["stage"],**details))
    model._save("expanded_resnet.json",dict(metrics=result,examples=targets))


if __name__=="__main__":train()
