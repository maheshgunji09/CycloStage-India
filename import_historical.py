"""Extract original IMD observations from a local IBTrACS v04r01 North Indian Ocean CSV."""
import csv
import json
import sys
from pathlib import Path

from model import ROOT, STAGES

URL = "https://www.ncei.noaa.gov/data/international-best-track-archive-for-climate-stewardship-ibtracs/v04r01/access/csv/ibtracs.NI.list.v04r01.csv"
SEASONS = {"PHAILIN":"2013","BIPARJOY":"2023","MICHAUNG":"2023","REMAL":"2024","DANA":"2024","GAJA":"2018","VARDAH":"2016","OCKHI":"2017","NISARGA":"2020"}


def extract(path):
    output = []
    with Path(path).open(encoding="utf-8-sig",newline="") as file:
        rows=list(csv.DictReader(file))
        active={}
        for entry in rows:
            active.setdefault(entry["ISO_TIME"],set()).add(entry["SID"])
        for row in rows:
            if SEASONS.get(row["NAME"]) != row["SEASON"] or row["IFLAG"][5:6] != "O":
                continue
            stage = row["NEWDELHI_GRADE"].strip()
            if stage not in STAGES or not all(row["NEWDELHI_"+k].strip() for k in ["LAT","LON","WIND"]):
                continue
            output.append(dict(storm=row["NAME"].title(), time=row["ISO_TIME"].replace(" ","T")+"Z",
                               lat=float(row["NEWDELHI_LAT"]),lon=float(row["NEWDELHI_LON"]),
                               stage=stage,wind=float(row["NEWDELHI_WIND"]),
                               pressure=float(row["NEWDELHI_PRES"]) if row["NEWDELHI_PRES"].strip() else None,
                               unique_storm_at_time=len(active[row["ISO_TIME"]])==1,source=URL,cyclone_id=row["SID"],status="Original IMD observation via IBTrACS v04r01"))
    if {r["storm"].upper() for r in output} != set(SEASONS):
        raise ValueError("Missing requested storm in input CSV")
    (ROOT/"datasets/historical_tracks.json").write_text(json.dumps(output,indent=2))


if __name__=="__main__":
    extract(sys.argv[1])
