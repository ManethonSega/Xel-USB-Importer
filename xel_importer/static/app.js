"use strict";
const q = id => document.getElementById(id);
let parts=[], selected="", roots=[];
let feedbackTimer;
function status(message,error=false){
  clearTimeout(feedbackTimer);
  q("feedback").hidden=!message;
  q("feedback").classList.toggle("error",error);
  q("message").textContent=message;
  if(message&&!error)feedbackTimer=setTimeout(()=>status(""),8000);
}
q("dismiss").onclick=()=>status("");
function signedOut(){
  loggedIn=ready=false;
  q("workspace").hidden=q("logout").hidden=q("page-location").hidden=q("menu").hidden=true;
  q("login-panel").hidden=false;q("load-failed").hidden=true;
  document.title="Xel USB Importer";
}

async function api(path, body) {
  const options = {credentials:"same-origin",cache:"no-store"};
  if(body!==undefined){options.method="POST";options.headers={"Content-Type":"application/json","X-Xel-Request":"1"};options.body=JSON.stringify(body);}
  const res=await fetch("/api/"+path,options);
  const data=await res.json();
  if(!res.ok){
    if(res.status===401){if(loggedIn){history.replaceState(null,"",location.pathname);location.reload();throw new Error("Session expired");}signedOut();if(path==="setup")throw new Error("");}
    throw new Error(typeof data.detail==="string"?data.detail:"Request failed");
  }
  return data;
}
function item(list, text, value) {
  const li=document.createElement("li"),label=document.createElement("span");label.className="item-text";label.textContent=text;li.append(label);
  if(value!==undefined){const span=document.createElement("span");span.className="status";span.textContent=value;li.append(span);}
  list.append(li);
}
function options(el,values,label,id){el.replaceChildren();for(const v of values){const o=document.createElement("option");o.value=v[id];o.textContent=v[label];el.append(o);}}
function actionButton(title,handle,art){
  const button=document.createElement("button");
  button.type="button";button.className="secondary";
  if(art)button.append(icon(art));
  button.append(document.createTextNode(title));button.onclick=handle;return button;
}
function trail(node,title,path,visit){
  node.replaceChildren();
  [title,...path].forEach((name,index)=>{
    const b=actionButton(name,()=>visit(path.slice(0,index)));
    if(index===path.length){b.setAttribute("aria-current","location");b.disabled=true;}
    node.append(b);
  });
}
let folderEpoch=0,secondEpoch=0,second=null,backStack=[],forwardStack=[],children=[];
function locationCopy(){return {root:selected,parts:[...parts]};}
function visitFolder(path,root=selected,history=true){
  if(history){backStack.push(locationCopy());forwardStack=[];}
  selected=root;parts=[...path];q("root").value=root;q("folder-filter").value="";
  run(folders);
}
function moveFolder(from,to){
  if(!from.length)return;
  to.push(locationCopy());const loc=from.pop();visitFolder(loc.parts,loc.root,false);
}
q("folder-back").onclick=()=>moveFolder(backStack,forwardStack);
q("folder-forward").onclick=()=>moveFolder(forwardStack,backStack);
function folderRows(node,names,open){
  node.replaceChildren();
  for(const name of names){
    const li=document.createElement("li");li.append(actionButton(name,()=>open(name),"folder"));node.append(li);
  }
  if(!names.length)item(node,"No folders here");
}
function filterFolders(){
  const term=q("folder-filter").value.trim().toLocaleLowerCase();
  const names=children.filter(name=>name.toLocaleLowerCase().includes(term));
  folderRows(q("folders"),names,name=>visitFolder([...parts,name]));
  q("folder-count").textContent=names.length+" of "+children.length+" folders";
}
q("folder-filter").oninput=filterFolders;
q("tiles").onclick=()=>{
  const icons=q("folders").classList.toggle("tiles");
  q("tiles").setAttribute("aria-pressed",String(icons));
};
async function folderData(loc){
  const data=await api("folders?"+new URLSearchParams({root:loc.root,parts:loc.parts.join("/")}));
  // Internal staging directories are never useful output choices.
  data.folders=data.folders.filter(name=>!/^\.xel-work-[a-f0-9]{32}$/.test(name));
  return data;
}
async function secondView(loc){
  const epoch=++secondEpoch;
  second=loc;q("swap").disabled=true;q("second-folders").replaceChildren();
  const root=roots.find(r=>r.id===loc.root);
  trail(q("second-path"),root?.label||"Unavailable",loc.parts,p=>run(()=>secondView({root:loc.root,parts:p})));
  if(!root?.available){item(q("second-folders"),"Location unavailable");return;}
  const data=await folderData(loc);
  if(epoch!==secondEpoch)return;
  q("swap").disabled=false;
  folderRows(q("second-folders"),data.folders,name=>run(()=>secondView({root:loc.root,parts:[...loc.parts,name]})));
}
q("split").onclick=()=>{
  const open=q("second").hidden;
  q("second").hidden=!open;q("split").setAttribute("aria-pressed",String(open));
  if(open)run(()=>secondView(locationCopy()));
  else{second=null;secondEpoch++;q("second-folders").replaceChildren();}
};
q("swap").onclick=()=>{
  const before=locationCopy();visitFolder(second.parts,second.root);run(()=>secondView(before));
};
async function folders(){
  const epoch=++folderEpoch;
  children=[];q("folders").replaceChildren();q("folder-count").textContent="";
  targetText();updateLocations();
  const root=roots.find(r=>r.id===selected);
  trail(q("path"),root?.label||"No destination",parts,p=>visitFolder(p));
  q("folder-back").disabled=!backStack.length;q("folder-forward").disabled=!forwardStack.length;
  q("places").replaceChildren();
  for(const r of roots){
    const b=actionButton(r.label,()=>visitFolder([],r.id),"drive");
    b.disabled=!r.available;
    if(r.id===selected)b.setAttribute("aria-current","location");
    q("places").append(b);
  }
  q("up").disabled=!parts.length;
  for(const node of q("mkdir").elements)node.disabled=!root?.available;
  q("sample").disabled=!root?.available||!q("source").value;
  q("return-folder").disabled=true;q("folder-filter").disabled=true;
  if(!root?.available){item(q("folders"),"Choose an available root or request access below.");return;}
  const data=await folderData(locationCopy());
  if(epoch!==folderEpoch)return;
  q("folder-filter").disabled=false;q("return-folder").disabled=false;
  children=data.folders;filterFolders();
}
function renderSetup(data){
  q("login-panel").hidden=true;q("logout").hidden=false;
  q("checks").replaceChildren();
  for(const [label,value] of [["Access method",data.mode],["Transport",data.transport],["Database schema",data.schema],["CPU threads visible",data.cpu_count],["Memory visible",(data.memory_bytes/2**30).toFixed(1)+" GiB"]]){
    const dt=document.createElement("dt"),dd=document.createElement("dd");dt.textContent=label;dd.textContent=value;q("checks").append(dt,dd);
  }
  q("tools").replaceChildren();for(const [tool,present] of Object.entries(data.tools))item(q("tools"),tool,present?"Found":"Unavailable");
  roots=data.roots;
  backStack=[];forwardStack=[];
  if(second)run(()=>secondView(second));
  options(q("root"),roots.map(r=>({...r,label:r.label+(r.available?"":" (unavailable)")})),"label","id");
  if(!roots.some(r=>r.id===selected)){selected=roots[0]?.id||"";parts=[];}q("root").value=selected;
  q("sample-panel").hidden=!data.synthetic_test;
}
async function run(action){try{status("");await action();}catch(e){status(e.message,true);}}
q("login").onsubmit=e=>{e.preventDefault();const p=Object.fromEntries(new FormData(e.target));q("login").elements.password.value="";run(async()=>{await api("login",p);await refresh();});};
q("logout").onclick=()=>run(async()=>{await api("logout",{});signedOut();history.replaceState(null,"",location.pathname);location.reload();});
q("refresh").onclick=()=>run(refresh);
q("root").onchange=()=>visitFolder([],q("root").value);
q("up").onclick=()=>visitFolder(parts.slice(0,-1));
q("mkdir").onsubmit=e=>{e.preventDefault();const name=e.target.elements.name.value;run(async()=>{await api("folders",{root:selected,parts,name});e.target.reset();q("folder-filter").value="";await folders();if(second)await secondView(second);status("Folder created");});};
q("request").onsubmit=e=>{e.preventDefault();const path=e.target.elements.path.value;run(async()=>{const r=await api("folder-requests",{path});e.target.reset();await refreshAccess();status(r.status);});};
q("sample").onclick=()=>run(async()=>{const r=await api("sample-test",{root:selected,parts,connection:q("source").value});await refresh();jobSubmitted(r.verified?"Sample verified: "+r.file:"Sample checksum mismatch");});

// Run 2 controls. All text is rendered through textContent; source names
// remain data, never HTML. A preflight is required by the interface; the
// server revalidates everything independently when a job is submitted.
let currentMode="demo",physicalSignature="",deviceList=[],inventoryRows=[],selectedPaths=new Map(),preflightPayload=null,currentReport=null,loggedIn=false;
const fmtBytes=n=>n===null||n===undefined?"Unknown":n<1024?n+" B":n<2**20?(n/1024).toFixed(1)+" KiB":n<2**30?(n/2**20).toFixed(2)+" MiB":(n/2**30).toFixed(2)+" GiB";
function invalidatePreview(){preflightPayload=null;q("start").disabled=true;q("preflight").replaceChildren();}
function targetText(){
  q("import-target").textContent="Destination: "+(roots.find(r=>r.id===selected)?.label||"No storage selected")+" / "+[...parts,q("import-name").value||"(new folder)"].join(" / ");
  invalidatePreview();invalidateImage();
}
function selectedDevice(){return deviceList.find(d=>d.id===q("import-source").value);}
function renderDevice(){
  const d=selectedDevice();
  q("volumes").replaceChildren();
  q("device-info").textContent=d?[d.model,d.port,d.native_sample?"Read-only sealed image":(d.serial||"No serial"),fmtBytes(d.size)+" in volumes",d.authorization,d.busy?"Worker active":"Safe to release sample"].join(" · "):"No connected samples";
  const allowed=d&&["once","remembered"].includes(d.authorization);
  q("once").hidden=q("remember").hidden=!!allowed||d?.authorization==="blocked";
  q("unblock").hidden=d?.authorization!=="blocked";
  q("approval-hint").textContent=!d?"Reconnect a sample under Device controls.":d.authorization==="blocked"?"Unblock this sample to request access.":d.native_sample&&pageId!=="import-panel"?"This sample supports file import only. Choose a whole-disk sample.":allowed?"Read access approved.":"Choose Allow once to read this sample for one job.";
  q("once").disabled=!d||d.authorization==="blocked";
  q("remember").disabled=!d||!d.recognition_reliable||d.authorization==="blocked";
  q("block").disabled=!d||d.authorization==="blocked";
  q("unblock").disabled=!d||d.authorization!=="blocked";
  q("revoke").disabled=!d;
  q("release").disabled=!d||d.busy;
  q("inventory").disabled=!allowed;
  q("preview").disabled=!allowed;
  q("image-preview").disabled=!allowed||!!d?.native_sample;diskInventory(d);
  q("image-compare").disabled=!allowed||!!d?.native_sample||d?.busy;
  updateResume();
  invalidateImage();
  if(d)for(const v of d.volumes)item(q("volumes"),v.label+" · "+v.filesystem+" · "+fmtBytes(v.bytes)+" · "+v.reason,v.status);
  if(!allowed){inventoryRows=[];selectedPaths.clear();renderSelection();}
}
let sourcePath=[];
q("source-filter").oninput=renderSelection;
function renderSelection(){
  q("source-browser").hidden=!inventoryRows.length;
  if(!inventoryRows.length){sourcePath=[];q("source-filter").value="";}
  function openSource(path){sourcePath=path;q("source-filter").value="";renderSelection();}
  trail(q("source-path"),"All volumes",sourcePath,openSource);
  const term=q("source-filter").value.trim().toLocaleLowerCase();
  q("selection").replaceChildren();importScope();
  const all=q("all-files").checked;
  for(const entry of inventoryRows){
    if(sourcePath.length&&(entry.path.length<=sourcePath.length||!sourcePath.every((part,i)=>entry.path[i]===part)))continue;
    if(term&&!entry.path.join("/").toLocaleLowerCase().includes(term))continue;
    const key=JSON.stringify(entry.path),li=document.createElement("li"),label=document.createElement("label"),cb=document.createElement("input"),txt=document.createElement("span");
    cb.type="checkbox";cb.checked=all||selectedPaths.has(key);
    cb.onchange=()=>{
      if(cb.checked)selectedPaths.set(key,entry.path);else selectedPaths.delete(key);
      invalidatePreview();importScope();
    };
    cb.disabled=all;
    txt.textContent=(entry.kind==="dir"?"Folder · ":entry.kind==="volume"?"Volume · ":"")+entry.path.join(" / ")+(entry.kind==="file"?" · "+fmtBytes(entry.bytes):"");
    label.append(cb,icon(entry.kind==="file"?"file":"folder"),txt);li.append(label);
    if(["dir","volume"].includes(entry.kind)){
      const open=actionButton("Open",()=>openSource(entry.path));
      open.setAttribute("aria-label","Open "+entry.path.join(" / "));li.append(open);
    }
    q("selection").append(li);
  }
}
function importScope(){
  q("import-scope").textContent=q("all-files").checked?"All accessible files are included. Clear the checkbox to choose individual items.":selectedPaths.size+" paths selected. Folders include their contents.";
}
async function refreshSources(){
  const old=q("import-source").value,data=await api("sources");
  deviceList=data.sources;
  options(q("source"),deviceList,"label","id");
  options(q("import-source"),deviceList,"label","id");
  if(deviceList.some(d=>d.id===old))q("import-source").value=old;
  else {inventoryRows=[];selectedPaths.clear();renderSelection();}
  renderDevice();invalidatePreview();homeDrives(deviceList);
  await refreshRegistry();
}
const physicalReasons={
  PORT_NOT_APPROVED:"Port not approved. Ask the administrator to review guest port policy.",
  BLOCK_READ_ONLY_REQUIRED:"Kernel read-only protection is absent. Do not mount or read this device.",
  SOURCE_IN_USE:"A mount or block holder is present. Administrator review required.",
  TARGET_QUALIFICATION_REQUIRED:"Metadata checks passed. Target protection and acquisition remain unqualified."
};
const inventoryMessages={
  POLICY_NOT_CONFIGURED:"No trusted guest controller policy configured. Keep original media disconnected.",
  KERNEL_MONITOR_UNAVAILABLE:"Kernel event monitoring is unavailable. Detection and approvals are blocked.",
  INVENTORY_UNAVAILABLE:"Guest inventory could not be verified. Recheck the controller and event monitor.",
  METADATA_ONLY:"Controller metadata is available. USB candidates are not authorized for acquisition.",
  INVENTORY_PENDING:"Waiting for a guest inventory observation."
};
let registryRows=[];
function renderPhysical(data){
  const inv=data.inventory;
  if(!inv)return;
  q("physical-inventory-status").textContent=(inventoryMessages[inv.state]||"Inventory unavailable.")+" "+inv.candidates+" candidates · "+inv.configured_ports+" configured ports";
  const list=q("physical-candidates");list.replaceChildren();
  if(!data.sources.length){item(list,"No observable USB storage candidates. Connect only expendable test media after administrator review.");return;}
  for(const d of data.sources){
    const li=document.createElement("li"),title=document.createElement("strong"),details=document.createElement("p"),reason=document.createElement("p"),actions=document.createElement("div");
    title.textContent=d.model+" · "+fmtBytes(d.size);
    details.textContent=d.port+" · "+(d.read_only?"Kernel read-only indicated":"Read-only not indicated")+" · "+(d.port_approved?"Configured port":"Unapproved port")+" · "+d.authorization;
    reason.textContent=physicalReasons[d.reason_code]||"Protection cannot be verified.";
    reason.className="source-reason";
    li.append(title,details,reason);
    if(d.volumes.length){const volumes=document.createElement("ul");volumes.className="checks";for(const v of d.volumes)item(volumes,v.label+" · "+fmtBytes(v.bytes),v.read_only?"Read-only indicated":"Blocked");li.append(volumes);}
    actions.className="actions";
    for(const [decision,label,disabled] of [["once","Record approval intent",!d.source_eligible_hint||d.authorization==="blocked"||d.authorization==="once"],["block","Block connection",d.authorization==="blocked"],["unblock","Unblock connection",d.authorization!=="blocked"],["revoke","Revoke intent",d.authorization!=="once"]]){
      const button=document.createElement("button");button.className="secondary";button.textContent=label;button.disabled=disabled;
      button.onclick=()=>run(async()=>{button.disabled=true;try{await api("sources/decision",{connection:d.id,decision});await refreshPhysical(true);status("Connection permission updated. Acquisition remains blocked.");}finally{button.disabled=disabled;}});
      actions.append(button);
    }
    li.append(actions);list.append(li);
  }
}
async function refreshPhysical(force=false){
  const data=await api("sources"),sig=JSON.stringify(data);
  if(force||sig!==physicalSignature){physicalSignature=sig;renderPhysical(data);await refreshRegistry();}
}
async function refreshRegistry(){
  const data=await api("device-history"),old=q("registry-device").value;
  registryRows=data.connections;
  q("registry").replaceChildren();
  if(!registryRows.length)item(q("registry"),"No connections recorded yet.");
  for(const row of registryRows)item(q("registry"),row.label+" · "+row.port+" · "+(row.connected?"Connected":"Previous connection"),row.jobs.length+" jobs");
  options(q("registry-device"),registryRows.map(r=>({...r,label:r.label+" · "+r.port+(r.connected?" (connected)":" (previous)")})),"label","id");
  if(registryRows.some(r=>r.id===old)){q("registry-device").value=old;}
  else loadRegistryLabel();
  for(const el of [q("registry-device"),q("registry-label"),q("registry-save")])el.disabled=!registryRows.length;
}
function loadRegistryLabel(){q("registry-label").value=registryRows.find(r=>r.id===q("registry-device").value)?.label||"";}
q("registry-device").onchange=loadRegistryLabel;
q("registry-refresh").onclick=()=>run(async()=>{if(currentMode==="C")await refreshPhysical(true);else await refreshRegistry();});
q("registry-label-form").onsubmit=e=>{
  e.preventDefault();
  run(async()=>{const id=q("registry-device").value,label=q("registry-label").value,button=q("registry-save");button.disabled=true;
    q("registry-feedback").textContent="Saving…";
    try{const result=await api("device-label",{connection:id,label});await refreshRegistry();q("registry-label").value=result.label;q("registry-feedback").textContent="Label saved. Source permissions are unchanged.";}
    catch(error){q("registry-feedback").textContent=error.message;throw error;}
    finally{button.disabled=!registryRows.length;}
  });
};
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
  const selectedSource=selectedDevice();
  if(!selectedSource||selectedSource.id!==data.connection||!["once","remembered"].includes(selectedSource.authorization))return;
  selectedSource.volumes=data.volumes;renderDevice();
  inventoryRows=[...data.volumes.map(v=>({path:[v.id],kind:"volume",bytes:v.bytes})),...data.entries];
  selectedPaths.clear();renderSelection();invalidatePreview();status("Approved contents loaded");
});
q("all-files").onchange=()=>{
  renderSelection();invalidatePreview();importScope();
  if(!q("all-files").checked&&!inventoryRows.length)q("inventory").click();
};
q("import-name").oninput=targetText;
q("import-schedule").oninput=invalidatePreview;
q("save-floor").onclick=()=>run(async()=>{
  const n=Number(q("floor").value);
  if(!Number.isFinite(n)||n<0)throw new Error("Enter a nonnegative amount");
  await api("import-settings",{min_free_bytes:Math.floor(n*2**30)});invalidatePreview();status("Free-space limit saved");
});
function requestBody(){
  return {connection:q("import-source").value,root:selected,parts:[...parts],name:q("import-name").value,
          selection:q("all-files").checked?null:[...selectedPaths.values()],...scheduled("import-schedule")};
}
q("preview").onclick=()=>run(async()=>{
  invalidatePreview();const body=requestBody();
  requireName("import-name");
  if(body.selection&&!body.selection.length)throw new Error("Select at least one path");
  const p=await api("imports/preflight",body);
  if(JSON.stringify(body)!==JSON.stringify(requestBody()))return;
  const el=q("preflight"),heading=document.createElement("strong"),list=document.createElement("ul");
  heading.textContent=p.can_start?"Ready to import":"Needs attention";el.append(heading,list);
  reviewTarget("preflight",body);item(list,p.destination);
  item(list,p.files+" files · "+p.directories+" directories",fmtBytes(p.bytes));
  item(list,"Estimated allocation",fmtBytes(p.estimated_allocation_bytes));
  item(list,"Unreserved space after minimum free-space limit",fmtBytes(p.capacity.usable_bytes));
  if(p.conflict)item(list,p.conflict);
  if(p.previous_imports?.length)item(list,"Earlier imports of this source: "+p.previous_imports.length+". All source paths will be retained.");
  for(const issue of p.issues)item(list,(issue.path.join(" / ")||"Metadata")+" · "+issue.detail,issue.severity);
  if(p.can_start){preflightPayload=JSON.stringify(body);q("start").disabled=false;}
});
q("start").onclick=()=>run(async()=>{
  const body=requestBody();if(preflightPayload!==JSON.stringify(body))throw new Error("Selection changed. Preview again.");
  invalidatePreview();const data=await api("imports",body);jobSubmitted("Import submitted. You may close the browser.");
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
  const full=await api("jobs/"+encodeURIComponent(job)+"/report");
  for(const d of full.duplicates)item(q("report-issues"),"Exact duplicate, retained: "+d.path.join(" / ")+" = "+d.other_path.join(" / "),"warning");
  q("resume").hidden=r.state!=="interrupted";go("report-panel");
}
async function openSampleReport(job){
  const r=await api("jobs/"+encodeURIComponent(job)+"/report");
  currentReport=null;q("report-panel").hidden=false;
  fields(q("report-summary"),[["State",r.state],["Details",r.detail],["Destination",r.destination.join(" / ")],["Verified",fmtBytes(r.bytes_verified)+" · "+r.verified_files+" files"]]);
  q("report-issues").replaceChildren();q("report-entries").replaceChildren();
  for(const entry of r.entries)item(q("report-entries"),entry.path.join(" / ")+" · SHA-256 "+entry.sha256,entry.status);
  q("resume").hidden=true;go("report-panel");
}
q("close-report").onclick=()=>{q("report-panel").hidden=true;currentReport=null;go("history-panel",true);};
q("resume").onclick=()=>run(async()=>{
  if(!currentReport)throw new Error("Open an interrupted job report");
  const id=currentReport.id;await api("imports/"+encodeURIComponent(id)+"/resume",{connection:q("import-source").value});
  await refreshJobs();await refreshSources();await openReport(id);status("Resume queued");
});
let jobsRefresh=null;
function refreshJobs(){
  if(!jobsRefresh)jobsRefresh=refreshJobsOnce().finally(()=>{jobsRefresh=null;});
  return jobsRefresh;
}
async function refreshJobsOnce(){
  const jobs=await api("jobs");
  const fragment=document.createDocumentFragment(),oldRows=new Map([...q("jobs").children].map(row=>[row.dataset.jobId,row]));
  const alerts=[];
  for(const j of jobs){
    const li=document.createElement("li"),detail=document.createElement("div"),state=document.createElement("strong");
    li.dataset.jobId=j.id;li.dataset.state=j.state;li.dataset.operation=j.operation;
    state.className="report-status";state.textContent=j.state+" · "+j.operation+" · ";detail.append(state,document.createTextNode(j.detail||j.operation));li.append(detail);
    if(["import","image","recovery","register","verify"].includes(j.operation)){
      const target=document.createElement("p");target.textContent=(j.source_label||"Saved image")+" → "+[j.root_id,...j.destination].join(" / ");
      li.append(target);
      const progress=document.createElement("progress");if(j.estimated_bytes!==null){progress.max=Math.max(1,j.estimated_bytes);progress.value=j.work_bytes||0;}else if(j.state!=="running"){progress.max=1;progress.value=j.state==="completed"?1:0;}
      progress.setAttribute("aria-label",j.work_label+" bytes");
      li.append(progress,document.createTextNode(fmtBytes(j.work_bytes)+" "+j.work_label+(j.estimated_bytes===null?"":" / "+fmtBytes(j.estimated_bytes))));
      const live=j.state==="running";
      const info=document.createElement("p");info.className="hint";info.textContent=[live?j.stage:null,!live?null:j.speed==null?"Rate unknown":fmtBytes(j.speed)+"/s "+j.work_label,j.elapsed_seconds==null?"Not started":Math.round(j.elapsed_seconds)+" s elapsed",!live?null:j.eta_seconds==null?"ETA unknown":"Hash phase ≈ "+Math.ceil(j.eta_seconds)+" s remaining",j.errors?j.errors+" recorded errors":null,j.queue_reason,j.request?"Requested: "+j.request:null,j.local_time?j.local_time+" "+j.timezone:null].filter(Boolean).join(" · ");li.append(info);
      if(j.native_io?.active_native_processes){const io=document.createElement("p");io.className="hint";io.textContent="Live native children: "+j.native_io.active_native_processes+" · kernel read/write counters "+fmtBytes(j.native_io.read_bytes)+" / "+fmtBytes(j.native_io.write_bytes)+" (not USB speed)";li.append(io);}
      const actions=document.createElement("div");actions.className="actions";
      const add=(name,fn)=>{const b=document.createElement("button");b.className="secondary";b.textContent=name;b.onclick=()=>run(fn);actions.append(b);};
      add("View report",()=>j.operation==="import"?openReport(j.id):openArchiveReport(j.id));
      for(const type of ["json","csv","text"]){const a=document.createElement("a");a.href="/api/jobs/"+j.id+"/report?format="+type;a.download="xel-"+j.id+"."+type;a.textContent=type.toUpperCase()+" report";actions.append(a);}
      const action=async a=>{await api("jobs/"+j.id+"/action",{action:a});await refreshJobs();};
      if(j.state==="queued"){add("Move first",()=>action("first"));add("Move last",()=>action("last"));}
      if(["queued","running"].includes(j.state)){
        if(!j.request){add("Pause",()=>action("pause"));add("Cancel",async()=>{if(confirm("Cancel this job? Partial output will be retained."))await action("cancel");});}
      }
      if(j.state==="interrupted"&&["image","import"].includes(j.operation)){
        add("Resume",async()=>{await api(j.operation==="image"?"images/"+j.id+"/resume":"imports/"+j.id+"/resume",{connection:q("import-source").value,...(j.operation==="image"?{retries:Number(q("image-retries").value)}:{})});await refreshJobs();});
      }
      if(["interrupted","failed","cancelled"].includes(j.state)&&["image","import","recovery"].includes(j.operation)){
        add(j.operation==="recovery"?"Restart scan":"Retry in new folder",async()=>{const name=prompt("New destination folder (old output stays untouched)");if(!name)return;await api("jobs/"+j.id+"/retry",{name,connection:q("import-source").value||null});await refreshJobs();});
      }
      li.append(actions);
    }else if(j.operation==="sample"){
      const target=document.createElement("p");target.textContent=[j.root_id,...j.destination].join(" / ");li.append(target);
      const actions=document.createElement("div");actions.className="actions";
      const b=document.createElement("button");b.className="secondary";b.textContent="View setup report";b.onclick=()=>run(()=>openSampleReport(j.id));actions.append(b);
      for(const type of ["json","csv","text"]){const a=document.createElement("a");a.href="/api/jobs/"+j.id+"/report?format="+type;a.download="xel-"+j.id+"."+type;a.textContent=type.toUpperCase()+" report";actions.append(a);}
      li.append(actions);
    }
    if(j.alert&&["failed","interrupted"].includes(j.state))alerts.push([j.operation+" · "+j.alert,j.state]);
    fragment.append(li);
  }
  // Keep existing nodes for unchanged jobs. Polls must preserve keyboard focus.
  let index=0;
  for(const row of [...fragment.children]){
    const old=oldRows.get(row.dataset.jobId);
    if(old){
      oldRows.delete(row.dataset.jobId);
      const oldActions=old.querySelector(".actions"),newActions=row.querySelector(".actions");
      if(oldActions&&newActions&&oldActions.isEqualNode(newActions)){
        newActions.remove();
        if(old.dataset.state!==row.dataset.state||!row.firstChild.isEqualNode(old.firstChild)||row.textContent!==old.textContent.slice(0,-oldActions.textContent.length)){
          while(old.firstChild!==oldActions)old.firstChild.remove();
          old.prepend(...row.childNodes);old.dataset.state=row.dataset.state;
        }
      }else if(!old.isEqualNode(row))old.replaceWith(row);
    }
    const node=old?.isConnected?old:row;
    if(q("jobs").children[index]!==node)q("jobs").insertBefore(node,q("jobs").children[index]||null);
    index++;
  }
  for(const node of oldRows.values())node.remove();
  if(!jobs.length)item(q("jobs"),"No jobs yet. Submitted work will appear here.");
  filterJobs();
  const count=jobs.filter(j=>["running","queued"].includes(j.state)).length;
  q("job-count").textContent=String(count);q("job-count").hidden=!count;
  const refreshed=await api("sources"),currentSources=refreshed.candidate_only?[]:refreshed.sources;
  if(refreshed.candidate_only){const sig=JSON.stringify(refreshed);if(sig!==physicalSignature){physicalSignature=sig;renderPhysical(refreshed);await refreshRegistry();}}
  const previous=selectedDevice(),actual=currentSources.find(d=>d.id===previous?.id);
  if(currentSources.map(d=>d.id).join()!==deviceList.map(d=>d.id).join()){await refreshSources();}
  else {
    deviceList=currentSources;
    if(actual){
      q("device-info").textContent=[actual.model,actual.port,actual.serial||"No serial",fmtBytes(actual.size)+" in volumes",actual.authorization,actual.busy?"Worker active":"Safe to release"].join(" · ");
      q("release").disabled=actual.busy;
      if(previous.authorization!==actual.authorization||previous.busy!==actual.busy){invalidatePreview();renderDevice();}
    }
  }
  homeDrives(currentSources);
  const waiting=currentSources.filter(d=>!["once","remembered"].includes(d.authorization));
  q("alerts").replaceChildren();for(const [msg,state] of alerts.slice(0,8))item(q("alerts"),msg,state);
  for(const d of waiting)item(q("alerts"),d.label+(d.authorization==="blocked"?" · blocked":" · waiting for approval"),d.authorization);
  const scope=await api("performance");renderEffective(scope);
  const setup=await api("setup");
  const free=setup.roots.filter(r=>r.available).map(r=>r.label+": "+fmtBytes(r.usable_bytes)).join("; ");
  for(const r of setup.roots){if(!r.available)item(q("alerts"),r.label+" · storage unavailable","review");else if(r.usable_bytes===0)item(q("alerts"),r.label+" · free-space floor reached","review");}
  if(scope.kernel.memory_used!=null&&scope.kernel.memory_bytes&&scope.kernel.memory_used>=.8*scope.kernel.memory_bytes)item(q("alerts"),"Aggregate memory pressure","review");
  if(!q("alerts").children.length)item(q("alerts"),"No issues to review.");
  fields(q("dashboard-metrics"),[["Running",jobs.filter(j=>j.state==="running").length],["Queued",jobs.filter(j=>j.state==="queued").length],
    ["Observed job work rates",jobs.some(j=>j.speed!=null)?Object.entries(jobs.filter(j=>j.speed!=null).reduce((a,j)=>(a[j.work_label]=(a[j.work_label]||0)+j.speed,a),{})).map(([k,v])=>fmtBytes(v)+"/s "+k).join(" · "):"Unknown"],["Available for jobs",free||"Unavailable"],
    ["Kernel CPU ceiling",scope.kernel.cpu??"Unverified"],["Kernel memory used",fmtBytes(scope.kernel.memory_used)]]);
}
// The server owns the queue. Keep polling independent of the current view.
setInterval(()=>{
  if(loggedIn&&!q("workspace").hidden&&!document.hidden){
    refreshJobs().then(()=>q("connection").hidden=true).catch(()=>q("connection").hidden=false);
  }
},2000);

// Run 3 imaging and detached recovery. No untrusted HTML or device path input.
let currentImage=null, imagePreviewPayload=null, imageEntries=[], selectedRecovery=new Set(), recoveryPage=0;
function fields(el,values){
  el.replaceChildren();
  for(const [label,value] of values){const dt=document.createElement("dt"),dd=document.createElement("dd");dt.textContent=label;dd.textContent=value??"";el.append(dt,dd);}
}
let diskStep=0;
function diskPage(index,focus=true){
  diskStep=index;
  const panels=["disk-source","disk-output","disk-review"];
  panels.forEach((id,n)=>{
    q(id).hidden=index!==n;
    const label=q("image-steps").children[n];
    if(n===index)label.setAttribute("aria-current","step");
    else label.removeAttribute("aria-current");
  });
  if(focus&&pageId==="image-panel"){
    const heading=q(panels[index]).querySelector("h3");
    heading.tabIndex=-1;heading.focus({preventScroll:true});heading.scrollIntoView({block:"nearest"});
  }
}
function diskInventory(d){
  q("image-next").disabled=q("image-preview").disabled;
  q("disk-map").replaceChildren();
  if(!d){diskPage(0,false);return;}
  const title=document.createElement("strong");
  title.textContent=d.label+" · Volumes on this source";
  const list=document.createElement("ul");list.className="checks";
  for(const v of d.volumes)item(list,v.label+" · "+v.filesystem,fmtBytes(v.bytes));
  q("disk-map").append(title,list);
  if(q("image-next").disabled&&diskStep)diskPage(0,false);
}
q("image-next").onclick=()=>diskPage(1);
q("image-back").onclick=()=>diskPage(0);
q("image-edit").onclick=()=>{invalidateImage();diskPage(1);};
function imageBody(){return {connection:q("import-source").value,root:selected,parts:[...parts],name:q("image-name").value,retries:Number(q("image-retries").value),chain:q("image-chain").value||null,...scheduled("image-schedule")};}
function invalidateImage(){
  if(diskStep===2)diskPage(1,false);
  imagePreviewPayload=null;q("image-start").disabled=true;q("image-preflight").replaceChildren();
  q("image-target").textContent="Destination: "+(roots.find(r=>r.id===selected)?.label||"No storage selected")+" / "+[...parts,q("image-name").value||"(new folder)"].join(" / ");
}
for(const id of ["image-name","image-retries","image-chain","image-schedule"])q(id).oninput=invalidateImage;
q("image-preview").onclick=()=>run(async()=>{
  invalidateImage();requireName("image-name");const body=imageBody();const d=await api("images/preflight",body);
  if(JSON.stringify(body)!==JSON.stringify(imageBody()))return;
  q("image-preflight").textContent=fmtBytes(d.size)+" whole disk · "+fmtBytes(d.required_bytes)+" reserved · "+d.sector+" byte sectors · "+d.engine;
  reviewTarget("image-preflight",body);imagePreviewPayload=JSON.stringify(body);q("image-start").disabled=false;
  fields(q("image-choices"),[["Scope","Entire disk, including unallocated sectors"],["Destination",destinationName()+" / "+body.name],["Retry passes",String(body.retries)],["After imaging",q("image-chain").selectedOptions[0].textContent],["Timing",startTime("image-schedule").slice(3)]]);
  diskPage(2);
});
q("image-start").onclick=()=>run(async()=>{
  const body=imageBody();if(imagePreviewPayload!==JSON.stringify(body))throw new Error("Preview changed; review again.");
  invalidateImage();await api("images",body);diskPage(0,false);q("image-name").value="";q("image-schedule").value="";q("image-retries").value="0";q("image-chain").value="";jobSubmitted("Imaging queued. You may close the browser.");await refreshJobs();await refreshSources();await refreshLibrary();
});
let libraryEpoch=0;
async function refreshLibrary(){
  const epoch=++libraryEpoch;
  const result=await api("images?"+new URLSearchParams({q:q("library-query").value}));
  if(epoch!==libraryEpoch)return;
  q("image-library").replaceChildren();
  for(const image of result.images){
    const li=document.createElement("li"),btn=document.createElement("button");
    const name=document.createElement("strong"),detail=document.createElement("span");
    name.textContent=image.label;detail.textContent=image.status+" · "+fmtBytes(image.size);btn.append(icon("disk"),name,detail);btn.className="secondary";btn.onclick=()=>run(()=>openImage(image));
    li.append(btn);q("image-library").append(li);
  }
  if(!result.images.length)item(q("image-library"),q("library-query").value?
    "No matches. Try a different name or clear the search.":"No images yet. Register an existing file below or create a disk image from a sample.");
}
q("search-form").onsubmit=e=>{e.preventDefault();run(refreshLibrary);};
q("library-refresh").onclick=()=>run(refreshLibrary);
const tags=id=>q(id).value.split(",").map(x=>x.trim()).filter(Boolean);
q("register-image").onclick=()=>run(async()=>{
  await api("images/register-job",{root:selected,parts:[...parts],filename:q("register-file").value,label:q("register-label").value,tags:tags("register-tags"),sector:Number(q("register-sector").value)});
  jobSubmitted("Image indexing queued. Review progress in Jobs.");await refreshLibrary();await refreshJobs();
});
function updateResume(){
  q("image-resume").disabled=q("image-compare").disabled||!q("resume-retries").value;
}
q("resume-retries").onchange=updateResume;
let inspectEpoch=0;
async function openImage(i){
  inspectEpoch++;
  if(currentImage?.id!==i.id){
    q("original-actions").open=false;
    q("recovery-name").value="";q("recovery-schedule").value="";q("schedule-box").open=false;q("recover-all").checked=true;
    for(const id of ["sig-pdf","sig-png","free-only"])q(id).checked=true;
  }
  currentImage=i;q("image-detail-panel").hidden=false;q("recovery-controls").hidden=true;imageEntries=[];selectedRecovery.clear();q("recovery-search").value="";q("recovery-mode").value="extract";q("image-title").textContent=i.label+" · "+fmtBytes(i.size)+" · "+i.status;go("image-detail-panel");
  fields(q("image-detail"),[["Name",i.label],["Status",i.status],["Original device",i.original_device||"Unknown"],["Location",[i.root_label,...i.location.slice(1)].join(" / ")],["Engine",i.engine],["Logical size",fmtBytes(i.size)],["Logical sector",i.sector+" bytes"],["SHA-256",i.sha256||"Not saved"],["Protection",i.protection_note],["Chain",i.chain_state||"None"]]);
  q("image-linked-jobs").replaceChildren();
  for(const job of i.recovery_runs){
    const li=document.createElement("li"),b=document.createElement("button");
    b.className="secondary";b.textContent=job.operation+" · "+job.state+" · View report";
    b.onclick=()=>run(()=>openArchiveReport(job.id));li.append(b);q("image-linked-jobs").append(li);
  }
  if(!i.recovery_runs.length)item(q("image-linked-jobs"),"No related jobs");
  q("image-tags").value=i.tags.join(", ");q("image-partitions").replaceChildren();q("image-coverage").replaceChildren();
  if(i.coverage){for(const [label,key] of [["Readable","readable_bytes"],["Unreadable","unreadable_bytes"],["Untried","untried_bytes"]])item(q("image-coverage"),label,fmtBytes(i.coverage[key]));}
  else item(q("image-coverage"),"Registered file: original disk coverage unknown");
  q("image-inspect").disabled=!["complete","registered"].includes(i.status);
  q("image-verify").disabled=!i.sha256||["queued","running"].includes(i.status);
  q("image-stop").hidden=!["queued","running"].includes(i.status);
  q("image-resume").hidden=!i.job||!["interrupted","partial"].includes(i.status);
  q("image-compare").hidden=!i.job||i.status!=="complete";
  const resume=!q("image-resume").hidden;
  q("original-actions").hidden=currentMode!=="demo"||(!resume&&q("image-compare").hidden);
  q("original-label").textContent=resume?"Resume from the original drive":"Compare with the source drive";
  q("original-guide").textContent=resume?"Select the original sample. Check the retry count before resuming.":"This reads the entire sample again. Only compare healthy media.";
  const minimum=i.retry_passes+(i.status==="partial"?1:0);
  q("resume-options").hidden=!resume||minimum>2;
  for(const option of q("resume-retries").options)option.disabled=option.value!==""&&Number(option.value)<minimum;
  q("resume-retries").value=resume&&i.status==="interrupted"?String(i.retry_passes):"";
  if(resume&&minimum>2)q("original-guide").textContent="Retry limit reached. The image is incomplete. Check the coverage report.";
  updateResume();
  q("chain-continue").hidden=!i.chain||i.status!=="complete"||Boolean(i.chain_job);
  if(i.job){
    const r=await api("archive-jobs/"+encodeURIComponent(i.job));
    if(currentImage?.id!==i.id)return;
    for(const range of r.ranges.filter(r=>r.status!=="+"&&r.status!=="?"))item(q("image-coverage"),"Unreadable offset "+range.offset+" · "+fmtBytes(range.bytes),range.attempts+" attempt(s)");
  }
}
async function refreshCurrent(){const result=await api("images");const i=result.images.find(x=>x.id===currentImage?.id);if(i)await openImage(i);await refreshLibrary();}
q("image-close").onclick=()=>{inspectEpoch++;q("image-detail-panel").hidden=true;currentImage=null;go("library-panel",true);};
q("image-stop").onclick=()=>run(async()=>{await api("images/"+currentImage.id+"/stop",{});status("Stop requested");await refreshCurrent();});
q("image-resume").onclick=()=>run(async()=>{
  const retries=Number(q("resume-retries").value);
  if(!confirm("Resume "+currentImage.label+" from "+selectedDevice().label+" with "+retries+" retry passes?"))return;
  await api("images/"+currentImage.id+"/resume",{connection:q("import-source").value,retries});
  jobSubmitted("Resume queued. Review progress in Jobs.");await refreshJobs();
});
q("image-verify").onclick=()=>run(async()=>{await api("images/"+currentImage.id+"/verify-job",{});jobSubmitted("Verification queued. Review checksum and map results in Jobs.");await refreshJobs();});
q("image-compare").onclick=()=>run(async()=>{
  if(!window.confirm("Read all of "+selectedDevice().label+" again to compare with "+currentImage.label+"? Only continue with healthy media."))return;
  const r=await api("images/"+currentImage.id+"/compare",{connection:q("import-source").value,confirmed:true});status(r.matches?"Source comparison matches":"Source comparison mismatch");
});
q("chain-continue").onclick=()=>run(async()=>{await api("images/"+currentImage.id+"/continue-chain",{});await refreshCurrent();});
q("tags-save").onclick=()=>run(async()=>{await api("images/"+currentImage.id+"/tags",{tags:tags("image-tags")});await refreshCurrent();});
q("image-inspect").onclick=()=>run(async()=>{
  const epoch=++inspectEpoch,id=currentImage.id;
  const r=await api("images/"+id+"/inspect");if(epoch!==inspectEpoch||currentImage?.id!==id)return;
  q("image-partitions").replaceChildren();
  for(const p of r.partitions)item(q("image-partitions"),"Partition "+p.id+" · "+fmtBytes(p.bytes),p.status);
  item(q("image-partitions"),r.note);
  if(!r.supported){q("recovery-controls").hidden=true;return;}
  imageEntries=r.entries;selectedRecovery.clear();resetResults();for(const opt of q("recovery-mode").options)opt.disabled=!r.modes.includes(opt.value);if(q("recovery-mode").selectedOptions[0].disabled)q("recovery-mode").value=r.modes[0];q("recovery-controls").hidden=false;renderRecovery();q("found-heading").focus();
});
let resultView="path",resultFolder=[],resultType="",listed=[],inspected=null;
function fileGroup(entry){
  if(entry.kind==="dir")return "Folders";
  const ext=entry.path.at(-1).split(".").at(-1).toLowerCase();
  for(const [name,extensions] of [
    ["Pictures","jpg jpeg png gif bmp heic tiff tif raw webp svg"],
    ["Documents","pdf doc docx odt txt rtf ppt pptx xls xlsx csv md"],
    ["Video","mov avi mp4 mkv webm mpeg mpg"],
    ["Audio","mp3 wav aac flac m4a ogg"],
    ["Archives","zip rar tar gz 7z bz2 xz"]
  ])if(extensions.split(" ").includes(ext))return name;
  return "Other files";
}
function isFiltered(){
  return !!(q("recovery-search").value.trim()||resultFolder.length||resultType);
}
function resetResults(view="path",clearSearch=true){
  resultView=view;resultFolder=[];resultType="";recoveryPage=0;inspected=null;
  if(clearSearch)q("recovery-search").value="";
}
function inspectEntry(entry){
  inspected=entry;
  q("file-details").replaceChildren();
  q("file-guide").textContent=entry?"Metadata only. File contents stay closed.":"Choose a name to inspect its location and size.";
  for(const btn of q("recovery-entries").querySelectorAll("button"))btn.setAttribute("aria-pressed",String(btn.dataset.id===entry?.id));
  if(!entry)return;
  const props=[["Name",entry.path.at(-1)],["Location",entry.path.slice(0,-1).join(" / ")||"Image root"],
    ["Type",fileGroup(entry)],["Status",entry.deleted?"Deleted entry":"Existing entry"]];
  if(entry.kind!=="dir")props.push(["Size",fmtBytes(entry.bytes)]);
  if(entry.note)props.push(["Notes",entry.note]);
  fields(q("file-details"),props);
}
function groupResults(items){
  const groups=q("result-groups");groups.replaceChildren();
  const byType=resultView==="type";
  q("by-type").setAttribute("aria-pressed",String(byType));
  q("by-path").setAttribute("aria-pressed",String(!byType));
  function link(name,selected,change,art){
    const button=actionButton(name,()=>{change();recoveryPage=0;renderRecovery();},art);
    button.setAttribute("aria-pressed",String(selected));groups.append(button);
  }
  link((byType?"All types":"All paths")+" ("+items.length+")",!resultType&&!resultFolder.length,()=>{resultType="";resultFolder=[];});
  if(byType){
    const types=new Map();
    for(const entry of items){const group=fileGroup(entry);types.set(group,(types.get(group)||0)+1);}
    for(const [name,n] of [...types].sort())link(name+" ("+n+")",resultType===name,()=>{resultType=name;});
    return resultType?items.filter(e=>fileGroup(e)===resultType):items;
  }
  const depth=resultFolder.length;
  const nested=items.filter(e=>depth===0||(e.path.length>depth&&resultFolder.every((part,i)=>e.path[i]===part)));
  if(depth)link("Up one level",false,()=>{resultFolder.pop();});
  const folders=new Set();
  for(const e of nested)if(e.path.length>depth+1||e.kind==="dir")folders.add(e.path[depth]);
  for(const name of [...folders].sort())link(name,false,()=>{resultFolder.push(name);},"folder");
  return nested;
}
function renderRecovery(){
  const list=q("recovery-entries"),mode=q("recovery-mode").value;
  list.replaceChildren();q("found").hidden=mode==="deep";q("signature-controls").hidden=mode!=="deep";
  if(mode==="deep"){scopeSummary();return;}
  const term=q("recovery-search").value.trim().toLocaleLowerCase();
  const candidates=imageEntries.filter(e=>e.deleted===(mode==="metadata"));
  const matches=groupResults(candidates).filter(e=>e.path.join(" / ").toLocaleLowerCase().includes(term));
  const order=q("result-sort").value;
  if(order==="size")matches.sort((a,b)=>b.bytes-a.bytes);
  else if(order==="name")matches.sort((a,b)=>a.path.at(-1).localeCompare(b.path.at(-1)));
  else matches.sort((a,b)=>a.path.join("/").localeCompare(b.path.join("/")));
  q("result-title").textContent=resultType||resultFolder.join(" / ")||(mode==="metadata"?"Deleted entries":"Existing entries");
  if(!matches.length)item(list,"No matching paths. Reset filters or change the recovery method.");
  const pages=Math.max(1,Math.ceil(matches.length/100));
  recoveryPage=Math.min(recoveryPage,pages-1);
  q("recovery-page").hidden=pages===1;
  q("recovery-page-label").textContent=(pages>1?"Page "+(recoveryPage+1)+" of "+pages+" · ":"")+matches.length+" of "+candidates.length;
  q("recovery-prev").disabled=recoveryPage===0;q("recovery-next").disabled=recoveryPage>=pages-1;
  listed=matches.slice(recoveryPage*100,(recoveryPage+1)*100);
  q("select-shown").disabled=!listed.some(e=>e.kind!=="dir");
  for(const e of listed){
    const li=document.createElement("li"),cb=document.createElement("input"),size=document.createElement("small");
    cb.type="checkbox";cb.checked=q("recover-all").checked||selectedRecovery.has(e.id);cb.disabled=q("recover-all").checked;
    cb.setAttribute("aria-label","Select "+e.path.join(" / "));
    cb.onchange=()=>{if(cb.checked)selectedRecovery.add(e.id);else selectedRecovery.delete(e.id);inspectEntry(e);scopeSummary();};
    const detail=actionButton(e.path.join(" / "),()=>inspectEntry(e),e.kind==="dir"?"folder":"file");
    detail.dataset.id=e.id;size.textContent=e.kind==="dir"?"Folder":fmtBytes(e.bytes);
    li.append(cb,detail,size);list.append(li);
  }
  inspectEntry(listed.includes(inspected)?inspected:listed[0]);scopeSummary();
}
q("by-path").onclick=()=>{resetResults("path",false);renderRecovery();};
q("by-type").onclick=()=>{resetResults("type",false);renderRecovery();};
q("clear-filters").onclick=()=>{resetResults(resultView);renderRecovery();};
q("result-sort").onchange=()=>{recoveryPage=0;renderRecovery();};
q("select-shown").onclick=()=>{
  selectedRecovery=new Set(listed.filter(e=>e.kind!=="dir").map(e=>e.id));
  q("recover-all").checked=false;renderRecovery();
};
q("clear-choice").onclick=()=>{selectedRecovery.clear();q("recover-all").checked=false;renderRecovery();};
q("recovery-prev").onclick=()=>{recoveryPage--;renderRecovery();};
q("recovery-next").onclick=()=>{recoveryPage++;renderRecovery();};
q("recover-all").onchange=()=>{selectedRecovery.clear();renderRecovery();};
q("recovery-search").oninput=()=>{recoveryPage=0;renderRecovery();};
q("recovery-mode").onchange=()=>{selectedRecovery.clear();resetResults();renderRecovery();};
q("recover-start").onclick=()=>run(async()=>{
  const mode=q("recovery-mode").value;const types=["pdf","png"].filter(x=>q("sig-"+x).checked);
  requireName("recovery-name");
  if(mode!=="deep"&&q("recover-all").checked&&isFiltered()&&!confirm("Recover ALL entries, including those hidden by search or filters? Cancel to select specific paths."))return;
  if(mode==="deep"&&!types.length)throw new Error("Select at least one signature type");
  await api("images/"+currentImage.id+"/recover",{root:selected,parts:[...parts],name:q("recovery-name").value,mode,selection:mode==="deep"||q("recover-all").checked?null:[...selectedRecovery],types,free_only:q("free-only").checked,...scheduled("recovery-schedule")});
  jobSubmitted("Recovery queued. Original USB is not required.");await refreshJobs();
});
async function openArchiveReport(j){
  const r=await api("archive-jobs/"+j);q("archive-report-panel").hidden=false;
  fields(q("archive-report"),[["State",r.state],["Operation",r.operation],["Details",r.detail],["Output",r.destination.join(" / ")],["Image",r.image.label],["Image checksum",r.image.sha256||"Not saved"],["Chain",r.image.chain_state||"None"]]);
  q("archive-entries").replaceChildren();
  for(const e of r.entries)item(q("archive-entries"),e.path.join(" / ")+(e.note?" · "+e.note:""),e.sha256||e.kind);
  for(const range of r.ranges.filter(r=>r.status!=="+"&&r.status!=="?"))item(q("archive-entries"),"Unreadable offset "+range.offset,fmtBytes(range.bytes));
  go("archive-report-panel");
}
q("archive-report-close").onclick=()=>{q("archive-report-panel").hidden=true;go("history-panel",true);};
const zone=Intl.DateTimeFormat().resolvedOptions().timeZone;
for(const el of document.querySelectorAll(".schedule-zone"))el.textContent="Timezone: "+zone+". Blank starts now. Missed starts after restart require review.";
function scheduled(id){
  const value=q(id).value;
  if(!value)return {};
  const date=new Date(value),offset=-date.getTimezoneOffset(),sign=offset>=0?"+":"-",abs=Math.abs(offset);
  return {local_time:value+sign+String(Math.floor(abs/60)).padStart(2,"0")+":"+String(abs%60).padStart(2,"0"),timezone:zone};
}
let profileStatus=null;
function renderEffective(s){
  const last=profileStatus;profileStatus=s;
  const cpuDelta=last&&s.kernel.cpu_usage_usec!=null&&last.kernel.cpu_usage_usec!=null&&last.sampleAt?Math.max(0,(s.kernel.cpu_usage_usec-last.kernel.cpu_usage_usec)/((Date.now()-last.sampleAt)*1000)):null;
  s.sampleAt=Date.now();
  fields(q("effective-limits"),[["Requested",s.requested.cpu+" CPU / "+s.requested.ram_gib+" GiB"],["Observed hard CPU cap",s.kernel.cpu??"Unavailable"],["Observed hard RAM cap",fmtBytes(s.kernel.memory_bytes)],["Aggregate CPU usage",cpuDelta==null?"Unknown":cpuDelta.toFixed(2)+" CPU equivalents"],["Aggregate RAM usage",fmtBytes(s.kernel.memory_used)],["Kernel storage I/O totals",s.kernel.io_bytes?fmtBytes(s.kernel.io_bytes.rbytes)+" read / "+fmtBytes(s.kernel.io_bytes.wbytes)+" written":"Unavailable"],["Memory pressure events",s.kernel.memory_events?.oom==null?"Unknown":String(s.kernel.memory_events.oom)+" OOM events"],["Admission slots",s.effective_slots+(s.slot_change_pending?" (draining active jobs)":"")],["Copy rate",s.requested.rate_mib==null?"Unlimited":s.requested.rate_mib+" MiB/s"]]);
  q("limit-note").textContent=s.note+" "+s.rate_scope;
}
async function loadPerformance(){
  const s=await api("performance");renderEffective(s);
  for(const o of q("profile").options){if(s.profiles[o.value]){o.disabled=!s.profiles[o.value].available;o.textContent=o.value+(o.disabled?" (over budget)":"");}}
  const p=s.requested;q("profile").value=p.profile;q("cpu").value=p.cpu;q("ram").value=p.ram_gib;q("slots").value=p.slots;q("priority").value=p.priority;q("rate").value=p.rate_mib??"";
  q("cpu").max=s.maximum.cpu;q("ram").max=s.maximum.ram_gib;profileChanged();
}
function profileChanged(){const name=q("profile").value,p=profileStatus?.profiles[name];if(p){q("cpu").value=p.cpu;q("ram").value=p.ram_gib;q("slots").value=p.slots;}for(const id of ["cpu","ram","slots"])q(id).readOnly=name!=="Custom";}
q("profile").onchange=profileChanged;
q("performance-form").onsubmit=e=>{e.preventDefault();run(async()=>{const s=await api("performance",{profile:q("profile").value,cpu:Number(q("cpu").value),ram_gib:Number(q("ram").value),slots:Number(q("slots").value),priority:q("priority").value,rate_mib:q("rate").value?Number(q("rate").value):null});renderEffective(s);status("Performance settings saved. "+s.note);await refreshJobs();});};
let setupSteps=[],setupIndex=0;
function renderSetupGuide(){
  if(!setupSteps.length)return;
  setupIndex=Math.min(setupIndex,setupSteps.length-1);
  q("setup-steps").replaceChildren();
  setupSteps.forEach((step,index)=>{
    const li=document.createElement("li"),button=actionButton(step.title,()=>{setupIndex=index;renderSetupGuide();});
    if(index===setupIndex)button.setAttribute("aria-current","step");
    const state=document.createElement("span");state.className="status";state.textContent=step.status;
    li.append(button,state);q("setup-steps").append(li);
  });
  const step=setupSteps[setupIndex];
  q("setup-progress").textContent="Check "+(setupIndex+1)+" of "+setupSteps.length;
  q("setup-title").textContent=step.title;q("setup-state").textContent=step.status;
  q("setup-detail").textContent=step.detail;q("setup-action").href="#"+step.link;
  q("setup-back").disabled=setupIndex===0;q("setup-next").disabled=setupIndex===setupSteps.length-1;
}
q("setup-back").onclick=()=>{setupIndex--;renderSetupGuide();};
q("setup-next").onclick=()=>{setupIndex++;renderSetupGuide();};
q("setup-refresh").onclick=()=>run(refreshDiagnostics);
async function refreshDiagnostics(){
  const data=await api("diagnostics");
  const activation=data.activation;
  setupSteps=data.setup_steps;renderSetupGuide();
  q("activation-request").checked=activation.requested;
  q("activation-status").textContent=activation.state+" · "+activation.note;
  q("activation-checks").replaceChildren();
  for(const check of activation.checks)item(q("activation-checks"),check.detail,check.passed?"Verified":"Not qualified");
  fields(q("diagnostics-summary"),[["Version",data.version],["Method",data.mode],["Authorized destinations",data.destinations.authorized],
    ["Available destinations",data.destinations.available],["Pending review",data.destinations.pending_review],
    ["Source approvals pending review",data.source_approvals_pending_review],
    ["Approved physical ports",data.source_access.physical_approved_ports],["Physical read-only proof",data.source_access.physical_protection],
    ["Lowest usable destination capacity",fmtBytes(data.destinations.lowest_usable_bytes)],["Private state",data.state_storage.private?"Yes":"Review"],["State free space",fmtBytes(data.state_storage.free_bytes)],["CPU requested / kernel",(data.resources.requested_cpu+" / "+(data.resources.observed_cpu??"Unbounded"))],["RAM kernel ceiling",fmtBytes(data.resources.observed_memory_bytes)]]);
  q("diagnostics-tools").replaceChildren();
  for(const [tool,present] of Object.entries(data.dependencies))item(q("diagnostics-tools"),tool,present?((data.dependency_versions[tool]||"Version not recorded")+" · "+data.tool_integrity[tool]):"Unavailable");
  const target=data.target_qualification;
  q("target-decision").textContent=target.decision==="NO-GO"?"Not approved for original drives":target.decision;
  q("target-note").textContent=target.note;
  fields(q("target-methods"),Object.entries(target.methods));
  q("target-checks").replaceChildren();
  for(const check of target.checks)item(q("target-checks"),check.id+" · "+check.title,check.status);
  q("diagnostics-issues").replaceChildren();
  for(const issue of data.issues)item(q("diagnostics-issues"),issue.code+" · "+issue.remedy);
}
q("activation-save").onclick=()=>run(async()=>{
  await api("activation",{requested:q("activation-request").checked});
  await refreshDiagnostics();
  status("Activation preference saved; live USB remains blocked until qualified.");
});
q("diagnostics-refresh").onclick=()=>run(refreshDiagnostics);
async function refresh(){
  try{
    const setup=await api("setup");
    loggedIn=true;
    currentMode=setup.mode;
    renderSetup(setup);
    q("registry-panel").hidden=q("devices-nav").hidden=currentMode==="D+";
    q("physical-inventory").hidden=currentMode!=="C";
    for(const id of ["import-nav","imaging-nav","import-panel","image-panel"])q(id).hidden=!setup.synthetic_test;
    q("library-panel").hidden=false;
    q("native-source").hidden=!setup.native_sample;
    if(setup.synthetic_test){
      await refreshSources();
      q("floor").value=setup.minimum_free_bytes/2**30;
    }else if(currentMode==="C")await refreshPhysical(true);
    await folders();
    await Promise.all([refreshAccess(),refreshJobs(),loadPerformance(),refreshDiagnostics()]);
    q("workspace").hidden=false;
    enableWorkspace(setup);
  }catch(error){
    if(!loggedIn)q("login-panel").hidden=false;
    else if(!ready)showSetupError();
    throw error;
  }
}

async function refreshAccess(){
  const data=await api("destination-access");
  q("access-role").textContent=data.role==="administrator"?"Local administrator · registered roots only":"Operator · requests require independent administrator review";
  q("access-requests").replaceChildren();
  for(const entry of data.requests)item(q("access-requests"),entry.requested+(entry.root?" → "+entry.root:""),entry.status);
  if(!data.requests.length)item(q("access-requests"),"No destination requests.");
  q("access-review").hidden=data.role!=="administrator";
  q("access-pending").replaceChildren();q("access-grants").replaceChildren();
  for(const entry of data.pending){
    const li=document.createElement("li"),title=document.createElement("p");li.className="access-review-card";title.textContent=entry.username+": "+entry.requested;li.append(title);
    const label=document.createElement("label");label.textContent="Approve entire registered root";
    const select=document.createElement("select"),blank=document.createElement("option");blank.value="";blank.textContent="Select a root";select.append(blank);
    for(const root of data.registered_roots){const option=document.createElement("option");option.value=root.id;option.textContent=root.label+" · "+root.path;select.append(option);}
    label.append(select);li.append(label);
    const actions=document.createElement("div");actions.className="actions";
    const approve=document.createElement("button"),deny=document.createElement("button");approve.className="secondary";deny.className="secondary";approve.textContent="Approve";deny.textContent="Deny";approve.disabled=true;
    select.onchange=()=>{approve.disabled=!select.value;};
    approve.onclick=()=>run(async()=>{await api("destination-access/review",{request_id:entry.id,decision:"approve",root:select.value});await refreshAccess();status("Registered destination granted");});
    deny.onclick=()=>run(async()=>{await api("destination-access/review",{request_id:entry.id,decision:"deny"});await refreshAccess();status("Request denied");});
    actions.append(approve,deny);li.append(actions);q("access-pending").append(li);
  }
  if(!data.pending.length)item(q("access-pending"),"No requests from other operators.");
  for(const grant of data.grants){
    const li=document.createElement("li"),span=document.createElement("span"),button=document.createElement("button");
    span.textContent=grant.username+" · "+grant.label;button.textContent="Revoke grant";button.className="secondary";
    button.onclick=()=>run(async()=>{if(!window.confirm("Revoke this operator’s destination access? Active work will stop when revalidated."))return;await api("destination-access/revoke",{user_id:grant.user_id,root:grant.root_id});await refreshAccess();status("Destination grant revoked");});
    li.append(span,button);q("access-grants").append(li);
  }
  if(!data.grants.length)item(q("access-grants"),"No other operators have destination grants.");
}
q("native-source").onclick=()=>run(async()=>{
  const result=await api("demo/native-source",{});await refreshSources();q("import-source").value=result.connection;
  inventoryRows=[];selectedPaths.clear();renderSelection();renderDevice();invalidatePreview();status("Real filesystem sample loaded. Approve access and preview the copy.");
});

// Fixed local artwork. Device labels, filenames and server messages are always text.
const paths={
  home:"M3 10 12 3l9 7v11h-7v-7h-4v7H3Z",
  drive:"M3 14 6 4h12l3 10v6H3ZM3 14h18M7 17h1m3 0h1",
  folder:"M3 6V4h7l3 3h8v13H3ZM3 10h18",
  copy:"M9 3h11v13h-4M5 8h10v13H5ZM8 14h4m-2-2 2 2-2 2",
  disk:"M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0M6 12a6 6 0 0 1 6-6m0 12a6 6 0 0 0 6-6",
  recover:"M3 5v6h6M3 11a9 9 0 1 1 2 7m7-11v5l3 2",
  jobs:"m3 6 2 2 3-4m3 2h10M3 13l2 2 3-4m3 2h10M4 20h3m4 0h10",
  settings:"M3 6h4m4 0h10M3 12h11m4 0h3M3 18h4m4 0h10M7 4h4v4H7ZM14 10h4v4h-4ZM7 16h4v4H7Z",
  pulse:"M2 12h5l3-9 4 18 3-9h5",
  lock:"M5 10h14v11H5ZM8 10V7a4 4 0 0 1 8 0v3m-4 4v3",
  refresh:"M4 4v6h6M4 10a8 8 0 0 1 15-2m1 12v-6h-6m6 0a8 8 0 0 1-15 2",
  file:"M5 3h9l5 5v13H5Zm9 0v6h5M9 13h6m-6 4h4",
};
function icon(name){
  const ns="http://www.w3.org/2000/svg",svg=document.createElementNS(ns,"svg"),p=document.createElementNS(ns,"path");
  svg.setAttribute("viewBox","0 0 24 24");svg.setAttribute("aria-hidden","true");p.setAttribute("d",paths[name]);svg.append(p);return svg;
}
document.querySelectorAll("[data-icon]").forEach(el=>el.prepend(icon(el.dataset.icon)));
const views={
  dashboard:["Overview"],"registry-panel":["Devices"],destinations:["Folders"],
  "import-panel":["Import files"],"image-panel":["Create disk image"],"library-panel":["Images & recovery"],
  "image-detail-panel":["Image details","library-panel"],"history-panel":["Jobs"],
  "report-panel":["Import report","history-panel"],"archive-report-panel":["Archive report","history-panel"],
  "settings-panel":["Settings"],"activation-panel":["USB protection","settings-panel"],
  "setup-panel":["Setup guide"],"diagnostics-panel":["Diagnostics"],"checks-panel":["System checks","diagnostics-panel"],
  "sample-panel":["Test import","diagnostics-panel"]
};
let pageId="",returnTo=null,ready=false;
const narrow=matchMedia("(max-width: 760px)");
function menu(open){
  q("sections").hidden=narrow.matches&&!open;
  document.querySelector(".layout").inert=narrow.matches&&open;
  q("menu").setAttribute("aria-expanded",String(!q("sections").hidden));
}
function layoutMenu(){q("menu").hidden=!ready||!narrow.matches;menu(false);}
narrow.addEventListener("change",layoutMenu);
q("menu").onclick=()=>{menu(q("sections").hidden);if(!q("sections").hidden)q("sections").querySelector('[aria-current="page"]').focus();};
document.addEventListener("keydown",e=>{
  if(e.key==="Escape"&&narrow.matches&&!q("sections").hidden){menu(false);q("menu").focus();}
});
function showPage(id,focus=true){
  if(!ready)return;
  if(!Object.hasOwn(views,id)||q(id).hidden)id="dashboard";
  const [title,parent]=views[id],active=parent||id;
  if(id!=="history-panel")q("job-notice").hidden=true;
  pageId=id;layoutMenu();q("return-image").hidden=!currentImage;
  for(const key of Object.keys(views)){
    const group=views[key][1]||key;
    const together=["settings-panel","diagnostics-panel"].includes(active)&&group===active;
    q(key).classList.toggle("offstage",key!==id&&!together);
  }
  for(const a of q("sections").querySelectorAll("a")){
    if(a.hash==="#"+active)a.setAttribute("aria-current","page");
    else a.removeAttribute("aria-current");
  }
  q("page-location").textContent=title;q("page-location").hidden=false;
  document.title=title+" · Xel USB Importer";
  const slot={"image-panel":"image-slot","import-panel":"import-slot","image-detail-panel":"original-slot"}[id];
  if(slot){
    q(slot).prepend(q("source-picker"));
    renderDevice();
  }
  if(id==="library-panel")run(refreshLibrary);
  if(id==="setup-panel")run(refreshDiagnostics);
  if(id!=="destinations")returnTo=null;
  q("return-folder").hidden=!returnTo;
  if(focus){
    const heading=q(id).querySelector("h1,h2");heading.tabIndex=-1;heading.focus({preventScroll:true});
    if(parent===active&&["checks-panel","sample-panel","activation-panel"].includes(id))heading.scrollIntoView();
    else window.scrollTo(0,0);
  }
}
function go(id,replace=false){
  if(!ready)return;
  if(location.hash!=="#"+id)history[replace?"replaceState":"pushState"](null,"","#"+id);
  showPage(id);
}
window.addEventListener("hashchange",()=>{if(location.hash!=="#main-content")showPage(location.hash.slice(1));});
q("workspace").addEventListener("click",e=>{
  const a=e.target.closest('a[href^="#"]');
  if(!a||e.ctrlKey||e.metaKey||e.shiftKey||e.altKey)return;
  e.preventDefault();status("");go(a.hash.slice(1));
});
for(const button of document.querySelectorAll(".choose-folder"))button.onclick=()=>{
  returnTo={id:pageId,button};go("destinations");
};
q("return-folder").onclick=()=>{
  const back=returnTo;if(!back)return;go(back.id,true);back.button.focus();
};
function destinationName(){
  return [roots.find(r=>r.id===selected)?.label||"No storage selected",...parts].join(" / ");
}
function updateLocations(){
  for(const el of document.querySelectorAll(".chosen-path"))el.textContent=destinationName();
  q("return-folder").disabled=!roots.some(r=>r.id===selected&&r.available);
  scopeSummary();
}
function homeDrives(list){
  const container=q("home-drives");
  const sig=JSON.stringify(list.map(d=>[d.id,d.label,d.size,d.authorization,d.busy,d.port]));
  if(container.dataset.state===sig)return;
  container.dataset.state=sig;container.replaceChildren();
  if(!list.length){item(container,currentMode==="C"?"Open Devices to review discovery and protection.":"No sample drives connected.");return;}
  for(const d of list){
    const li=document.createElement("li"),label=document.createElement("strong"),sub=document.createElement("small"),meta=document.createElement("div");
    label.textContent=d.label;sub.textContent=d.port+" · "+fmtBytes(d.size)+" in volumes";
    meta.append(label,sub);li.append(icon("drive"),meta);
    const permission=document.createElement("span");
    permission.textContent=d.busy?"In use":({once:"Allowed once",remembered:"Approved",blocked:"Blocked"})[d.authorization]||"Needs approval";
    permission.className="permission";li.append(permission);
    const b=document.createElement("button");b.className="secondary";b.textContent="Import files";
    b.setAttribute("aria-label","Import files from "+d.label);
    b.onclick=()=>{q("import-source").value=d.id;q("import-source").onchange();go("import-panel");};
    li.append(b);container.append(li);
  }
}
function showSetupError(){
  q("workspace").hidden=true;
  q("load-failed").hidden=false;
}
q("try-again").onclick=()=>location.reload();
function enableWorkspace(setup){
  q("home-import").hidden=q("home-image").hidden=!setup.synthetic_test;
  q("home-devices").closest(".panel").hidden=setup.mode==="D+";
  q("drive-heading").textContent=setup.synthetic_test?"Sample drives":"Device access";
  q("dashboard-description").textContent=setup.synthetic_test?"Use a sample drive or open a saved image.":"Open an authorized saved image to browse or recover files.";
  const first=!ready;ready=true;
  showPage(first?location.hash.slice(1):pageId,first);
}
function jobSubmitted(message){
  q("job-filter").value="all";filterJobs();go("history-panel");
  q("job-notice").hidden=false;q("job-notice").textContent=message;

}
function filterJobs(){
  const filter=q("job-filter").value;
  let visible=0;
  for(const row of q("jobs").children){
    const s=row.dataset.state;
    row.hidden=filter!=="all"&&!(filter==="active"?["running","queued"].includes(s):filter==="attention"?["interrupted","failed"].includes(s):filter===s);
    if(!row.hidden)visible++;
  }
  q("empty-filter").hidden=visible>0;
}
q("job-filter").onchange=filterJobs;
q("return-image").onclick=()=>go("image-detail-panel");
function scopeSummary(){
  const mode=q("recovery-mode").value,all=q("recover-all").checked;
  const count=imageEntries.filter(e=>e.deleted===(mode==="metadata")).length;
  const term=isFiltered();
  const types=["pdf","png"].filter(t=>q("sig-"+t).checked).map(t=>t.toUpperCase());
  const scope=mode==="deep"?(types.length?"Scan for "+types.join(", ")+(q("free-only").checked?" in free space":" on the whole image"):"Choose a file type") :
    all?"All "+count+(count===1?" entry":" entries")+(term?", including any hidden by search or filters":""):selectedRecovery.size+(selectedRecovery.size===1?" selected path":" selected paths")+", including folder contents";
  const hidden=all||mode==="deep"?0:[...selectedRecovery].filter(id=>!listed.some(e=>id===e.id)).length;
  q("recovery-scope").textContent=scope+(hidden?" ("+hidden+" outside this page)":"")+" → "+destinationName()+" / "+(q("recovery-name").value||"(new folder)")+startTime("recovery-schedule");
  q("recovery-scope").classList.toggle("caution",mode!=="deep"&&all&&!!term);
  q("recover-start").disabled=mode==="deep"?!types.length:(all?!count:!selectedRecovery.size);
}
for(const id of ["sig-pdf","sig-png","free-only","recovery-name","recovery-schedule"])q(id).addEventListener("input",scopeSummary);
function requireName(id){
  const input=q(id);
  if(input.value.trim())return;
  input.setAttribute("aria-invalid","true");input.setAttribute("aria-describedby","message");input.focus();
  input.addEventListener("input",()=>{input.removeAttribute("aria-invalid");input.removeAttribute("aria-describedby");status("");},{once:true});
  throw new Error("Enter a new destination folder name.");
}
function startTime(id){
  const value=q(id).value;
  return value?" · Scheduled for "+value.replace("T"," ")+" ("+zone+")":" · Start now";
}
function reviewTarget(id,body){
  const line=document.createElement("p");line.className="review-line";
  line.textContent=(selectedDevice()?.label||"Source")+" → "+destinationName()+" / "+body.name+startTime(id==="preflight"?"import-schedule":"image-schedule");
  q(id).prepend(line);
}

// Guard repeated submissions without overriding disabled safety states.
for(const id of ["start","image-start","recover-start","register-image","image-verify","image-resume","image-compare","preview","image-preview","image-inspect","sample","inventory"]){
  const button=q(id),handler=button.onclick;
  button.onclick=async event=>{
    if(button.hasAttribute("aria-busy"))return;
    button.setAttribute("aria-busy","true");
    try{await handler(event);}finally{button.removeAttribute("aria-busy");}
  };
}
run(refresh);
