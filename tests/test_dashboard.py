"""Exercise hosted routes and scientific output contracts with Flask's test client."""
import io
import unittest
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app
import model


class DashboardTest(unittest.TestCase):
    def setUp(self):
        self.client = app.app.test_client()

    def test_all_views_and_shared_assets(self):
        for view in app.VIEWS:
            with self.subTest(view=view):
                r = self.client.get("/?view="+view)
                self.assertEqual(r.status_code,200)
                self.assertIn(b'aria-current="page"',r.data)
        for path in ["/static/atlas.js","/static/atlas.css","/terrain.jpg","/explorer","/api/health"]:
            with self.client.get(path) as r:
                self.assertEqual(r.status_code,200,path)

    def test_four_image_inference_parity(self):
        rows=app.records("samples.json")
        payload=self.client.post("/api/analyze",json={"sample_indices":[3,1,2,0]}).get_json()
        expected=model.predict_images([app.ROOT/r["image"] for r in rows])
        self.assertEqual([r["prediction"] for r in payload["results"]],expected)
        for result in payload["results"]:
            self.assertAlmostEqual(sum(result["probabilities"].values()),1)
            self.assertEqual(result["prediction"],max(result["probabilities"],key=result["probabilities"].get))
            self.assertNotIn("SuCS",result["probabilities"])

    def test_temporal_inference_and_upload_matching(self):
        rows=app.records("training/incyde/manifest.json")
        from datetime import datetime
        a,b=next((a,b) for a,b in zip(rows,rows[1:]) if a["storm"]==b["storm"] and
                 (datetime.fromisoformat(b["time"])-datetime.fromisoformat(a["time"])).total_seconds()==10800)
        images=[(io.BytesIO((app.ROOT/"training"/"incyde"/r["image"]).read_bytes()),"image.jpg") for r in [b,a]]
        r=self.client.post("/api/analyze?engine=transition",data={"images":images})
        self.assertEqual(r.status_code,200,r.data[:200])
        results=r.get_json()["results"]
        self.assertFalse(results[0]["used_transition"])
        self.assertTrue(results[1]["used_transition"])
        for row in results:
            self.assertEqual(row["record"]["storm"],a["storm"])
            self.assertAlmostEqual(sum(row["probabilities"].values()),1)

    def test_bad_batches(self):
        for payload in [[],{"sample_indices":[-1]},{"sample_indices":[True]},{"sample_indices":[0]*5}]:
            self.assertEqual(self.client.post("/api/analyze",json=payload).status_code,400)
        self.assertEqual(self.client.post("/api/analyze",data={"images":(io.BytesIO(b"invalid"),"bad.png")}).status_code,400)

    def test_provenance_and_assets(self):
        groups,frames=app.catalog()
        observations={(r["storm"],r["time"]) for series in groups.values() for r in series}
        self.assertLessEqual(set(frames),observations)
        for path in frames.values(): self.assertTrue((app.ROOT/path).is_file(),path)
        self.assertEqual(self.client.get("/frame/README.md").status_code,404)
        first=next(iter(frames.values()))
        with self.client.get("/thumbnail/"+first) as r:
            self.assertEqual(r.mimetype,"image/jpeg")
            self.assertGreater(r.cache_control.max_age,0)

    def test_offline_export(self):
        r=self.client.get("/presentation/download")
        self.assertEqual(r.status_code,200)
        self.assertIn(b"data:image/jpeg;base64,",r.data)
        self.assertNotIn(b'"/thumbnail/',r.data)
        self.assertEqual(r.data.count(b"<article hidden>"),4)

if __name__=="__main__":
    unittest.main()
