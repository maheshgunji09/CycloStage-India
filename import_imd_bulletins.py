"""Import IMD national bulletin analysis rows. Inspect observations before merging."""
import concurrent.futures
import re
from datetime import datetime,timedelta

import requests
from pypdf import PdfReader

from build_recent import DATA, save
import json
import csv

# Number/time pairs confirmed from the IMD national series. Before naming, bulletin
# intervals vary. Ignore unpublished URLs and require the timestamp and ID in the PDF.
series=[("Arnab",8,16,"2026-10-27 05:30",10,36),
        ("Murasu",9,21,"2026-11-03 08:30",4,27),
        ("Akvan",10,20,"2026-11-18 02:30",4,41)]
formation=[("Arnab",8,"2026-10-24 17:30"),("Murasu",9,"2026-10-31 11:30"),("Akvan",10,"2026-11-15 05:30")]
names={"depression":"D","deep depression":"DD","cyclonic storm":"CS",
       "severe cyclonic storm":"SCS","very severe cyclonic storm":"VSCS"}
archive=DATA/"source_documents"
archive.mkdir(exist_ok=True)
def fetch(job):
    storm,bob,n,when=job
    file=f"{n}__National_Bulletin_No_{n}-{when:%d%b%Y_%H%M}IST.pdf"
    link="https://mausam.imd.gov.in/backend/assets/cyclone_pdf/"+file
    path=archive/file
    if not path.exists():
        reply=requests.get(link,timeout=12)
        if reply.status_code!=200 or not reply.content.startswith(b"%PDF"):
            return
        path.write_bytes(reply.content)
    reader=PdfReader(path)
    text=" ".join(" ".join(p.extract_text() or "" for p in reader.pages[:2]).split())
    if not re.search(r"BOB\s*/\s*0?"+str(bob)+r"\s*/\s*2026",text,re.I): return
    pattern=r"(\d{1,2}\.\d{1,2}\.\d{2,4})\s*/\s*(\d{4})\s+(\d+\.\d+)\s*/\s*(\d+\.\d+)\s+(\d+)\s*-\s*(\d+)\s+gusting\s*to\s*(\d+)\s+(very severe cyclonic storm|severe cyclonic storm|cyclonic storm|deep depression|depression)"
    row=re.search(pattern,text,re.I)
    if not row: return
    date,clock,lat,lon,lo,hi,gust,category=row.groups()
    if date not in (when.strftime("%d.%m.%y"),when.strftime("%d.%m.%Y")) or clock!=when.strftime("%H%M"): return
    return storm,file,link,[(when-timedelta(hours=5,minutes=30)).strftime("%m%d%H"),lat,lon,names[category.lower()],file,lo,hi,gust]+[""]*5

def main():
    jobs=[(storm,bob,i,datetime.fromisoformat(anchor)+timedelta(hours=3*(i-number))) for storm,bob,number,anchor,start,end in series for i in range(start,end+1)]
    jobs += [(name,bob,i,datetime.fromisoformat(anchor)+timedelta(hours=6*(i-1))) for name,bob,anchor in formation for i in range(1,5)]
    sources=json.loads((DATA/"bulletins.json").read_text())
    by_name={}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futures=[pool.submit(fetch,job) for job in jobs]
        for f in concurrent.futures.as_completed(futures):
            try: result=f.result()
            except (OSError,requests.RequestException,ValueError) as exc:
                print(type(exc).__name__,flush=True);continue
            if result:
                storm,key,url,row=result
                sources[key]=url
                by_name.setdefault(storm,[]).append(row)
    for name,rows in by_name.items():
        path=DATA/(name.lower()+"_2026")/"reviewed.csv"
        with path.open() as source: header,*old=csv.reader(source)
        known={r[0] for r in old}
        fresh=[]
        for row in rows:
            if row[0] not in known:
                fresh.append(row)
                known.add(row[0])
        with path.open("w",newline="") as output:
            csv.writer(output).writerows([header,*sorted(old+fresh)])
        print(name,len(fresh),"additional bulletin positions",flush=True)
    save(DATA/"bulletins.json",sources)

if __name__=="__main__":
    main()

