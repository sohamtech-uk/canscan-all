import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { BloodCounts } from "./BloodCounts";
import "./style.css";

type Event = { day: number; source: string; detail: string };
type CaseOption = { key: string; title: string; reviewed?: boolean };
type Review = {
  id: string;
  revision: number;
  recorded: string;
  role: string;
  focus: string;
  decision: string;
  source_event: number;
};
type Case = {
  title: string;
  context: string;
  task?: {
    focus: string;
    cutoff_day: number;
    question: string;
    findings: string[];
  };
  events: Event[];
  history: Review[];
};
async function get<T>(path: string): Promise<T> {
  const response = await fetch(path);
  if (!response.ok) throw Error("Unable to load the study record.");
  return response.json();
}

function Scenario({
  code,
  assigned,
  fixedRole,
  markRecorded,
}: {
  code: string;
  assigned: boolean;
  fixedRole: string;
  markRecorded: () => void;
}) {
  const url = "./api/scenarios/" + code;
  const [record, setRecord] = useState<Case>();
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let current = true;
    get<Case>(url)
      .then((r) => {
        if (current) setRecord(r);
      })
      .catch((e) => {
        if (current) setMessage(e.message);
      });
    return () => {
      current = false;
    };
  }, [url]);
  async function save(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!record || busy) return;
    setBusy(true);
    setMessage("");
    const input = Object.fromEntries(new FormData(e.currentTarget));
    try {
      const resp = await fetch(url + "/reviews", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ...input,
          source_event: Number(input.source_event),
          id: crypto.randomUUID(),
          revision: record.history.length,
        }),
      });
      if (resp.status === 409) {
        const updated = await get<Case>(url);
        setRecord(updated);
        if (updated.history.length) markRecorded();
        throw Error(
          "Another review was recorded. Check the updated history before saving.",
        );
      }
      if (assigned && resp.status === 404)
        throw Error(
          "This reviewer session has ended. Ask the facilitator to reopen it.",
        );
      if (!resp.ok) throw Error("Review could not be recorded.");
      markRecorded();
      setRecord(await get<Case>(url));
      setMessage("Review recorded.");
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "Request failed.");
    } finally {
      setBusy(false);
    }
  }
  if (!record) return <p role="status">{message || "Loading scenario…"}</p>;
  return (
    <>
      <h2>{record.title}</h2>
      <p>{record.context}</p>
      <div className="columns">
        <section>
          <h3>
            {record.task
              ? `Source timeline through day ${record.task.cutoff_day}`
              : "Source timeline"}
          </h3>
          <ol>
            {record.events.map((e, i) => (
              <li key={i}>
                <small>
                  Day {e.day} · Event {i + 1}
                </small>
                <strong>{e.source}</strong>
                <p>{e.detail}</p>
              </li>
            ))}
          </ol>
        </section>
        <section>
          <h3>{fixedRole ? "Independent reading" : "Reviewer observation"}</h3>
          {record.task && <p>{record.task.question}</p>}
          <form onSubmit={save}>
            {fixedRole ? (
              <input type="hidden" name="role" value={fixedRole} />
            ) : (
              <label>
                Reviewer role
                <select
                  name="role"
                  required
                  defaultValue={assigned ? "" : "primary-care reviewer"}
                >
                  {assigned && (
                    <option value="" disabled>
                      Select your role
                    </option>
                  )}
                  {["primary-care reviewer", "specialist reviewer"].map(opt)}
                  {!assigned && opt("study facilitator")}
                </select>
              </label>
            )}
            <label>
              Question reviewed
              <select name="focus">
                {(record.task
                  ? [record.task.focus]
                  : ["result review", "referral receipt", "follow-up plan"]
                ).map(opt)}
              </select>
            </label>
            <label>
              Source event
              <select
                name="source_event"
                required
                defaultValue={record.task ? "" : "1"}
              >
                {record.task && (
                  <option value="" disabled>
                    Select the supporting event
                  </option>
                )}
                {record.events.map((e, i) => (
                  <option value={i + 1} key={i}>
                    {i + 1} · {e.source}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Evidence finding
              <select name="decision" required defaultValue="">
                <option value="" disabled>
                  Select a finding
                </option>
                {(
                  record.task?.findings ?? [
                    "evidence missing",
                    "handoff documented",
                    "uncertain",
                  ]
                ).map(opt)}
              </select>
            </label>
            <button disabled={busy}>Record observation</button>
          </form>
          <p role="status">{message}</p>
          <h3>Review history</h3>
          {record.history.length === 0 ? (
            <p>No observations recorded.</p>
          ) : (
            <ul>
              {record.history.map((h) => (
                <li key={h.id}>
                  <strong>{h.decision}</strong>
                  {h.focus} · Event {h.source_event}
                  <small>
                    {h.role} · {h.recorded} UTC
                  </small>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </>
  );
}
function opt(x: string) {
  return <option key={x}>{x}</option>;
}
function App() {
  const [hash, setHash] = useState(window.location.hash);
  useEffect(() => {
    const update = () => setHash(window.location.hash);
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);
  const [cases, setCases] = useState<CaseOption[]>([]),
    [code, setCode] = useState(""),
    [reviewer, setReviewer] = useState(""),
    [fixedRole, setFixedRole] = useState(""),
    [error, setError] = useState("");
  useEffect(() => {
    fetch("./api/scenarios")
      .then(async (response) => {
        if (!response.ok) throw Error("Unable to load the study scenarios.");
        setReviewer(response.headers.get("X-CanScan-Reviewer") ?? "");
        setFixedRole(response.headers.get("X-CanScan-Role") ?? "");
        return (await response.json()) as CaseOption[];
      })
      .then((xs) => {
        setCases(xs);
        setCode((xs.find((entry) => !entry.reviewed) ?? xs[0]).key);
      })
      .catch((e) => setError(e.message));
  }, []);
  const position = cases.findIndex((entry) => entry.key === code);
  const standalone = cases.length > 0 && !reviewer;
  const blood = standalone && hash === "#blood-counts";
  const next = [...cases.slice(position + 1), ...cases.slice(0, position)].find(
    (entry) => !entry.reviewed,
  );
  function markRecorded() {
    if (reviewer)
      setCases((previous) =>
        previous.map((entry) =>
          entry.key === code ? { ...entry, reviewed: true } : entry,
        ),
      );
  }
  return (
    <main>
      <header>
        <h1>canscan-all</h1>
        <p>
          Synthetic research exercise. Use established clinical pathways for
          real patients.
        </p>
      </header>
      {standalone && (
        <nav aria-label="Research tools" className="workbench-nav">
          <a href="#referrals" aria-current={!blood ? "page" : undefined}>
            Referral exercise
          </a>
          <a href="#blood-counts" aria-current={blood ? "page" : undefined}>
            Blood count timeline
          </a>
        </nav>
      )}
      {blood ? (
        <BloodCounts />
      ) : (
        <>
          {reviewer && position >= 0 && (
            <p>
              {fixedRole ? "Independent adjudicator" : "Reviewer"} {reviewer} ·{" "}
              {cases.filter((entry) => entry.reviewed).length} of {cases.length}{" "}
              cases recorded
            </p>
          )}
          <label className="picker">
            Study scenario
            <select value={code} onChange={(e) => setCode(e.target.value)}>
              {cases.map((c) => (
                <option key={c.key} value={c.key}>
                  {c.title}
                  {c.reviewed ? " · recorded" : ""}
                </option>
              ))}
            </select>
          </label>
          {error && <p role="alert">{error}</p>}
          {code && (
            <Scenario
              key={code}
              code={code}
              assigned={Boolean(reviewer)}
              fixedRole={fixedRole}
              markRecorded={markRecorded}
            />
          )}
          {reviewer && next && (
            <button
              className="next-case"
              type="button"
              onClick={() => setCode(next.key)}
            >
              Next unanswered case
            </button>
          )}
        </>
      )}
      <footer>
        {blood
          ? "A missing review note leaves the actual review status uncertain. The timeline reports source evidence only."
          : "Missing documentation leaves the handoff uncertain. A review records an observation about this fictional record."}
      </footer>
    </main>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
