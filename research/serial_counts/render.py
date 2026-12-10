"""Render only the aggregate, held-out comparison for the public journal."""

import argparse
from html import escape
import json
from pathlib import Path

NAMES = {"hb": "Haemoglobin", "wbc": "White blood cells", "plt": "Platelets"}


def study_navigation(current):
    pages = (("one", "./first-panel.html", "One blood panel"), ("two", "./research.html", "Two blood panels"))
    links = []
    for key, path, label in pages:
        active = ' aria-current="page"' if key == current else ""
        links.append(f'<a href="{path}"{active}>{label}</a>')
    return '<nav class="studies" aria-label="Forecasting studies">' + "".join(links) + '</nav>'


def render(report):
    totals = report["participants"]
    rows = []
    details = []
    for key, name in NAMES.items():
        result = report["results"][key]
        unit = escape(result["unit"])
        chosen = escape(result["selected_on_validation"])
        low, high = result["paired_95pct_interval"]
        rows.append(f"""<tr><th scope="row">{name}<small>{unit}</small></th>
            <td>{chosen}</td><td>{result['carry_forward_test_mae']:.2f}</td>
            <td>{result['test_mae']:.2f}</td><td>{result['test_mae_reduction']:.2f}
            <small>95% interval {low:.2f} to {high:.2f}</small></td></tr>""")
        scores = sorted(result["validation_mae"].items(), key=lambda item: item[1])
        score_rows = "".join(f'<tr><th scope="row">{escape(label)}</th><td>{value:.3f}</td></tr>'
                             for label, value in scores)
        details.append(f"""<details><summary>{name} model comparison</summary>
            <table><caption>Validation mean absolute error ({unit})</caption>
            <thead><tr><th scope="col">Candidate</th><th scope="col">Error</th></tr></thead>
            <tbody>{score_rows}</tbody></table></details>""")
    return f"""<!doctype html>
<html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer"><meta http-equiv="Content-Security-Policy"
content="default-src 'self'; script-src 'none'; style-src 'self'; connect-src 'none'; form-action 'none'; object-src 'none'; base-uri 'none'">
<title>canscan-all · Research results</title><link rel="stylesheet" href="./style.css"></head>
<body><header><div class="brand"><span class="mark" aria-hidden="true">c</span><strong>canscan-all</strong></div>
<nav aria-label="Application"><a class="demo-link" href="./index.html">Blood count journal</a></nav></header>
<main class="research"><div class="intro"><h1>Research results</h1>
<p>Can two earlier blood panels improve an estimate of the next measured count?</p></div>{study_navigation("two")}
<section class="card"><h2>Errors on held-out people</h2>
<p>We compared each selected model with carrying the latest result forward. Mean absolute error is the average distance
between an estimate and the next measurement. Lower is better. Each row uses the unit shown beside its blood count.</p>
<div class="table-scroll" tabindex="0" role="region" aria-label="Held-out results">
<table><caption>Assessment on {totals['test']:,} people who were kept out of training and model selection</caption>
<thead><tr><th scope="col">Blood count</th><th scope="col">Selected model</th><th scope="col">Carry-forward error</th>
<th scope="col">Model error</th><th scope="col">Reduction in error</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>
</section><section class="card"><h2>What this measures</h2>
<p>The endpoint is the first blood draw on the next observed test date, one to seven calendar days after the current
panel. The model has access only to the current and earlier measurements. It cannot see when the next draw will happen.</p>
<p>The study uses repeat tests from one German hospital. Age, neutrophils and leukaemia outcomes are unavailable in this
release. The results measure laboratory forecasting accuracy. They do not establish childhood leukaemia detection,
relapse prediction or clinical benefit. Personal journal entries are never used for this study.</p></section>
<section class="card"><h2>How the models compared</h2><p>Each eligible person contributed one sequence.
We trained on {totals['training']:,} people and chose the lowest-error model for each blood count using a
separate group of {totals['validation']:,}. We then assessed it once on the held-out group. The intervals above
use 1,000 paired resamples of held-out people.</p>{''.join(details)}</section>
<section class="card"><h2>Study source</h2><p>Barış Gün Sürmeli and colleagues, <cite>Pseudonymized Complete Blood Count Test Data</cite>,
v1 (2025), CC BY 4.0. This analysis standardised units and constructed serial panels from the original release.
<a href="https://doi.org/10.5281/zenodo.15674541" rel="noreferrer">Publisher record and licence</a></p></section>
</main></body></html>
"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("html", type=Path)
    args = parser.parse_args()
    args.html.write_text(render(json.loads(args.report.read_text(encoding="utf-8"))), encoding="utf-8")
