import json
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from canscan.app import create_app
from canscan.blood_counts import Episode, Result, ReviewNote, snapshot
from canscan.blood_fixtures import ASTER, HAZEL
from canscan.blood_replay import make_html, replay_data
from canscan.reviewer_study import initialize, reviewer_app


class BloodCountTests(unittest.TestCase):
    def test_issued_and_reviewed_are_separate_times(self):
        self.assertEqual(snapshot(ASTER, 0)["panels"], [])
        on_issue = snapshot(ASTER, 1)["panels"][0]
        self.assertEqual(on_issue["collected_day"], 0)
        self.assertEqual(on_issue["review_evidence"], [])
        self.assertEqual(
            snapshot(ASTER, 2)["panels"][0]["review_evidence"][0]["source"],
            "Practice result inbox",
        )
        self.assertNotIn("E-119", json.dumps(snapshot(ASTER, 12)))

    def test_correction_replaces_value_but_requires_version_specific_review(self):
        old = snapshot(ASTER, 6)["panels"][-1]
        self.assertEqual(
            (old["results"]["plt"]["raw"], old["results"]["plt"]["source_flag"]),
            ("142", "Low"),
        )
        self.assertEqual(old["prior_versions"], [])
        corrected = snapshot(ASTER, 7)["panels"][-1]
        self.assertEqual(corrected["results"]["plt"]["raw"], "174")
        self.assertIsNone(corrected["results"]["plt"]["source_flag"])
        self.assertEqual(corrected["review_evidence"], [])
        self.assertEqual(
            corrected["review"], "Review documented for an earlier version only"
        )
        self.assertEqual(corrected["prior_versions"][0]["review_evidence"][0]["day"], 6)
        self.assertEqual(
            snapshot(ASTER, 9)["panels"][-1]["review_evidence"][0]["day"], 9
        )
        self.assertNotIn("Amendment review log", json.dumps(corrected))

    def test_exact_unit_conversions_and_corrected_baseline(self):
        a, b, c = snapshot(ASTER, 14)["panels"]
        self.assertEqual(
            (
                a["results"]["hb"]["raw"],
                a["results"]["hb"]["unit"],
                a["results"]["hb"]["standard_value"],
            ),
            ("12.4", "g/dL", "124"),
        )
        self.assertEqual(b["results"]["hb"]["change"], "-8")
        self.assertEqual(c["results"]["wbc"]["change"], "-0.1")
        self.assertEqual(c["results"]["anc"]["change"], "0.2")
        self.assertEqual(c["results"]["plt"]["change"], "8")
        self.assertEqual(c["results"]["plt"]["previous_accession"], "E-108")
        self.assertEqual(c["results"]["wbc"]["source_interval"], ("4000", "13000"))

    def test_review_interval_is_version_specific_and_preserves_zero(self):
        same_day = snapshot(HAZEL, 1)["panels"][0]
        self.assertEqual(same_day["days_to_first_documented_review"], 0)
        amended = snapshot(ASTER, 8)["panels"][-1]
        self.assertIsNone(amended["days_to_first_documented_review"])
        self.assertEqual(amended["days_observed_since_issue"], 1)
        self.assertEqual(
            snapshot(ASTER, 9)["panels"][-1]["days_to_first_documented_review"], 2
        )

    def test_incompatible_sources_preliminary_results_and_gaps(self):
        preliminary = snapshot(HAZEL, 5)["panels"][-1]
        self.assertEqual(
            preliminary["results"]["wbc"]["change_reason"],
            "Current report is preliminary",
        )
        p = snapshot(HAZEL, 14)["panels"]
        self.assertIn("Laboratory", p[1]["results"]["wbc"]["change_reason"])
        self.assertTrue(p[2]["results"]["hb"]["conversion_unavailable"])
        self.assertEqual(p[2]["results"]["wbc"]["change"], "0.2")
        self.assertIsNone(p[2]["results"]["plt"]["change"])
        self.assertEqual(p[1]["results"]["plt"]["missing_reason"], "Specimen clotted")
        self.assertEqual(
            p[3]["results"]["hb"]["change_reason"], "Unit conversion is unavailable"
        )
        self.assertIsNone(p[3]["results"]["anc"]["change"])
        self.assertIsNone(p[3]["results"]["anc"]["source_interval"])
        self.assertIsNone(p[3]["results"]["anc"]["source_flag"])

    def test_collection_ties_and_source_changes_break_comparisons(self):
        p = ASTER.reports[0]
        for modified in (
            replace(p, method="Other analyser"),
            replace(p, specimen="Capillary EDTA blood"),
            replace(p, lab="Different lab"),
        ):
            q = replace(modified, accession="next", collected=2, issued=2)
            r = snapshot(Episode("Tie", 8, (p, q), ()), 3)["panels"][-1]["results"][
                "hb"
            ]
            self.assertIsNone(r["change"])
        q = replace(p, accession="second")
        r = replace(p, accession="third", collected=2, issued=3)
        rows = snapshot(Episode("Tie", 8, (q, r, p), ()), 3)["panels"]
        for row in rows:
            self.assertIsNone(row["results"]["hb"]["change"])
            self.assertIsNone(row["results"]["hb"]["previous_accession"])

    def test_invalid_provenance_numerics_and_missingness_fail_at_load(self):
        p = ASTER.reports[0]
        for bad in (
            replace(p, collected=4),
            replace(p, version=2),
            replace(p, status="unknown"),
            replace(p, results={"hb": Result("NaN", "g/L")}),
            replace(p, results={"hb": Result("-1", "g/L")}),
            replace(p, results={"hb": Result(None, "g/L")}),
            replace(p, results={"hb": Result("12", "g/dL", ("14", "10"))}),
        ):
            with self.assertRaises(ValueError):
                Episode("Invalid", 8, (bad,), ())
        with self.assertRaises(ValueError):
            Episode("Invalid", 8, (p,), (ReviewNote(p.accession, 1, 0, "Inbox"),))
        with self.assertRaises(ValueError):
            Episode("Invalid", 8, (p, p), ())
        for d in (-1, 15):
            with self.assertRaises(ValueError):
                snapshot(ASTER, d)

    def test_standalone_api_only_and_no_file_uploads(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            client = TestClient(create_app(root / "workbench.sqlite3"))
            self.assertEqual(len(client.get("/api/blood-counts").json()["episodes"]), 2)
            self.assertEqual(
                client.get("/api/blood-counts/aster?as_of_day=7").json()["as_of_day"], 7
            )
            self.assertEqual(
                client.get("/api/blood-counts/aster?as_of_day=15").status_code, 422
            )
            self.assertEqual(client.get("/api/blood-counts/unknown").status_code, 404)
            self.assertEqual(
                client.post("/api/blood-counts/aster", json={}).status_code, 405
            )
            assigned = TestClient(reviewer_app(initialize(root / "study", 2), 1, None))
            path = assigned.get("/", follow_redirects=False).headers["location"]
            self.assertEqual(assigned.get(path + "api/blood-counts").status_code, 404)

    def test_offline_replay_exactly_matches_snapshots_and_embeds_no_later_records(self):
        replay = replay_data(6)
        self.assertEqual(replay["catalog"]["horizon"], 6)
        self.assertEqual(len(replay["snapshots"]["aster"]), 7)
        self.assertEqual(replay["snapshots"]["hazel"][6], snapshot(HAZEL, 6))
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            for filename in ("replay.js", "replay.css", "third-party-notices.md"):
                (path / filename).write_text("/*fixture*/")
            html = make_html(6, path)
            for later in ("E-119", "Amendment review log", "S-029"):
                self.assertNotIn(later, html)
            self.assertIn("connect-src 'none'", html)
            self.assertIn("Software notices", html)
