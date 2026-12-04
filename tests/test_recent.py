"""External evaluation consistency checks on the bundled bulletin panels."""
import unittest
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app
import model


class RecentArchiveTests(unittest.TestCase):
    def test_external_matches_artifact_and_api(self):
        client=app.app.test_client()
        with client.get("/recent-evaluation.json") as response:
            external=response.get_json()["models"]["Image baseline"]
        labels={r["image"]:r["prediction"] for r in external["predictions"]}
        recent=app.records("datasets/recent.json")
        self.assertEqual(external["combined"]["count"],sum(i["images"] for i in recent))
        for item in recent:
            storm=item["name"]
            samples=app.sample_collection(storm)
            self.assertEqual(len(samples),4)
            with self.subTest(storm=storm):
                payload=client.post("/api/analyze",json=dict(collection=storm,sample_indices=[3,2,1,0])).get_json()
                for r,out in zip(samples,payload["results"],strict=True):
                    self.assertEqual(labels[r["image"]],out["prediction"])
                    self.assertEqual(out["record"]["scan_start"],r["scan_start"])
                    self.assertEqual(out["record"]["ordinal_error"],abs(model.STAGES.index(out["prediction"])-model.STAGES.index(r["stage"])))
                with client.get("/presentation/download?storm="+storm) as deck:
                    self.assertEqual(deck.status_code,200)
                    self.assertIn(("INSAT image of "+storm).encode(),deck.data)

    def test_every_track_and_source(self):
        rows=app.recent_tracks()
        self.assertEqual(len(rows),len({(r["storm"],r["time"]) for r in rows}))
        for r in rows:
            self.assertIn(".imd.gov.in/",r["source"])
            self.assertIn(r["stage"],model.STAGES)
            if r["image"]:
                self.assertTrue((app.ROOT/r["original_image"]).is_file())
                self.assertIn(".imd.gov.in/",r["image_source"])
                self.assertLess(r["scan_start"],r["scan_end"])
