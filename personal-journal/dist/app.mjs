import { measures, statuses, noteSources, validate, previous, change, rangeText, parseReadings, encodeJournal, readJournal } from "./journal.mjs";
import { backtestHistory, fictionalHistory } from "./history-study.mjs";

const $=id=>document.getElementById(id);
const node=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;};
const humanDate=iso=>new Intl.DateTimeFormat("en-GB",{dateStyle:"long",timeZone:"UTC"}).format(new Date(iso+"T00:00:00Z"));
let panels=[], selected=null, editing=null, dirty=false;
function option(select,value,title=value){select.add(new Option(title,value));}
function field(id,label) {
  const input=node("input");input.id=id;input.setAttribute("aria-label",label);
  input.type="text";input.inputMode="decimal";input.autocomplete="off";input.spellcheck=false;input.maxLength=16;
  return input;
}
for(const m of measures){
  const row=node("div",undefined,"measure"), name=node("label",m.short);name.htmlFor=m.key;name.append(node("small",m.name));
  const value=field(m.key,m.name+" value");value.placeholder="Value";
  const unit=node("select");unit.id=m.key+"Unit";unit.setAttribute("aria-label",m.name+" unit");
  option(unit,"","Unit unconfirmed");for(const u of m.units)option(unit,u);
  row.append(name,value,unit);$("rows").append(row);
  const limits=node("div",undefined,"measure range");const meta=node("span",m.short);const low=field(m.key+"Low",m.name+" lower limit"),high=field(m.key+"High",m.name+" upper limit");
  low.placeholder="Lower limit";high.placeholder="Upper limit";limits.append(meta,low,high);$("ranges").append(limits);
}
for(const status of statuses)option($("status"),status);
for(const source of noteSources)option($("noteSource"),source);
function setFileStatus(text){$("fileStatus").textContent=text;}
function clearStudy() {
  $("studyOutput").hidden = true;
  $("studyRows").replaceChildren();
  $("studyCaption").textContent = "";
  $("studyStatus").textContent = "";
  $("journalStudy").disabled = !panels.length;
}

function showStudy(records, label) {
  const results = backtestHistory(records);
  const fmt = new Intl.NumberFormat("en-GB", {minimumFractionDigits: 2, maximumFractionDigits: 2});
  $("studyRows").replaceChildren();
  const hasScores = results.some(result => result.modelMae !== null);
  $("studyStatus").textContent = hasScores
    ? label + " · Average absolute errors are shown in the unit beside each count. Lower is better."
    : label + " · There are too few comparable readings to report an average error yet.";
  $("studyCaption").textContent = label + " · " + records.length + (records.length === 1 ? " panel" : " panels");
  for (const result of results) {
    const measure = measures.find(item => item.key === result.key);
    const row = node("tr");
    const heading = node("th", measure.name);
    heading.scope = "row";
    heading.append(node("small", result.key === "hb" ? "g/L" : "×10⁹/L"));
    row.append(heading, node("td", String(result.scored)),
      node("td", result.repeatMae === null ? "Too few" : fmt.format(result.repeatMae)),
      node("td", result.modelMae === null ? "Too few" : fmt.format(result.modelMae)));
    $("studyRows").append(row);
  }
  $("studyOutput").hidden = false;
}
$("exampleStudy").onclick = () => showStudy(fictionalHistory(), "Fictional history");
$("journalStudy").onclick = () => showStudy(panels, "Your journal history");
function resetForm(){
  editing=null;$("entry").reset();$("formTitle").textContent="New blood panel";$("submit").textContent="Show results";
  $("cancel").hidden=true;$("error").textContent="";$("pasteStatus").textContent="";
}
function panelFromForm(){
  const values={};
  for(const m of measures){
    const value=$(m.key).value.trim(),low=$(m.key+"Low").value.trim(),high=$(m.key+"High").value.trim();
    if(value)values[m.key]={value,unit:$(m.key+"Unit").value,low,high};
    else if(low||high)throw Error("Enter a "+m.short+" value or clear its reference limits.");
  }
  return validate({id:editing??crypto.randomUUID(),date:$("date").value,values,status:$("status").value,team:$("team").value,noteSource:$("noteSource").value,note:$("note").value});
}
function drawHistory(){
  $("history").replaceChildren();$("historyCount").textContent=String(panels.length);$("empty").hidden=!!panels.length;$("download").disabled=!panels.length;
  [...panels].reverse().sort((a,b)=>b.date.localeCompare(a.date)).forEach((p)=>{
    const btn=node("button",undefined,"history-item");btn.type="button";btn.setAttribute("aria-pressed",p.id===selected?"true":"false");
    btn.append(node("strong",humanDate(p.date)),node("small",Object.entries(p.values).map(([key,r])=>measures.find(m=>m.key===key).short+" "+r.value).join(" · ")));
    btn.addEventListener("click",()=>showPanel(p,true));$("history").append(btn);
  });
}
function showDeltas(p,prev){
  $("deltas").replaceChildren();
  if(!prev.panel || !$("comparable").checked)return;
  for(const m of measures){
    if(!p.values[m.key] && !prev.panel.values[m.key])continue;
    const row=node("div",undefined,"delta-row");row.append(node("strong",m.name),node("span",change(m.key,p.values[m.key],prev.panel.values[m.key])));$("deltas").append(row);
  }
}
function showPanel(p,focus){
  selected=p.id;drawHistory();$("results").hidden=false;$("resultDate").textContent=humanDate(p.date);
  $("resultRows").replaceChildren();
  for(const m of measures){
    const r=p.values[m.key];if(!r)continue;
    let title=m.name;
    if(m.key==="n")title=r.unit==="%"?"Relative neutrophils":r.unit?"Absolute neutrophils":"Neutrophils · type unconfirmed";
    const card=node("div",undefined,"tile");card.append(node("div",title,"tile-label"),node("b",r.value),node("span",r.unit||"Unit unconfirmed","tile-unit"));
    card.append(node("small",r.low===""?"No interval entered":rangeText(r)+" · "+r.low+"–"+r.high+" "+r.unit));$("resultRows").append(card);
  }
  const prev=previous(panels,p);$("comparable").checked=false;$("compareLabel").hidden=!prev.panel;
  $("compareInfo").textContent=prev.panel?"Previous panel: "+humanDate(prev.panel.date)+" · "+prev.days+" "+(prev.days===1?"day":"days")+" earlier.":prev.reason;
  $("comparable").onchange=()=>showDeltas(p,prev);showDeltas(p,prev);
  $("care").replaceChildren();
  if(p.status!==statuses[0]||p.team||p.note){
    $("care").append(node("h3","Care-team update"),node("p",p.status+(p.team?" · "+p.team:"")));
    if(p.note)$("care").append(node("p",p.noteSource+" · "+p.note));
  }
  if(focus){$("results").focus({preventScroll:true});$("results").scrollIntoView({block:"start"});}
}
$("entry").addEventListener("submit",e=>{
  e.preventDefault();$("error").textContent="";
  try{
    const p=panelFromForm();
    if(editing)panels=panels.map(old=>old.id===editing?p:old);else {
      if(panels.length>=2000) throw Error("This journal holds up to 2,000 panels. Start a new journal to record more.");
      panels.push(p);
    }
    dirty=true;resetForm();clearStudy();showPanel(p,true);setFileStatus("");
  }catch(error){$("error").textContent=error.message;}
});
$("fill").onclick=()=>{
  const {found,repeated,skipped}=parseReadings($("paste").value);
  if (!Object.keys(found).length && !repeated.length) {
    $("pasteStatus").textContent="No readings recognised. Enter one label and number per line, or type them in the fields below.";
    return;
  }
  const hasReadings = measures.some(({key}) => [key, key+"Unit", key+"Low", key+"High"].some(id => $(id).value));
  if (hasReadings && !confirm("Replace the readings, units and reference limits currently in the form?")) return;
  for (const {key} of measures) {
    $(key).value = found[key] ?? "";
    for (const suffix of ["Unit", "Low", "High"]) $(key+suffix).value="";
  }
  $("pasteStatus").textContent=Object.keys(found).length+" readings filled. Check the date and units."+(repeated.length?" Repeated labels left blank: "+repeated.join(", ")+".":"")+(skipped?" Unrecognised lines skipped: "+skipped+".":"");
};
$("edit").onclick=()=>{
  const p=panels.find(x=>x.id===selected);if(!p)return;
  resetForm();editing=p.id;$("date").value=p.date;
  for(const m of measures){const r=p.values[m.key];if(!r)continue;$(m.key).value=r.value;$(m.key+"Unit").value=r.unit;$(m.key+"Low").value=r.low;$(m.key+"High").value=r.high;}
  for(const k of ["status","team","noteSource","note"])$(k).value=p[k];
  $("formTitle").textContent="Edit blood panel";$("submit").textContent="Update results";$("cancel").hidden=false;
  $("formTitle").scrollIntoView({block:"start"});$("date").focus({preventScroll:true});
};
$("cancel").onclick=resetForm;
$("download").onclick=()=>{
  if(!panels.length)return;
  const link=node("a");const url=URL.createObjectURL(new Blob([encodeJournal(panels)],{type:"application/json"}));
  link.href=url;link.download="canscan-all-journal.json";link.click();setTimeout(()=>URL.revokeObjectURL(url),2000);dirty=false;
  setFileStatus("Journal download requested. Keep the file somewhere private.");
};
$("open").onclick=()=>$("file").click();
$("file").onchange=async()=>{
  const f=$("file").files[0];$("file").value="";if(!f)return;
  try{
    if(f.size>4*1024*1024)throw Error("This file is too large for a personal journal.");
    const loaded=readJournal(await f.text());
    if(panels.length && !confirm("Replace the journal currently open in this tab? Download it first if you want to keep it."))return;
    panels=loaded;dirty=false;selected=null;resetForm();clearStudy();$("results").hidden=true;drawHistory();
    if(panels.length){const latest=[...panels].sort((a,b)=>b.date.localeCompare(a.date))[0];showPanel(latest,true);}
    setFileStatus("Opened "+panels.length+" panels on this device.");
  }catch{setFileStatus("The file could not be opened as a valid canscan-all journal. Your existing entries are unchanged.");}
};
window.addEventListener("beforeunload",e=>{if(dirty){e.preventDefault();e.returnValue="";}});
