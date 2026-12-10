import json
import shutil
import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from fastapi.testclient import TestClient

from canscan.app import create_app
from canscan.reviewer_study import compare, initialize, load_study, reviewer_app


class ReviewerStudyTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name) / "pilot"
        self.study = initialize(self.folder, 3)

    def session(self, number):
        client = TestClient(reviewer_app(self.study, number, None))
        landing = client.get("/", follow_redirects=False)
        return client, landing.headers["location"] + "api/scenarios"

    def review(self, session, key, finding, **changes):
        client, url = session
        payload = {
            "id": str(uuid4()),
            "revision": 0,
            "role": "primary-care reviewer",
            "focus": "referral receipt",
            "source_event": 3,
            "decision": finding,
        } | changes
        return client.post(f"{url}/{key}/reviews", json=payload)

    def test_orders_scoped_to_reviewer_and_study(self):
        first, second = self.session(1), self.session(2)
        a, b = first[0].get(first[1]), second[0].get(second[1])
        keys = [x["key"] for x in a.json()]
        self.assertEqual(len(keys), 5)
        self.assertEqual(a.headers["X-CanScan-Reviewer"], "R01")
        self.assertEqual([x["key"] for x in b.json()], keys[1:] + keys[:1])
        self.assertEqual(second[0].get(first[1]).status_code, 404)
        self.assertEqual(
            self.review(
                (second[0], first[1]), "birch", "cannot establish receipt"
            ).status_code,
            404,
        )
        self.assertEqual(first[0].get(first[1] + "/cedar").status_code, 404)
        self.assertEqual(
            self.review(first, "cedar", "evidence missing").status_code, 404
        )
        self.assertEqual(
            self.review(
                first, "birch", "cannot establish receipt", role="study facilitator"
            ).status_code,
            422,
        )
        self.assertEqual(
            self.review(first, "birch", "cannot establish receipt").status_code, 200
        )
        self.assertEqual(second[0].get(second[1] + "/birch").json()["history"], [])
        resumed, url = self.session(1)
        self.assertEqual(len(resumed.get(url + "/birch").json()["history"]), 1)
        self.assertEqual(
            [entry["key"] for entry in resumed.get(url).json() if entry["reviewed"]],
            ["birch"],
        )
        self.assertFalse(
            any(entry["reviewed"] for entry in second[0].get(second[1]).json())
        )
        other = initialize(self.folder.with_name("other"), 2)
        self.assertEqual(
            TestClient(reviewer_app(other, 1, None)).get(url).status_code, 404
        )

    def test_overlap_agreement_and_first_responses(self):
        p1, p2, p3 = [self.session(i) for i in (1, 2, 3)]
        for session, key, finding in [
            (p1, "birch", "cannot establish receipt"),
            (p2, "birch", "cannot establish receipt"),
            (p3, "birch", "receipt confirmed"),
            (p1, "elm", "non-receipt confirmed"),
            (p2, "elm", "non-receipt confirmed"),
            (p2, "linden", "cannot establish receipt"),
        ]:
            self.assertEqual(self.review(session, key, finding).status_code, 200)
        self.assertEqual(
            self.review(
                p3, "birch", "cannot establish receipt", revision=1
            ).status_code,
            200,
        )
        original = {p.name: p.read_bytes() for p in self.study.folder.iterdir()}
        report = compare(load_study(self.folder))
        self.assertEqual(
            original, {p.name: p.read_bytes() for p in self.study.folder.iterdir()}
        )
        self.assertEqual(
            report["responses"], {"assigned": 15, "submitted": 6, "unanswered": 9}
        )
        self.assertEqual(
            report["agreement_with_extract"], {"matches": 3, "assessed": 6}
        )
        self.assertEqual(
            report["agreement_between_reviewers"],
            {"matching_pairs": 2, "observed_pairs": 4, "possible_pairs": 15},
        )
        self.assertEqual(
            report["cases_for_discussion"],
            [
                {"scenario": "birch", "reason": "reviewers disagree"},
                {"scenario": "elm", "reason": "shared finding unsupported by extract"},
            ],
        )
        cases = {c["scenario"]: c for c in report["cases"]}
        self.assertIsNone(cases["elm"]["first_findings"]["R03"]["finding"])
        self.assertEqual(
            cases["birch"]["first_findings"]["R03"],
            {"finding": "receipt confirmed", "cited_event": 3},
        )
        self.assertEqual(cases["linden"]["observed_pairs"], 0)

    def test_empty_run_and_distinct_databases(self):
        result = compare(self.study)
        self.assertEqual(result["responses"]["submitted"], 0)
        self.assertEqual(result["agreement_between_reviewers"]["observed_pairs"], 0)
        self.assertEqual(result["cases_for_discussion"], [])
        with self.assertRaises(ValueError):
            create_app(self.study.database(1))
        shutil.copyfile(self.study.database(1), self.study.database(2))
        with self.assertRaisesRegex(ValueError, "different assignment"):
            compare(self.study)
        with self.assertRaisesRegex(ValueError, "different assignment"):
            self.session(2)

    def test_edition_missing_files_and_existing_roster(self):
        with self.assertRaises(FileExistsError):
            initialize(self.folder, 2)
        with self.assertRaises(ValueError):
            initialize(self.folder.with_name("invalid"), 1)
        self.assertFalse(self.folder.with_name("invalid").exists())
        with self.assertRaises(ValueError):
            self.session(0)
        path = self.study.database(3)
        path.unlink()
        with self.assertRaises(sqlite3.OperationalError):
            compare(self.study)
        self.assertFalse(path.exists())
        manifest = self.study.folder / "roster.json"
        roster = json.loads(manifest.read_text())
        manifest.write_text(json.dumps(roster | {"edition": "prior-fixture-version"}))
        with self.assertRaisesRegex(ValueError, "edition"):
            load_study(self.folder)
