"""Vercel-ready Flask web application for Cyclone Atlas | SIH26070."""
import csv
import base64
import hashlib
import io
import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

from flask import Flask, Response, jsonify, render_template, request, abort, send_file
from PIL import Image, ImageOps

import model

ROOT = Path(__file__).resolve().parent
IST = timezone(timedelta(hours=5, minutes=30))
STAGES = dict(
    D="Depression",
    DD="Deep Depression",
    CS="Cyclonic Storm",
    SCS="Severe Cyclonic Storm",
    VSCS="Very Severe Cyclonic Storm",
    ESCS="Extremely Severe Cyclonic Storm",
    SuCS="Super Cyclonic Storm",
)

app = Flask(__name__, static_folder="public/static", static_url_path="/static")
app.config["MAX_CONTENT_LENGTH"] = 12 * 1024 * 1024


@lru_cache(maxsize=32)
def records(name):
    path = ROOT / name
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else []


@lru_cache(maxsize=1)
def recent_tracks():
    return [r for info in records("datasets/recent.json")
            for r in records("datasets/"+info["name"].lower()+"_2026/cyclone_track.json")]


@lru_cache(maxsize=1)
def historical_frames():
    return [dict(r,image=folder+"/"+r["image"]) for folder in
            ("training/incyde","training/hudhud","training/historical","training/mosdac") for r in records(folder+"/manifest.json")]


@lru_cache(maxsize=1)
def all_tracks():
    return records("tracks.json")+records("datasets/hudhud_track.json")+records("datasets/historical_tracks.json")+recent_tracks()


def sample_collection(name=None):
    if name in {item["name"] for item in records("datasets/recent.json")}:
        return records("Sample Images/"+name+"/manifest.json")
    return records("samples.json")


def all_samples():
    return records("samples.json") + [r for r in recent_tracks() if r["image"]]


def local_time(value):
    return (
        datetime.fromisoformat(value.replace("Z", "+00:00"))
        .astimezone(IST)
        .strftime("%d %b %Y · %H:%M IST")
    )


def stage_name(code):
    return STAGES.get(code, code or "Unrecorded")


def jpeg_uri(raw):
    return "data:image/jpeg;base64," + base64.b64encode(raw).decode("ascii")


def make_thumbnail_uri(path, size=(220, 220), quality=80):
    with Image.open(path) as img:
        thumb = ImageOps.exif_transpose(img).convert("RGB")
        thumb.thumbnail(size)
        buf = io.BytesIO()
        thumb.save(buf, format="JPEG", quality=quality)
    return jpeg_uri(buf.getvalue())


@lru_cache(maxsize=2)
def build_explorer_html(offline=False):
    tracks = all_tracks()
    samples = all_samples()
    regions = records("regional_systems.json")
    template = (ROOT / "explorer.html").read_text(encoding="utf-8-sig")

    frames = {}
    all_rows = samples + historical_frames()
    estimates = archived_estimates()
    for row in all_rows:
        path = ROOT / row["image"]
        estimate = estimates.get(row["image"])
        frames[row["storm"] + "|" + row["time"]] = dict(
            src=make_thumbnail_uri(path,(96,96),52) if offline else '/thumbnail/'+quote(row['image']),
            stage=stage_name(estimate) if estimate else None,
        )

    rows = []
    for row in tracks:
        change = model.predict_change(row["lat"], row["lon"], row["wind"])
        rows.append(dict(row, change=round(change, 1) if change is not None else None))

    data = dict(
        tracks=rows, recent={r["name"]:r for r in records("datasets/recent.json")},
        regions=regions,
        stages=STAGES,
        frames=frames,
        coast=records("coastlines.json"),
        terrain=jpeg_uri((ROOT / "india-terrain.jpg").read_bytes()) if offline else "/terrain.jpg",
    )
    return template.replace("__DATA__", json.dumps(data).replace("<", r"\u003c"))


VIEWS = {
    "overview": ("Overview", "Archive at a glance"),
    "explorer": ("Track explorer", "Explore the Indian Ocean"),

    "broadcaster": ("Weather broadcaster", "Listen to a historical weather briefing"),
    "time": ("Cyclone time machine", "Replay a historical observation"),
    "comparison": ("Cyclone comparison", "Compare recorded storm evolution"),
    "transitions": ("Transition analysis", "Follow changes between recorded stages"),
    "forecast": ("Intensity forecast","Compare historical wind forecasts with observations"),
    "research": ("AI research laboratory", "Inspect experiments and model limitations"),
    "dataset": ("Dataset explorer", "Browse sourced observations and matched images"),
    "presentation": ("Presentation mode", "Present the archive offline or full screen"),
}


@lru_cache(maxsize=1)
def catalog():
    samples = all_samples()
    frames = { (r["storm"],r["time"]): r["image"] for r in samples }
    frames.update({(r["storm"],r["time"]):r["image"] for r in historical_frames()})
    from stage_study import split,windows
    markers=windows(all_tracks())
    image_metadata={r["image"]:r for r in all_samples()+historical_frames()}
    rows=[]
    for original in all_tracks():
        key=(original["storm"],original["time"])
        row=dict(original,image=frames.get(key),observation_id="|".join(key),partition=split(key[0]),
                 transition_window=markers[key])
        if row["image"]:
            meta=image_metadata[row["image"]]
            row.setdefault("image_source",meta.get("image_source") or meta["source"])
            if meta.get("sensor"):row["sensor"]=meta["sensor"]
            row.setdefault("scan_start",meta.get("scan_start") or row["time"])
        row.setdefault("cyclone_id",key[0]+"-"+key[1][:4])
        row.setdefault("sensor","INSAT-3D/3DR archive" if row["image"] else None)
        if key[0]=="Amphan" and row["image"]:row["sensor"]="INSAT-3D enhanced colour"
        row.setdefault("status","Reviewed IMD track" if not row.get("quality_note") else "Flagged IMD observation")
        rows.append(row)
    by_storm={}
    for row in sorted(rows,key=lambda r:(r["storm"],r["time"])):
        prev=by_storm.get(row["storm"])
        row.setdefault("transition",row["stage"]!=prev if prev else None)
        by_storm[row["storm"]]=row["stage"]
    groups = defaultdict(list)
    for r in rows:
        groups[r["storm"]].append(r)
    for series in groups.values():
        series.sort(key=lambda r:r["time"])
    return groups, frames


@lru_cache(maxsize=1)
def archived_estimates():
    names = list(dict.fromkeys(catalog()[1].values()))
    if not model.model_available():
        return {}
    cache=records("models/map_estimates.json") or {}
    if set(cache.get("stages",{}))==set(names) and cache.get("artifact")==hashlib.sha256((ROOT/"models/image.json").read_bytes()).hexdigest():
        return cache["stages"]
    return dict(zip(names,model.predict_images([ROOT/name for name in names]),strict=True))


@app.get("/")
def index():
    view = request.args.get("view","overview")
    if view not in VIEWS:
        abort(404)
    groups, frames = catalog()
    storm = request.args.get("storm")
    if storm not in groups:
        storm = next(iter(groups))
    samples = sample_collection(storm)
    return render_template("atlas.html", view=view, views=VIEWS, groups=groups, frames=frames,
                           recent=records("datasets/recent.json"), external=records("datasets/evaluation.json") if view=="research" else None, storm=storm, stages=STAGES, samples=samples, local_time=local_time,
                           resnet_study=records("models/expanded_resnet.json") if view=="research" else None,study=records("models/study.json") if view=="research" else None,
                           forecasts=records("models/forecast_study.json") if view=="forecast" else None,baseline=model.read_metrics(), change=records("models/change.json"),
                           voice_estimates=archived_estimates() if view=="broadcaster" else {},
                           research_available=(ROOT/"models/research.json").exists(),
                           research=records("models/research.json") if view=="research" else None)


@app.get("/frame/<path:name>")
def frame(name):
    if name not in catalog()[1].values():
        abort(404)
    return send_file(ROOT/name, conditional=True, max_age=86400)


@lru_cache(maxsize=256)
def thumbnail_bytes(name):
    with Image.open(ROOT/name) as image:
        thumb = ImageOps.exif_transpose(image).convert("RGB")
        thumb.thumbnail((220,220))
        data = io.BytesIO()
        thumb.save(data,format="JPEG",quality=80)
        return data.getvalue()


@app.get("/thumbnail/<path:name>")
def thumbnail(name):
    if name not in catalog()[1].values():
        abort(404)
    return send_file(io.BytesIO(thumbnail_bytes(name)),mimetype="image/jpeg",max_age=86400)


@app.get("/terrain.jpg")
def terrain():
    return send_file(ROOT/"india-terrain.jpg",max_age=86400)


@app.get("/explanation/<name>")
def explanation(name):
    examples=(records("models/research.json") or {}).get("resnet",{}).get("examples",[])
    examples=examples+(records("models/expanded_resnet.json") or {}).get("examples",[])
    allowed={Path(r["overlay"]).name:r["overlay"] for r in examples}
    if name not in allowed:
        abort(404)
    return send_file(ROOT/allowed[name],max_age=86400)


@app.get("/presentation/download")
def offline_deck():
    samples = sample_collection(request.args.get("storm"))[:4]
    paths = [ROOT / r["image"] for r in samples]
    previews = [make_thumbnail_uri(path, (420, 420), 78) for path in paths]
    probabilities = model.predict_probabilities(paths) if model.model_available() else [{} for _ in paths]
    estimates = [max(p, key=p.get) if p else None for p in probabilities]
    slides = list(zip(samples, estimates, previews, probabilities))
    html = render_template("presentation.html",map_html=build_explorer_html(True),slides=slides,
                           stages=STAGES, local_time=local_time)
    return Response(html,mimetype="text/html",headers={"Content-Disposition":"attachment; filename=Cyclone-Atlas.html"})

@app.route("/explorer")
def explorer():
    return Response(build_explorer_html(), mimetype="text/html",headers={"Cache-Control":"public, max-age=300"})


@app.get("/dataset-metadata.csv")
def dataset_metadata():
    rows=[{**r,"stage":stage_name(r.get("stage")),"previous_stage":stage_name(r["previous_stage"]) if r.get("previous_stage") else r.get("previous_stage")} for series in catalog()[0].values() for r in series]
    output=io.StringIO()
    writer=csv.DictWriter(output,fieldnames=sorted(set().union(*(r.keys() for r in rows))))
    writer.writeheader()
    writer.writerows(rows)
    return Response(output.getvalue(),mimetype="text/csv",headers={
        "Content-Disposition":"attachment; filename=cyclone-atlas-metadata.csv"})


@app.get("/recent-evaluation.json")
def external_evaluation():
    return send_file(ROOT/"datasets/evaluation.json",conditional=True)


@app.route("/api/health")
def health():
    return jsonify(status="ok", model_available=model.model_available())


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
