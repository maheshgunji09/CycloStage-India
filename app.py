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


def analyze_batch(batch, engine="baseline"):
    previews, paths = [], []
    for _, raw, _ in batch:
        with Image.open(io.BytesIO(raw)) as image:
            if image.width * image.height > 16_000_000:
                raise ValueError("Select images smaller than 16 megapixels.")
            thumbnail = ImageOps.exif_transpose(image).convert("RGB")
            thumbnail.thumbnail((420,420))
            buffer = io.BytesIO()
            thumbnail.save(buffer,format="JPEG",quality=78)
            previews.append(jpeg_uri(buffer.getvalue()))
        paths.append(io.BytesIO(raw))
    if engine == "hybrid":
        from stage_study import predict
        probs=predict(paths,records("models/hybrid.json"))
        return [max(p,key=p.get) for p in probs],previews,probs,[False]*len(paths)
    if engine == "transition":
        from research import predict_sequence
        rows = [r for _,_,r in batch]
        times = None
        if all(rows) and len({r["storm"] for r in rows}) == 1:
            sequence = [r.get("scan_start") or r["time"] for r in rows]
            if len(set(sequence)) == len(sequence):
                times = sequence
        output = predict_sequence(paths,times)
        return ([r["stage"] for r in output],previews,[r["probabilities"] for r in output],
                [r["used_transition"] for r in output])
    probabilities = model.predict_probabilities(paths) if model.model_available() else [{} for _ in paths]
    return [max(p,key=p.get) if p else None for p in probabilities], previews, probabilities, [False]*len(batch)


VIEWS = {
    "overview": ("Overview", "Archive at a glance"),
    "explorer": ("Track explorer", "Explore the Indian Ocean"),
    "analysis": ("Multi-image analysis", "Classify satellite observations"),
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


@lru_cache(maxsize=1)
def known_images():
    rows = all_samples() + historical_frames()
    return {hashlib.sha256((ROOT/r["image"]).read_bytes()).digest():r for r in rows}


@app.get("/presentation/download")
def offline_deck():
    samples = sample_collection(request.args.get("storm"))[:4]
    batch = [(Path(r["image"]).name,(ROOT/r["image"]).read_bytes(),r) for r in samples]
    estimates, previews, probabilities, _ = analyze_batch(batch)
    slides = list(zip(samples,estimates,previews,probabilities))
    html = render_template("presentation.html",map_html=build_explorer_html(True),slides=slides,
                           stages=STAGES, local_time=local_time)
    return Response(html,mimetype="text/html",headers={"Content-Disposition":"attachment; filename=Cyclone-Atlas.html"})

@app.route("/explorer")
def explorer():
    return Response(build_explorer_html(), mimetype="text/html",headers={"Cache-Control":"public, max-age=300"})


@app.route("/api/analyze", methods=["POST"])
def api_analyze():
    samples = records("samples.json")
    batch = []

    if request.is_json:
        payload = request.get_json(silent=True) or {}
        if not isinstance(payload, dict):
            return jsonify(error="Expected an object with sample_indices."), 400
        collection = payload.get("collection", "Amphan")
        if collection not in ["Amphan"] + [s["name"] for s in records("datasets/recent.json")]:
            return jsonify(error="Unknown sample collection."),400
        samples = sample_collection(collection)
        indices = payload.get("sample_indices", [])
        if not isinstance(indices, list) or not indices or len(indices) > 4:
            return jsonify(error="Select between 1 and 4 sample observations."), 400
        for idx in indices:
            if type(idx) is not int or idx < 0 or idx >= len(samples):
                return jsonify(error="Invalid sample selection."), 400
            row = samples[idx]
            path = ROOT / row["image"]
            batch.append((path.name, path.read_bytes(), row))
    else:
        files = request.files.getlist("images")
        if not files:
            return jsonify(error="Choose at least one image."), 400
        if len(files) > 4:
            return jsonify(error="Select at most four images per briefing."), 400
        known = known_images()
        for file in files:
            raw = file.read()
            if not raw:
                return jsonify(error=f"Uploaded file '{file.filename}' is empty."), 400
            batch.append((file.filename or "upload.jpg", raw, known.get(hashlib.sha256(raw).digest())))

    if all(entry[2] for entry in batch):
        batch.sort(key=lambda entry: (entry[2]["storm"], entry[2]["time"]))

    engine = request.args.get("engine","baseline")
    if engine not in {"baseline","transition","hybrid"}:
        return jsonify(error="Unknown classifier."),400
    if engine=="transition" and not (ROOT/"models/research.json").exists():
        return jsonify(error="Research model unavailable."),503
    try:
        predictions, previews, probabilities, transition_flags = analyze_batch(batch,engine)
    except (ValueError, OSError, Image.DecompressionBombError) as exc:
        return jsonify(error=str(exc)), 400

    results = []
    paired = defaultdict(list)
    for (name, _, row), prediction, preview, probability, used in zip(batch, predictions, previews, probabilities, transition_flags, strict=True):
        record_data = None
        if row:
            paired[row["storm"]].append(row)
            record_data = dict(
                storm=row["storm"].title(),
                local_time=local_time(row["time"]),
                lat=row.get("lat"),
                lon=row.get("lon"),
                wind=row.get("wind"),
                stage_label=stage_name(row["stage"]),
                source=row.get("source"), pressure=row.get("pressure"),
                scan_start=row.get("scan_start"), transition=row.get("transition"),
                wind_range_kmh=[row.get("wind_min_kmh"),row.get("wind_max_kmh")],
                correct=prediction==row.get("stage_code",row["stage"]) if prediction else None,
                previous_stage=row.get("previous_stage"),sensor=row.get("sensor"),image_source=row.get("image_source"),
                ordinal_error=abs(model.STAGES.index(row.get("stage_code",row["stage"]))-model.STAGES.index(prediction)) if prediction else None,
            )
        results.append(
            dict(
                name=name,
                preview=preview,
                probabilities=probability,
                used_transition=used,
                record=record_data,
                prediction=prediction,
                prediction_label=stage_name(prediction) if prediction else None,
            )
        )

    summaries = []
    for name, series in paired.items():
        if len(series) > 1:
            summaries.append(
                f'Across the selected observations for {name}, the recorded stage began at {stage_name(series[0]["stage"]).lower()} and ended at {stage_name(series[-1]["stage"]).lower()}.'
            )

    return jsonify(results=results, summaries=summaries,engine=engine)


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
