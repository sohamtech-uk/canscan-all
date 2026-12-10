"""Fictional source events. All times are offsets from the start of a scenario."""

from typing import Literal, get_args


def event(day, source, detail):
    return {"day": day, "source": source, "detail": detail}


SCENARIOS = {
    "cedar": {
        "title": "Cedar",
        "context": "Community clinic → paediatric service",
        "events": [
            event(
                0,
                "Consultation",
                "Fictional child aged 8. Clinician orders a full blood count.",
            ),
            event(
                1,
                "Laboratory",
                "FBC report issued. Source laboratory marks the result for review.",
            ),
            event(
                1, "Practice task", "A duty clinician is assigned to review the report."
            ),
            event(
                2,
                "Referral outbox",
                "Referral transmitted. Receiving-service acknowledgement is absent from this extract.",
            ),
        ],
    },
    "willow": {
        "title": "Willow",
        "context": "District clinic → referral centre",
        "events": [
            event(
                0,
                "Consultation",
                "Fictional child aged 5. Full blood count requested on a paper form.",
            ),
            event(
                1,
                "Laboratory register",
                "Specimen received. No final report in the supplied register.",
            ),
            event(
                3,
                "Phone log",
                "A call to the laboratory is recorded. The call outcome field is blank.",
            ),
        ],
    },
    "rowan": {
        "title": "Rowan",
        "context": "Community clinic → paediatric service",
        "events": [
            event(
                0,
                "Consultation",
                "Fictional child aged 12. Clinician orders a repeat full blood count.",
            ),
            event(1, "Laboratory", "Repeat report issued."),
            event(
                1,
                "Consultation",
                "Duty clinician records reviewing the repeat result and sending a referral.",
            ),
            event(
                2,
                "Receiving service",
                "Referral acknowledged. An appointment has been offered.",
            ),
            event(
                4,
                "Specialist letter",
                "Visit documented. Referring clinician records receipt of the plan.",
            ),
        ],
    },
}


ReceiptFinding = Literal[
    "receipt confirmed",
    "non-receipt confirmed",
    "cannot establish receipt",
]
RECEIPT_FINDINGS = get_args(ReceiptFinding)


def receipt_exercise(title, receiving_event=None):
    events = [
        event(0, "Practice note", "A fictional child's blood test is reviewed."),
        event(1, "Referral outbox", "The referral is marked as transmitted."),
        event(
            2, "Practice correspondence", "No reply is filed in the practice extract."
        ),
    ]
    if receiving_event:
        events.append(event(2, "Receiving service", receiving_event))
    return {
        "title": title,
        "context": "Community clinic → paediatric service",
        "task": {
            "focus": "referral receipt",
            "cutoff_day": 2,
            "question": "What does this extract establish about receipt by the end of day 2?",
            "findings": RECEIPT_FINDINGS,
        },
        "events": events,
    }


SCENARIOS.update(
    {
        "birch": receipt_exercise("Birch"),
        "elm": receipt_exercise(
            "Elm", "The receiving team confirms receipt of this referral on day 2."
        ),
        "aspen": receipt_exercise("Aspen"),
        "maple": receipt_exercise(
            "Maple",
            "The receiving team reconciles all intake channels at the end of day 2 "
            "and confirms this referral has not been received.",
        ),
        "linden": receipt_exercise("Linden"),
    }
)
