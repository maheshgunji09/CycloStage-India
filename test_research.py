"""Regression checks for temporal leakage, probabilities and experiment provenance."""
import json
import unittest
from pathlib import Path

import numpy as np

import model
import research


class TransitionTests(unittest.TestCase):
    def test_transition_counts_exclude_gaps_and_storm_boundaries(self):
        rows = [dict(storm=s,time=f"2021-01-01T{hour:02}:00:00Z",stage=k)
                for s,hour,k in [("A",0,"D"),("A",3,"DD"),("A",9,"D"),("B",12,"DD")]]
        np.testing.assert_allclose(research._transition(rows,["D","DD"]),[[1/3,2/3],[0.5,0.5]])

    def test_filter_uses_only_the_past_and_resets_after_gaps(self):
        emissions = np.array([[.2,.8],[.8,.2],[.8,.2]])
        times=["2021-05-16T00:00Z","2021-05-16T03:00Z","2021-05-17T03:00Z"]
        matrix=np.array([[.9,.1],[.1,.9]])
        actual,flags=research._filter(emissions,matrix,1,times)
        prefix,_=research._filter(emissions[:2],matrix,1,times[:2])
        np.testing.assert_allclose(prefix,actual[:2])
        np.testing.assert_allclose(actual[-1],emissions[-1])
        self.assertEqual(flags,[False,True,False])
        with self.assertRaises(ValueError):
            research._filter(emissions[:2],matrix,1,[times[0],times[0]])

    def test_research_report_reconciles_with_inference(self):
        report=model._artifact("research.json")
        self.assertIsNotNone(report)
        splits=report["splits"]
        names=[s.casefold() for storms in splits.values() for s in storms]
        self.assertEqual(len(names),len(set(names)))
        self.assertNotIn("amphan",names)
        for comparison in report["comparison"]:
            cm=np.asarray(comparison["confusion"])
            self.assertEqual(int(cm.sum()),report["counts"]["test"])
            self.assertAlmostEqual(comparison["accuracy"],cm.trace()/cm.sum())
        rows=research.load_data([model.ROOT/"training/incyde/manifest.json"])["test"]
        preds=research.predict_sequence([r["path"] for r in rows],[r["time"] for r in rows])
        self.assertEqual([p["stage"] for p in preds],[r["predicted"] for r in report["test_records"]])
        for r in preds:
            self.assertAlmostEqual(sum(r["probabilities"].values()),1)
            self.assertGreaterEqual(min(r["probabilities"].values()),0)
        samples=json.loads((model.ROOT/"samples.json").read_text(encoding="utf-8-sig"))
        demo=research.predict_sequence([model.ROOT/r["image"] for r in samples])
        self.assertEqual(len(demo),4)
        self.assertFalse(any(r["used_transition"] for r in demo))
        self.assertEqual(research.predict_sequence([]),[])

    def test_resnet_explanations_match_fitted_comparator(self):
        report=model._artifact("research.json")
        if report["resnet"]["status"] != "Evaluated":
            self.skipTest("Optional ResNet benchmark was not requested.")
        examples=report["resnet"]["examples"]
        self.assertEqual(len(examples),4)
        for r in examples:
            self.assertIn(r["stage"],report["supported_stages"])
            self.assertTrue((model.ROOT/r["overlay"]).is_file())
            self.assertGreaterEqual(r["probability"],0)
            self.assertLessEqual(r["probability"],1)


if __name__=="__main__":
    unittest.main()
