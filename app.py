"""Vercel-ready Flask web application for Cyclone Atlas | SIH26070."""
import base64
import hashlib
import io
import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

from flask import Flask, Response, jsonify, render_template_string, request
from PIL import Image, ImageOps

import model

ROOT = Path(__file__).resolve().parent
IST = timezone(timedelta(hours=5, minutes=30))
STAGES = dict(
    D="Depression",
    DD="Deep depression",
    CS="Cyclonic storm",
    SCS="Severe cyclonic storm",
    VSCS="Very severe cyclonic storm",
    ESCS="Extremely severe cyclonic storm",
    SuCS="Super cyclonic storm",
)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 12 * 1024 * 1024


def records(name):
    path = ROOT / name
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else []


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


@lru_cache(maxsize=1)
def build_explorer_html():
    tracks = records("tracks.json")
    samples = records("samples.json")
    training = records("training/incyde/manifest.json")
    regions = records("regional_systems.json")
    template = (ROOT / "explorer.html").read_text(encoding="utf-8-sig")

    frames = {}
    all_rows = samples + [dict(r, image="training/incyde/" + r["image"]) for r in training]
    available = model.model_available()
    paths = [ROOT / r["image"] for r in all_rows]
    predictions = model.predict_images(paths) if (available and paths) else [None] * len(paths)

    for row, path, estimate in zip(all_rows, paths, predictions, strict=True):
        frames[row["storm"] + "|" + row["time"]] = dict(
            src=make_thumbnail_uri(path),
            stage=stage_name(estimate) if estimate else None,
        )

    rows = []
    for row in tracks:
        change = model.predict_change(row["lat"], row["lon"], row["wind"])
        rows.append(dict(row, change=round(change, 1) if change is not None else None))

    data = dict(
        tracks=rows,
        regions=regions,
        stages=STAGES,
        frames=frames,
        coast=records("coastlines.json"),
        terrain=jpeg_uri((ROOT / "india-terrain.jpg").read_bytes()),
    )
    return template.replace("__DATA__", json.dumps(data).replace("<", r"\u003c"))


def analyze_batch(batch):
    with TemporaryDirectory() as temp:
        paths = []
        previews = []
        for index, (_, raw, _) in enumerate(batch):
            path = Path(temp) / f"{index}.png"
            with Image.open(io.BytesIO(raw)) as im:
                if im.width * im.height > 16_000_000:
                    raise ValueError("Select images smaller than 16 megapixels.")
                im = ImageOps.exif_transpose(im).convert("RGB")
                im.save(path)
                thumb = im.copy()
                thumb.thumbnail((560, 560))
                buf = io.BytesIO()
                thumb.save(buf, format="JPEG", quality=85)
                previews.append(jpeg_uri(buf.getvalue()))
            paths.append(path)
        preds = model.predict_images(paths) if model.model_available() else [None] * len(paths)
        return preds, previews


PAGE_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Cyclone Atlas | SIH26070</title>
  <style>
    :root {
      --bg: #101a22;
      --surface: #1b2b35;
      --surface-2: #15232d;
      --border: #344955;
      --text: #edf4f4;
      --muted: #9fb4bc;
      --accent: #58d4b2;
      --accent-ink: #07221b;
      --warn: #ffbc62;
      --err: #ff7b7b;
      --radius: 10px;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      background: var(--bg);
      color: var(--text);
      font-family: "Segoe UI", system-ui, -apple-system, sans-serif;
      line-height: 1.45;
      min-height: 100vh;
      display: flex;
      flex-direction: column;
    }
    .topbar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      padding: 10px 20px;
      background: var(--surface-2);
      border-bottom: 1px solid var(--border);
      flex-wrap: wrap;
    }
    .brand {
      display: flex;
      align-items: center;
      gap: 10px;
      font-weight: 700;
      font-size: 1.05rem;
      letter-spacing: 0.01em;
    }
    .brand .dot { color: var(--accent); font-size: 1.25rem; }
    .brand .sub {
      font-weight: 500;
      font-size: 0.78rem;
      color: var(--muted);
      border-left: 1px solid var(--border);
      padding-left: 10px;
    }
    .tabs {
      display: flex;
      gap: 6px;
      flex-wrap: wrap;
    }
    .tab {
      background: transparent;
      color: var(--muted);
      border: 1px solid transparent;
      border-radius: 8px;
      padding: 7px 14px;
      font: inherit;
      font-size: 0.9rem;
      font-weight: 600;
      cursor: pointer;
      transition: background 0.15s, color 0.15s, border-color 0.15s;
    }
    .tab:hover { color: var(--text); background: #223542; }
    .tab.active {
      background: var(--surface);
      color: var(--accent);
      border-color: var(--border);
    }
    .view { display: none; flex: 1; }
    .view.active { display: block; }
    #view-explorer.active { display: flex; flex-direction: column; }
    iframe.explorer-frame {
      width: 100%;
      height: calc(100dvh - 54px);
      min-height: 520px;
      border: 0;
      display: block;
      background: #142231;
    }
    .container {
      max-width: 1120px;
      margin: 0 auto;
      padding: 24px 20px 44px;
    }
    h1 { margin: 0 0 8px; font-size: 1.7rem; }
    h2 { margin: 26px 0 10px; font-size: 1.2rem; }
    .caption { color: var(--muted); font-size: 0.88rem; margin: 4px 0 16px; }
    .card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 16px;
    }
    .seg {
      display: inline-flex;
      background: var(--surface-2);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 3px;
      gap: 4px;
      margin-bottom: 16px;
    }
    .seg button {
      background: transparent;
      color: var(--muted);
      border: 0;
      border-radius: 6px;
      padding: 6px 14px;
      font: inherit;
      font-size: 0.9rem;
      font-weight: 600;
      cursor: pointer;
    }
    .seg button.active {
      background: var(--accent);
      color: var(--accent-ink);
    }
    .samples-grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
      gap: 12px;
      margin-bottom: 16px;
    }
    .sample-card {
      display: flex;
      gap: 10px;
      align-items: center;
      padding: 10px;
      border-radius: 8px;
      border: 1px solid var(--border);
      background: var(--surface-2);
      cursor: pointer;
      user-select: none;
    }
    .sample-card.selected {
      border-color: var(--accent);
      background: #17343a;
    }
    .sample-card img {
      width: 54px;
      height: 54px;
      object-fit: cover;
      border-radius: 6px;
      flex-shrink: 0;
    }
    .sample-meta { font-size: 0.84rem; }
    .sample-meta strong { display: block; color: var(--text); }
    .sample-meta span { color: var(--muted); font-size: 0.78rem; }
    .upload-box {
      border: 1.5px dashed var(--border);
      border-radius: var(--radius);
      padding: 20px;
      background: var(--surface-2);
      margin-bottom: 14px;
      text-align: center;
    }
    .upload-box input[type="file"] {
      color: var(--text);
      margin-top: 8px;
    }
    .btn-primary {
      background: var(--accent);
      color: var(--accent-ink);
      border: 0;
      border-radius: 8px;
      padding: 10px 18px;
      font: inherit;
      font-weight: 700;
      cursor: pointer;
    }
    .btn-primary:disabled {
      opacity: 0.45;
      cursor: not-allowed;
    }
    .alert {
      padding: 10px 14px;
      border-radius: 8px;
      margin: 12px 0;
      font-size: 0.9rem;
      border: 1px solid var(--border);
      background: var(--surface);
    }
    .alert.error { border-color: var(--err); color: #ffd4d4; background: #341b20; }
    .alert.info { border-color: #46788e; background: #162b38; }
    .results-list { display: grid; gap: 14px; margin-top: 14px; }
    .brief-row {
      display: grid;
      grid-template-columns: minmax(180px, 260px) 1fr;
      gap: 18px;
      align-items: start;
    }
    .brief-row img {
      width: 100%;
      border-radius: 8px;
      border: 1px solid var(--border);
    }
    .brief-name { color: var(--muted); font-size: 0.8rem; margin-top: 6px; text-align: center; }
    .source-link {
      display: inline-block;
      margin-top: 8px;
      padding: 6px 12px;
      border-radius: 6px;
      border: 1px solid var(--border);
      color: var(--accent);
      text-decoration: none;
      font-size: 0.86rem;
      font-weight: 600;
    }
    .source-link:hover { background: #223845; }
    .kpi-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
      gap: 14px;
      margin: 16px 0 8px;
    }
    .kpi .label { color: var(--muted); font-size: 0.84rem; }
    .kpi .value { font-size: 1.9rem; font-weight: 700; margin-top: 4px; color: var(--accent); }
    table {
      width: 100%;
      border-collapse: collapse;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      overflow: hidden;
      font-size: 0.9rem;
    }
    th, td {
      padding: 9px 12px;
      border-bottom: 1px solid var(--border);
      text-align: left;
    }
    th { background: var(--surface-2); color: var(--muted); font-weight: 600; }
    td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; }
    td.diag { background: rgba(88, 212, 178, 0.14); font-weight: 700; color: var(--accent); }
    details {
      margin-top: 18px;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 12px 16px;
    }
    summary { cursor: pointer; font-weight: 600; }
    details table { margin-top: 12px; }
    @media (max-width: 680px) {
      .brief-row { grid-template-columns: 1fr; }
      iframe.explorer-frame { height: calc(100dvh - 96px); }
    }
  </style>
</head>
<body>
  <header class="topbar">
    <div class="brand">
      <span class="dot">◉</span>
      <span>Cyclone Atlas</span>
      <span class="sub">SIH26070 · Historical observations</span>
    </div>
    <nav class="tabs" aria-label="Workspaces">
      <button class="tab active" data-tab="explorer">Track explorer</button>
      <button class="tab" data-tab="briefing">Image briefing</button>
      <button class="tab" data-tab="evaluation">Model evaluation</button>
    </nav>
  </header>

  <section id="view-explorer" class="view active">
    <iframe class="explorer-frame" src="/explorer" title="Cyclone Atlas Track Explorer"></iframe>
  </section>

  <section id="view-briefing" class="view">
    <div class="container">
      <h1>Satellite image briefing</h1>
      <div class="seg" role="tablist" aria-label="Image source">
        <button type="button" class="active" data-mode="samples">Sample Images</button>
        <button type="button" data-mode="upload">Upload images</button>
      </div>

      <div id="panel-samples">
        <div class="samples-grid" id="samples-grid"></div>
      </div>

      <div id="panel-upload" hidden>
        <div class="upload-box">
          <div>Choose up to four cyclone images (<code>.jpg</code>, <code>.jpeg</code>, <code>.png</code>, <code>.webp</code>)</div>
          <input id="file-input" type="file" accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp" multiple>
          <div class="caption" id="upload-note" style="margin-bottom:0"></div>
        </div>
      </div>

      {% if model_available %}
      <p class="caption">Experimental classifier · Six trained stages. Super cyclonic storm has no training examples. The four Amphan report panels use a different image product.</p>
      {% else %}
      <div class="alert info">Archive briefing mode. Image-stage predictions become available after training.</div>
      {% endif %}

      <button id="analyze-btn" class="btn-primary" type="button">Analyze images</button>
      <div id="briefing-error" class="alert error" hidden></div>
      <div id="briefing-output"></div>
    </div>
  </section>

  <section id="view-evaluation" class="view">
    <div class="container">
      <h1>Classifier evaluation</h1>
      {% if change_metrics %}
      <p class="alert info">
        Six-hour wind-change model · Mean absolute error <strong>{{ "%.1f"|format(change_metrics.mae_kt) }} kt</strong> on {{ change_metrics.test_storms|join(", ") }}.
        Predicting unchanged wind gives {{ "%.1f"|format(change_metrics.persistence_mae_kt) }} kt.
      </p>
      {% endif %}

      {% if report %}
      <div class="kpi-grid">
        <div class="card kpi">
          <div class="label">Held-out accuracy</div>
          <div class="value">{{ "%.1f%%"|format(report.accuracy * 100) }}</div>
        </div>
        <div class="card kpi">
          <div class="label">Training frames</div>
          <div class="value">{{ report.train_count }}</div>
        </div>
        <div class="card kpi">
          <div class="label">Test frames</div>
          <div class="value">{{ report.test_count }}</div>
        </div>
      </div>
      <p class="caption">Trained on {{ report.train_storms|join(", ") }} · Tested on {{ report.test_storms|join(", ") }}</p>

      <h2>Per-stage performance</h2>
      <table>
        <thead>
          <tr><th>Stage</th><th class="num">Precision</th><th class="num">Recall</th><th class="num">F1</th><th class="num">Support</th></tr>
        </thead>
        <tbody>
          {% for row in report.per_class %}
          <tr>
            <td>{{ row.stage }}</td>
            <td class="num">{{ "%.3f"|format(row.precision) }}</td>
            <td class="num">{{ "%.3f"|format(row.recall) }}</td>
            <td class="num">{{ "%.3f"|format(row.f1) }}</td>
            <td class="num">{{ row.support }}</td>
          </tr>
          {% endfor %}
        </tbody>
      </table>

      <h2>Confusion matrix</h2>
      <p class="caption">Rows show the recorded stage. Columns show the predicted stage.</p>
      <table>
        <thead>
          <tr>
            <th>Actual \\ Predicted</th>
            {% for col in report.stages %}<th class="num">{{ col }}</th>{% endfor %}
          </tr>
        </thead>
        <tbody>
          {% for row in report.confusion %}
          {% set row_idx = loop.index0 %}
          <tr>
            <th>{{ report.stages[row_idx] }}</th>
            {% for val in row %}
            <td class="num {% if loop.index0 == row_idx %}diag{% endif %}">{{ val }}</td>
            {% endfor %}
          </tr>
          {% endfor %}
        </tbody>
      </table>

      <details>
        <summary>Neighbouring-stage errors</summary>
        {% if report.adjacent_errors %}
        <table>
          <thead><tr><th>Actual</th><th>Predicted</th><th class="num">Count</th></tr></thead>
          <tbody>
            {% for err in report.adjacent_errors %}
            <tr><td>{{ err.actual }}</td><td>{{ err.predicted }}</td><td class="num">{{ err.count }}</td></tr>
            {% endfor %}
          </tbody>
        </table>
        {% else %}
        <p class="caption" style="margin:10px 0 0">No adjacent-stage errors in this test split.</p>
        {% endif %}
      </details>
      {% else %}
      <div class="alert info">Evaluation results will appear after training and testing on separate storms.</div>
      {% endif %}
    </div>
  </section>

  <script>
    const SAMPLES = {{ samples_payload|tojson }};
    let mode = "samples";
    const selected = new Set(SAMPLES.slice(0, 4).map((_, i) => i));

    const tabs = document.querySelectorAll(".tab");
    const views = {
      explorer: document.getElementById("view-explorer"),
      briefing: document.getElementById("view-briefing"),
      evaluation: document.getElementById("view-evaluation"),
    };
    tabs.forEach(btn => btn.addEventListener("click", () => {
      tabs.forEach(b => b.classList.toggle("active", b === btn));
      Object.entries(views).forEach(([k, v]) => v.classList.toggle("active", k === btn.dataset.tab));
    }));

    const modeBtns = document.querySelectorAll(".seg button");
    const panelSamples = document.getElementById("panel-samples");
    const panelUpload = document.getElementById("panel-upload");
    const fileInput = document.getElementById("file-input");
    const analyzeBtn = document.getElementById("analyze-btn");
    const errorEl = document.getElementById("briefing-error");
    const outputEl = document.getElementById("briefing-output");
    const uploadNote = document.getElementById("upload-note");

    function esc(str) {
      return String(str).replace(/[&<>"']/g, ch => ({ "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;" }[ch]));
    }

    function syncAnalyzeState() {
      if (mode === "samples") {
        analyzeBtn.disabled = selected.size === 0;
      } else {
        const count = fileInput.files.length;
        analyzeBtn.disabled = count === 0 || count > 4;
      }
    }

    const samplesGrid = document.getElementById("samples-grid");
    SAMPLES.forEach((s, i) => {
      const card = document.createElement("div");
      card.className = "sample-card" + (selected.has(i) ? " selected" : "");
      card.innerHTML = `<img src="${s.thumb}" alt="${esc(s.label)}"><div class="sample-meta"><strong>${esc(s.storm)}</strong><span>${esc(s.local_time)}</span></div>`;
      card.addEventListener("click", () => {
        if (selected.has(i)) selected.delete(i);
        else if (selected.size < 4) selected.add(i);
        card.classList.toggle("selected", selected.has(i));
        syncAnalyzeState();
      });
      samplesGrid.appendChild(card);
    });

    modeBtns.forEach(btn => btn.addEventListener("click", () => {
      mode = btn.dataset.mode;
      modeBtns.forEach(b => b.classList.toggle("active", b === btn));
      panelSamples.hidden = mode !== "samples";
      panelUpload.hidden = mode !== "upload";
      errorEl.hidden = true;
      syncAnalyzeState();
    }));

    fileInput.addEventListener("change", () => {
      const files = Array.from(fileInput.files);
      if (files.length > 4) {
        uploadNote.textContent = "Select at most four images per briefing.";
      } else {
        uploadNote.textContent = files.length ? `${files.length} image(s) ready.` : "";
      }
      syncAnalyzeState();
    });

    analyzeBtn.addEventListener("click", async () => {
      errorEl.hidden = true;
      analyzeBtn.disabled = true;
      analyzeBtn.textContent = "Analyzing…";
      try {
        let res;
        if (mode === "samples") {
          res = await fetch("/api/analyze", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ sample_indices: Array.from(selected) }),
          });
        } else {
          const form = new FormData();
          for (const file of fileInput.files) form.append("images", file);
          res = await fetch("/api/analyze", { method: "POST", body: form });
        }
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || "Analysis failed.");
        renderBriefing(data);
      } catch (err) {
        errorEl.textContent = err.message;
        errorEl.hidden = false;
      } finally {
        analyzeBtn.textContent = "Analyze images";
        syncAnalyzeState();
      }
    });

    function renderBriefing(data) {
      if (!data.results || !data.results.length) {
        outputEl.innerHTML = "";
        return;
      }
      let html = `<h2>Weather briefing</h2><div class="results-list">`;
      for (const item of data.results) {
        let details = "";
        if (item.record) {
          const r = item.record;
          const pos = r.lat != null && r.lon != null ? ` near ${r.lat}°N, ${r.lon}°E` : "";
          const wind = r.wind != null ? `, with sustained winds of ${r.wind} knots` : "";
          details += `<p style="margin:0 0 8px"><strong>${esc(r.storm)} · ${esc(r.local_time)}</strong></p>`;
          details += `<p style="margin:0 0 8px">The archive places the system${pos} at the ${esc(r.stage_label)} stage${wind}.</p>`;
        }
        if (item.prediction_label) {
          details += `<p style="margin:0 0 8px">The image classifier estimates the stage as <strong>${esc(item.prediction_label)}</strong>.</p>`;
        } else if (!item.record) {
          details += `<p style="margin:0 0 8px">No matching archive record is available for this image.</p>`;
        }
        if (item.record && item.record.source) {
          details += `<a class="source-link" href="${esc(item.record.source)}" target="_blank" rel="noopener">Source record ↗</a>`;
        }
        html += `<div class="card brief-row">
          <div><img src="${item.preview}" alt="${esc(item.name)}"><div class="brief-name">${esc(item.name)}</div></div>
          <div>${details}</div>
        </div>`;
      }
      html += `</div>`;
      if (data.summaries && data.summaries.length) {
        html += data.summaries.map(s => `<div class="alert info">${esc(s)}</div>`).join("");
      }
      outputEl.innerHTML = html;
    }

    syncAnalyzeState();
  </script>
</body>
</html>
"""


@app.route("/")
def index():
    samples = records("samples.json")
    samples_payload = [
        dict(
            storm=row["storm"],
            local_time=local_time(row["time"]),
            label=f'{row["storm"]} · {local_time(row["time"])}',
            thumb=make_thumbnail_uri(ROOT / row["image"], size=(120, 120), quality=75),
        )
        for row in samples
    ]
    change = records("models/change.json")
    change_metrics = change.get("metrics") if change else None
    return render_template_string(
        PAGE_TEMPLATE,
        samples_payload=samples_payload,
        model_available=model.model_available(),
        change_metrics=change_metrics,
        report=model.read_metrics(),
    )


@app.route("/explorer")
def explorer():
    return Response(build_explorer_html(), mimetype="text/html; charset=utf-8")


@app.route("/api/analyze", methods=["POST"])
def api_analyze():
    samples = records("samples.json")
    batch = []

    if request.is_json:
        payload = request.get_json(silent=True) or {}
        indices = payload.get("sample_indices", [])
        if not isinstance(indices, list) or not indices or len(indices) > 4:
            return jsonify(error="Select between 1 and 4 sample observations."), 400
        for idx in indices:
            if not isinstance(idx, int) or idx < 0 or idx >= len(samples):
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
        known = {hashlib.sha256((ROOT / r["image"]).read_bytes()).digest(): r for r in samples}
        for file in files:
            raw = file.read()
            if not raw:
                return jsonify(error=f"Uploaded file '{file.filename}' is empty."), 400
            batch.append((file.filename or "upload.jpg", raw, known.get(hashlib.sha256(raw).digest())))

    if all(entry[2] for entry in batch):
        batch.sort(key=lambda entry: (entry[2]["storm"], entry[2]["time"]))

    try:
        predictions, previews = analyze_batch(batch)
    except (ValueError, OSError, Image.DecompressionBombError) as exc:
        return jsonify(error=str(exc)), 400

    results = []
    paired = defaultdict(list)
    for (name, _, row), prediction, preview in zip(batch, predictions, previews, strict=True):
        record_data = None
        if row:
            paired[row["storm"]].append(row)
            record_data = dict(
                storm=row["storm"].title(),
                local_time=local_time(row["time"]),
                lat=row.get("lat"),
                lon=row.get("lon"),
                wind=row.get("wind"),
                stage_label=stage_name(row["stage"]).lower(),
                source=row.get("source"),
            )
        results.append(
            dict(
                name=name,
                preview=preview,
                record=record_data,
                prediction=prediction,
                prediction_label=stage_name(prediction).lower() if prediction else None,
            )
        )

    summaries = []
    for name, series in paired.items():
        if len(series) > 1:
            summaries.append(
                f'Across the selected observations for {name}, the recorded stage began at {stage_name(series[0]["stage"]).lower()} and ended at {stage_name(series[-1]["stage"]).lower()}.'
            )

    return jsonify(results=results, summaries=summaries)


@app.route("/api/health")
def health():
    return jsonify(status="ok", model_available=model.model_available())


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
