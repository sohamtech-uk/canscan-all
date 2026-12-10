"""Run with Python's standard library. The records below are entirely fictional."""
from pathlib import Path
import sqlite3
import unittest

QUERY = Path(__file__).with_name("coverage.sql").read_text(encoding="utf-8")


class CoverageTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE eligible_child (
                child_key TEXT PRIMARY KEY,
                study_group TEXT NOT NULL CHECK (study_group IN ('all_case','comparison'))
            );
            CREATE TABLE panel_version (
                child_key TEXT NOT NULL, specimen_key TEXT NOT NULL, version INTEGER NOT NULL,
                collection_day INTEGER NOT NULL, available_day INTEGER NOT NULL,
                status TEXT NOT NULL, hb_ok INTEGER NOT NULL, wbc_ok INTEGER NOT NULL,
                anc_ok INTEGER NOT NULL, plt_ok INTEGER NOT NULL,
                PRIMARY KEY(child_key, specimen_key, version)
            );
            INSERT INTO eligible_child VALUES ('A','all_case'), ('B','all_case'),
                                              ('C','comparison'), ('D','comparison');
        """)

    def report(self):
        return {(group, cutoff): counts for group, cutoff, *counts in self.db.execute(QUERY)}

    def panel(self, child, key, draw, release, version=1, status="final", anc=1):
        self.db.execute("INSERT INTO panel_version VALUES (?,?,?,?,?,?,1,1,?,1)",
                        (child, key, version, draw, release, status, anc))

    def test_denominator_includes_children_without_bloods(self):
        rows = self.report()
        self.assertEqual(len(rows), 6)
        self.assertTrue(all(counts == [2, 0, 0, 0] for counts in rows.values()))

    def test_as_of_cutoffs_and_distinct_draw_dates(self):
        self.panel("A", "first", -90, -89)
        self.panel("A", "second", -7, -7)
        self.panel("A", "am", -7, -7)
        self.panel("C", "p1", -31, -29)
        self.panel("C", "p2", -31, -28)
        self.panel("C", "p3", -8, -7, anc=0)
        rows = self.report()
        self.assertEqual(rows["all_case", 30], [2, 1, 1, 0])
        self.assertEqual(rows["all_case", 7], [2, 1, 1, 1])
        self.assertEqual(rows["comparison", 7], [2, 1, 1, 0])
        self.assertEqual(rows["comparison", 30], [2, 0, 0, 0])

    def test_latest_visible_version_includes_withdrawals(self):
        self.panel("A", "r", -40, -40, status="preliminary")
        self.panel("A", "r", -40, -10, version=2)
        self.panel("A", "r", -40, -3, version=3, status="withdrawn")
        self.panel("C", "r", -40, -40, anc=0)
        self.panel("C", "r", -40, -40, version=2, anc=1)
        rows = self.report()
        self.assertEqual(rows["all_case", 30], [2, 0, 0, 0])
        self.assertEqual(rows["all_case", 7], [2, 1, 1, 0])
        self.assertEqual(rows["all_case", 1], [2, 0, 0, 0])
        self.assertEqual(rows["comparison", 30], [2, 1, 1, 0])

    def test_missing_absolute_count_late_results_and_index_day_excluded(self):
        self.panel("C", "late", -5, 0)
        self.panel("C", "same", 0, 0)
        self.panel("C", "old", -91, -80)
        self.panel("C", "invalid", -3, -4)
        self.panel("D", "partial", -30, -30, anc=0)
        self.assertTrue(all(self.report()["comparison", k] == [2, 1, 0, 0] for k in (1, 7, 30)))


if __name__ == "__main__":
    unittest.main()
