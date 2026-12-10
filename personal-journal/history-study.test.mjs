import test from "node:test";
import assert from "node:assert/strict";
import { backtestHistory, fictionalHistory } from "./dist/history-study.mjs";

const date = i => new Date(Date.UTC(2025, 0, 1 + i)).toISOString().slice(0, 10);
const hbSeries = numbers => numbers.map((n, i) => ({
  date: date(i), values: {hb: {value: String(n), unit: "g/L"}},
}));
const forCount = (rows, key = "hb") => backtestHistory(rows).find(row => row.key === key);

test("the example runs without a journal and does not change its inputs", () => {
  const records = fictionalHistory();
  const original = JSON.stringify(records);
  const results = backtestHistory(records);
  assert.ok(results.every(row => row.scored === 11 && Number.isFinite(row.modelMae)));
  assert.deepEqual(results, backtestHistory([...records].reverse()));
  assert.equal(JSON.stringify(records), original);
  assert.ok(backtestHistory([]).every(row => row.scored === 0 && row.modelMae === null));
});

test("an exact drift is learned and the last result cannot train its own forecast", () => {
  const drift = Array.from({length: 10}, (_, i) => 110 + i);
  const constant = forCount(hbSeries(drift));
  assert.deepEqual(constant, {key: "hb", scored: 3, modelMae: 0, repeatMae: 1});
  drift[9] += 9;
  const changed = forCount(hbSeries(drift));
  assert.equal(changed.modelMae, 3);
  assert.equal(changed.repeatMae, 4);
  assert.equal(forCount(hbSeries(drift.slice(0, 9))).modelMae, null);
});

test("mixed confirmed units backtest identically; percentages and unconfirmed units are withheld", () => {
  const records = fictionalHistory();
  const expected = backtestHistory(records);
  for (let i = 0; i < records.length; i += 2) {
    const r = records[i].values;
    r.hb = {value: (Number(r.hb.value) / 10).toFixed(1), unit: "g/dL"};
    r.plt = {value: String(Number(r.plt.value) * 1000), unit: "cells/µL"};
  }
  assert.deepEqual(backtestHistory(records), expected);
  for (const {values} of records) {
    values.n.unit = "%";
    values.wbc.unit = "";
  }
  assert.equal(forCount(records, "n").scored, 0);
  assert.equal(forCount(records, "wbc").scored, 0);
});

test("missing or ambiguous dates and gaps break a sequence without joining the remaining readings", () => {
  const full = hbSeries(Array.from({length: 13}, (_, i) => 105 + i));
  assert.equal(forCount(full).scored, 6);
  const missing = structuredClone(full);
  missing[5].values = {};
  assert.equal(forCount(missing).scored, 3);
  assert.equal(forCount([...full, full[5]]).scored, 3);
  const withGap = full.map((p, i) => ({...p, date: date(i < 6 ? i : i + 9)}));
  assert.equal(forCount(withGap).scored, 4);
});
