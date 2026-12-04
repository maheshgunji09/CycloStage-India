"""Build the 2026 operational archive from reviewed IMD transcriptions and original panels."""
import csv
import json
import shutil
import hashlib
from urllib.parse import urlparse
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "datasets"
IST = timezone(timedelta(hours=5, minutes=30))
NAMES = ["Arnab", "Murasu", "Akvan"]
STAGES = ["D", "DD", "CS", "SCS", "VSCS", "ESCS", "SuCS"]


def save(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf8")


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf8") as out:
        writer = csv.DictWriter(out, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def build():
    sources = json.loads((DATA / "bulletins.json").read_text())
    summaries = []
    seen_hashes=set()
    for storm in NAMES:
        folder = DATA / (storm.lower() + "_2026")
        inputs = list(csv.DictReader((folder / "reviewed.csv").read_text().splitlines()))
        info=json.loads((folder/"lifecycle.json").read_text())
        rows = []
        for fields in inputs:
            time = datetime.strptime(fields["utc"], "%m%d%H").replace(year=2026, tzinfo=timezone.utc)
            stamp = time.isoformat().replace("+00:00", "Z")
            if rows and stamp <= rows[-1]["time"]:
                raise ValueError(f"Duplicate or unordered observation: {storm} {stamp}")
            lat, lon = float(fields["lat"]), float(fields["lon"])
            if not (-90 <= lat <= 90 and -180 <= lon <= 180 and fields["stage"] in STAGES):
                raise ValueError(fields)
            source = sources[fields["doc"]]
            if urlparse(source).scheme!="https" or not (urlparse(source).hostname or "").endswith(".imd.gov.in"):
                raise ValueError(f"Expected an official IMD source: {source}")
            stage = fields["stage"]
            wind = int(fields["kt"]) if fields["kt"] else None
            low, high, gust = (int(fields[k]) if fields[k] else None for k in ("low","high","gust"))
            if low and (high < low or gust < high):
                raise ValueError(f"Inconsistent wind units: {fields}")
            quality_note = None
            if low and wind and not low-4 <= wind*1.852 <= high+4:
                if not sources.get(fields["extra"]):
                    raise ValueError(f"Unexplained wind discrepancy: {fields}")
                quality_note = f"Supplementary advisory gives {wind} kt. Position bulletin gives {low}–{high} km/h."
            prev = rows[-1] if rows else {}
            past = next((r for r in rows if datetime.fromisoformat(r["time"]) == time-timedelta(hours=6)), {})
            row = dict(storm=storm, cyclone_id={"Arnab":"BOB/08/2026","Murasu":"BOB/09/2026","Akvan":"BOB/10/2026"}[storm], year=2026, basin="Bay of Bengal",
                       time=stamp, time_ist=time.astimezone(IST).isoformat(), lat=lat, lon=lon, stage=stage,
                       quality_note=quality_note, wind=wind, wind_kmh=round(wind*1.852,1) if wind else None,
                       wind_min_kmh=low, wind_max_kmh=high, gust_kmh=gust,
                       pressure=int(fields["hpa"]) if fields["hpa"] else None,
                       previous_stage=prev.get("stage"), transition=stage!=prev["stage"] if prev else None,
                       wind_change_6h=wind-past["wind"] if wind and past.get("wind") else None,
                       formation_date=info["formation"],remnant_date=info["remnant"],landfall=info["landfall"],landfall_time=info["landfall_time"],landfall_source=info["landfall_source"],
                       movement_direction=fields.get("direction") or None, movement_kmh=int(fields["speed"]) if fields.get("speed") else None,
                       image_source=None,image_page=int(fields["page"]) if fields.get("page") else None,original_image=None,source=source, supplementary_source=sources.get(fields["extra"]), status="Preliminary IMD operational record",
                       image=None, scan_start=None, scan_end=None, sensor=None, channel=None)
            if fields["scan"]:
                start,end=fields["scan"].split("-")
                def scan_time(clock):
                    return time.replace(hour=int(clock[:2]), minute=int(clock[2:])).isoformat().replace("+00:00","Z")
                row.update(scan_start=scan_time(start), scan_end=scan_time(end), sensor="INSAT-3"+fields["sensor"], channel="Thermal IR1")
                if fields.get("day_offset"):
                    for key in ("scan_start","scan_end"):
                        row[key]=(datetime.fromisoformat(row[key])+timedelta(days=int(fields["day_offset"]))).isoformat().replace("+00:00","Z")
                if row["scan_end"] <= row["scan_start"] or abs((datetime.fromisoformat(row["scan_start"])-time).total_seconds())>10800:
                    raise ValueError(fields)
                image_source=sources.get(fields.get("image_doc"),source)
                stem=image_source.rsplit("/",1)[1].removesuffix(".pdf")
                path=folder/"satellite_images"/stage/(stem+".webp")
                path.parent.mkdir(exist_ok=True,parents=True)
                original=next((folder/"original_images").glob(stem+".*"))
                row.update(original_image=original.relative_to(ROOT).as_posix(),image_source=image_source)
                with Image.open(original) as panel:
                    w,h=panel.size
                    if fields["sensor"]=="DS":
                        x,y=.143+(lon-50)*.0143,.855-lat*.0148
                    elif fields.get("domain")=="wide":
                        x,y=.015+(lon-40)*.0134,.771-lat*.0142
                    else:
                        x,y=.011+(lon-74)*.037,.955-lat*.034
                    radius=w*.125
                    panel.crop(tuple(round(k) for k in (w*x-radius,h*y-radius,w*x+radius,h*y+radius))).resize((256,256),Image.Resampling.LANCZOS).save(path,quality=91)
                row["image"]=path.relative_to(ROOT).as_posix()
                digest=hashlib.sha256(path.read_bytes()).hexdigest()
                if digest in seen_hashes: raise ValueError(f"Repeated image: {path}")
                seen_hashes.add(digest)
            rows.append(row)
        save(folder/"cyclone_track.json",rows)
        write_csv(folder/"metadata.csv",rows)
        write_csv(folder/"stage_transitions.csv",[{k:r[k] for k in ("time","previous_stage","stage","transition","wind_change_6h")} for r in rows])
        save(folder/"sources.json",sorted({u for r in rows for u in (r["source"],r["supplementary_source"],r["image_source"],info["landfall_source"]) if u}))
        images=[r for r in rows if r["image"]]
        scans={(r["sensor"],r["scan_start"]) for r in images}
        if len(scans)!=len(images):
            raise ValueError(f"Repeated satellite scan: {storm}")
        # First and last frames anchor the presentation. Select intervening stages
        # before filling remaining slots with the most distant observations.
        selected=[0,len(images)-1]
        while len(set(selected)) < min(len(images),4):
            used_stages={images[i]["stage"] for i in selected}
            choices=(i for i in range(len(images)) if i not in selected)
            selected.append(max(choices,key=lambda i:(images[i]["stage"] not in used_stages,min(abs(i-j) for j in selected))))
        sample_folder=ROOT/"Sample Images"/storm
        sample_folder.mkdir(parents=True,exist_ok=True)
        sample_rows=[images[i] for i in sorted(set(selected))]
        for i,row in enumerate(sample_rows,1):
            shutil.copyfile(ROOT/row["image"],sample_folder/f"sample-{i}.webp")
        save(sample_folder/"manifest.json",sample_rows)
        info=json.loads((folder/"lifecycle.json").read_text())
        summaries.append(dict(name=storm, records=len(rows),images=len(images),thumbnail=images[0]["image"],
            min_pressure=min((r["pressure"] for r in rows if r["pressure"]),default=None),
            max_scan_offset_minutes=max(abs((datetime.fromisoformat(r["scan_start"])-datetime.fromisoformat(r["time"])).total_seconds())/60 for r in images),
            first=rows[0]["time"],last=rows[-1]["time"],stages=dict(Counter(r["stage"] for r in rows)),
            image_stages=dict(Counter(r["stage"] for r in images)), peak=max((r["stage"] for r in rows),key=STAGES.index),
            wind_upper=max(r["wind_max_kmh"] or 0 for r in rows),missing={k:sum(r[k] is None for r in rows) for k in rows[0]},**info))
    save(DATA/"recent.json",summaries)


if __name__=="__main__":
    build()
