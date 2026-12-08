"""Exercise hosted routes and scientific output contracts with Flask's test client."""
import unittest
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app


class DashboardTest(unittest.TestCase):
    def setUp(self):
        self.client = app.app.test_client()

    def test_all_views_and_shared_assets(self):
        for removed in ("analysis","comparison","research"):
            self.assertNotIn(removed,app.VIEWS)
            self.assertEqual(self.client.get("/?view="+removed).status_code,404)
        self.assertEqual(self.client.post("/api/analyze",json={"sample_indices":[0]}).status_code,404)
        self.assertEqual(self.client.get("/recent-evaluation.json").status_code,404)
        self.assertEqual(self.client.get("/explanation/study-Yaas.jpg").status_code,404)
        for view in app.VIEWS:
            with self.subTest(view=view):
                r = self.client.get("/?view="+view)
                self.assertEqual(r.status_code,200)
                self.assertIn(b'aria-current="page"',r.data)
        for path in ["/static/atlas.js","/static/atlas.css","/terrain.jpg","/explorer","/api/health"]:
            with self.client.get(path) as r:
                self.assertEqual(r.status_code,200,path)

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
