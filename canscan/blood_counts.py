"""Reconstruct fixed fictional blood reports using only material available at a cutoff."""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

D = Decimal
ANALYTES = {
    "hb": ("Haemoglobin", "g/L"),
    "wbc": ("White blood cells", "10*9/L"),
    "plt": ("Platelets", "10*9/L"),
    "anc": ("Absolute neutrophils", "10*9/L"),
}
FACTORS = {
    "g/L": {"g/L": D("1"), "g/dL": D("10")},
    "10*9/L": {"10*9/L": D("1"), "10*3/uL": D("1"), "/uL": D("0.001")},
}
HORIZON = 14


def magnitude(text):
    try:
        value = D(text)
    except (TypeError, ValueError, InvalidOperation) as exc:
        raise ValueError("Invalid numeric source value") from exc
    if not value.is_finite() or value < 0:
        raise ValueError("Source value must be finite and non-negative")
    return value


@dataclass(frozen=True)
class Result:
    value: str | None
    unit: str
    interval: tuple[str, str] | None = None
    flag: str | None = None
    missing_reason: str | None = None


@dataclass(frozen=True)
class Report:
    accession: str
    version: int
    collected: int
    issued: int
    lab: str
    method: str
    status: str
    results: dict[str, Result]
    specimen: str = "Venous EDTA blood"
    reference_age_band: tuple[int, int] | None = None


@dataclass(frozen=True)
class ReviewNote:
    accession: str
    version: int
    day: int
    source: str


@dataclass(frozen=True)
class Episode:
    title: str
    age_years: int
    reports: tuple[Report, ...]
    notes: tuple[ReviewNote, ...]

    def __post_init__(self):
        if not 0 <= self.age_years < 18:
            raise ValueError("Exercise requires a fictional child")
        versions = {}
        for report in self.reports:
            if not 0 <= report.collected <= report.issued <= HORIZON:
                raise ValueError("Invalid specimen or issue day")
            if report.status not in ("preliminary", "final", "corrected"):
                raise ValueError("Unknown report status")
            if not all((report.accession, report.lab, report.method, report.specimen)):
                raise ValueError("Report provenance is incomplete")
            band = report.reference_age_band
            if band is not None and not 0 <= band[0] < band[1]:
                raise ValueError("Invalid source age band")
            versions.setdefault(report.accession, []).append(report)
            for code, row in report.results.items():
                if code not in ANALYTES or (row.value is None) != bool(
                    row.missing_reason
                ):
                    raise ValueError("Invalid analyte or missing-value metadata")
                if row.value is not None:
                    if not row.unit:
                        raise ValueError("Source measurement requires a unit")
                    magnitude(row.value)
                if row.interval:
                    lower, upper = map(magnitude, row.interval)
                    if lower > upper:
                        raise ValueError("Invalid source interval")
        issued = {}
        for key, items in versions.items():
            ordered = sorted(items, key=lambda r: r.version)
            source = ordered[0]
            last_issue = -1
            for version, row in enumerate(ordered, start=1):
                if (
                    row.version != version
                    or row.issued < last_issue
                    or (row.lab, row.collected, row.specimen)
                    != (source.lab, source.collected, source.specimen)
                ):
                    raise ValueError("Invalid report version chain")
                issued[key, version] = last_issue = row.issued
        for note in self.notes:
            start = issued.get((note.accession, note.version))
            if start is None or not note.source or not start <= note.day <= HORIZON:
                raise ValueError("Review must identify an issued report version")


def number(value):
    """Keep exact decimal unit conversions in both JSON and the display."""
    return format(value.normalize(), "f")


def measurement(code, result):
    _, standard_unit = ANALYTES[code]
    factor = FACTORS[standard_unit].get(result.unit)
    value = None
    if result.value is not None and factor is not None:
        value = number(D(result.value) * factor)
    return {
        "raw": result.value,
        "unit": result.unit,
        "standard_value": value,
        "standard_unit": standard_unit,
        "source_interval": result.interval,
        "source_flag": result.flag,
        "missing_reason": result.missing_reason,
        "conversion_unavailable": result.value is not None and factor is None,
    }


def change(code, current, prior, ambiguous_day):
    standard_unit = ANALYTES[code][1]
    if current.status not in ("final", "corrected"):
        return None, "Current report is preliminary"
    if ambiguous_day:
        return None, "Collection order within a day is unknown"
    if prior is None:
        return None, "No earlier visible panel"
    if prior.status not in ("final", "corrected"):
        return None, "Previous report is preliminary"
    if (current.lab, current.method, current.specimen) != (
        prior.lab,
        prior.method,
        prior.specimen,
    ):
        return None, "Laboratory, method or specimen changed"
    values = []
    for report in (prior, current):
        result = report.results.get(code)
        if result is None or result.value is None:
            return None, "A value is missing from one of the two panels"
        factor = FACTORS[standard_unit].get(result.unit)
        if factor is None:
            return None, "Unit conversion is unavailable"
        values.append(D(result.value) * factor)
    return number(values[1] - values[0]), None


def raw_version(report, notes):
    return {
        "version": report.version,
        "issued_day": report.issued,
        "status": report.status,
        "method": report.method,
        "reference_age_band": report.reference_age_band,
        "results": {
            code: measurement(code, value) for code, value in report.results.items()
        },
        "review_evidence": [
            {"day": note.day, "source": note.source}
            for note in notes
            if (note.accession, note.version) == (report.accession, report.version)
        ],
    }


def snapshot(episode, day):
    if not 0 <= day <= HORIZON:
        raise ValueError("Cutoff outside this exercise")
    visible_notes = sorted(
        (n for n in episode.notes if n.day <= day), key=lambda n: n.day
    )
    versions = {}
    for report in sorted(episode.reports, key=lambda r: (r.issued, r.version)):
        if report.collected <= day and report.issued <= day:
            versions.setdefault(report.accession, []).append(report)
    current = sorted(
        (items[-1] for items in versions.values()),
        key=lambda r: (r.collected, r.accession),
    )
    day_counts = {}
    for report in current:
        day_counts[report.collected] = day_counts.get(report.collected, 0) + 1
    panels = []
    prior = None
    for report in current:
        history = [raw_version(r, visible_notes) for r in versions[report.accession]]
        latest = history[-1]
        if latest["review_evidence"]:
            review = "Review documented for this version"
        elif any(v["review_evidence"] for v in history[:-1]):
            review = "Review documented for an earlier version only"
        else:
            review = "No review documented in this extract"
        values = {}
        for code in ANALYTES:
            result = latest["results"].get(code)
            if result is None:
                result = measurement(
                    code,
                    Result(None, "", missing_reason="Analyte absent from this panel"),
                )
            ambiguous = day_counts[report.collected] > 1 or (
                prior is not None and day_counts[prior.collected] > 1
            )
            delta, reason = change(code, report, prior, ambiguous)
            values[code] = {
                **result,
                "change": delta,
                "change_reason": reason,
                "previous_accession": prior.accession
                if prior and not ambiguous
                else None,
            }
        panels.append(
            {
                "accession": report.accession,
                "version": report.version,
                "collected_day": report.collected,
                "issued_day": report.issued,
                "lab": report.lab,
                "method": report.method,
                "specimen": report.specimen,
                "status": report.status,
                "reference_age_band": report.reference_age_band,
                "review": review,
                "review_evidence": latest["review_evidence"],
                "days_to_first_documented_review": (
                    latest["review_evidence"][0]["day"] - report.issued
                    if latest["review_evidence"]
                    else None
                ),
                "days_observed_since_issue": day - report.issued,
                "results": values,
                "prior_versions": history[:-1],
            }
        )
        prior = report
    return {
        "synthetic": True,
        "title": episode.title,
        "age_years": episode.age_years,
        "as_of_day": day,
        "panels": panels,
        "analytes": [
            {"code": k, "name": name, "unit": unit}
            for k, (name, unit) in ANALYTES.items()
        ],
    }
