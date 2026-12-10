"""Facilitator-only debrief for one fictional referral-receipt exercise."""

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import NamedTuple

from .scenarios import RECEIPT_FINDINGS


class Reference(NamedTuple):
    supported_finding: str
    receiver_status: str
    receiver_record: str


# These are scripted facts at the same cutoff as the index extract.
# Only the facilitator's offline reports expose this key.
REFERENCE = {
    "birch": Reference(
        "cannot establish receipt",
        "received",
        "A separate receiver log records a day-2 intake before the cutoff.",
    ),
    "elm": Reference(
        "receipt confirmed",
        "received",
        "The receiver's day-2 intake matches the acknowledgement in the extract.",
    ),
    "aspen": Reference(
        "cannot establish receipt",
        "outstanding",
        "After reconciliation the receiver confirms first intake on day 3.",
    ),
    "maple": Reference(
        "non-receipt confirmed",
        "outstanding",
        "The receiver's reconciled day-2 record verifies non-receipt at cutoff.",
    ),
    "linden": Reference(
        "cannot establish receipt",
        "indeterminate",
        "The receiving log for the period is unavailable.",
    ),
}


def summarize(database: Path) -> dict:
    uri = database.resolve().as_uri() + "?mode=ro"
    first = {}
    with closing(sqlite3.connect(uri, uri=True)) as db:
        reviews = db.execute(
            """SELECT scenario, decision, source_event FROM review
               WHERE focus = 'referral receipt'
                 AND role IN ('primary-care reviewer', 'specialist reviewer')
               ORDER BY revision"""
        )
        for case, decision, source in reviews:
            if case in REFERENCE:
                first.setdefault(case, (decision, source))

    by_status = {
        status: dict.fromkeys(RECEIPT_FINDINGS, 0)
        for status in ("received", "outstanding", "indeterminate")
    }
    agreement = 0
    cases = []
    for case, ref in REFERENCE.items():
        decision, source = first.get(case, (None, None))
        if decision is not None:
            if decision not in RECEIPT_FINDINGS:
                raise ValueError(f"Unknown receipt finding in the review for {case}")
            by_status[ref.receiver_status][decision] += 1
            agreement += decision == ref.supported_finding
        cases.append(
            {
                "scenario": case,
                "reviewer_finding": decision,
                "cited_event": source,
                "supported_by_extract": ref.supported_finding,
                "scripted_receiver_status": ref.receiver_status,
                "scripted_receiver_record": ref.receiver_record,
            }
        )
    return {
        "exercise": "Fictional referral receipt by the end of day 2",
        "assigned_cases": len(REFERENCE),
        "reviewed_cases": len(first),
        "unreviewed_cases": len(REFERENCE) - len(first),
        "agreement_with_extract": {"matches": agreement, "assessed": len(first)},
        "reviewer_findings_by_scripted_receiver_status": by_status,
        "debrief": cases,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path, help="Existing workbench SQLite file")
    args = parser.parse_args()
    try:
        report = summarize(args.database)
    except (sqlite3.Error, ValueError) as exc:
        parser.exit(2, f"Cannot read the exercise: {exc}\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
