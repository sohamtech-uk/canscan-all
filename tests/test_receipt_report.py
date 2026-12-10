import json
import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from fastapi.testclient import TestClient

from canscan.app import create_app
from canscan.receipt_report import REFERENCE, summarize


class ReceiptExerciseTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "reviewer's exercise #1.sqlite3"
        self.client = TestClient(create_app(self.db))

    def submit(self, key, decision, revision=0, **overrides):
        observation = {
            "id": str(uuid4()),
            "revision": revision,
            "role": "primary-care reviewer",
            "decision": decision,
            "focus": "referral receipt",
            "source_event": 3,
        } | overrides
        return self.client.post(f"/api/scenarios/{key}/reviews", json=observation)

    def test_matched_index_records_have_different_scripted_outcomes(self):
        cases = ["birch", "aspen", "linden"]
        views = []
        for key in cases:
            detail = self.client.get(f"/api/scenarios/{key}").json()
            detail.pop("title")
            views.append(detail)
        self.assertEqual(views[0], views[1])
        self.assertEqual(views[0], views[2])
        self.assertEqual(
            {REFERENCE[k].receiver_status for k in cases},
            {"received", "outstanding", "indeterminate"},
        )

    def test_reviewer_routes_expose_only_index_material(self):
        index = self.client.get("/api/scenarios").json()
        assigned = set()
        for entry in index:
            self.assertEqual(set(entry), {"key", "title"})
            detail = self.client.get("/api/scenarios/" + entry["key"]).json()
            if "task" in detail:
                assigned.add(entry["key"])
                self.assertEqual(
                    set(detail), {"title", "context", "events", "task", "history"}
                )
                self.assertEqual(
                    set(detail["task"]), {"focus", "cutoff_day", "question", "findings"}
                )
                for event in detail["events"]:
                    self.assertEqual(set(event), {"day", "source", "detail"})
                    self.assertLessEqual(event["day"], detail["task"]["cutoff_day"])
                for ref in REFERENCE.values():
                    self.assertNotIn(ref.receiver_record, json.dumps(detail))
        self.assertEqual(assigned, set(REFERENCE))
        self.assertEqual(self.client.get("/api/receipt_report").status_code, 404)

    def test_route_enforces_the_assignment_and_keeps_practice_compatible(self):
        self.assertEqual(self.submit("aspen", "evidence missing").status_code, 422)
        self.assertEqual(
            self.submit(
                "aspen", "cannot establish receipt", focus="result review"
            ).status_code,
            422,
        )
        self.assertEqual(self.submit("cedar", "receipt confirmed").status_code, 422)
        self.assertEqual(self.submit("cedar", "evidence missing").status_code, 200)

    def test_report_counts_first_participant_finding_only(self):
        self.assertEqual(self.submit("cedar", "evidence missing").status_code, 200)
        self.assertEqual(
            self.submit(
                "aspen", "receipt confirmed", role="study facilitator"
            ).status_code,
            200,
        )
        self.assertEqual(
            self.submit("aspen", "non-receipt confirmed", revision=1).status_code, 200
        )
        self.assertEqual(
            self.submit("aspen", "cannot establish receipt", revision=2).status_code,
            200,
        )
        self.assertEqual(
            self.submit("birch", "cannot establish receipt").status_code, 200
        )
        self.assertEqual(
            self.submit("linden", "cannot establish receipt").status_code, 200
        )
        self.assertEqual(
            self.submit("maple", "non-receipt confirmed", source_event=4).status_code,
            200,
        )
        report = summarize(self.db)
        self.assertEqual(
            (
                report["assigned_cases"],
                report["reviewed_cases"],
                report["unreviewed_cases"],
            ),
            (5, 4, 1),
        )
        self.assertEqual(
            report["agreement_with_extract"], {"matches": 3, "assessed": 4}
        )
        table = report["reviewer_findings_by_scripted_receiver_status"]
        self.assertEqual(table["outstanding"]["non-receipt confirmed"], 2)
        self.assertEqual(table["indeterminate"]["cannot establish receipt"], 1)
        self.assertEqual(sum(sum(row.values()) for row in table.values()), 4)
        rows = {x["scenario"]: x for x in report["debrief"]}
        self.assertIsNone(rows["elm"]["reviewer_finding"])
        self.assertEqual(rows["maple"]["cited_event"], 4)

    def test_empty_and_missing_databases(self):
        self.assertEqual(
            summarize(self.db)["agreement_with_extract"], {"matches": 0, "assessed": 0}
        )
        missing = self.db.with_name("missing.sqlite3")
        with self.assertRaises(sqlite3.OperationalError):
            summarize(missing)
        self.assertFalse(missing.exists())
