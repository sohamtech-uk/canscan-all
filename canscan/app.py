"""Local, single-workstation synthetic research exercise."""

import os
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Literal, get_args
from uuid import UUID

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .blood_counts import HORIZON, snapshot
from .blood_fixtures import EPISODES, catalog
from .scenarios import SCENARIOS, ReceiptFinding

GeneralFinding = Literal["evidence missing", "handoff documented", "uncertain"]
GENERAL_FINDINGS = get_args(GeneralFinding)
ADJUDICATOR_ROLE = "independent adjudicator"


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    revision: int = Field(ge=0)
    role: Literal[
        "primary-care reviewer",
        "specialist reviewer",
        "study facilitator",
        "independent adjudicator",
    ]
    decision: GeneralFinding | ReceiptFinding
    focus: Literal["result review", "referral receipt", "follow-up plan"]
    source_event: int = Field(ge=1)


def initialize_reviews(db: sqlite3.Connection):
    db.execute("""CREATE TABLE IF NOT EXISTS review (
            id TEXT PRIMARY KEY, scenario TEXT NOT NULL, revision INTEGER NOT NULL,
            role TEXT NOT NULL, decision TEXT NOT NULL, focus TEXT NOT NULL,
            source_event INTEGER NOT NULL, recorded TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(scenario, revision))""")


def create_app(
    database: Path,
    assets: Path | None = None,
    *,
    case_order=None,
    reviewer_label=None,
    adjudicator=False,
):
    app = FastAPI(title="canscan-all | Synthetic research")
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
    )
    with closing(sqlite3.connect(database)) as db, db:
        if (
            reviewer_label is None
            and db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='assignment'"
            ).fetchone()
        ):
            raise ValueError("Open this assigned database with reviewer_study run")
        initialize_reviews(db)
    available = (
        SCENARIOS if case_order is None else {k: SCENARIOS[k] for k in case_order}
    )

    def case(key):
        if key not in available:
            raise HTTPException(404, "Unknown fictional scenario")
        return available[key]

    @app.get("/api/scenarios")
    def scenarios(response: Response):
        entries = [
            {"key": key, "title": record["title"]} for key, record in available.items()
        ]
        if reviewer_label:
            response.headers["X-CanScan-Reviewer"] = reviewer_label
            if adjudicator:
                response.headers["X-CanScan-Role"] = ADJUDICATOR_ROLE
            response.headers["Cache-Control"] = "no-store"
            with closing(sqlite3.connect(database)) as db:
                recorded = {
                    row[0] for row in db.execute("SELECT DISTINCT scenario FROM review")
                }
            for entry in entries:
                entry["reviewed"] = entry["key"] in recorded
        return entries

    @app.get("/api/scenarios/{key}")
    def detail(key: str):
        record = case(key)
        with closing(sqlite3.connect(database)) as db:
            db.row_factory = sqlite3.Row
            history = db.execute(
                "SELECT * FROM review WHERE scenario=? ORDER BY revision", (key,)
            )
            return {**record, "history": [dict(r) for r in history]}

    @app.post("/api/scenarios/{key}/reviews")
    def review(key: str, item: Review):
        scenario = case(key)
        task = scenario.get("task")
        if (item.role == ADJUDICATOR_ROLE) != adjudicator:
            raise HTTPException(422, "Choose the role assigned to this session")
        if reviewer_label and item.role == "study facilitator":
            raise HTTPException(422, "Use a participant role in this reviewer session")
        if task and item.focus != task["focus"]:
            raise HTTPException(422, "Choose the focus assigned to this exercise")
        if item.decision not in (task["findings"] if task else GENERAL_FINDINGS):
            raise HTTPException(422, "Choose a finding offered for this exercise")
        if item.source_event > len(scenario["events"]):
            raise HTTPException(422, "Source event is outside this scenario")
        data = (
            str(item.id),
            key,
            item.revision + 1,
            item.role,
            item.decision,
            item.focus,
            item.source_event,
        )
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT id,scenario,revision,role,decision,focus,source_event FROM review WHERE id=?",
                (str(item.id),),
            ).fetchone()
            if existing == data:
                return {"revision": existing[2]}
            current = db.execute(
                "SELECT count(*) FROM review WHERE scenario=?", (key,)
            ).fetchone()[0]
            if existing or current != item.revision:
                raise HTTPException(409, "Review history changed. Reload the scenario.")
            db.execute(
                "INSERT INTO review(id,scenario,revision,role,decision,focus,source_event) VALUES(?,?,?,?,?,?,?)",
                data,
            )
        return {"revision": item.revision + 1}

    if reviewer_label is None:

        @app.get("/api/blood-counts")
        def blood_episodes():
            return catalog()

        @app.get("/api/blood-counts/{key}")
        def blood_timeline(
            key: str, as_of_day: int = Query(default=HORIZON, ge=0, le=HORIZON)
        ):
            if key not in EPISODES:
                raise HTTPException(404, "Unknown fictional blood-count episode")
            return snapshot(EPISODES[key], as_of_day)

    if assets and assets.is_dir():
        app.mount("/", StaticFiles(directory=assets, html=True), name="workbench")
    return app


def local_app():
    return create_app(
        Path(os.environ.get("CANSCAN_DB", "reviews.sqlite3")),
        Path(__file__).resolve().parents[1] / "web" / "dist",
    )
