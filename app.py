"""Offline historical cyclone dashboard for SIH26070."""
import hashlib
import io
import json
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from PIL import Image, ImageOps

import model

ROOT = Path(__file__).resolve().parent
IST = timezone(timedelta(hours=5, minutes=30))
STAGES = dict(D="Depression", DD="Deep depression", CS="Cyclonic storm",
              SCS="Severe cyclonic storm", VSCS="Very severe cyclonic storm",
              ESCS="Extremely severe cyclonic storm", SuCS="Super cyclonic storm")
st.set_page_config(page_title="Cyclone Atlas | SIH26070", page_icon="🌀", layout="wide")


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


@st.cache_data
def base_map():
    x, y = [], []
    for ring in records("coastlines.json"):
        for lon, lat in ring:
            x.append(lon)
            y.append(lat)
        x.append(None)
        y.append(None)
    fig = go.Figure(go.Scatter(x=x, y=y, mode="lines", fill="toself", fillcolor="#304a50",
                               line=dict(color="#819d9b", width=1), hoverinfo="skip"))
    for lon, lat, label in [(78,23,"I N D I A"),(65.5,15,"Arabian Sea"),(89,15,"Bay of Bengal"),
                            (80.8,6.3,"Sri Lanka"),(75,3,"Indian Ocean")]:
        fig.add_annotation(x=lon,y=lat,text=label,showarrow=False,font=dict(size=14,color="#b9cccd"))
    axis = dict(showgrid=True, gridcolor="#243943", zeroline=False, color="#a1b9bf", dtick=5)
    fig.update_layout(height=465, margin=dict(l=35,r=8,t=10,b=28), plot_bgcolor="#152c39",
                      paper_bgcolor="#152c39", showlegend=False, dragmode="pan",
                      xaxis=dict(**axis, range=[58,101],ticksuffix="°E"),
                      yaxis=dict(**axis, range=[2,35],ticksuffix="°N",scaleanchor="x",scaleratio=1.05))
    return fig


def map_view(rows, index, key):
    fig = base_map()
    row = rows[index]
    fig.add_scatter(x=[r["lon"] for r in rows], y=[r["lat"] for r in rows], mode="lines+markers",
                    line=dict(color="#66ccb5",width=2), marker=dict(size=7),
                    text=[f'{local_time(r["time"])}<br>{stage(r["stage"])}' for r in rows],
                    hovertemplate="%{text}<extra></extra>")
    fig.add_scatter(x=[row["lon"]], y=[row["lat"]], mode="markers",
                    marker=dict(color="#ffbc62",size=17,line=dict(width=3,color="#fff1d2")),
                    hovertemplate="Selected observation<extra></extra>")
    fig.update_layout(uirevision=key)
    def select_point():
        points = st.session_state[key].selection.points
        if points and points[-1]["curve_number"] == 1:
            st.session_state[key + "time"] = points[-1]["point_index"]
    st.plotly_chart(fig, theme=None, key=key, selection_mode="points", on_select=select_point,
                    config={"displaylogo": False, "scrollZoom": True})


def archive(tracks, samples):
    st.title("Cyclone track explorer")
    groups = defaultdict(list)
    for row in tracks:
        groups[row["storm"]].append(row)
    if not groups:
        st.info("The local track archive is empty.")
        return
    storm = st.selectbox("Historical cyclone", groups.keys())
    rows = sorted(groups[storm], key=lambda r:r["time"])
    key = "track_" + storm
    index = st.session_state.get(key + "time", max(range(len(rows)),key=lambda i:rows[i].get("wind") or 0))
    row = rows[index]
    left, right = st.columns([2.3,1], gap="medium")
    with left:
        map_view(rows, index, key)
        if len(rows)>1:
            st.select_slider("Observation timeline", options=range(len(rows)),value=index,
                             format_func=lambda i:local_time(rows[i]["time"]),key=key+"time")
        st.caption("IMD historical track · Amber marks the selected observation · Coastline from Natural Earth")
    with right:
        with st.container(border=True):
            st.caption("HISTORICAL OBSERVATION")
            st.subheader(storm.title())
            st.write(local_time(row["time"]))
            st.markdown(f'**{stage(row["stage"])}**')
            a,b=st.columns(2)
            a.metric("Sustained wind",f'{row["wind"]} kt' if row.get("wind") is not None else "—")
            b.metric("Pressure",f'{row["pressure"]} hPa' if row.get("pressure") else "—")
            st.caption(f'{row["lat"]}°N  ·  {row["lon"]}°E')
            if row.get("wind") is not None:
                delta = model.predict_change(row["lat"],row["lon"],row["wind"])
                if delta is not None:
                    st.write(f"Experimental six-hour wind change: {delta:+.1f} kt")
            st.link_button("Observation source",row["source"])
        for sample in samples:
            if sample["storm"].casefold()==storm.casefold() and local_time(sample["time"])==local_time(row["time"]):
                st.image(str(ROOT/sample["image"]),caption="Satellite observation")
                break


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
    report=model.read_metrics()
    if not report:
        st.info("Evaluation results will appear after training and testing on separate storms.")
        return
    st.json(report,expanded=1)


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
