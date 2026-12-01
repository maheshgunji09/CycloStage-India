"""Offline historical cyclone dashboard for SIH26070."""
import base64
import hashlib
import io
import json
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd
import streamlit as st
from PIL import Image, ImageOps

import model

ROOT = Path(__file__).resolve().parent
IST = timezone(timedelta(hours=5, minutes=30))
STAGES = dict(D="Depression", DD="Deep depression", CS="Cyclonic storm",
              SCS="Severe cyclonic storm", VSCS="Very severe cyclonic storm",
              ESCS="Extremely severe cyclonic storm", SuCS="Super cyclonic storm")
st.set_page_config(page_title="Cyclone Atlas | SIH26070", page_icon="🌀", layout="wide", initial_sidebar_state="collapsed")


@st.cache_data
def read_json(name, modified):
    return json.loads((ROOT / name).read_text(encoding="utf-8-sig"))


def records(name):
    path = ROOT / name
    return read_json(name, path.stat().st_mtime_ns) if path.exists() else []


def local_time(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(IST).strftime("%d %b %Y · %H:%M IST")


def stage(code):
    return STAGES.get(code, code or "Unrecorded")


def jpeg_uri(raw):
    return "data:image/jpeg;base64," + base64.b64encode(raw).decode("ascii")


@st.cache_data(show_spinner=False)
def explorer_html(tracks, samples, training, regions, template, version):
    frames = {}
    for row in samples + [dict(r,image="training/incyde/"+r["image"]) for r in training]:
        path = ROOT / row["image"]
        with Image.open(path) as img:
            thumb = img.convert("RGB")
            thumb.thumbnail((220,220))
            buffer = io.BytesIO()
            thumb.save(buffer,format="JPEG",quality=80)
        estimate = model.predict_images([path])[0] if model.model_available() else None
        frames[row["storm"]+"|"+row["time"]] = dict(src=jpeg_uri(buffer.getvalue()),stage=stage(estimate) if estimate else None)
    rows = []
    for row in tracks:
        change = model.predict_change(row["lat"],row["lon"],row["wind"])
        rows.append(dict(row,change=round(change,1) if change is not None else None))
    data = dict(tracks=rows, regions=regions, stages=STAGES, frames=frames,
                coast=records("coastlines.json"),terrain=jpeg_uri((ROOT/"india-terrain.jpg").read_bytes()))
    return template.replace("__DATA__",json.dumps(data).replace("<",r"\u003c"))


def archive(tracks,samples):
    template = (ROOT/"explorer.html").read_text(encoding="utf-8-sig")
    assets = ["models/image.json","models/change.json","india-terrain.jpg","coastlines.json"]
    version = tuple((ROOT/name).stat().st_mtime_ns if (ROOT/name).exists() else None for name in assets)
    html = explorer_html(tracks,samples,records("training/incyde/manifest.json"),
                         records("regional_systems.json"),template,version)
    st.html("""<style>
        .stMainBlockContainer {padding:0; max-width:100%}
        [data-testid="stHeader"] {position:relative; height:2.75rem}
        [data-testid="stMain"] iframe {height:calc(100dvh - 3rem); min-height:490px}
    </style>""")
    st.iframe(html,height=760)


@st.cache_resource
def executor():
    return ThreadPoolExecutor(max_workers=1)


def analyze(batch):
    with TemporaryDirectory() as temp:
        paths=[]
        for index, (_,raw,_) in enumerate(batch):
            path=Path(temp)/f"{index}.png"
            with Image.open(io.BytesIO(raw)) as im:
                if im.width*im.height>16_000_000:
                    raise ValueError("Select images smaller than 16 megapixels.")
                im=ImageOps.exif_transpose(im).convert("RGB")
                im.save(path)
            paths.append(path)
        return model.predict_images(paths) if model.model_available() else [None]*len(paths)


@st.fragment(run_every=0.5)
def pending():
    job=st.session_state.job
    if not job.done():
        st.info("Analyzing the selected observations…")
        return
    try:
        st.session_state.result = list(zip(st.session_state.batch, job.result(), strict=True))
    except (ValueError, OSError, Image.DecompressionBombError) as exc:
        st.session_state.analysis_error=str(exc)
    finally:
        del st.session_state.job
    st.rerun()


def lab(samples):
    st.title("Satellite image briefing")
    mode=st.segmented_control("Image source",["Sample Images","Upload images"],default="Sample Images",required=True)
    batch=[]
    if mode=="Sample Images":
        pick=st.multiselect("Presentation observations",range(len(samples)),default=list(range(min(len(samples),4))),
                            format_func=lambda i:f'{samples[i]["storm"]} · {local_time(samples[i]["time"])}',
                            max_selections=4)
        for i in pick:
            record=samples[i]
            path=ROOT/record["image"]
            batch.append((path.name,path.read_bytes(),record))
    else:
        files=st.file_uploader("Choose up to four cyclone images",type=["jpg","jpeg","png","webp"],accept_multiple_files=True)
        if len(files)>4:
            st.warning("Select at most four images per briefing.")
            return
        known={hashlib.sha256((ROOT/r["image"]).read_bytes()).digest():r for r in samples}
        for file in files:
            raw=file.getvalue()
            batch.append((file.name,raw,known.get(hashlib.sha256(raw).digest())))
    if all(entry[2] for entry in batch):
        batch.sort(key=lambda entry:(entry[2]["storm"],entry[2]["time"]))
    if model.model_available():
        st.caption("Experimental classifier · Six trained stages. Super cyclonic storm has no training examples. The four Amphan report panels use a different image product.")
    if not model.model_available():
        st.info("Archive briefing mode. Image-stage predictions become available after training.")
    if st.button("Analyze images",type="primary",disabled=not batch or "job" in st.session_state):
        st.session_state.pop("analysis_error",None)
        st.session_state.pop("result",None)
        st.session_state.batch=batch
        st.session_state.job=executor().submit(analyze,batch)
    if "job" in st.session_state:
        pending()
    if "analysis_error" in st.session_state:
        st.error(st.session_state.analysis_error)
    results=st.session_state.get("result",[])
    if results and [x[0] for x in results]==batch:
        st.subheader("Weather briefing")
        for (name,raw,row),prediction in results:
            left,right=st.columns([1,2])
            left.image(raw,caption=name)
            with right:
                if row:
                    st.markdown(f'**{row["storm"].title()} · {local_time(row["time"])}**')
                    position = f' near {row["lat"]}°N, {row["lon"]}°E' if row.get("lat") is not None and row.get("lon") is not None else ""
                    wind = f', with sustained winds of {row["wind"]} knots' if row.get("wind") is not None else ""
                    st.write(f'The archive places the system{position} at the {stage(row["stage"]).lower()} stage{wind}.')
                    st.link_button("Source record",row["source"])
                if prediction:
                    st.write(f"The image classifier estimates the stage as {stage(prediction).lower()}.")
                elif not row:
                    st.write("No matching archive record is available for this image.")
        paired=defaultdict(list)
        for (_,_,row),pred in results:
            if row: paired[row["storm"]].append(row)
        for name,series in paired.items():
            if len(series)>1:
                st.write(f'Across the selected observations for {name}, the recorded stage began at {stage(series[0]["stage"]).lower()} and ended at {stage(series[-1]["stage"]).lower()}.')


def evaluation():
    st.title("Classifier evaluation")
    change=records("models/change.json")
    if change:
        m=change["metrics"]
        st.write(f'Six-hour wind-change model · Mean absolute error {m["mae_kt"]:.1f} kt on {", ".join(m["test_storms"])}. Predicting unchanged wind gives {m["persistence_mae_kt"]:.1f} kt.')
    report=model.read_metrics()
    if not report:
        st.info("Evaluation results will appear after training and testing on separate storms.")
        return
    a,b,c=st.columns(3)
    a.metric("Held-out accuracy", f'{report["accuracy"]:.1%}')
    b.metric("Training frames", report["train_count"])
    c.metric("Test frames", report["test_count"])
    st.caption(f'Trained on {", ".join(report["train_storms"])} · Tested on {", ".join(report["test_storms"])}')
    st.subheader("Per-stage performance")
    st.dataframe(pd.DataFrame(report["per_class"]).round(3),hide_index=True)
    st.subheader("Confusion matrix")
    st.caption("Rows show the recorded stage. Columns show the predicted stage.")
    st.dataframe(pd.DataFrame(report["confusion"],index=report["stages"],columns=report["stages"]))
    with st.expander("Neighbouring-stage errors"):
        if report["adjacent_errors"]:
            st.dataframe(report["adjacent_errors"],hide_index=True)
        else:
            st.write("No adjacent-stage errors in this test split.")


st.sidebar.title("Cyclone Atlas")
st.sidebar.caption("SIH26070 · Historical observations")
view=st.sidebar.radio("Workspace",["Track explorer","Image briefing","Model evaluation"])
samples=records("samples.json")
if view=="Track explorer":
    archive(records("tracks.json"),samples)
elif view=="Image briefing":
    lab(samples)
else:
    evaluation()
