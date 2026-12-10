"""Run independent reviewers through the fictional referral-receipt exercise."""

import argparse
import hashlib
import json
import sqlite3
from collections import Counter
from contextlib import closing
from dataclasses import dataclass
from math import comb
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

import uvicorn
from fastapi import FastAPI
from fastapi.responses import RedirectResponse

from . import adjudication
from .app import create_app, initialize_reviews
from .receipt_report import REFERENCE, summarize
from .scenarios import SCENARIOS


def exercise_version():
    # The case order, visible material, receiver key and scoring rule define this edition.
    cases = [(k, SCENARIOS[k], ref) for k, ref in REFERENCE.items()]
    material = json.dumps(["first-clinician-response-v1", cases], sort_keys=True)
    return hashlib.sha256(material.encode()).hexdigest()


@dataclass(frozen=True)
class Study:
    folder: Path
    study_id: UUID
    count: int

    def label(self, number):
        if not 1 <= number <= self.count:
            raise ValueError(f"Choose a reviewer number between 1 and {self.count}")
        return f"R{number:02d}"

    def database(self, number):
        label = self.label(number)
        path = self.folder / f"{label}.sqlite3"
        with closing(
            sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
        ) as db:
            identity = db.execute(
                "SELECT study_id, reviewer FROM assignment"
            ).fetchall()
        if identity != [(str(self.study_id), label)]:
            raise ValueError(
                f"The database in slot {label} belongs to a different assignment"
            )
        return path


def initialize(folder, count):
    if count < 2:
        raise ValueError("A reviewer comparison needs at least two reviewers")
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    study_id = uuid4()
    try:
        with TemporaryDirectory(dir=folder) as temporary:
            stage = Path(temporary) / "sessions"
            stage.mkdir()
            study = Study(stage, study_id, count)
            for number in range(1, count + 1):
                label = study.label(number)
                with closing(sqlite3.connect(stage / f"{label}.sqlite3")) as db, db:
                    initialize_reviews(db)
                    db.execute("CREATE TABLE assignment (study_id TEXT, reviewer TEXT)")
                    db.execute(
                        "INSERT INTO assignment VALUES (?, ?)", (str(study_id), label)
                    )
            roster = {
                "id": str(study_id),
                "reviewers": count,
                "edition": exercise_version(),
            }
            (stage / "roster.json").write_text(
                json.dumps(roster) + "\n", encoding="utf-8"
            )
            stage.rename(folder / "sessions")
    except Exception:
        if not (folder / "sessions").exists():
            folder.rmdir()
        raise
    return Study(folder / "sessions", study_id, count)


def load_study(folder):
    sessions = folder / "sessions"
    roster = json.loads((sessions / "roster.json").read_text(encoding="utf-8"))
    if not isinstance(roster, dict) or roster.get("edition") != exercise_version():
        raise ValueError("Use the exercise edition that created this study")
    count = roster.get("reviewers")
    if type(count) is not int or count < 2 or not isinstance(roster.get("id"), str):
        raise ValueError("Invalid study roster")
    return Study(sessions, UUID(roster["id"]), count)


def reviewer_app(study, number, assets):
    label = study.label(number)
    keys = list(REFERENCE)
    offset = (number - 1) % len(keys)
    app = create_app(
        study.database(number),
        assets,
        case_order=keys[offset:] + keys[:offset],
        reviewer_label=label,
    )
    return scoped_session(study, label, app)


def adjudicator_app(study, assets):
    keys = adjudication.prepare(study, participant_comparison(study))
    if not keys:
        return None
    app = create_app(
        adjudication.database_path(study),
        assets,
        case_order=keys,
        reviewer_label="A01",
        adjudicator=True,
    )
    return scoped_session(study, "A01", app)


def scoped_session(study, label, app):
    root = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    prefix = f"/s/{study.study_id}/{label}"

    @root.get("/")
    def start():
        return RedirectResponse(prefix + "/", headers={"Cache-Control": "no-store"})

    root.mount(prefix, app)
    return root


def participant_comparison(study):
    answers = {key: {} for key in REFERENCE}
    for number in range(1, study.count + 1):
        label = study.label(number)
        for row in summarize(study.database(number))["debrief"]:
            answers[row["scenario"]][label] = {
                "finding": row["reviewer_finding"],
                "cited_event": row["cited_event"],
            }

    cases = []
    discussion = []
    submitted = supported = matched_pairs = observed_pairs = 0
    for key, findings in answers.items():
        counts = Counter(
            row["finding"] for row in findings.values() if row["finding"] is not None
        )
        observed = counts.total()
        supported_here = counts[REFERENCE[key].supported_finding]
        compared_here = comb(observed, 2)
        matched_here = sum(comb(n, 2) for n in counts.values())
        submitted += observed
        supported += supported_here
        observed_pairs += compared_here
        matched_pairs += matched_here
        if matched_here < compared_here:
            discussion.append({"scenario": key, "reason": "reviewers disagree"})
        elif compared_here and supported_here == 0:
            discussion.append(
                {"scenario": key, "reason": "shared finding unsupported by extract"}
            )
        cases.append(
            {
                "scenario": key,
                "first_findings": findings,
                "supported_by_extract": REFERENCE[key].supported_finding,
                "unanswered": study.count - observed,
                "matching_pairs": matched_here,
                "observed_pairs": compared_here,
            }
        )
    assigned = study.count * len(cases)
    return {
        "study_id": str(study.study_id),
        "exercise_edition": exercise_version(),
        "reviewers": study.count,
        "responses": {
            "assigned": assigned,
            "submitted": submitted,
            "unanswered": assigned - submitted,
        },
        "agreement_with_extract": {"matches": supported, "assessed": submitted},
        "agreement_between_reviewers": {
            "matching_pairs": matched_pairs,
            "observed_pairs": observed_pairs,
            "possible_pairs": comb(study.count, 2) * len(cases),
        },
        "cases_for_discussion": discussion,
        "cases": cases,
    }


def compare(study):
    report = participant_comparison(study)
    report["adjudication"] = adjudication.debrief(study, report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init", help="Create a new study folder")
    init.add_argument("folder", type=Path)
    init.add_argument("--reviewers", type=int, required=True)
    run = commands.add_parser(
        "run", help="Serve one reviewer's cases on this workstation"
    )
    run.add_argument("folder", type=Path)
    run.add_argument("reviewer", type=int)
    run.add_argument("--port", type=int, default=8000)
    adjudicate = commands.add_parser(
        "adjudicate", help="Open flagged cases for a blinded independent reading"
    )
    adjudicate.add_argument("folder", type=Path)
    adjudicate.add_argument("--port", type=int, default=8000)
    report = commands.add_parser("compare", help="Print the facilitator's comparison")
    report.add_argument("folder", type=Path)
    report.add_argument("--format", choices=["json", "markdown"], default="json")
    args = parser.parse_args()
    try:
        if args.command == "init":
            study = initialize(args.folder, args.reviewers)
            print(
                f"Created {study.count} independent reviewer sessions in {args.folder}."
            )
        elif args.command in ("run", "adjudicate"):
            assets = Path(__file__).resolve().parents[1] / "web" / "dist"
            if not (assets / "index.html").is_file():
                raise ValueError(
                    "Build the workbench with npm ci and npm run build in web/"
                )
            if not 1 <= args.port <= 65535:
                raise ValueError("Use a port between 1 and 65535")
            study = load_study(args.folder)
            if args.command == "adjudicate":
                app = adjudicator_app(study, assets)
                if app is None:
                    print("There are no cases flagged for independent reading.")
                    return
                label = "A01"
            else:
                app = reviewer_app(study, args.reviewer, assets)
                label = study.label(args.reviewer)
            print(
                f"{label}: open http://127.0.0.1:{args.port}/",
                flush=True,
            )
            uvicorn.run(app, host="127.0.0.1", port=args.port)
        else:
            result = compare(load_study(args.folder))
            print(
                adjudication.markdown(result)
                if args.format == "markdown"
                else json.dumps(result, indent=2)
            )
    except (OSError, sqlite3.Error, ValueError) as exc:
        parser.exit(2, f"Study error: {exc}\n")


if __name__ == "__main__":
    main()
