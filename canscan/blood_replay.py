"""Create a self-contained private HTML replay of the built-in fictional panels."""

import argparse
import json
from html import escape
from pathlib import Path

from .blood_counts import HORIZON, snapshot
from .blood_fixtures import EPISODES, catalog


def replay_data(through_day):
    if not 0 <= through_day <= HORIZON:
        raise ValueError(f"Choose a cutoff between 0 and {HORIZON}")
    return {
        "catalog": catalog(through_day),
        "snapshots": {
            key: [snapshot(case, day) for day in range(through_day + 1)]
            for key, case in EPISODES.items()
        },
    }


def make_html(through_day, assets):
    data = json.dumps(
        replay_data(through_day), ensure_ascii=True, separators=(",", ":")
    ).replace("<", "\\u003c")
    script = (assets / "replay.js").read_text(encoding="utf-8")
    style = (assets / "replay.css").read_text(encoding="utf-8")
    notices = (assets / "third-party-notices.md").read_text(encoding="utf-8")
    if "</script" in script.lower() or "</style" in style.lower():
        raise ValueError("The built assets cannot be embedded safely")
    return f"""<!doctype html>
<html lang="en-GB"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'none'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>canscan-all | Fictional blood-count replay</title><style>{style}</style></head>
<body><div id="root"></div><noscript>Open this demonstration in a browser with JavaScript enabled.</noscript>
<details class="software-notices"><summary>Software notices</summary><pre>{escape(notices)}</pre></details>
<script type="application/json" id="episode-replay">{data}</script><script>{script}</script></body></html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--through-day", type=int, default=HORIZON)
    args = parser.parse_args()
    assets = Path(__file__).resolve().parents[1] / "web" / "dist-replay"
    try:
        html = make_html(args.through_day, assets)
        with args.output.open("x", encoding="utf-8") as file:
            file.write(html)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"Could not create replay: {exc}\n")
    print(args.output)


if __name__ == "__main__":
    main()
