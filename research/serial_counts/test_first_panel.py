import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from first_panel import (ALL_MODELS, BLEND, CARRY, CAT_CHANGE, FOUNDATION, calibrate_intervals, conformal_radius,
                         first_panels, interval_assessment, partition, predict_candidates,
                         run, select_models)
from render_first import render


def dated(person, days):
    return [dict(person=person, collected=f"2025-05-{day:02d} 08:00", hb=hb, wbc=7, plt=200)
            for day, hb in days]


class ConstantChange:
    def __init__(self, value):
        self.value = value

    def predict(self, x, **kwargs):
        return np.full(len(x), self.value)


class FirstPanelTests(unittest.TestCase):
    def test_first_observed_pair_and_previous_study_exclusion(self):
        frame = pd.DataFrame(dated(1, [(1, 120), (8, 115)])
                             + dated(2, [(1, 121), (2, 119), (4, 117)])
                             + dated(3, [(1, 122), (9, 118)]))
        pairs, excluded = first_panels(frame.sample(frac=1, random_state=5))
        self.assertEqual((list(pairs.index), excluded), ([1], 1))
        self.assertEqual((pairs.loc[1, "hb"], pairs.loc[1, "target_hb"]), (120, 115))
        self.assertEqual(list(pairs.columns), ["hb", "wbc", "plt", "target_hb", "target_wbc", "target_plt"])
        frame.loc[1, "hb"] = 90
        other, _ = first_panels(frame)
        pd.testing.assert_frame_equal(pairs.drop(columns="target_hb"), other.drop(columns="target_hb"))

    def test_ambiguous_earliest_and_missing_next_draw_do_not_get_replaced(self):
        rows = dated(1, [(1, 123), (1, 127), (2, 120)]) + dated(2, [(1, 111), (2, np.nan), (3, 110)])
        rows += dated(3, [(1, 125), (2, 128)])
        rows.append(dict(person=3, collected="2025-05-01 11:00", hb=99, wbc=7, plt=200))
        pairs, _ = first_panels(pd.DataFrame(rows))
        self.assertEqual(list(pairs.index), [3])
        self.assertEqual(pairs.loc[3, "hb"], 125)

    def test_four_reproducible_disjoint_splits(self):
        samples = pd.DataFrame(index=range(503))
        parts = partition(samples)
        self.assertEqual([len(p) for p in parts], [251, 75, 76, 101])
        self.assertEqual(len(set.union(*(set(p.index) for p in parts))), len(samples))
        reordered = partition(samples.sample(frac=1, random_state=3))
        self.assertTrue(all(p.index.equals(q.index) for p, q in zip(parts, reordered)))
        with self.assertRaises(ValueError):
            partition(pd.concat([samples, samples]))

    def test_models_estimate_change_and_average_in_original_units(self):
        x = np.ones((300, 3)) * 100
        models = {CAT_CHANGE: ConstantChange(-4), FOUNDATION: ConstantChange(-6)}
        pred = predict_candidates(x, 0, models, (BLEND, FOUNDATION, CARRY))
        np.testing.assert_equal(pred[BLEND], np.full(300, 95))
        np.testing.assert_equal(pred[FOUNDATION], np.full(300, 94))
        np.testing.assert_equal(pred[CARRY], x[:, 0])
        scores = dict.fromkeys(ALL_MODELS, 1.)
        self.assertEqual(select_models(scores), (CARRY, CARRY))
        scores[FOUNDATION] = .9
        self.assertEqual(select_models(scores), (FOUNDATION, CARRY))

    def test_radius_uses_finite_sample_order_and_separate_calibration(self):
        self.assertEqual(conformal_radius(np.arange(1, 11)), 10)
        with self.assertRaises(ValueError):
            conformal_radius([1, 2])
        levels = np.repeat([1., 5., 9.], 12)
        errors = np.repeat([2., 3., 4.], 12)
        inputs, predicted = np.array([1., 5., 9.]), np.array([1., 5., 9.])
        calibration = calibrate_intervals(levels, levels, errors)
        below = interval_assessment(calibration, inputs, predicted, np.array([3., 8., 13.]))
        above = interval_assessment(calibration, inputs, predicted, np.array([4., 9., 14.]))
        self.assertEqual([b["mean_width"] for b in below["bands"]], [3., 6., 8.])
        self.assertEqual((below["coverage"], above["coverage"]), (1., 0.))
        self.assertEqual(below["mean_width"], above["mean_width"])

    def test_unverified_checkpoint_rejected_before_loading_data(self):
        with TemporaryDirectory() as tmp:
            checkpoint = Path(tmp, "wrong.ckpt")
            checkpoint.write_bytes(b"fictional")
            with self.assertRaisesRegex(ValueError, "Checkpoint differs"):
                run(Path(tmp, "unused.xlsx"), checkpoint)

    def test_published_page_reproduces_aggregate_results(self):
        site = Path(__file__).resolve().parents[2] / "personal-journal" / "dist"
        report = json.loads((site / "first-panel-results.json").read_text(encoding="utf-8"))
        self.assertEqual(render(report), (site / "first-panel.html").read_text(encoding="utf-8"))
        n = report["participants"]["test"]
        for result in report["results"].values():
            self.assertEqual(set(result["validation_mae"]), set(ALL_MODELS))
            self.assertEqual(result["selected"], select_models(result["validation_mae"])[0])
            intervals = result["intervals"]
            bands = intervals["bands"]
            self.assertEqual(sum(b["people"] for b in bands), n)
            observed = sum(b["people"] * b["coverage"] for b in bands if b["people"]) / n
            self.assertAlmostEqual(observed, intervals["coverage"])


if __name__ == "__main__":
    unittest.main()
