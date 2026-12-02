"""CycloStage-India storm-disjoint ordinal and transition-aware experiment.

Run python research.py [--resnet] after preparing the INCYDE manifest.
Inference requires NumPy/Pillow only. Timestamps are for one verified storm.
"""
import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path

import numpy as np

import model

SPLITS = {"train": ["Fani", "Nivar"], "validation": ["Tauktae"], "test": ["Yaas"]}
STAGES = model.STAGES


def _instant(text):
    stamp = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if stamp.utcoffset() is None:
        raise ValueError("Each observation time must include a timezone.")
    return stamp


def _hours(a, b):
    return (_instant(b) - _instant(a)).total_seconds() / 3600


def _ordinal(artifact, features):
    z = (features - artifact["mean"]) / artifact["scale"]
    logits = z @ np.asarray(artifact["coef"]).T + artifact["intercept"]
    above = 1 / (1 + np.exp(-np.clip(logits, -40, 40)))
    # Enforce P(stage > k+1) <= P(stage > k) before differencing.
    tails = np.minimum.accumulate(above, axis=1)
    return -np.diff(tails, axis=1, prepend=1.0, append=0.0)


def _filter(probs, matrix, weight, times):
    if times is not None and len(times) != len(probs):
        raise ValueError("Supply one timestamp for each image.")
    output = np.array(probs, copy=True)
    flags = [False] * len(output)
    if times:
        _instant(times[0])
        for i in range(1, len(times)):
            hours = _hours(times[i-1], times[i])
            if hours <= 0:
                raise ValueError("Sequence times must be strictly increasing.")
            if hours in (3, 6, 9, 12) and weight:
                prior = output[i-1] @ np.linalg.matrix_power(matrix, int(hours/3))
                output[i] *= prior ** weight
                output[i] /= output[i].sum()
                flags[i] = True
    return output, flags


def predict_sequence(paths, times=None):
    """Estimate current stages. Omit times for unrelated images or unknown order."""
    if not paths:
        return []
    report = model._artifact("research.json")
    if not report:
        raise RuntimeError("First train the research model with python research.py.")
    a = report["ordinal_model"]
    probs = _ordinal(a, np.array([model._features(path) for path in paths]))
    probs, flags = _filter(probs, np.array(a["transition"]), a["weight"], times)
    stages = report["supported_stages"]
    return [dict(stage=stages[int(p.argmax())], probabilities=dict(zip(stages, p.tolist())),
                 used_transition=used) for p, used in zip(probs, flags)]


def load_data(manifests):
    groups = {key: [] for key in SPLITS}
    owner = {s.casefold(): k for k, names in SPLITS.items() for s in names}
    reserved = json.loads((model.ROOT/"samples.json").read_text(encoding="utf-8-sig"))
    reserved_names = {r["storm"].casefold() for r in reserved}
    if reserved_names.intersection(owner):
        raise ValueError("A presentation storm appears in a research split.")
    seen = {hashlib.sha256((model.ROOT/r["image"]).read_bytes()).digest() for r in reserved}
    for manifest in map(Path, manifests):
        for row in json.loads(manifest.read_text(encoding="utf-8-sig")):
            split = owner.get(row["storm"].casefold())
            if not split:
                continue
            path = manifest.parent / row["image"]
            digest = hashlib.sha256(path.read_bytes()).digest()
            if digest in seen:
                raise ValueError(f"Duplicate image in research split: {path}")
            seen.add(digest)
            if not row.get("source") or row["stage"] not in STAGES:
                raise ValueError(f"Missing source or stage for {path}")
            groups[split].append(dict(row, path=path))
    for split, rows in groups.items():
        missing = set(SPLITS[split]) - {r["storm"] for r in rows}
        if missing:
            raise ValueError(f"Missing image data for {split}: {sorted(missing)}")
        rows.sort(key=lambda row: (row["storm"], _instant(row["time"])))
    return groups


def _metrics(name, rows, predicted):
    from sklearn.metrics import confusion_matrix, precision_recall_fscore_support

    actual = [row["stage"] for row in rows]
    cm = confusion_matrix(actual, predicted, labels=STAGES)
    p, r, f1, support = precision_recall_fscore_support(actual, predicted, labels=STAGES, zero_division=0)
    errors = np.array([abs(STAGES.index(a)-STAGES.index(b)) for a,b in zip(actual,predicted)])
    return dict(name=name, accuracy=float(np.mean(errors==0)), ordinal_mae=float(errors.mean()),
                macro_f1=float(f1[support>0].mean()), confusion=cm.tolist(),
                adjacent_errors=[dict(actual=a,predicted=b,count=int(cm[i,j])) for i,a in enumerate(STAGES)
                                 for j,b in enumerate(STAGES) if abs(i-j)==1 and cm[i,j]],
                per_class=[dict(stage=s, precision=float(p[i]), recall=float(r[i]), f1=float(f1[i]),
                                support=int(support[i])) for i,s in enumerate(STAGES)])


def _transition(rows, classes):
    # One pseudo-count per cell keeps novel paths possible. Only exact 3h pairs
    # from the same training storm contribute observed transitions.
    counts = np.ones((len(classes), len(classes)))
    for a,b in zip(rows,rows[1:]):
        if a["storm"] == b["storm"] and _hours(a["time"],b["time"]) == 3:
            counts[classes.index(a["stage"]),classes.index(b["stage"])] += 1
    return counts / counts.sum(axis=1, keepdims=True)


def _sequence_predictions(rows, emission, transition, weight, classes):
    from itertools import groupby
    pos = 0
    output = []
    for _, seq in groupby(rows,key=lambda r:r["storm"]):
        times = [r["time"] for r in seq]
        p, _ = _filter(emission[pos:pos+len(times)], transition, weight, times)
        output.extend(classes[i] for i in p.argmax(axis=1))
        pos += len(times)
    return output


def train(manifests, with_resnet):
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    from sklearn.utils.class_weight import compute_sample_weight

    groups = load_data(manifests)
    rows = groups["train"]
    x = {k: np.stack([model._features(r["path"]) for r in v]) for k,v in groups.items()}
    scaler = StandardScaler().fit(x["train"])
    z = {k: scaler.transform(a) for k,a in x.items()}
    y = [r["stage"] for r in rows]
    classes = [s for s in STAGES if s in y]
    conventional = LogisticRegression(C=0.2, class_weight="balanced", max_iter=1000).fit(z["train"], y)
    ranks = np.asarray([classes.index(t) for t in y])
    weights = compute_sample_weight("balanced", y)
    estimators = [LogisticRegression(C=0.2,max_iter=1000).fit(z["train"], ranks>k, sample_weight=weights)
                  for k in range(len(classes)-1)]
    matrix = _transition(rows, classes)
    a = dict(mean=scaler.mean_.tolist(), scale=scaler.scale_.tolist(),
             coef=[e.coef_[0].tolist() for e in estimators], intercept=[float(e.intercept_[0]) for e in estimators],
             transition=matrix.tolist())
    emission = {k:_ordinal(a,v) for k,v in x.items()}
    def ordinal_metrics(split, weight, name):
        pred = _sequence_predictions(groups[split], emission[split],matrix,weight,classes)
        return _metrics(name,groups[split],pred)
    validation = []
    for weight in (0.25, 0.5, 1.0):
        m = ordinal_metrics("validation",weight,"validation")
        validation.append(dict(weight=weight, ordinal_mae=m["ordinal_mae"],macro_f1=m["macro_f1"]))
    a["weight"] = min(validation,key=lambda r:(r["ordinal_mae"],-r["macro_f1"],r["weight"]))["weight"]
    test = groups["test"]
    comparisons = [_metrics("Balanced logistic regression",test,conventional.predict(z["test"])),
                   ordinal_metrics("test",0,"Ordinal image classifier"),
                   ordinal_metrics("test",a["weight"],"Transition-aware ordinal classifier")]
    resnet = dict(status="Not run",detail="Run python research.py --resnet for the frozen ImageNet benchmark.",examples=[])
    if with_resnet:
        from resnet_experiment import run
        resnet, predicted = run(groups)
        comparisons.append(_metrics("Frozen ResNet-18 + balanced linear head",test,predicted))
    report = dict(splits=SPLITS, counts={k:len(v) for k,v in groups.items()}, stages=STAGES,
                  supported_stages=classes, unsupported_stages=[s for s in STAGES if s not in classes],
                  comparison=comparisons, ordinal_model=a, validation=validation, resnet=resnet,
                  macro_f1_definition="Unweighted mean across stages with test observations.",
                  test_records=[dict(storm=r["storm"],time=r["time"],actual=r["stage"],predicted=p)
                                for r,p in zip(test,_sequence_predictions(test,emission["test"],matrix,a["weight"],classes))])
    model._save("research.json",report)
    return report


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest",nargs="+", default=["training/incyde/manifest.json"])
    parser.add_argument("--resnet",action="store_true")
    args = parser.parse_args()
    result = train(args.manifest,args.resnet)
    print(json.dumps({r["name"]: {"accuracy":r["accuracy"],"ordinal_mae":r["ordinal_mae"]} for r in result["comparison"]},indent=2))
