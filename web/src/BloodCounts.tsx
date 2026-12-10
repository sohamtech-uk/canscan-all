import { useEffect, useRef, useState } from "react";

type Episode = { key: string; title: string; age_years: number };
type Catalog = { episodes: Episode[]; horizon: number };
type Note = { day: number; source: string };
type Result = {
  conversion_unavailable: boolean;
  raw: string | null;
  unit: string;
  standard_value: string | null;
  standard_unit: string;
  source_interval: [string, string] | null;
  source_flag: string | null;
  missing_reason: string | null;
};
type Measured = Result & {
  change: string | null;
  change_reason: string | null;
  previous_accession: string | null;
};
type Version = {
  version: number;
  issued_day: number;
  status: string;
  method: string;
  reference_age_band: [number, number] | null;
  review_evidence: Note[];
  results: Record<string, Result>;
};
type Panel = Version & {
  accession: string;
  collected_day: number;
  lab: string;
  specimen: string;
  review: string;
  days_to_first_documented_review: number | null;
  days_observed_since_issue: number;
  results: Record<string, Measured>;
  prior_versions: Version[];
};
type Analyte = { code: string; name: string; unit: string };
type Snapshot = {
  title: string;
  age_years: number;
  as_of_day: number;
  panels: Panel[];
  analytes: Analyte[];
};

function unit(code: string) {
  return (
    (
      { "10*9/L": "×10⁹/L", "10*3/uL": "×10³/µL", "/uL": "/µL" } as Record<
        string,
        string
      >
    )[code] ?? code
  );
}

function sourceValue(r: Result) {
  return r.raw === null
    ? (r.missing_reason ?? "Unavailable")
    : r.raw + " " + unit(r.unit);
}

function reviewNotes(notes: Note[]) {
  return notes.map((n) => `Day ${n.day} · ${n.source}`).join(" / ");
}

function ageBand(band: [number, number] | null, age: number) {
  if (!band) return "Age band unavailable";
  return `Ages ${band[0]} to under ${band[1]}${age >= band[0] && age < band[1] ? "" : " · outside this child's age band"}`;
}

function loadJson<T>(url: string, signal: AbortSignal): Promise<T> {
  return fetch(url, { signal }).then((r) => {
    if (!r.ok) throw Error("Unable to load the blood-count exercise.");
    return r.json();
  });
}

function TrendPlot({
  report,
  analyte,
}: {
  report: Snapshot;
  analyte: Analyte;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const node = canvas.current;
    if (!node) return;
    function draw() {
      if (!node) return;
      const w = node.clientWidth,
        h = 158,
        ratio = window.devicePixelRatio || 1;
      if (!w) return;
      node.width = Math.round(w * ratio);
      node.height = h * ratio;
      const ctx = node.getContext("2d");
      if (!ctx) return;
      ctx.scale(ratio, ratio);
      const points = report.panels.flatMap((panel) => {
        const r = panel.results[analyte.code];
        return panel.status !== "preliminary" && r.standard_value !== null
          ? [
              {
                day: panel.collected_day,
                value: Number(r.standard_value),
                accession: panel.accession,
                prior: r.change !== null ? r.previous_accession : null,
              },
            ]
          : [];
      });
      ctx.font = "12px system-ui";
      ctx.fillStyle = "#365953";
      if (!points.length) {
        ctx.fillText("No final comparable-unit values to plot.", 12, 78);
        return;
      }
      const vals = points.map((p) => p.value);
      const lo = Math.min(...vals),
        hi = Math.max(...vals);
      const pad = (hi - lo) * 0.15 || Math.max(Math.abs(lo) * 0.05, 1);
      const bottom = lo - pad,
        top = hi + pad;
      const left = 53,
        right = w - 24;
      const x = (d: number) =>
        left + (d / Math.max(report.as_of_day, 1)) * (right - left);
      const y = (v: number) => 18 + ((top - v) / (top - bottom)) * 105;
      ctx.lineWidth = 1;
      for (const tick of new Set([lo, hi])) {
        ctx.strokeStyle = "#d2e1dd";
        ctx.beginPath();
        ctx.moveTo(left, y(tick));
        ctx.lineTo(right, y(tick));
        ctx.stroke();
        ctx.fillText(String(tick), 5, y(tick) + 4);
      }
      ctx.fillText("Day 0", left - 9, 149);
      if (report.as_of_day > 0)
        ctx.fillText("Day " + report.as_of_day, right - 21, 149);
      for (const [i, point] of points.entries()) {
        const prev = points[i - 1];
        if (prev && point.prior === prev.accession) {
          ctx.beginPath();
          ctx.lineWidth = 2;
          ctx.strokeStyle = "#1d6959";
          ctx.moveTo(x(prev.day), y(prev.value));
          ctx.lineTo(x(point.day), y(point.value));
          ctx.stroke();
        }
        ctx.beginPath();
        ctx.fillStyle = "#17483f";
        ctx.arc(x(point.day), y(point.value), 4, 0, 2 * Math.PI);
        ctx.fill();
      }
    }
    draw();
    const observer = new ResizeObserver(draw);
    observer.observe(node);
    return () => observer.disconnect();
  }, [report, analyte]);
  return (
    <canvas
      ref={canvas}
      className="blood-chart"
      role="img"
      aria-label={
        analyte.name +
        " by collection day. Exact values and comparison limitations appear in the table below."
      }
    />
  );
}

function saveSnapshot(report: Snapshot, key: string) {
  const link = document.createElement("a");
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(report, null, 2) + "\n"], {
      type: "application/json",
    }),
  );
  link.href = url;
  link.download = `synthetic-${key}-day-${report.as_of_day}.json`;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

type Selection = { code: string; setCode: (code: string) => void };

function Timeline({
  id,
  day,
  code,
  setCode,
}: { id: string; day: number } & Selection) {
  const [report, setReport] = useState<Snapshot>();
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    loadJson<Snapshot>(
      `./api/blood-counts/${id}?as_of_day=${day}`,
      controller.signal,
    )
      .then((r) => {
        if (!controller.signal.aborted) setReport(r);
      })
      .catch(() => {
        if (!controller.signal.aborted)
          setError("Unable to load the selected timeline.");
      });
    return () => controller.abort();
  }, [id, day]);
  if (!report) return <p role="status">{error || "Loading reports…"}</p>;
  return (
    <SnapshotView
      report={report}
      episodeKey={id}
      code={code}
      setCode={setCode}
    />
  );
}

function SnapshotView({
  report,
  episodeKey,
  code,
  setCode,
}: { report: Snapshot; episodeKey: string } & Selection) {
  const analyte = report.analytes.find((a) => a.code === code)!;
  return (
    <>
      <div className="blood-heading">
        <div>
          <h3>
            {report.title} · Day {report.as_of_day}
          </h3>
          <p>
            Age {report.age_years} years · {report.panels.length} issued panels
            visible
          </p>
        </div>
        <button
          className="secondary"
          onClick={() => saveSnapshot(report, episodeKey)}
        >
          Download snapshot
        </button>
      </div>
      {report.panels.length === 0 ? (
        <p className="blood-empty">No panel had been issued by this cutoff.</p>
      ) : (
        <>
          <section className="blood-section">
            <div className="blood-heading">
              <div>
                <h3>Blood-count trend</h3>
                <p>By specimen collection day · {unit(analyte.unit)}</p>
              </div>
              <label>
                Analyte
                <select value={code} onChange={(e) => setCode(e.target.value)}>
                  {report.analytes.map((a) => (
                    <option key={a.code} value={a.code}>
                      {a.name}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <TrendPlot report={report} analyte={analyte} />
            <p className="blood-caption">
              Points show final or corrected measurements. A line joins
              consecutive panels only when their laboratory, method, specimen
              and units support a comparison.
            </p>
            <div
              className="blood-table-wrap"
              tabIndex={0}
              aria-label="Blood measurements, scroll horizontally if needed"
            >
              <table>
                <caption>
                  {analyte.name} measurements through day {report.as_of_day}
                </caption>
                <thead>
                  <tr>
                    <th>Specimen</th>
                    <th>Source result</th>
                    <th>Standard value</th>
                    <th>Change from previous panel</th>
                    <th>Interval and flag on report</th>
                  </tr>
                </thead>
                <tbody>
                  {report.panels.map((p) => {
                    const r = p.results[code];
                    return (
                      <tr key={p.accession}>
                        <th scope="row">
                          Day {p.collected_day}
                          <small>
                            {p.accession} · v{p.version} · {p.status}
                          </small>
                        </th>
                        <td>{sourceValue(r)}</td>
                        <td>
                          {r.standard_value === null
                            ? r.conversion_unavailable
                              ? "Unsupported source unit"
                              : "Unavailable"
                            : r.standard_value + " " + unit(r.standard_unit)}
                        </td>
                        <td>
                          {r.change === null ? (
                            r.change_reason
                          ) : (
                            <>
                              {Number(r.change) > 0 ? "+" : ""}
                              {r.change} {unit(r.standard_unit)}
                              <small>From {r.previous_accession}</small>
                            </>
                          )}
                        </td>
                        <td>
                          {r.source_interval ? (
                            <>
                              {r.source_interval.join("–")} {unit(r.unit)}
                              <small>
                                {ageBand(
                                  p.reference_age_band,
                                  report.age_years,
                                )}
                              </small>
                            </>
                          ) : (
                            "No interval supplied"
                          )}
                          {r.source_flag && (
                            <strong className="lab-flag">
                              Source flag · {r.source_flag}
                            </strong>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>
          <section className="blood-section">
            <h3>Report versions and review evidence</h3>
            {report.panels.map((p) => (
              <article key={p.accession} className="blood-panel">
                <h4>
                  {p.accession} · Version {p.version} · {p.status}
                </h4>
                <p>
                  Collected day {p.collected_day} · Issued day {p.issued_day}
                  <br />
                  {p.lab} · {p.method} · {p.specimen}
                </p>
                <strong>{p.review}</strong>
                <small>
                  {p.days_to_first_documented_review === null
                    ? `Days observed since issue of this version: ${p.days_observed_since_issue}`
                    : `Days from issue to first documented review: ${p.days_to_first_documented_review}`}
                </small>
                {p.review_evidence.length > 0 && (
                  <p>{reviewNotes(p.review_evidence)}</p>
                )}
                {p.prior_versions.map((v) => (
                  <details key={v.version}>
                    <summary>
                      Earlier version {v.version} · issued day {v.issued_day}
                    </summary>
                    <p>
                      {v.status} · {v.method}
                    </p>
                    <ul>
                      {report.analytes.map(
                        (a) =>
                          v.results[a.code] && (
                            <li key={a.code}>
                              {a.name} · {sourceValue(v.results[a.code])}
                              {v.results[a.code].source_flag &&
                                " · " + v.results[a.code].source_flag}
                            </li>
                          ),
                      )}
                    </ul>
                    <p>
                      {reviewNotes(v.review_evidence) ||
                        "No review documented for this version."}
                    </p>
                  </details>
                ))}
              </article>
            ))}
          </section>
        </>
      )}
    </>
  );
}

export type Replay = {
  catalog: Catalog;
  snapshots: Record<string, Snapshot[]>;
};

export function BloodCounts({ replay }: { replay?: Replay } = {}) {
  const [code, setCode] = useState(replay ? "plt" : "hb");
  const [catalog, setCatalog] = useState<Catalog>(
      replay?.catalog ?? { episodes: [], horizon: 0 },
    ),
    [episode, setEpisode] = useState(replay?.catalog.episodes[0].key ?? ""),
    [day, setDay] = useState(replay ? Math.min(7, replay.catalog.horizon) : 0),
    [error, setError] = useState("");
  useEffect(() => {
    if (replay) return;
    const controller = new AbortController();
    loadJson<Catalog>("./api/blood-counts", controller.signal)
      .then((c) => {
        if (!controller.signal.aborted) {
          setCatalog(c);
          setEpisode(c.episodes[0].key);
          setDay(c.horizon);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted)
          setError("Unable to load fictional episodes.");
      });
    return () => controller.abort();
  }, [replay]);
  return (
    <div className="blood-workbench">
      <h2>Full blood count timeline</h2>
      <p>
        Reconstruct the reports and review notes available by the end of a
        selected day. Values and laboratory intervals in these episodes are
        fictional.
      </p>
      {!catalog.episodes.length ? (
        <p role="status">{error || "Loading episodes…"}</p>
      ) : (
        <>
          <div className="blood-controls">
            <label>
              Fictional episode
              <select
                value={episode}
                onChange={(e) => setEpisode(e.target.value)}
              >
                {catalog.episodes.map((c) => (
                  <option key={c.key} value={c.key}>
                    {c.title} · age {c.age_years}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Evidence cutoff
              <select
                value={day}
                onChange={(e) => setDay(Number(e.target.value))}
              >
                {Array.from({ length: catalog.horizon + 1 }, (_, i) => (
                  <option key={i} value={i}>
                    End of day {i}
                  </option>
                ))}
              </select>
            </label>
          </div>
          {replay ? (
            <SnapshotView
              report={replay.snapshots[episode][day]}
              episodeKey={episode}
              code={code}
              setCode={setCode}
            />
          ) : (
            <Timeline
              key={episode + "-" + day}
              id={episode}
              day={day}
              code={code}
              setCode={setCode}
            />
          )}
        </>
      )}
    </div>
  );
}
