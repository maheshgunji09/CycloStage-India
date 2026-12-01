"""Fetch timestamp-matched INCYDE frames using byte ranges from the published ZIP."""
import io
import json
import struct
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import requests
from PIL import Image
from incyde_probe import Remote, url

ROOT = Path(__file__).resolve().parent
SOURCE = "https://doi.org/10.5281/zenodo.8015544"


def main():
    archive = zipfile.ZipFile(Remote())
    folder = ROOT / "training" / "incyde"
    folder.mkdir(parents=True, exist_ok=True)
    jobs = []
    for row in json.loads((ROOT / "tracks.json").read_text()):
        if row["storm"] not in {"Fani", "Tauktae"}:
            continue
        stamp = datetime.fromisoformat(row["time"].replace("Z","+00:00"))
        name = stamp.strftime("%d%b%Y_%H%M_1.jpg").upper().replace(".JPG",".jpg")
        member = "Cropped_cyclone_data/Cropped_cyclone_images/" + name
        if member in archive.NameToInfo:
            jobs.append((row, archive.getinfo(member)))

    def fetch(job):
        row, info = job
        dest = folder / Path(info.filename).name
        if not dest.exists():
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
            dest.write_bytes(payload)
        return dict(row, image=dest.name, image_source=SOURCE)

    with ThreadPoolExecutor(max_workers=3) as pool:
        rows = list(pool.map(fetch,jobs))
    (folder/"manifest.json").write_text(json.dumps(rows,indent=2))
    print(f"Prepared {len(rows)} observations.")


if __name__ == "__main__":
    main()
