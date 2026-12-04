"""Supplement existing positions from IMD tropical cyclone advisory analysis paragraphs."""
import argparse
import csv
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from urllib.parse import quote

import requests
from pypdf import PdfReader
from build_recent import DATA, NAMES, save

FORMATS = {
    "Arnab": ("102600","Tropical_cyclone_advisory_No__"),
    "Murasu": ("110109","TROPICAL_CYCLONE_ADVISORY_NO__"),
    "Akvan": ("111612","Tropical_cylone_advisory_no__"),
}

def match(job):
    storm,row,cached=job
    date=datetime.strptime("2026"+row["utc"],"%Y%m%d%H")
    first,prefix=FORMATS[storm]
    hours=(date-datetime.strptime("2026"+first,"%Y%m%d%H")).total_seconds()/3600
    if hours<0 or hours%3 or row["hpa"]: return
    n=int(hours//3)+1
    filename=f"{prefix}{n}_based_on_{date:%H}00_UTC_of_{date:%d_%m_%Y}.pdf"
    url="https://mausam.imd.gov.in/backend/assets/cyclone_pdf/"+quote(filename)
    path=DATA/"source_documents"/filename
    if not path.exists():
        if cached:return
        try:
            result=requests.get(url,timeout=12)
        except requests.RequestException:
            return
        if result.status_code!=200 or not result.content.startswith(b"%PDF"): return
        path.write_bytes(result.content)
    with path.open("rb") as file:
        pages=PdfReader(file).pages
        txt=" ".join(" ".join((p.extract_text() or "") for p in pages[:4]).lower().split())
    compact=re.sub(r"\s+","",txt)
    pattern=r"centralpressureis(\d+(?:\.\d+)?)hpaandmaximumsustainedwindspeedis(\d+)kt"
    value=re.search(pattern,compact)
    # Cross-check the actual table's position and UTC against the existing record.
    position=re.search(r"(\d\d\.\d\d\.\d{2})\s*/\s*(\d{4})\s+(\d+\.\d+)\s*/\s*(\d+\.\d+)",txt)
    if not value or not position or storm.lower() not in txt:return
    day,clock,lat,lon=position.groups()
    if (day,clock)!=(date.strftime("%d.%m.%y"),date.strftime("%H00")) or (float(lat),float(lon))!=(float(row["lat"]),float(row["lon"])):return
    return row,filename,url,str(int(float(value[1]))),value[2]

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cached",action="store_true",help="Process only previously downloaded advisories")
    cached=parser.parse_args().cached
    sources=json.loads((DATA/"bulletins.json").read_text())
    (DATA/"source_documents").mkdir(exist_ok=True)
    for name in NAMES:
        path=DATA/(name.lower()+"_2026")/"reviewed.csv"
        rows=list(csv.DictReader(path.read_text().splitlines()))
        count=0
        with ThreadPoolExecutor(max_workers=4) as pool:
            for result in pool.map(match,[(name,r,cached) for r in rows]):
                if result:
                    row,key,url,hpa,wind=result
                    row.update(hpa=hpa,kt=wind,extra=key)
                    sources[key]=url
                    count+=1
        with path.open("w",newline="") as f:
            out=csv.DictWriter(f,fieldnames=rows[0]);out.writeheader();out.writerows(rows)
        print(name,count,"additional scalar wind and pressure pairs",flush=True)
    save(DATA/"bulletins.json",sources)

if __name__=="__main__":
    main()
