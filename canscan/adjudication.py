"""Offline assignment and debrief for an independent reading of flagged cases."""

import json
import sqlite3
from contextlib import closing

from .app import ADJUDICATOR_ROLE, initialize_reviews
from .scenarios import SCENARIOS


def database_path(study):
    return study.folder / "adjudication.sqlite3"


def check_assignment(db, study, edition):
    identity = db.execute(
        "SELECT study_id, reviewer, edition FROM assignment"
    ).fetchall()
    if identity != [(str(study.study_id), "A01", edition)]:
        raise ValueError(
            "Adjudication database belongs to a different study or exercise edition"
        )


def prepare(study, comparison):
    """Keep the first assignment of each case even if another participant answers later."""
    path = database_path(study)
    flags = {
        item["scenario"]: item["reason"] for item in comparison["cases_for_discussion"]
    }
    if not flags and not path.exists():
        return []
    edition = comparison["exercise_edition"]
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' LIMIT 1"
        ).fetchone():
            initialize_reviews(db)
            db.execute(
                "CREATE TABLE assignment (study_id TEXT, reviewer TEXT, edition TEXT)"
            )
            db.execute(
                "INSERT INTO assignment VALUES (?, 'A01', ?)",
                (str(study.study_id), edition),
            )
            db.execute("""CREATE TABLE queued (
                scenario TEXT PRIMARY KEY, reason TEXT NOT NULL, first_findings TEXT NOT NULL,
                queued_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
        check_assignment(db, study, edition)
        for case in comparison["cases"]:
            key = case["scenario"]
            if key in flags:
                db.execute(
                    """INSERT INTO queued(scenario, reason, first_findings) VALUES (?, ?, ?)
                              ON CONFLICT(scenario) DO NOTHING""",
                    (
                        key,
                        flags[key],
                        json.dumps(case["first_findings"], sort_keys=True),
                    ),
                )
        # Stable presentation order, independent of the reason a case was queued.
        return [
            row[0]
            for row in db.execute("SELECT scenario FROM queued ORDER BY scenario")
        ]


def read_records(study, edition):
    path = database_path(study)
    queued = {}
    decisions = {}
    if not path.exists():
        return queued, decisions
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        # A first launch can have created the SQLite file but not committed its queue yet.
        if not db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' LIMIT 1"
        ).fetchone():
            return queued, decisions
        check_assignment(db, study, edition)
        for key, reason, snapshot, queued_at in db.execute(
            "SELECT scenario, reason, first_findings, queued_at FROM queued"
        ):
            queued[key] = (reason, json.loads(snapshot), queued_at)
        for key, rev, finding, event, recorded in db.execute(
            """SELECT scenario, revision, decision, source_event, recorded FROM review
               WHERE role=? ORDER BY scenario, revision""",
            (ADJUDICATOR_ROLE,),
        ):
            decisions.setdefault(key, []).append(
                {
                    "revision": rev,
                    "finding": finding,
                    "cited_event": event,
                    "recorded_utc": recorded,
                }
            )

    return queued, decisions


def debrief(study, comparison):
    """Read independent findings without changing any participant or adjudication record."""
    queued, decisions = read_records(study, comparison["exercise_edition"])
    unassigned = [
        item["scenario"]
        for item in comparison["cases_for_discussion"]
        if item["scenario"] not in queued
    ]
    cases = []
    for case in comparison["cases"]:
        key = case["scenario"]
        if key in queued:
            reason, original, queued_at = queued[key]
            history = decisions.get(key, [])
            cases.append(
                {
                    "scenario": key,
                    "reason_at_assignment": reason,
                    "queued_utc": queued_at,
                    "first_findings_at_assignment": original,
                    "participant_findings_changed": original != case["first_findings"],
                    "source_timeline": SCENARIOS[key]["events"],
                    "independent_readings": history,
                    "latest_reading_matches_extract": (
                        history[-1]["finding"] == case["supported_by_extract"]
                        if history
                        else None
                    ),
                }
            )
    return {
        "awaiting_assignment": unassigned,
        "awaiting_reading": [
            case["scenario"] for case in cases if not case["independent_readings"]
        ],
        "cases_read": sum(bool(case["independent_readings"]) for case in cases),
        "cases": cases,
    }


def markdown(report):
    """Render a facilitator handout from the same comparison used for JSON."""
    responses = report["responses"]
    pairs = report["agreement_between_reviewers"]
    agreement = report["agreement_with_extract"]
    debrief = report["adjudication"]
    pair_summary = (
        f"- Reviewer pairs agreed in {pairs['matching_pairs']} of {pairs['observed_pairs']} observed comparisons "
        f"({pairs['possible_pairs']} possible)."
        if pairs["observed_pairs"]
        else "- Reviewer agreement cannot be assessed yet because no pair has answered the same case."
    )
    lines = [
        "# Fictional referral study",
        "",
        f"Study `{report['study_id']}` · {report['reviewers']} enrolled reviewers",
        "",
        f"- First findings recorded for {responses['submitted']} of {responses['assigned']} assignments.",
        pair_summary,
        f"- The extract supported {agreement['matches']} of {agreement['assessed']} first findings.",
        f"- Independent readings recorded for {debrief['cases_read']} cases.",
    ]
    current_flags = {
        item["scenario"]: item["reason"] for item in report["cases_for_discussion"]
    }
    queued = {item["scenario"]: item for item in debrief["cases"]}
    for case in report["cases"]:
        key = case["scenario"]
        assigned = queued.get(key)
        if not assigned and key not in current_flags:
            continue
        record = SCENARIOS[key]
        reason = assigned["reason_at_assignment"] if assigned else current_flags[key]
        lines.extend(
            [
                "",
                f"## {record['title']}",
                "",
                f"Reason for review — {reason}.",
                "",
                f"Finding supported by the extract — {case['supported_by_extract']}.",
                "",
                "| Reviewer | First finding | Cited event |",
                "|---|---|---|",
            ]
        )
        for label, answer in case["first_findings"].items():
            lines.append(
                f"| {label} | {answer['finding'] or 'Unanswered'} | {answer['cited_event'] or '—'} |"
            )
        lines.extend(["", "### Source timeline", ""])
        for index, event in enumerate(record["events"], start=1):
            lines.append(
                f"{index}. Day {event['day']} · {event['source']} — {event['detail']}"
            )
        lines.extend(["", "### Independent reading", ""])
        if not assigned:
            lines.append("Awaiting assignment.")
        elif not assigned["independent_readings"]:
            lines.append("Assigned and awaiting a reading.")
        else:
            for reading in assigned["independent_readings"]:
                lines.append(
                    f"- Revision {reading['revision']} · {reading['finding']} · "
                    f"event {reading['cited_event']} · {reading['recorded_utc']} UTC"
                )
            if assigned["latest_reading_matches_extract"] is False:
                lines.extend(
                    [
                        "",
                        "The latest independent reading differs from the authored finding. Review the case wording and source evidence.",
                    ]
                )
        if assigned and assigned["participant_findings_changed"]:
            lines.extend(
                [
                    "",
                    "Participant findings have changed since assignment. The table shows current first findings. The JSON comparison retains the assignment snapshot.",
                ]
            )
    return "\n".join(lines)
