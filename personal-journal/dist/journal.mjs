export const measures = [
  {key:"hb", short:"Hb", name:"Haemoglobin", units:["g/L","g/dL"]},
  {key:"wbc", short:"WBC", name:"White blood cells", units:["×10⁹/L","×10³/µL","cells/µL"]},
  {key:"n", short:"N", name:"Neutrophils", units:["×10⁹/L","×10³/µL","cells/µL","%"]},
  {key:"plt", short:"Plts", name:"Platelets", units:["×10⁹/L","×10³/µL","cells/µL"]},
];
export const statuses = ["No update recorded","Sent to care team","Receipt confirmed","Review confirmed"];
export const noteSources = ["Family update","Treating team","Laboratory report"];
const numeric = /^\d{1,9}(?:\.\d{1,6})?$/;
const DAY = 86400000;
const ids = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

function cleanText(s,max=160) {
  if(typeof s!=="string" || s.length>max) throw Error("An entry contains invalid text.");
  return s.trim();
}
export function validate(p) {
  if (!p || typeof p!=="object" || typeof p.id!=="string" || !ids.test(p.id) || typeof p.date!=="string" || !/^\d{4}-\d{2}-\d{2}$/.test(p.date)) throw Error("Choose a valid collection date.");
  const timestamp=Date.parse(p.date+"T00:00:00Z");
  if (!Number.isFinite(timestamp) || new Date(timestamp).toISOString().slice(0,10)!==p.date) throw Error("Choose a valid collection date.");
  if(!statuses.includes(p.status) || !noteSources.includes(p.noteSource)) throw Error("Select a valid communication status and note source.");
  const values={};
  for(const m of measures) {
    const row=p.values?.[m.key];
    if(row==null) continue;
    if(typeof row.value!=="string" || !numeric.test(row.value)) throw Error(m.short+" must be a non-negative decimal number.");
    if(row.unit!=="" && !m.units.includes(row.unit)) throw Error("Check the unit for "+m.short+".");
    const low=row.low, high=row.high;
    if(low!=="" || high!=="") {
      if(!row.unit || !numeric.test(low) || !numeric.test(high) || typeof low!=="string" || typeof high!=="string" || Number(low)>Number(high)) throw Error("Enter both reference limits in the confirmed unit for "+m.short+", with the lower limit first.");
    }
    if(m.key==="n" && row.unit==="%" && (Number(row.value)>100 || Number(high)>100)) throw Error("Relative neutrophil percentages and limits must be between 0 and 100.");
    values[m.key]={value:row.value,unit:row.unit,low,high};
  }
  if(!Object.keys(values).length) throw Error("Enter at least one blood count.");
  return {id:p.id,date:p.date,values,status:p.status,team:cleanText(p.team,80),noteSource:p.noteSource,note:cleanText(p.note,240)};
}
export function readJournal(text) {
  const raw=JSON.parse(text);
  if(raw?.format!=="canscan-personal-journal" || raw.version!==1 || !Array.isArray(raw.panels) || raw.panels.length>2000) throw Error("Choose a canscan-all journal file.");
  const panels=raw.panels.map(validate);
  if(new Set(panels.map(p=>p.id)).size!==panels.length) throw Error("File contains duplicate entries.");
  return panels;
}
export function encodeJournal(panels) {
  return JSON.stringify({format:"canscan-personal-journal",version:1,panels},null,2);
}
export function previous(panels,current) {
  if(panels.filter(p=>p.date===current.date).length>1) return {reason:"Collection order is unknown for panels on the same date."};
  const earlier=panels.filter(p=>p.date<current.date).sort((a,b)=>b.date.localeCompare(a.date));
  if(!earlier.length) return {reason:"This is the earliest panel in this journal."};
  if(earlier[1]?.date===earlier[0].date) return {reason:"The preceding date has multiple panels with unknown collection order."};
  return {panel:earlier[0],days:(Date.parse(current.date)-Date.parse(earlier[0].date))/DAY};
}
// Store exact decimal magnitudes as integers scaled by 10^9 after unit conversion.
function standard(key,row) {
  if(!row?.unit || row.unit==="%") return null;
  const [whole,frac=""]=row.value.split(".");
  const scale=key==="hb" && row.unit==="g/dL" ? 10n : 1n;
  const divisor=row.unit==="cells/µL" ? 1000n : 1n;
  return (BigInt(whole)*1000000n+BigInt(frac.padEnd(6,"0")))*1000n*scale/divisor;
}
export function canonicalValue(key, row) {
  const scaled = standard(key, row);
  return scaled === null ? null : Number(scaled) / 1e9;
}
function decimal(n) {
  const value=n<0n ? -n : n;
  const frac=(value%1000000000n).toString().padStart(9,"0").replace(/0+$/,"");
  return (n<0n?"−":"")+(value/1000000000n).toString()+(frac?"."+frac:"");
}
export function change(key,now,before) {
  if(!now || !before) return "Missing value in one panel";
  const a=standard(key,now), b=standard(key,before);
  if(!now.unit || !before.unit) return "Confirm the units on both reports";
  if(a===null || b===null) return "A percentage cannot be compared as an absolute count";
  return (a>b?"+":"")+decimal(a-b)+" "+(key==="hb"?"g/L":"×10⁹/L");
}
export function rangeText(row) {
  if(row.low==="") return "No interval entered";
  if(Number(row.value)<Number(row.low)) return "Below entered interval";
  if(Number(row.value)>Number(row.high)) return "Above entered interval";
  return "Within entered interval";
}
export function parseReadings(text) {
  const found={}, repeated=new Set(); let skipped=0;
  const keys={hb:"hb",hgb:"hb",haemoglobin:"hb",hemoglobin:"hb",wbc:"wbc",wcc:"wbc",n:"n",anc:"n",neutrophils:"n",plt:"plt",plts:"plt",platelets:"plt"};
  for(const line of text.split(/\r?\n/).map(s=>s.trim()).filter(Boolean)){
    const m=line.match(/^(hb|hgb|haemoglobin|hemoglobin|wbc|wcc|n|anc|neutrophils|plt|plts|platelets)\s*[:=]?\s+(\d{1,9}(?:\.\d{1,6})?)\s*$/i) ?? line.match(/^(hb|hgb|wbc|wcc|n|anc|plt|plts)[:=](\d{1,9}(?:\.\d{1,6})?)$/i);
    if(!m){skipped++;continue;}
    const key=keys[m[1].toLowerCase()];
    if(key in found || repeated.has(key)){repeated.add(key);delete found[key];continue;}
    found[key]=m[2];
  }
  return {found,repeated:[...repeated],skipped};
}
