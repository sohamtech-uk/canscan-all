"""Build the one-panel public study page from aggregate metrics."""

import argparse
from html import escape
import json
from pathlib import Path

from render import NAMES, study_navigation


def scroll_table(label, caption, headings, rows):
    headers = "".join(f'<th scope="col">{escape(heading)}</th>' for heading in headings)
    return (f'<div class="table-scroll" role="region" tabindex="0" aria-label="{escape(label)}">'
            f'<table><caption>{escape(caption)}</caption><thead><tr>{headers}</tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>')


def outcome_detail(name, result):
    unit = escape(result["unit"])
    ranks = sorted(result["validation_mae"].items(), key=lambda item: item[1])
    rows = [f'<tr><th scope="row">{escape(method)}</th><td>{score:.3f}</td></tr>' for method, score in ranks]
    ranking = scroll_table(name + " candidate models", "Model selection on the validation group",
                           ("Candidate", f"Average absolute error ({unit})"), rows)
    reference = result["established_reference"]
    comparison = result["comparisons"][reference]
    low, high = comparison["paired_95pct_interval"]
    improvement = comparison["mae_reduction"]
    if reference == result["selected"]:
        comparison_text = f'{escape(reference)} was also the strongest established method on validation.'
    else:
        comparison_text = (f'The strongest established method on validation was {escape(reference)}. '
                           f'On the test group its error was {comparison["mae"]:.2f} {unit}. '
                           f'Its error minus the selected model’s error was {improvement:+.3f} {unit} '
                           f'(paired 95% interval {low:+.3f} to {high:+.3f}). '
                           'A positive difference favours the selected model.')
    bands = []
    for band in result["intervals"]["bands"]:
        coverage = "—" if not band["people"] else format(band["coverage"], ".1%")
        width = "—" if not band["people"] else format(band["mean_width"], ".2f")
        bands.append(f'<tr><th scope="row">{escape(band["band"])}</th><td>{band["people"]:,}</td>'
                     f'<td>{coverage}</td><td>{width}</td></tr>')
    calibration = scroll_table(name + " interval coverage", "Held-out results by the first measured count",
                               ("First reading", "People", "Inside interval", f"Mean width ({unit})"), bands)
    return (f'<details><summary>{name} model comparison and interval coverage</summary>'
            f'<p>{comparison_text}</p>{ranking}{calibration}</details>')


def render(report):
    counts = report["participants"]
    rows, details = [], []
    for key, name in NAMES.items():
        result = report["results"][key]
        coverage = result["intervals"]["coverage"]
        baseline = result["comparisons"]["Carry forward"]["mae"]
        rows.append(f'<tr><th scope="row">{name}<small>{escape(result["unit"])}</small></th>'
                    f'<td>{escape(result["selected"])}</td><td>{baseline:.2f}</td>'
                    f'<td>{result["test_mae"]:.2f}</td><td>{coverage:.1%}</td></tr>')
        details.append(outcome_detail(name, result))
    summary = scroll_table("One-panel test results", f"Final assessment on {counts['test']:,} held-out people",
                           ("Blood count", "Selected model", "Carry-forward error",
                            "Model error", "Inside 90% interval"), rows)
    total = sum(counts.values())
    return f"""<!doctype html>
<html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer"><meta http-equiv="Content-Security-Policy"
content="default-src 'self'; script-src 'none'; style-src 'self'; connect-src 'none'; form-action 'none'; object-src 'none'; base-uri 'none'">
<title>canscan-all · One-panel forecasting study</title><link rel="stylesheet" href="./style.css"></head>
<body><header><div class="brand"><span class="mark" aria-hidden="true">c</span><strong>canscan-all</strong></div>
<nav aria-label="Application"><a class="demo-link" href="./index.html">Blood count journal</a></nav></header>
<main class="research"><div class="intro"><h1>Forecasting from one blood panel</h1>
<p>How close can a model get to the next blood count using only the first recorded haemoglobin,
white blood cell and platelet measurements?</p></div>{study_navigation("one")}
<section class="card"><h2>Accuracy on new people</h2>
<p>Each person had a repeat test one to seven days later. Carry-forward uses the first reading as its forecast.
The two error columns give the average distance from the next measurement in the unit shown. Lower error is better.</p>
{summary}<p>The last column shows how often the next measurement fell inside the model’s prediction interval.
The target was 90% for each count. These intervals describe forecasting uncertainty in this study.</p></section>
<section class="card"><h2>Explore the model comparisons</h2>
<p>Open a blood count to compare all seven methods. The lower, middle and upper groups refer to thirds of the
first readings in the training group. They are statistical groupings, with no clinical cut-offs.</p>
{''.join(details)}</section>
<section class="card"><h2>Who was included</h2><p>All {total:,} people came from one German hospital and had
usable results on their first two recorded test dates. The {report['previous_study_people_excluded']:,} people
in the earlier two-panel study were excluded. Eligibility and follow-up differ between the two studies.</p>
<p>We fitted models on {counts['training']:,} people, chose each model on {counts['validation']:,},
and set its interval widths on {counts['calibration']:,} others. The last {counts['test']:,} people
were reserved for testing. Each person contributed once. Age, neutrophil counts and leukaemia diagnoses
are unavailable in the release. This experiment cannot assess early detection in children or predict relapse.
Personal journal entries stay outside the study.</p></section>
<section class="card"><h2>Study materials</h2>
<p>Barış Gün Sürmeli and colleagues, <cite>Pseudonymized Complete Blood Count Test Data</cite>, v1 (2025), CC BY 4.0.
We standardised units and paired consecutive collection dates. The benchmark also used Inria’s open TabICLv2 regression model.</p>
<ul class="materials"><li><a href="./first-panel-results.json" download>Download aggregate results (JSON)</a></li>
<li><a href="https://doi.org/10.5281/zenodo.15674541" rel="noreferrer">Data source and licence</a></li>
<li><a href="https://github.com/soda-inria/tabicl" rel="noreferrer">TabICLv2 model</a></li>
<li><a href="https://github.com/sohamtech-uk/canscan-all/tree/main/research/serial_counts" rel="noreferrer">Study code and reproduction instructions</a></li></ul></section>
</main></body></html>
"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("aggregate_report", type=Path)
    parser.add_argument("html", type=Path)
    args = parser.parse_args()
    report = json.loads(args.aggregate_report.read_text(encoding="utf-8"))
    args.html.write_text(render(report), encoding="utf-8")
