"""Check the local image/track join, including the presentation storm holdout."""
import hashlib
import json
import unittest
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


class DatasetIntegrityTest(unittest.TestCase):
    def test_archive(self):
        tracks = load(ROOT / "tracks.json")
        keys = {(r["storm"], r["time"]): r for r in tracks}
        self.assertEqual(len(keys), len(tracks))
        folder = ROOT / "training" / "incyde"
        samples = load(ROOT / "samples.json")
        reserved = {r["storm"] for r in samples}
        manifest = load(folder / "manifest.json")
        names = set()
        hashes = set()
        for row in manifest:
            track = keys[row["storm"], row["time"]]
            self.assertFalse(track.get("quality_note"))
            self.assertTrue(track["source"].startswith("https://rsmcnewdelhi.imd.gov.in/"))
            for field in ("lat", "lon", "pressure", "wind", "stage", "source"):
                self.assertEqual(row[field], track[field])
            self.assertNotIn(row["storm"], reserved)
            stamp = datetime.fromisoformat(row["time"].replace("Z", "+00:00"))
            self.assertEqual(stamp.utcoffset(), timezone.utc.utcoffset(stamp))
            self.assertEqual(row["image"], stamp.strftime("%d%b%Y_%H%M_1").upper() + ".jpg")
            self.assertEqual(row["image_source"], "https://doi.org/10.5281/zenodo.8015544")
            digest = hashlib.sha256((folder / row["image"]).read_bytes()).digest()
            self.assertNotIn(digest, hashes)
            hashes.add(digest)
            names.add(row["image"])
            with Image.open(folder / row["image"]) as im:
                im.verify()
        self.assertEqual(names, {p.name for p in folder.glob("*.jpg")})
        self.assertTrue({"Nivar", "Yaas"} <= {r["storm"] for r in manifest})
        for row in samples:
            digest = hashlib.sha256((ROOT / row["image"]).read_bytes())
            self.assertEqual(digest.hexdigest(), row["sha256"])
            self.assertNotIn(digest.digest(), hashes)


if __name__ == "__main__":
    unittest.main()
