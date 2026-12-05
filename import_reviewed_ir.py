"""Import reviewed IR storm crops with an exact UTC match to an existing IMD position.

Input JSON rows need file, storm, time, image_source, sensor, channel,
crop_box [left, top, right, bottom] and annotation_free=true. Use local source
files exported from the official archive. Preserve their original product IDs.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
from urllib.parse import urlparse
from datetime import datetime,timezone
from PIL import Image
from model import ROOT
from prepare_images import replace_bytes
from stage_study import tracks,split


def ingest(manifest):
    folder=ROOT/"training/mosdac"
    folder.mkdir(parents=True,exist_ok=True)
    dest=folder/"manifest.json"
    known=json.loads(dest.read_text()) if dest.exists() else []
    index={(r["storm"],r["time"]):r for r in tracks()}
    occupied=set()
    for listing in (ROOT/"training").glob("*/manifest.json"):
        for r in json.loads(listing.read_text(encoding="utf-8-sig")):occupied.add((r["storm"],r["time"]))
    additions=[]
    for item in json.loads(manifest.read_text(encoding="utf-8-sig")):
        t=datetime.fromisoformat(item["time"])
        if t.utcoffset() is None:raise ValueError("Source scan time requires a timezone")
        utc=t.astimezone(timezone.utc).isoformat().replace("+00:00","Z")
        key=item["storm"],utc
        if key in occupied:continue
        source=urlparse(item["image_source"])
        if source.scheme!="https" or source.hostname not in {"mosdac.gov.in","www.mosdac.gov.in","mausam.imd.gov.in","rsmcnewdelhi.imd.gov.in","internal.imd.gov.in"}:
            raise ValueError("Supply the official satellite product or bulletin URL")
        if key not in index or index[key].get("quality_note") or split(key[0]) not in {"train","validation","test"}:
            raise ValueError(f"Missing eligible historical IMD observation: {key}")
        if item["annotation_free"] is not True or not all(item.get(k) for k in ("sensor","channel","product_id")):
            raise ValueError("Review the crop for annotations and supply sensor, channel and product ID")
        with Image.open(manifest.parent/item["file"]) as im:
            l,t,r,b=item["crop_box"]
            if not (0<=l<r<=im.width and 0<=t<b<=im.height):raise ValueError("Invalid crop bounds")
            buf=io.BytesIO();im.crop((l,t,r,b)).convert("L").save(buf,"PNG")
        blob=buf.getvalue();name=hashlib.sha256(blob).hexdigest()+".png"
        if (folder/name).exists() or any(n==name for n,_ in additions):raise ValueError(f"Duplicate crop: {key}")
        additions.append((name,blob))
        known.append(dict(index[key],image=name,**{k:item[k] for k in ("sensor","channel","product_id","image_source","crop_box")}))
        occupied.add(key)
    for name,blob in additions:replace_bytes(folder/name,blob)
    replace_bytes(dest,json.dumps(known,indent=2).encode())


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest",type=Path)
    ingest(parser.parse_args().manifest)
