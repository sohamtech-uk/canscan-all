import { test } from "node:test";
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { validate, previous, change, rangeText, parseReadings, encodeJournal, readJournal } from "./dist/journal.mjs";

const reading = (value, unit = "", low = "", high = "") => ({value, unit, low, high});
const panel = (date, values) => validate({
  id: randomUUID(), date, values, status:"No update recorded", team:"", noteSource:"Family update", note:""
});

test("a first panel accepts missing units and gives no interpretation", () => {
  const first=panel("2026-01-04", {n:reading("3.8")});
  assert.equal(rangeText(first.values.n), "No interval entered");
  assert.match(previous([first], first).reason, /earliest/);
  assert.match(change("n", first.values.n, reading("3.6","×10⁹/L")), /Confirm the units/);
});
test("changes normalise supported units and keep exact decimals", () => {
  assert.equal(change("hb",reading("131","g/L"),reading("12.7","g/dL")), "+4 g/L");
  assert.equal(change("wbc",reading("3800","cells/µL"),reading("3.81","×10³/µL")), "−0.01 ×10⁹/L");
  assert.equal(change("n",reading("0","×10⁹/L"),reading("0","cells/µL")), "0 ×10⁹/L");
  assert.match(change("n",reading("51","%"),reading("3.1","×10⁹/L")), /percentage/);
  assert.match(change("plt",undefined,reading("196","×10⁹/L")), /Missing/);
});
test("only a unique preceding collection date is eligible", () => {
  const v={hb:reading("129","g/L")};
  const a=panel("2026-01-04",v), b=panel("2026-01-07",v), duplicate=panel(a.date,v);
  assert.deepEqual(previous([b,a],b),{panel:a,days:3});
  assert.match(previous([a,duplicate,b],b).reason,/multiple/);
  assert.match(previous([a,duplicate],a).reason,/same date/);
});
test("only valid report intervals are interpreted, with inclusive endpoints", () => {
  for(const [v,s] of [["11","Within"],["14","Within"],["10.9","Below"],["14.1","Above"]]) {
    const p=panel("2026-01-04",{hb:reading(v,"g/dL","11","14")});
    assert.ok(rangeText(p.values.hb).startsWith(s));
  }
  for(const r of [reading("7","","3","9"),reading("7","×10⁹/L","9","3"),reading("7","%","","110"),reading("102","%")]) {
    assert.throws(()=>panel("2026-01-04",{n:r}));
  }
});
test("pasted text treats repeated labels and unsupported lines as ambiguous", () => {
  const parsed=parseReadings("Hb 127\nPlts 219\nWBC 8.1\nWBC 9\nReviewed by team\nN 55%");
  assert.deepEqual(parsed,{found:{hb:"127",plt:"219"},repeated:["wbc"],skipped:2});
});
test("local journal round trips and rejects corrupt or ambiguous records", () => {
  const p=panel("2026-01-04",{plt:reading("219","×10⁹/L")});
  assert.deepEqual(readJournal(encodeJournal([p])),[p]);
  assert.throws(()=>readJournal(encodeJournal([p,p])));
  assert.throws(()=>panel("2026-02-30",p.values));
  assert.throws(()=>panel("2026-01-04",{}));
});
