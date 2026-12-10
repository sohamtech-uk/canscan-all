import unittest

import numpy as np
import pandas as pd

from benchmark import make_examples, paired_interval, split_people


def observations(days):
    return pd.DataFrame([
        dict(person=1, collected=f"2025-01-{day:02d} {clock}", hb=hb, wbc=wb, plt=pl)
        for day, clock, hb, wb, pl in days
    ])


class SerialCountTests(unittest.TestCase):
    def test_first_draw_each_day_and_first_window_per_person(self):
        rows = observations([(1,"08:00",120,7,200),(2,"08:00",119,6,190),
                             (2,"13:00",130,8,210),(3,"11:00",118,5,180),(5,"09:00",116,4,179)])
        example = make_examples(rows.sample(frac=1, random_state=1)).loc[1]
        self.assertEqual((example.prior_hb, example.hb, example.target_hb), (120,119,118))
        self.assertEqual(example.prior_gap, 1)
        self.assertNotIn("next_gap", example.index)

    def test_target_cannot_leak_into_predictors(self):
        frame = observations([(1,"08:00",123,7,200),(2,"08:00",122,6,190),(6,"08:00",121,5,180)])
        before = make_examples(frame)
        frame.loc[2, ["collected","hb"]] = ["2025-01-07 10:00",125]
        after = make_examples(frame)
        pd.testing.assert_frame_equal(before.drop(columns=["target_hb"]), after.drop(columns=["target_hb"]))
        self.assertNotEqual(before.loc[1,"target_hb"], after.loc[1,"target_hb"])

    def test_ties_incomplete_panels_and_long_gaps_withheld(self):
        frame = observations([(1,"08:00",120,7,200),(2,"08:00",119,6,190),(9,"08:00",118,5,180)])
        self.assertEqual(len(make_examples(frame)), 1)
        self.assertTrue(make_examples(pd.concat([frame,frame.iloc[[1]]])).empty)
        invalid = frame.copy()
        invalid.loc[1,"wbc"] = np.nan
        self.assertTrue(make_examples(invalid).empty)
        frame.loc[2,"collected"] = "2025-01-10 08:00"
        self.assertTrue(make_examples(frame).empty)

    def test_partitions_are_disjoint_and_reproducible(self):
        examples = pd.DataFrame(index=range(250))
        partitions = split_people(examples)
        ids = [set(p.index) for p in partitions]
        self.assertEqual(sum(map(len,ids)),len(set.union(*ids)))
        self.assertEqual(len(set.union(*ids)),250)
        self.assertEqual([len(p) for p in partitions],[150,50,50])
        self.assertTrue(all(a.index.equals(b.index) for a,b in zip(partitions,split_people(examples))))
        self.assertEqual(paired_interval(np.ones(3),np.ones(3)),[0,0])


if __name__ == "__main__":
    unittest.main()
