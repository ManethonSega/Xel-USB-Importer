"use strict";
const q = id => document.getElementById(id);
let parts=[], selected="", roots=[];
const status = message => {q("message").textContent=message;};
async function api(path, body) {
  const options = {credentials:"same-origin",cache:"no-store"};
  if(body!==undefined){options.method="POST";options.headers={"Content-Type":"application/json","X-Xel-Request":"1"};options.body=JSON.stringify(body);}
  const res=await fetch("/api/"+path,options);
  const data=await res.json();
  if(!res.ok){
    if(res.status===401){q("workspace").hidden=true;q("login-panel").hidden=false;q("logout").hidden=true;}
    throw new Error(typeof data.detail==="string"?data.detail:"Request failed");
  }
  return data;
}
function item(list, text, value) {
  const li=document.createElement("li");li.textContent=text;
  if(value!==undefined){const span=document.createElement("span");span.className="status";span.textContent=value;li.append(span);}
  list.append(li);
}
function options(el,values,label,id){el.replaceChildren();for(const v of values){const o=document.createElement("option");o.value=v[id];o.textContent=v[label];el.append(o);}}
async function folders(){
  q("folders").replaceChildren();q("path").textContent=(roots.find(r=>r.id===selected)?.label||"No destination")+(parts.length?" / "+parts.join(" / "):"");
  q("up").disabled=!parts.length;
  const available=roots.some(r=>r.id===selected && r.available);
  for(const node of q("mkdir").elements)node.disabled=!available;
  q("sample").disabled=!available||!q("source").value;
  if(!available)return;
  const data=await api("folders?"+new URLSearchParams({root:selected,parts:parts.join("/")}));
  for(const name of data.folders){const li=document.createElement("li"),button=document.createElement("button");button.textContent="▸ "+name;button.onclick=()=>{parts.push(name);run(folders);};li.append(button);q("folders").append(li);}
  if(!data.folders.length)item(q("folders"),"No subfolders");
}
async function refresh(){
  const data=await api("setup");
  q("workspace").hidden=false;q("login-panel").hidden=true;q("logout").hidden=false;
  q("reason").textContent=data.reason;
  q("checks").replaceChildren();
  for(const [label,value] of [["Access method",data.mode],["Transport",data.transport],["Database schema",data.schema],["CPU threads visible",data.cpu_count],["Memory visible",(data.memory_bytes/2**30).toFixed(1)+" GiB"]]){
    const dt=document.createElement("dt"),dd=document.createElement("dd");dt.textContent=label;dd.textContent=value;q("checks").append(dt,dd);
  }
  q("tools").replaceChildren();for(const [tool,present] of Object.entries(data.tools))item(q("tools"),tool,present?"Found":"Unavailable");
  roots=data.roots;
  options(q("root"),roots.map(r=>({...r,label:r.label+(r.available?"":" (unavailable)")})),"label","id");
  if(!roots.some(r=>r.id===selected)){selected=roots[0]?.id||"";parts=[];}q("root").value=selected;
  q("sample-panel").hidden=!data.synthetic_test;
  const sources=await api("sources");options(q("source"),sources.sources,"label","id");
  await folders();
  const jobs=await api("jobs");q("jobs").replaceChildren();
  for(const j of jobs)item(q("jobs"),j.detail||j.operation,j.state);
  if(!jobs.length)item(q("jobs"),"No test jobs yet");
}
async function run(action){try{status("");await action();}catch(e){status(e.message);}}
q("login").onsubmit=e=>{e.preventDefault();const p=Object.fromEntries(new FormData(e.target));q("login").elements.password.value="";run(async()=>{await api("login",p);await refresh();});};
q("logout").onclick=()=>run(async()=>{await api("logout",{});q("workspace").hidden=true;q("logout").hidden=true;q("login-panel").hidden=false;});
q("refresh").onclick=()=>run(refresh);
q("root").onchange=()=>{selected=q("root").value;parts=[];run(folders);};
q("up").onclick=()=>{parts.pop();run(folders);};
q("mkdir").onsubmit=e=>{e.preventDefault();const name=e.target.elements.name.value;run(async()=>{await api("folders",{root:selected,parts,name});e.target.reset();await folders();status("Folder created");});};
q("request").onsubmit=e=>{e.preventDefault();const path=e.target.elements.path.value;run(async()=>{const r=await api("folder-requests",{path});e.target.reset();status(r.status);});};
q("sample").onclick=()=>run(async()=>{const r=await api("sample-test",{root:selected,parts,connection:q("source").value});await refresh();status(r.verified?"Sample verified: "+r.file:"Sample checksum mismatch");});

// Run 2 controls. All text is rendered through textContent; source names
// remain data, never HTML. A preflight is required by the interface; the
// server revalidates everything independently when a job is submitted.
let deviceList=[],inventoryRows=[],selectedPaths=new Map(),preflightPayload=null,currentReport=null,loggedIn=false;
const fmtBytes=n=>n===null||n===undefined?"Unknown":n<1024?n+" B":n<2**20?(n/1024).toFixed(1)+" KiB":n<2**30?(n/2**20).toFixed(2)+" MiB":(n/2**30).toFixed(2)+" GiB";
function invalidatePreview(){preflightPayload=null;q("start").disabled=true;q("preflight").replaceChildren();}
function targetText(){
  q("import-target").textContent="Destination: "+(roots.find(r=>r.id===selected)?.label||"No storage selected")+" / "+[...parts,q("import-name").value||"(new folder)"].join(" / ");
  invalidatePreview();
}
function selectedDevice(){return deviceList.find(d=>d.id===q("import-source").value);}
function renderDevice(){
  const d=selectedDevice();
  q("volumes").replaceChildren();
  q("device-info").textContent=d?[d.model,d.port,d.serial||"No serial",fmtBytes(d.size),d.authorization,d.busy?"Worker active":"Safe to release"].join(" · "):"No connected samples";
  const allowed=d&&["once","remembered"].includes(d.authorization);
  q("once").disabled=!d||d.authorization==="blocked";
  q("remember").disabled=!d||!d.recognition_reliable||d.authorization==="blocked";
  q("block").disabled=!d||d.authorization==="blocked";
  q("unblock").disabled=!d||d.authorization!=="blocked";
  q("revoke").disabled=!d;
  q("release").disabled=!d||d.busy;
  q("inventory").disabled=!allowed;
  q("preview").disabled=!allowed;
  if(d)for(const v of d.volumes)item(q("volumes"),v.label+" · "+v.filesystem+" · "+fmtBytes(v.bytes)+" · "+v.reason,v.status);
  if(!allowed){inventoryRows=[];selectedPaths.clear();renderSelection();}
}
function renderSelection(){
  q("selection").replaceChildren();
  const disabled=q("all-files").checked;
  for(const entry of inventoryRows){
    const key=JSON.stringify(entry.path),li=document.createElement("li"),label=document.createElement("label"),cb=document.createElement("input"),txt=document.createElement("span");
    cb.type="checkbox";cb.checked=selectedPaths.has(key);cb.disabled=disabled;
    cb.onchange=()=>{if(cb.checked)selectedPaths.set(key,entry.path);else selectedPaths.delete(key);invalidatePreview();};
    txt.textContent=(entry.kind==="dir"?"Folder · ":entry.kind==="volume"?"Volume · ":"")+entry.path.join(" / ")+(entry.kind==="file"?" · "+fmtBytes(entry.bytes):"");
    label.append(cb,txt);li.append(label);q("selection").append(li);
  }
}
async function refreshSources(){
  const old=q("import-source").value,data=await api("sources");
  deviceList=data.sources;
  options(q("source"),deviceList,"label","id");
  options(q("import-source"),deviceList,"label","id");
  if(deviceList.some(d=>d.id===old))q("import-source").value=old;
  else {inventoryRows=[];selectedPaths.clear();renderSelection();}
  renderDevice();invalidatePreview();
  const registry=await api("device-history");
  q("registry").replaceChildren();
  for(const d of registry.connections)item(q("registry"),d.label+" · "+d.medium_id+" · "+(d.connected?"Connected":"Previous connection"),d.jobs.length+" jobs");
}
async function chooseDecision(decision){
  const d=selectedDevice();if(!d)return;
  await api("sources/decision",{connection:d.id,decision});await refreshSources();
  status("Source permission updated");
}
for(const action of ["once","remember","block","unblock","revoke"])q(action).onclick=()=>run(()=>chooseDecision(action));
q("refresh-sources").onclick=()=>run(refreshSources);
q("import-source").onchange=()=>{inventoryRows=[];selectedPaths.clear();renderSelection();renderDevice();invalidatePreview();};
q("release").onclick=()=>run(async()=>{await api("sources/release",{connection:q("import-source").value});await refreshSources();status("Sample safely released");});
for(const [id,fixture] of [["reconnect-a","fixture-a"],["reconnect-b","fixture-b"]])q(id).onclick=()=>run(async()=>{await api("demo/reconnect",{connection:fixture});await refreshSources();status("Sample reconnected");});
q("inventory").onclick=()=>run(async()=>{
  const data=await api("sources/"+encodeURIComponent(q("import-source").value)+"/inventory");
  inventoryRows=[...data.volumes.map(v=>({path:[v.id],kind:"volume",bytes:v.bytes})),...data.entries];
  selectedPaths.clear();renderSelection();invalidatePreview();status("Approved contents loaded");
});
q("all-files").onchange=()=>{renderSelection();invalidatePreview();};
q("import-name").oninput=targetText;
q("save-floor").onclick=()=>run(async()=>{
  const n=Number(q("floor").value);
  if(!Number.isFinite(n)||n<0)throw new Error("Enter a nonnegative amount");
  await api("import-settings",{min_free_bytes:Math.floor(n*2**30)});invalidatePreview();status("Free-space limit saved");
});
function requestBody(){
  return {connection:q("import-source").value,root:selected,parts:[...parts],name:q("import-name").value,
          selection:q("all-files").checked?null:[...selectedPaths.values()]};
}
q("preview").onclick=()=>run(async()=>{
  invalidatePreview();const body=requestBody();
  if(!body.name.trim())throw new Error("Enter a new destination folder name");
  if(body.selection&&!body.selection.length)throw new Error("Select at least one path");
  const p=await api("imports/preflight",body);
  const el=q("preflight"),heading=document.createElement("strong"),list=document.createElement("ul");
  heading.textContent=p.can_start?"Ready to import":"Needs attention";el.append(heading,list);
  item(list,p.destination);
  item(list,p.files+" files · "+p.directories+" directories",fmtBytes(p.bytes));
  item(list,"Estimated allocation",fmtBytes(p.estimated_allocation_bytes));
  item(list,"Unreserved space after minimum free-space limit",fmtBytes(p.capacity.usable_bytes));
  if(p.conflict)item(list,p.conflict);
  for(const issue of p.issues)item(list,(issue.path.join(" / ")||"Metadata")+" · "+issue.detail,issue.severity);
  if(p.can_start){preflightPayload=JSON.stringify(body);q("start").disabled=false;}
});
q("start").onclick=()=>run(async()=>{
  const body=requestBody();if(preflightPayload!==JSON.stringify(body))throw new Error("Selection changed. Preview again.");
  invalidatePreview();const data=await api("imports",body);status("Import submitted. You may close the browser.");
  await refreshJobs();await refreshSources();
});
async function openReport(job){
  const r=await api("imports/"+encodeURIComponent(job));
  currentReport=r;q("report-panel").hidden=false;q("report-summary").replaceChildren();
  for(const [label,value] of [["State",r.state],["Details",r.detail],["Destination",r.destination_parts.join(" / ")],["Verified",fmtBytes(r.bytes_verified)+" · "+r.verified_files+" files"],["Selection",r.selection===null?"All accessible volumes":JSON.stringify(r.selection)],["Retained staging",r.retained_staging]]){
    const dt=document.createElement("dt"),dd=document.createElement("dd");dt.textContent=label;dd.textContent=value;q("report-summary").append(dt,dd);
  }
  q("report-issues").replaceChildren();for(const i of r.issues)item(q("report-issues"),(i.path.join(" / ")||"General")+": "+i.detail,i.severity);
  q("report-entries").replaceChildren();for(const e of r.entries)item(q("report-entries"),e.path.join(" / ")+(e.expected_hash?" · SHA-256 "+e.expected_hash:""),e.status);
  q("resume").hidden=r.state!=="interrupted";
}
q("close-report").onclick=()=>{q("report-panel").hidden=true;currentReport=null;};
q("resume").onclick=()=>run(async()=>{
  if(!currentReport)throw new Error("Open an interrupted job report");
  const id=currentReport.id;await api("imports/"+encodeURIComponent(id)+"/resume",{connection:q("import-source").value});
  await refreshJobs();await refreshSources();await openReport(id);status("Resume queued");
});
async function refreshJobs(){
  const jobs=await api("jobs");q("jobs").replaceChildren();
  for(const j of jobs){
    const li=document.createElement("li"),detail=document.createElement("div"),state=document.createElement("strong");
    state.className="report-status";state.textContent=j.state+" · ";detail.append(state,document.createTextNode(j.detail||j.operation));li.append(detail);
    if(j.operation==="import"){
      const progress=document.createElement("progress");progress.max=Math.max(1,j.estimated_bytes||0);progress.value=j.bytes_verified||0;progress.setAttribute("aria-label","Verified bytes");
      li.append(progress,document.createTextNode(fmtBytes(j.bytes_verified)+" / "+fmtBytes(j.estimated_bytes)+" verified"));
      const button=document.createElement("button");button.className="secondary";button.textContent="View report";button.onclick=()=>run(()=>openReport(j.id));li.append(button);
    }
    q("jobs").append(li);
  }
  if(!jobs.length)item(q("jobs"),"No jobs yet");
}
// Reuse the Run 1 refresh flow and refresh target after directory navigation.
const foundationFolders=folders;
folders=async function(){await foundationFolders();targetText();};
const foundationRefresh=refresh;
refresh=async function(){
  await foundationRefresh();loggedIn=true;
  const setup=await api("setup");q("import-panel").hidden=!setup.synthetic_test;q("registry-panel").hidden=!setup.synthetic_test;
  if(setup.synthetic_test){await refreshSources();q("floor").value=(await api("import-settings")).min_free_bytes/2**30;}
  await refreshJobs();
};
const foundationLogout=q("logout").onclick;
q("logout").onclick=()=>{loggedIn=false;foundationLogout();};
setInterval(()=>{if(loggedIn&&!q("workspace").hidden)refreshJobs().catch(()=>{});},2000);

q("refresh").onclick=()=>run(refresh);
run(refresh);
