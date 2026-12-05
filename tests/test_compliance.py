"""Check the expanded split, pixel-only inference and forecast chronology."""
import unittest
from datetime import datetime,timedelta
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app
from stage_study import read, windows, split
from forecast_study import examples


class ComplianceTests(unittest.TestCase):
    def test_split_and_dashboard_predictions(self):
        d=read("models/study.json")
        sets=[set(storms) for storms in d["partitions"].values()]
        self.assertEqual(sum(map(len,sets)),len(set.union(*sets)))
        sample=app.sample_collection("Akvan")
        with app.app.test_client() as client:
            out=client.post("/api/analyze?engine=hybrid",json=dict(collection="Akvan",sample_indices=list(range(4)))).get_json()
            predictions={r["image"]:r for r in d["evaluation"]["external"]["rows"]}
            for frame,result in zip(sample,out["results"],strict=True):
                self.assertEqual(result["prediction"], predictions[frame["image"]]["predicted"])
                self.assertAlmostEqual(sum(result["probabilities"].values()),1)
                self.assertNotIn("SuCS",result["probabilities"])

    def test_forecast_issuance(self):
        rows=app.all_tracks()
        indexed={(r["storm"],datetime.fromisoformat(r["time"])):r for r in rows}
        for h in (6,12,24):
            for key,records in examples(rows,h).items():
                for r in records:
                    t=datetime.fromisoformat(r["time"])
                    self.assertEqual(datetime.fromisoformat(r["valid"])-t,timedelta(hours=h))
                    self.assertEqual(split(r["storm"]),key)
                    self.assertEqual(r["features"][:3],[indexed[r["storm"],t-timedelta(hours=k)]["wind"] for k in (6,3,0)])

    def test_six_hour_window(self):
        rows=[dict(storm="Fani",time=f"2020-01-01T{h:02}:00:00Z",stage="D" if h<12 else "DD") for h in range(0,24,3)]
        mask=windows(rows)
        self.assertEqual([mask[r["storm"],r["time"]] for r in rows],[False,False,True,True,True,True,True,False])
