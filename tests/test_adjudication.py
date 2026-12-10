import json
import shutil
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from fastapi.testclient import TestClient

from canscan.adjudication import database_path, markdown, prepare
from canscan.app import ADJUDICATOR_ROLE, create_app
from canscan.receipt_report import REFERENCE
from canscan.reviewer_study import adjudicator_app, compare, initialize, reviewer_app


def session(app):
    client = TestClient(app)
    prefix = client.get("/", follow_redirects=False).headers["location"]
    return client, prefix + "api/scenarios"


def save(target, key, finding, role="primary-care reviewer", **changes):
    client, index = target
    data = {
        "id": str(uuid4()),
        "revision": 0,
        "role": role,
        "decision": finding,
        "focus": "referral receipt",
        "source_event": 3,
    } | changes
    return client.post(index + "/" + key + "/reviews", json=data)


class AdjudicationTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name) / "study"
        self.study = initialize(self.folder, 3)
        self.participants = [
            session(reviewer_app(self.study, n, None)) for n in range(1, 4)
        ]

    def flag(self, key="birch"):
        for target, finding in zip(
            self.participants[:2],
            ["cannot establish receipt", "receipt confirmed"],
            strict=True,
        ):
            self.assertEqual(save(target, key, finding).status_code, 200)

    def test_no_flags_creates_no_sidecar(self):
        self.assertIsNone(adjudicator_app(self.study, None))
        self.assertEqual(compare(self.study)["adjudication"]["cases"], [])
        self.assertFalse(database_path(self.study).exists())
        self.assertIn(
            "no pair has answered the same case", markdown(compare(self.study))
        )

    def test_in_progress_initialization_and_simultaneous_queue_refresh(self):
        self.flag()
        snapshot = compare(self.study)
        # A concurrent reader sees the last committed state during first initialization.
        with closing(sqlite3.connect(database_path(self.study))) as writer:
            writer.execute("BEGIN IMMEDIATE")
            writer.execute("CREATE TABLE transient_fixture (value TEXT)")
            self.assertEqual(
                compare(self.study)["adjudication"]["awaiting_assignment"], ["birch"]
            )
            writer.rollback()
        with ThreadPoolExecutor(max_workers=2) as pool:
            result = list(pool.map(lambda _: prepare(self.study, snapshot), range(2)))
        self.assertEqual(result, [["birch"], ["birch"]])
        self.assertEqual(
            compare(self.study)["adjudication"]["awaiting_reading"], ["birch"]
        )

    def test_only_flagged_timelines_and_own_findings_reach_the_adjudicator(self):
        self.flag()
        self.assertEqual(
            compare(self.study)["adjudication"]["awaiting_assignment"], ["birch"]
        )
        client, index = target = session(adjudicator_app(self.study, None))
        listing = client.get(index)
        self.assertEqual(listing.headers["X-CanScan-Role"], ADJUDICATOR_ROLE)
        self.assertEqual(
            listing.json(), [{"key": "birch", "title": "Birch", "reviewed": False}]
        )
        view = client.get(index + "/birch").json()
        self.assertEqual(set(view), {"title", "context", "task", "events", "history"})
        self.assertEqual(view["history"], [])
        for hidden in [
            "R01",
            "first_findings",
            "reviewers disagree",
            REFERENCE["birch"].receiver_record,
        ]:
            self.assertNotIn(hidden, json.dumps(view))
        self.assertEqual(client.get(index + "/elm").status_code, 404)
        self.assertEqual(
            save(target, "elm", "uncertain", ADJUDICATOR_ROLE).status_code, 404
        )
        self.assertEqual(save(target, "birch", "receipt confirmed").status_code, 422)
        self.assertEqual(
            save(
                self.participants[0], "birch", "receipt confirmed", ADJUDICATOR_ROLE
            ).status_code,
            422,
        )
        self.assertEqual(self.participants[0][0].get(index + "/birch").status_code, 404)
        self.assertEqual(
            client.get(self.participants[0][1] + "/birch").status_code, 404
        )
        with self.assertRaises(ValueError):
            create_app(database_path(self.study))

    def test_concurrent_retry_revisions_and_original_denominators(self):
        self.flag()
        original = compare(self.study)
        files = {p: p.read_bytes() for p in self.study.folder.glob("R*.sqlite3")}
        target = session(adjudicator_app(self.study, None))
        request_id = str(uuid4())

        def submit(_):
            return save(
                target,
                "birch",
                "cannot establish receipt",
                ADJUDICATOR_ROLE,
                id=request_id,
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(submit, range(2)))
        self.assertEqual(
            [r.json() for r in responses], [{"revision": 1}, {"revision": 1}]
        )
        self.assertEqual(
            save(target, "birch", "receipt confirmed", ADJUDICATOR_ROLE).status_code,
            409,
        )
        self.assertEqual(
            save(
                target, "birch", "receipt confirmed", ADJUDICATOR_ROLE, revision=1
            ).status_code,
            200,
        )
        result = compare(self.study)
        for key in original.keys() - {"adjudication"}:
            self.assertEqual(original[key], result[key])
        case = result["adjudication"]["cases"][0]
        self.assertEqual(
            [row["revision"] for row in case["independent_readings"]], [1, 2]
        )
        self.assertFalse(case["latest_reading_matches_extract"])
        self.assertFalse(case["participant_findings_changed"])
        self.assertEqual(
            case["source_timeline"][2]["source"], "Practice correspondence"
        )
        self.assertEqual({p: p.read_bytes() for p in files}, files)
        handout = markdown(result)
        for value in (
            "Revision 2",
            "Practice correspondence",
            "differs from the authored finding",
        ):
            self.assertIn(value, handout)

    def test_late_answers_preserve_assignment_and_only_add_new_flags(self):
        self.flag()
        first = session(adjudicator_app(self.study, None))
        self.assertEqual(
            save(
                first, "birch", "cannot establish receipt", ADJUDICATOR_ROLE
            ).status_code,
            200,
        )
        self.assertEqual(
            save(self.participants[2], "birch", "non-receipt confirmed").status_code,
            200,
        )
        for target in self.participants[:2]:
            self.assertEqual(
                save(target, "elm", "non-receipt confirmed").status_code, 200
            )
        before = compare(self.study)
        self.assertEqual(before["adjudication"]["awaiting_assignment"], ["elm"])
        self.assertEqual(first[0].get(first[1] + "/elm").status_code, 404)
        client, url = session(adjudicator_app(self.study, None))
        self.assertEqual(
            [item["key"] for item in client.get(url).json()], ["birch", "elm"]
        )
        results = compare(self.study)["adjudication"]
        case = results["cases"][0]
        self.assertIsNone(case["first_findings_at_assignment"]["R03"]["finding"])
        self.assertTrue(case["participant_findings_changed"])
        self.assertEqual(len(case["independent_readings"]), 1)
        self.assertEqual(results["awaiting_reading"], ["elm"])
        self.assertEqual(results["cases_read"], 1)
        self.assertEqual(
            results["cases"][1]["reason_at_assignment"],
            "shared finding unsupported by extract",
        )

    def test_foreign_adjudication_database_is_rejected(self):
        self.flag()
        adjudicator_app(self.study, None)
        other = initialize(self.folder.with_name("other"), 2)
        shutil.copyfile(database_path(self.study), database_path(other))
        with self.assertRaisesRegex(ValueError, "different study"):
            compare(other)
        with self.assertRaisesRegex(ValueError, "different study"):
            adjudicator_app(other, None)
