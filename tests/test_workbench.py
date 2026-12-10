from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
import unittest
from fastapi.testclient import TestClient
from canscan.app import create_app


class WorkbenchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "audit.sqlite3"
        self.client = TestClient(create_app(self.db))
        self.url = "/api/scenarios/cedar/reviews"

    def observation(self):
        return dict(
            id=str(uuid4()),
            revision=0,
            role="primary-care reviewer",
            focus="referral receipt",
            decision="evidence missing",
            source_event=4,
        )

    def test_source_and_audit_persist_independently(self):
        before = self.client.get("/api/scenarios/cedar").json()
        self.assertEqual(
            self.client.post(self.url, json=self.observation()).status_code, 200
        )
        after = TestClient(create_app(self.db)).get("/api/scenarios/cedar").json()
        self.assertEqual(before["events"], after["events"])
        self.assertEqual(after["history"][0]["focus"], "referral receipt")

    def test_retry_and_conflict(self):
        x = self.observation()
        for _ in range(2):
            self.assertEqual(self.client.post(self.url, json=x).json(), {"revision": 1})
        x["decision"] = "uncertain"
        self.assertEqual(self.client.post(self.url, json=x).status_code, 409)
        self.assertEqual(
            len(self.client.get("/api/scenarios/cedar").json()["history"]), 1
        )

    def test_concurrent_review(self):
        def submit(_):
            return self.client.post(self.url, json=self.observation()).status_code

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(submit, range(2))), [200, 409])

    def test_only_structured_observations(self):
        for change in [
            dict(notes="test"),
            dict(source_event=9),
            dict(decision="clinical diagnosis"),
        ]:
            self.assertEqual(
                self.client.post(
                    self.url, json=self.observation() | change
                ).status_code,
                422,
            )

    def test_no_cross_case_or_unknown_case(self):
        self.assertEqual(
            self.client.post(self.url, json=self.observation()).status_code, 200
        )
        self.assertEqual(self.client.get("/api/scenarios/willow").json()["history"], [])
        self.assertEqual(self.client.get("/api/scenarios/arbitrary").status_code, 404)

    def test_loopback_host(self):
        self.assertEqual(
            self.client.get(
                "/api/scenarios", headers={"Host": "outside.example"}
            ).status_code,
            400,
        )
