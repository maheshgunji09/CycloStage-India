"""Fetch timestamp-matched INCYDE frames using byte ranges from the published ZIP."""
import argparse
import io
import json
import os
import struct
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

import requests
from PIL import Image
from incyde_probe import Remote, url

ROOT = Path(__file__).resolve().parent
SOURCE = "https://doi.org/10.5281/zenodo.8015544"


def replace_bytes(path, payload):
    """Publish complete files atomically, including when ingestion is retried."""
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(payload)
    try:
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hudhud",action="store_true",help="Build the separate Hudhud research manifest")
    parser.add_argument("--historical",action="store_true",help="Build additional isolated historical storm frames")
    args=parser.parse_args()
    extended=args.hudhud
    historical=args.historical
    archive = zipfile.ZipFile(Remote())
    folder = ROOT / "training" / ("historical" if historical else "hudhud" if extended else "incyde")
    folder.mkdir(parents=True, exist_ok=True)
    jobs = []
    for row in json.loads((ROOT / ("datasets/historical_tracks.json" if historical else "datasets/hudhud_track.json" if extended else "tracks.json")).read_text()):
        if historical and not row["unique_storm_at_time"]:
            continue
        if not historical and row["storm"] not in ({"Hudhud"} if extended else {"Fani", "Tauktae", "Yaas", "Nivar"}) or row.get("quality_note"):
            continue
        stamp = datetime.fromisoformat(row["time"].replace("Z","+00:00"))
        name = stamp.strftime("%d%b%Y_%H%M_1.jpg").upper().replace(".JPG",".jpg")
        member = "Cropped_cyclone_data/Cropped_cyclone_images/" + name
        if member in archive.NameToInfo:
            jobs.append((row, archive.getinfo(member)))

    def fetch(job):
        row, info = job
        dest = folder / Path(info.filename).name
        if not dest.exists() or zlib.crc32(dest.read_bytes()) != info.CRC:
            start = info.header_offset
            end = start + info.compress_size + len(info.filename.encode()) + 4096
            response = requests.get(url, headers={"Range":f"bytes={start}-{end}"}, timeout=60, stream=True)
            with response:
                response.raise_for_status()
                if response.status_code != 206 or not response.headers["Content-Range"].startswith(f"bytes {start}-"):
                    raise ValueError("Archive server did not honor byte range")
                data = response.content
            n, m = struct.unpack_from("<HH", data, 26)
            payload = data[30+n+m:30+n+m+info.compress_size]
            if info.compress_type == zipfile.ZIP_DEFLATED:
                payload = zlib.decompress(payload, -15)
            if zlib.crc32(payload) != info.CRC:
                raise ValueError("ZIP integrity check failed")
            Image.open(io.BytesIO(payload)).verify()
            replace_bytes(dest, payload)
        return dict(row, image=dest.name, image_source=SOURCE)

    with ThreadPoolExecutor(max_workers=3) as pool:
        rows = list(pool.map(fetch,jobs))
    replace_bytes(folder/"manifest.json", json.dumps(rows,indent=2).encode("utf-8"))
    print(f"Prepared {len(rows)} observations.")


if __name__ == "__main__":
    main()
