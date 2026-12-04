"""Score immutable deployed models against independent operational bulletin imagery."""
from hashlib import sha256
import json

import model
import research
from build_recent import DATA, NAMES, ROOT, STAGES, save


def metrics(rows):
    if not rows:
        return None
    predictions=[r["prediction"] for r in rows]
    report=research._metrics("external",rows,predictions)
    errors=[abs(STAGES.index(r["stage"])-STAGES.index(r["prediction"])) for r in rows]
    report.update(count=len(rows),correct=errors.count(0),
                  neighbouring_accuracy=sum(e<=1 for e in errors)/len(rows),
                  weighted_f1=sum(c["f1"]*c["support"] for c in report["per_class"])/len(rows))
    return report


def evaluate():
    historical=json.loads((ROOT/"training/incyde/manifest.json").read_text(encoding="utf-8-sig"))
    model_report=model._artifact("research.json")
    baseline=model.read_metrics()
    report=dict(stage_order=STAGES,unsupported=model_report["unsupported_stages"],
                historical_baseline_accuracy=baseline["accuracy"],
                historical_research=model_report["comparison"],
                research_splits=research.SPLITS,models={})
    for label,artifact,training in [("Image baseline","image.json",baseline["train_storms"]),
                                    ("Ordinal transition model","research.json",research.SPLITS["train"])]:
        names={n.casefold() for n in training}
        if names.intersection(n.casefold() for n in NAMES):
            raise ValueError("External storm in training split")
        result=dict(artifact_sha256=sha256((ROOT/"models"/artifact).read_bytes()).hexdigest(),
                    last_training_observation=max(r["time"] for r in historical if r["storm"].casefold() in names),
                    cyclones={}, predictions=[])
        for name in NAMES:
            folder=DATA/(name.lower()+"_2026")
            rows=[r for r in json.loads((folder/"cyclone_track.json").read_text()) if r["image"]]
            paths=[ROOT/r["image"] for r in rows]
            if artifact=="image.json":
                outputs=[dict(stage=max(p,key=p.get),probabilities=p,used_transition=False)
                         for p in model.predict_probabilities(paths)]
            else:
                outputs=research.predict_sequence(paths,[r["scan_start"] for r in rows])
            for row,out in zip(rows,outputs,strict=True):
                row.update(prediction=out["stage"],probabilities=out["probabilities"],used_transition=out["used_transition"])
            result["cyclones"][name]=metrics(rows)
            result["predictions"].extend(rows)
        rows=result["predictions"]
        result.update(combined=metrics(rows),changed_since_previous_record=metrics([r for r in rows if r["transition"] is True]),
                      stable_since_previous_record=metrics([r for r in rows if r["transition"] is False]))
        report["models"][label]=result
    save(DATA/"evaluation.json",report)
    for name in NAMES:
        save(DATA/(name.lower()+"_2026")/"evaluation.json",{key:r["cyclones"][name] for key,r in report["models"].items()})


if __name__=="__main__":
    evaluate()
