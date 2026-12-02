"""Offline intensity baselines for Indian cyclone imagery and IMD best tracks."""
import argparse
import hashlib
import json
import os
import tempfile
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps


ROOT = Path(__file__).resolve().parent
ARTIFACTS = ROOT / "models"
STAGES = ["D", "DD", "CS", "SCS", "VSCS", "ESCS", "SuCS"]


def _save(name, payload):
    ARTIFACTS.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=ARTIFACTS, delete=False, encoding="utf-8") as f:
        json.dump(payload, f, allow_nan=False)
    os.replace(f.name, ARTIFACTS / name)


@lru_cache(maxsize=4)
def _load(path, mtime):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _artifact(name):
    path = ARTIFACTS / name
    return _load(path, path.stat().st_mtime_ns) if path.is_file() else None


def model_available():
    return (ARTIFACTS / "image.json").is_file()


def read_metrics():
    model = _artifact("image.json")
    return model["metrics"] if model else None


def _features(path):
    # Use only pixel intensities. Strip the border where archival products often
    # print names, dates, or legends. Inputs should already be storm-centred.
    with Image.open(path) as image:
        if image.width * image.height > 24_000_000:
            raise ValueError("Image exceeds 24 megapixels.")
        image = ImageOps.exif_transpose(image).convert("L")
        w, h = image.size
        image = image.crop((w // 12, h // 12, w - w // 12, h - h // 12))
        p = np.asarray(image.resize((64, 64), Image.Resampling.BILINEAR), dtype=float) / 255
    blocks = p.reshape(4, 16, 4, 16)
    return np.r_[blocks.mean(axis=(1, 3)).ravel(), blocks.std(axis=(1, 3)).ravel(),
                 np.histogram(p, bins=12, range=(0, 1))[0] / p.size,
                 np.abs(np.diff(p, axis=0)).mean(), np.abs(np.diff(p, axis=1)).mean()]


def _score(model, x):
    z = (np.asarray(x) - model["mean"]) / model["scale"]
    return z @ np.asarray(model["coef"]).T + model["intercept"]


def predict_images(paths):
    """Accept file paths or seekable PIL-compatible binary image streams."""
    model = _artifact("image.json")
    if model is None:
        raise RuntimeError("Train the image classifier with labelled storm images first.")
    if not paths:
        return []
    scores = _score(model, [_features(p) for p in paths])
    indices = (scores[:, 0] > 0).astype(int) if scores.shape[1] == 1 else scores.argmax(axis=1)
    return [model["classes"][i] for i in indices]


def predict_probabilities(paths):
    """Softmax probabilities from the deployed logistic regression coefficients."""
    artifact = _artifact("image.json")
    if not paths:
        return []
    if artifact is None:
        raise RuntimeError("Image model unavailable.")
    scores = _score(artifact, [_features(path) for path in paths])
    if scores.shape[1] == 1:
        scores = np.column_stack((np.zeros(len(scores)), scores[:, 0]))
    weights = np.exp(scores - scores.max(axis=1, keepdims=True))
    return [dict(zip(artifact["classes"], row.tolist(), strict=True))
            for row in weights / weights.sum(axis=1, keepdims=True)]


def _group_split(groups, labels=None):
    # Hold out one entire storm; maximise training coverage based only on
    # availability of classes. Use the storm name to break ties reproducibly.
    names = sorted(set(groups))
    if len(names) < 2:
        raise ValueError("Training and evaluation need at least two different storms.")
    if labels is not None:
        names.sort(key=lambda n: -len(set(labels[groups != n])))
    test = groups == names[0]
    return ~test, test


def _parameters(scaler, estimator):
    return {"mean": scaler.mean_.tolist(), "scale": scaler.scale_.tolist(),
            "coef": estimator.coef_.tolist(), "intercept": estimator.intercept_.tolist()}


def _reserved_storms():
    names = {"amphan"}
    samples = ROOT / "samples.json"
    if samples.exists():
        records = json.loads(samples.read_text(encoding="utf-8-sig"))
        names.update(row["storm"].strip().casefold() for row in records)
    return names


def train_images(manifests):
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import accuracy_score, confusion_matrix, precision_recall_fscore_support
    from sklearn.preprocessing import StandardScaler

    x, labels, groups, seen = [], [], [], set()
    reserved = _reserved_storms()
    for manifest in map(Path, manifests):
        for row in json.loads(manifest.read_text(encoding="utf-8-sig")):
            storm = row["storm"].strip().casefold()
            if storm in reserved:
                continue
            stage = row["stage"]
            if stage not in STAGES or not row.get("source") or not row.get("time"):
                raise ValueError(f"Expected a sourced, timestamped IMD stage in {row}")
            path = manifest.parent / row["image"]
            fingerprint = hashlib.sha256(path.read_bytes()).digest()
            if fingerprint in seen:
                raise ValueError(f"Duplicate training image: {path}")
            seen.add(fingerprint)
            x.append(_features(path))
            groups.append(storm)
            labels.append(stage)
    x, y, g = np.asarray(x), np.asarray(labels), np.asarray(groups)
    fit, test = _group_split(g, y)
    if len(set(y[fit])) < 2:
        raise ValueError("The training storms must cover at least two stages.")
    scaler = StandardScaler().fit(x[fit])
    clf = LogisticRegression(C=0.2, class_weight="balanced", max_iter=800)
    clf.fit(scaler.transform(x[fit]), y[fit])
    pred = clf.predict(scaler.transform(x[test]))
    cm = confusion_matrix(y[test], pred, labels=STAGES)
    p, r, f1, support = precision_recall_fscore_support(y[test], pred, labels=STAGES, zero_division=0)
    metrics = {
        "accuracy": float(accuracy_score(y[test], pred)), "stages": STAGES,
        "confusion": cm.tolist(), "train_storms": sorted(set(g[fit])), "test_storms": sorted(set(g[test])),
        "train_count": int(fit.sum()), "test_count": int(test.sum()),
        "training_stages": clf.classes_.tolist(),
        "per_class": [dict(stage=s, precision=float(p[i]), recall=float(r[i]), f1=float(f1[i]), support=int(support[i]))
                      for i, s in enumerate(STAGES)],
        "adjacent_errors": [dict(actual=s, predicted=t, count=int(cm[i, j]))
                            for i, s in enumerate(STAGES) for j, t in enumerate(STAGES)
                            if abs(i - j) == 1 and cm[i, j]],
    }
    _save("image.json", {**_parameters(scaler, clf), "classes": clf.classes_.tolist(), "metrics": metrics})
    return metrics


def train_change(path):
    """Fit six-hour wind change using only information known at observation time."""
    from sklearn.linear_model import Ridge
    from sklearn.preprocessing import StandardScaler

    observations = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    indexed = {(r["storm"], datetime.fromisoformat(r["time"].replace("Z", "+00:00"))): r
               for r in observations}
    features, targets, groups = [], [], []
    reserved = _reserved_storms()
    for (storm, when), r in indexed.items():
        if storm.strip().casefold() in reserved:
            continue
        future = indexed.get((storm, when + timedelta(hours=6)))
        if future and all(r.get(k) is not None for k in ("lat", "lon", "wind")) and future.get("wind") is not None:
            features.append([r["wind"]])
            targets.append(future["wind"] - r["wind"])
            groups.append(storm)
    x, y, g = np.asarray(features), np.asarray(targets), np.asarray(groups)
    fit, test = _group_split(g)
    scaler = StandardScaler().fit(x[fit])
    reg = Ridge(alpha=5.0).fit(scaler.transform(x[fit]), y[fit])
    pred = reg.predict(scaler.transform(x[test]))
    metrics = dict(test_storms=sorted(set(g[test])), train_storms=sorted(set(g[fit])),
                   train_count=int(fit.sum()), test_count=int(test.sum()),
                   mae_kt=float(np.abs(pred - y[test]).mean()), persistence_mae_kt=float(np.abs(y[test]).mean()))
    _save("change.json", {**_parameters(scaler, reg), "metrics": metrics})
    return metrics


def predict_change(lat, lon, wind):
    model = _artifact("change.json")
    if model is None or any(v is None for v in (lat, lon, wind)):
        return None
    return float(_score(model, [wind]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("train-images").add_argument("manifests", nargs="+")
    commands.add_parser("train-change").add_argument("tracks")
    args = parser.parse_args()
    result = train_images(args.manifests) if args.command == "train-images" else train_change(args.tracks)
    print(json.dumps(result, indent=2))

