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
  publicationSamples.clear();inventoryRequest++;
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
let currentMode="demo",reviewedPhysical=false,physicalSignature="",deviceList=[],inventoryRows=[],selectedPaths=new Map(),preflightPayload=null,importPlan=null,currentReport=null,loggedIn=false,sourceDecisionPending=false;
const fmtBytes=n=>n===null||n===undefined?"Unknown":n<1024?n+" B":n<2**20?(n/1024).toFixed(1)+" KiB":n<2**30?(n/2**20).toFixed(2)+" MiB":(n/2**30).toFixed(2)+" GiB";
let importPreviewEpoch=0,imagePreviewEpoch=0;
function invalidatePreview(){importPreviewEpoch++;preflightPayload=null;importPlan=null;q("start").disabled=true;q("preflight").replaceChildren();}
function targetText(){
  q("import-target").textContent="Destination: "+(roots.find(r=>r.id===selected)?.label||"No storage selected")+" / "+[...parts,q("import-name").value||"(new folder)"].join(" / ");
  invalidatePreview();invalidateImage();
}
function driveLabel(label,port){
  return [label||"Saved image",port].filter(Boolean).join(" · ");
}
function selectedDevice(){return deviceList.find(d=>d.id===q("import-source").value);}
function sourceScopeChanged(prior,current){
  return prior?.id!==current?.id||prior?.authorization!==current?.authorization||
         prior?.automatic_continuation!==current?.automatic_continuation||
         prior?.reviewed_c_import!==current?.reviewed_c_import||prior?.reviewed_folder!==current?.reviewed_folder;
}
function renderDevice(){
  const d=selectedDevice();
  q("volumes").replaceChildren();
  q("device-info").textContent=d?[d.model,d.port,d.native_sample?"Read-only sealed image":(d.serial||"No serial"),fmtBytes(d.size)+" in volumes",({once:"Allowed once",remembered:"Approved",ask:"Needs approval",blocked:"Blocked"})[d.authorization]||d.authorization,(d.reviewed_c_imaging_pending?"Pending independent resume intent":(d.reviewed_c_import||d.reviewed_c_imaging)?"Disposable reviewed source":d.busy?"Worker active":"Safe to release sample")].join(" · "):reviewedPhysical?"No reviewed source":"No connected samples";
  const allowed=d&&["once","remembered"].includes(d.authorization);
  const folder=q("import-name");
  if(d?.reviewed_c_import||folder.readOnly){
    const approved=allowed&&d?.reviewed_c_import?d.reviewed_folder||"":"";
    folder.readOnly=!!d?.reviewed_c_import;
    if(folder.value!==approved){folder.value=approved;targetText();}
  }
  const readReady=allowed&&!sourceDecisionPending;
  q("once").hidden=!!allowed||!!d?.automatic_continuation||d?.authorization==="blocked";
  q("remember").hidden=q("once").hidden||reviewedPhysical;
  for(const id of ["release","reconnect-a","reconnect-b"])q(id).hidden=reviewedPhysical;
  q("unblock").hidden=d?.authorization!=="blocked";
  q("approval-hint").textContent=sourceDecisionPending?"Updating source permission…":d?.automatic_continuation?"Continuing the original import automatically. Follow progress in Transfers.":d?.reviewed_c_import?(allowed?"Choose the approved destination. The import folder is filled in when you have access.":"Choose Allow once. An interrupted file import can continue automatically when the same drive returns."):!d?"Connect a source under Device controls.":d.authorization==="blocked"?"Unblock this sample to request access.":d.native_sample&&pageId!=="import-panel"?"This sample supports file import only. Choose a whole-disk sample.":allowed?"Read access approved.":"Choose Allow once to read this sample for one job.";
  for(const id of ["import-source","refresh-sources","reconnect-a","reconnect-b","native-source"])q(id).disabled=sourceDecisionPending;
  q("once").disabled=sourceDecisionPending||!d||d.authorization==="blocked";
  q("remember").disabled=sourceDecisionPending||!d||!d.recognition_reliable||d.authorization==="blocked";
  q("block").disabled=sourceDecisionPending||!d||d.authorization==="blocked";
  q("unblock").disabled=sourceDecisionPending||!d||d.authorization!=="blocked";
  q("revoke").disabled=sourceDecisionPending||!d;
  q("release").disabled=sourceDecisionPending||!d||d.busy;
  q("inventory").disabled=q("preview").disabled=!readReady||(reviewedPhysical&&!d?.reviewed_folder);
  q("scan-connected").hidden=q("connected-hint").hidden=!d?.direct_scan;
  q("scan-connected").disabled=!readReady||!d?.reviewed_folder;
  q("image-preview").disabled=!readReady||!!d?.native_sample||(reviewedPhysical&&!d?.reviewed_c_imaging);
  const review=reviewedPhysical&&d?.reviewed_c_imaging;
  q("image-retries").disabled=!!review;
  if(review)q("image-retries").value=String(d.reviewed_retry_budget??0);
  q("image-schedule").disabled=!!review;
  if(review)q("image-schedule").value="";
  q("image-chain").disabled=!!review&&!!d.reviewed_capture_domain;
  const deep=q("image-chain").querySelector?.('option[value="deep"]');
  if(deep)deep.disabled=!!review;
  if(q("image-chain").disabled||review&&q("image-chain").value==="deep")q("image-chain").value="";
  diskInventory(d);
  q("image-compare").disabled=!readReady||!!d?.native_sample||d?.busy||!!d?.reviewed_c_imaging_pending;
  updateResume();
  invalidateImage();
  if(d)for(const v of d.volumes)item(q("volumes"),v.label+" · "+v.filesystem+" · "+fmtBytes(v.bytes)+" · "+v.reason,v.status);
  if(!allowed)clearInventory();
}
let sourcePath=[];
let largeInventory=null,windowRequest=0,searchDelay;
async function loadWindow(view,window,request){
  try{
    const page=await api("imports/inventory",{...view.body,page_size:256,window});
    if(view!==largeInventory||request!==windowRequest)return;
    if(page.inventory_revision!==view.revision||page.offset!==window.offset||
       !Number.isSafeInteger(page.total)||page.total<0||!Array.isArray(page.entries)||
       page.entries.length!==Math.min(256,Math.max(0,page.total-page.offset)))
      throw new Error("Inventory changed. Reload the contents.");
    renderSelection(page.offset,page);
  }catch(error){
    if(view!==largeInventory||request!==windowRequest)return;
    clearInventory();invalidatePreview();throw error;
  }
}
q("source-filter").oninput=renderSelection;
q("source-sort").onchange=q("source-view").onchange=renderSelection;
function openSource(path){
  sourcePath=path;q("source-filter").value="";q("source-view").value="folder";renderSelection();
}
q("source-up").onclick=()=>openSource(sourcePath.slice(0,-1));
function renderSelection(offset=0,pageData=null){
  const request=++windowRequest;
  clearTimeout(searchDelay);
  if(!inventoryRows.length)largeInventory=null;
  if(!Number.isInteger(offset))offset=0;
  q("source-browser").hidden=!inventoryRows.length;
  if(!inventoryRows.length){sourcePath=[];q("source-filter").value="";q("source-view").value="all";}
  q("source-up").disabled=!sourcePath.length;
  trail(q("source-path"),"All volumes",sourcePath,openSource);
  const term=q("source-filter").value.trim().toLocaleLowerCase();
  q("selection").replaceChildren();importScope();
  const all=q("all-files").checked;
  const folder=q("source-view").value==="folder"&&!term;
  if(largeInventory&&!pageData){
    const view=largeInventory;
    const window={revision:view.revision,offset,folder:sourcePath,term,recursive:!folder,sort:q("source-sort").value};
    q("source-count").textContent="Loading entries…";
    searchDelay=setTimeout(()=>run(()=>loadWindow(view,window,request)),term?250:0);
    return;
  }
  const rows=pageData?pageData.entries:inventoryRows.filter(({path})=>
    path.length>sourcePath.length&&sourcePath.every((part,i)=>path[i]===part)&&
    (!folder||path.length===sourcePath.length+1)&&
    (!term||path.slice(sourcePath.length).join("/").toLocaleLowerCase().includes(term)));
  const sort=q("source-sort").value;
  if(!pageData){
  if(sort==="size")rows.sort((a,b)=>b.bytes-a.bytes);
  else if(sort==="name")rows.sort((a,b)=>a.path.at(-1).localeCompare(b.path.at(-1)));
  else rows.sort((a,b)=>Number(a.kind==="file")-Number(b.kind==="file")||a.path.join("/").localeCompare(b.path.join("/")));
  }
  const count=pageData?pageData.total:rows.length,end=Math.min(offset+256,count);
  q("source-count").textContent=count?(offset+1)+" to "+end+" of "+count+(term?" matching paths":" entries"):
    term?"No matching paths":"This folder is empty";
  function page(label,next){
    const li=document.createElement("li");li.append(actionButton(label,()=>renderSelection(next)));q("selection").append(li);
  }
  if(offset)page("Previous entries",offset-256);
  for(const entry of pageData?rows:rows.slice(offset,end)){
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
  if(end<count)page("Next entries",end);
}
function importScope(){
  q("import-scope").textContent=q("all-files").checked?"All accessible files are included. Clear the checkbox to choose individual items.":selectedPaths.size+" paths selected. Folders include their contents.";
}
async function refreshSources(){
  const old=q("import-source").value,prior=selectedDevice(),data=await api("sources");
  deviceList=importSources(data);
  options(q("source"),deviceList,"label","id");
  const choices=reviewedPhysical?deviceList.map(d=>({...d,label:driveLabel(d.label,d.port)})):deviceList;
  options(q("import-source"),choices,"label","id");
  if(deviceList.some(d=>d.id===old))q("import-source").value=old;
  if(sourceScopeChanged(prior,selectedDevice()))clearInventory();
  renderDevice();invalidatePreview();homeDrives(deviceList);
  await refreshRegistry();
}
function importSources(data){
  return data.candidate_only?data.sources.filter(source=>source.reviewed_c_import||source.reviewed_c_imaging||source.reviewed_c_imaging_pending):data.sources;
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
  const authority=inv.authority||{};
  const authorityText=authority.state==="disposable-qualification"?("Guest authority: disposable qualification · "+authority.protected+" protected candidates"):authority.state==="blocked"?"Guest authority: prerequisites blocked":"Guest authority: disconnected";
  q("physical-inventory-status").textContent=(inventoryMessages[inv.state]||"Inventory unavailable.")+" "+inv.candidates+" candidates · "+inv.configured_ports+" configured ports. "+authorityText+".";

  const list=q("physical-candidates");list.replaceChildren();
  if(!data.sources.length){item(list,"No observable USB storage candidates. Connect only expendable test media after administrator review.");return;}
  for(const d of data.sources){
    const li=document.createElement("li"),title=document.createElement("strong"),details=document.createElement("p"),reason=document.createElement("p"),actions=document.createElement("div");
    title.textContent=d.model+" · "+fmtBytes(d.size);
    details.textContent=d.port+" · "+(d.read_only?"Kernel read-only indicated":"Read-only not indicated")+" · "+(d.port_approved?"Configured port":"Unapproved port")+" · "+d.authorization;
    reason.textContent=physicalReasons[d.reason_code]||"Protection cannot be verified.";
    reason.className="source-reason";
    const health=document.createElement("p");
    health.textContent="SMART health: unknown. Safe live diagnostics are unavailable. For irreplaceable or potentially failing media, prefer imaging first after source protection is qualified.";
    li.append(title,details,reason,health);
    if(d.volumes.length){const volumes=document.createElement("ul");volumes.className="checks";for(const v of d.volumes)item(volumes,v.label+" · "+fmtBytes(v.bytes),v.read_only?"Read-only indicated":"Blocked");li.append(volumes);}
    actions.className="actions";
    for(const [decision,label,disabled] of [["once","Record approval intent",!d.source_eligible_hint||d.authorization==="blocked"||d.authorization==="once"],["block","Block connection",d.authorization==="blocked"],["unblock","Unblock connection",d.authorization!=="blocked"],["revoke","Revoke intent",d.authorization!=="once"]]){
      const button=document.createElement("button");button.className="secondary";button.textContent=label;button.disabled=disabled;
      button.onclick=()=>run(async()=>{button.disabled=true;try{if(selectedDevice()?.id===d.id){await chooseDecision(decision);await refreshPhysical(true);return;}await api("sources/decision",{connection:d.id,decision});await refreshPhysical(true);status("Connection permission updated. Acquisition remains blocked.");}finally{button.disabled=disabled;}});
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
q("registry-refresh").onclick=()=>run(async()=>{if(reviewedPhysical)await refreshPhysical(true);else await refreshRegistry();});
q("registry-label-form").onsubmit=e=>{
  e.preventDefault();
  run(async()=>{const id=q("registry-device").value,label=q("registry-label").value,button=q("registry-save");button.disabled=true;
    q("registry-feedback").textContent="Saving…";
    try{const result=await api("device-label",{connection:id,label});await refreshRegistry();q("registry-label").value=result.label;q("registry-feedback").textContent="Label saved. Source permissions are unchanged.";}
    catch(error){q("registry-feedback").textContent=error.message;throw error;}
    finally{button.disabled=!registryRows.length;}
  });
};
function clearInventory(){
  inventoryRequest++;inventoryRows=[];selectedPaths.clear();renderSelection();
}
async function chooseDecision(decision){
  const d=selectedDevice();if(!d||sourceDecisionPending)return;
  // Keep the source controls gated until BOTH the permission POST and the
  // registry refresh settle. The source-list update alone must not enable an
  // action whose feedback would then be overwritten by this older request.
  sourceDecisionPending=true;clearInventory();invalidatePreview();renderDevice();
  try{await api("sources/decision",{connection:d.id,decision});await refreshSources();}
  finally{sourceDecisionPending=false;renderDevice();}
  status("Source permission updated");
}
for(const action of ["once","remember","block","unblock","revoke"])q(action).onclick=()=>run(()=>chooseDecision(action));
q("refresh-sources").onclick=()=>run(refreshSources);
q("import-source").onchange=()=>{clearInventory();renderDevice();invalidatePreview();};
q("release").onclick=()=>run(async()=>{await api("sources/release",{connection:q("import-source").value});await refreshSources();status("Sample safely released");});
for(const [id,fixture] of [["reconnect-a","fixture-a"],["reconnect-b","fixture-b"]])q(id).onclick=()=>run(async()=>{await api("demo/reconnect",{connection:fixture});await refreshSources();status("Sample reconnected");});
async function reviewedListing(body,current){
  let cursor=null,revision=null,count=null,volumes=null;
  const entries=[];
  do{
    const page=await api("imports/inventory",{...body,page_size:256,cursor});
    if(!current())return null;
    if(revision===null){
      revision=page.inventory_revision;count=page.entry_count;volumes=page.volumes;
    }
    if(!revision||revision!==page.inventory_revision||page.connection!==body.connection||
       count!==page.entry_count||!Number.isSafeInteger(count)||count<0||
       !Array.isArray(page.entries)||page.entries.length>256||
       page.entries.some((e,i)=>e.id!==entries.length+i+1)||
       page.next_cursor!==null&&(!/^[a-f0-9]{64}$/.test(page.next_cursor)||page.entries.length!==256))
      throw new Error("Inventory changed. Reload the contents.");
    if(count>4096&&page.next_cursor)
      return {connection:body.connection,volumes,entries:[],view:{body,revision}};
    entries.push(...page.entries);
    cursor=page.next_cursor;
    if(entries.length>count||cursor&&entries.length>=count)
      throw new Error("Inventory count changed. Reload the contents.");
  }while(cursor);
  if(entries.length!==count)throw new Error("Incomplete inventory. Reload the contents.");
  return {connection:body.connection,volumes,entries};
}
let inventoryRequest=0;
q("inventory").onclick=()=>run(async()=>{
  if(sourceDecisionPending)return;
  if(reviewedPhysical)requireName("import-name");
  const sequence=++inventoryRequest,body=reviewedPhysical?requestBody():null;
  if(body)invalidatePreview();
  const current=()=>loggedIn&&!sourceDecisionPending&&sequence===inventoryRequest&&reviewedPhysical&&
    JSON.stringify(body)===JSON.stringify(requestBody());
  let data;
  try{
    if(body)q("scan-connected").hidden=q("connected-hint").hidden=true;
    data=body?await reviewedListing(body,current):await api("sources/"+encodeURIComponent(q("import-source").value)+"/inventory");
  }catch(error){
    if(sourceDecisionPending||sequence!==inventoryRequest||(body&&!current()))return;
    clearInventory();throw error;
  }
  if(!data||sourceDecisionPending||sequence!==inventoryRequest||(body&&!current()))return;
  const selectedSource=selectedDevice();
  if(!selectedSource||selectedSource.id!==data.connection||!["once","remembered"].includes(selectedSource.authorization))return;
  selectedSource.volumes=data.volumes;
  if(body)delete selectedSource.direct_scan;
  sourcePath=[];renderDevice();
  largeInventory=data.view||null;
  inventoryRows=[...data.volumes.map(v=>({path:[v.id],kind:"volume",bytes:v.bytes})),...data.entries];
  selectedPaths.clear();renderSelection();invalidatePreview();status("Approved contents loaded");
});
q("all-files").onchange=()=>{
  renderSelection();invalidatePreview();importScope();
  if(!q("all-files").checked&&!inventoryRows.length)q("inventory").click();
};
q("import-name").oninput=targetText;
q("import-schedule").oninput=()=>invalidatePreview();
q("save-floor").onclick=()=>run(async()=>{
  const n=Number(q("floor").value);
  if(!Number.isFinite(n)||n<0)throw new Error("Enter a nonnegative amount");
  invalidatePreview();invalidateImage();
  try{await api("import-settings",{min_free_bytes:Math.floor(n*2**30)});}
  finally{invalidatePreview();invalidateImage();}
  status("Free-space limit saved");
});
function requestBody(){
  return {connection:q("import-source").value,root:selected,parts:[...parts],name:q("import-name").value,
          selection:q("all-files").checked?null:[...selectedPaths.values()],...scheduled("import-schedule")};
}
q("scan-connected").onclick=()=>run(async()=>{
  const drive=selectedDevice();
  if(!drive?.direct_scan||sourceDecisionPending)throw new Error("Refresh the drive list and select a fresh drive.");
  const {connection,root,parts}=requestBody(),name=drive.direct_scan;
  if(!root||!name)throw new Error("Choose the approved server folder first.");
  const message="Scan "+drive.model+" on "+drive.port+" for deleted files? "+startTime("import-schedule").slice(3)+". Confirm this is a healthy test drive. Xel will read it without writing and save possible matches in "+[root,...parts,name].join(" / ")+".";
  if(!confirm(message))return;
  invalidatePreview();
  q("scan-connected").disabled=true;
  try{
    await api("recovery/connected",{connection,root,parts,name,confirm_healthy:true,...scheduled("import-schedule")});
    q("import-schedule").value="";
    jobSubmitted("Drive scan submitted. Check the report for saved candidates.");
    await refreshJobs();
  }finally{await refreshSources();}
});
q("preview").onclick=()=>run(async()=>{
  invalidatePreview();const epoch=importPreviewEpoch,body=requestBody();
  requireName("import-name");
  if(body.selection&&!body.selection.length)throw new Error("Select at least one path");
  let p;
  try{p=await api("imports/preflight",body);}
  catch(error){if(epoch!==importPreviewEpoch)return;throw error;}
  if(epoch!==importPreviewEpoch||JSON.stringify(body)!==JSON.stringify(requestBody()))return;
  const el=q("preflight"),heading=document.createElement("strong"),list=document.createElement("ul");
  heading.textContent=p.can_start?"Ready to import":"Needs attention";el.append(heading,list);
  if(p.can_start&&p.continuation){
    const note=document.createElement("p");
    note.textContent="Continue the interrupted import in this folder. Xel will check the selected source contents and verify the saved files again before copying the rest.";
    el.append(note);
  }
  reviewTarget("preflight",body);item(list,p.destination);
  item(list,p.files+" files · "+p.directories+" directories",fmtBytes(p.bytes));
  item(list,"Estimated allocation",fmtBytes(p.estimated_allocation_bytes));
  item(list,"Unreserved space after minimum free-space limit",fmtBytes(p.capacity.usable_bytes));
  if(p.conflict)item(list,p.conflict);
  if(p.previous_imports?.length)item(list,"Earlier imports of this source: "+p.previous_imports.length+". All source paths will be retained.");
  for(const issue of p.issues)item(list,(issue.path.join(" / ")||"Metadata")+" · "+issue.detail,issue.severity);
  if(p.can_start){preflightPayload=JSON.stringify(body);importPlan=p.plan_id??null;q("start").disabled=false;}
});
q("start").onclick=()=>run(async()=>{
  const body=requestBody();if(preflightPayload!==JSON.stringify(body))throw new Error("Selection changed. Preview again.");
  if(importPlan)body.plan_id=importPlan;
  invalidatePreview();
  try{await api("imports",body);}
  catch(error){
    // Retry an uncertain transport once, with the original immutable plan.
    // HTTP denials and clients without an idempotency receipt never retry.
    if(!body.plan_id||!(error instanceof TypeError||error instanceof SyntaxError))throw error;
    await api("imports",body);
  }
  q("import-schedule").value="";
  jobSubmitted("Import submitted. You may close the browser.");
  await refreshJobs();await refreshSources();
});
async function openReport(job,offset=0){
  const r=await api("imports/"+encodeURIComponent(job)+(offset?"?offset="+offset:""));
  currentReport=r;q("report-panel").hidden=false;q("report-summary").replaceChildren();
  const incomplete=r.mounted_transfer&&!r.mounted_transfer.publication_verified;
  const verification=incomplete
    ?(r.mounted_manifest?.length?"Incomplete. See the mounted manifest below.":"Incomplete. No publication receipt.")
    :fmtBytes(r.bytes_verified)+" · "+r.verified_files+" files";
  for(const [label,value] of [
    ["State",r.state],["Details",r.detail],["Destination",r.destination_parts.join(" / ")],
    [incomplete?"Verification":"Verified",verification],
    ...(r.transfer_summary?[["Retained files to recheck",r.transfer_summary.retained_files],
      ["Files remaining",r.transfer_summary.remaining_files],["Skipped entries",r.transfer_summary.skipped_entries],
      ["Errors",r.transfer_summary.errors]]:[]),
    ["Selection",r.selection===null?"All accessible volumes":JSON.stringify(r.selection)],
    ["Retained staging",r.retained_staging]
  ]){
    const dt=document.createElement("dt"),dd=document.createElement("dd");dt.textContent=label;dd.textContent=value;q("report-summary").append(dt,dd);
  }
  if(r.mounted_transfer){
    const t=r.mounted_transfer,dt=document.createElement("dt"),dd=document.createElement("dd");
    dt.textContent="Mounted rsync attempt "+t.attempt;
    dd.textContent=(t.publication_verified?"Verified at publication":"No complete publication receipt")+
      " · Source release "+t.release;
    q("report-summary").append(dt,dd);
  }
  if(r.held_reservation_bytes!==undefined){
    const dt=document.createElement("dt"),dd=document.createElement("dd");
    dt.textContent="Release unconfirmed";
    dd.textContent=fmtBytes(r.held_reservation_bytes)+" reserved. Independent review required before reuse.";
    q("report-summary").append(dt,dd);
  }
  const reviewedJob=reviewedPhysical||!!r.reviewed_import;
  if(reviewedJob&&["interrupted","cancelled","failed"].includes(r.state)&&r.held_reservation_bytes===undefined){
    const dt=document.createElement("dt"),dd=document.createElement("dd");
    dt.textContent="Retained output";
    const kinds=new Set((r.events||[]).map(e=>e.kind));
    const auto=r.state==="interrupted"&&kinds.has("resume-ready")&&kinds.has("mounted-released")&&
      !["control","resume-disabled","mounted-rsync","continuation-held"].some(k=>kinds.has(k));
    const successor=r.events?.find(e=>e.kind==="continued-by");
    dd.textContent=successor?"See the next attempt in Transfers ("+successor.detail+").":auto
      ?"Reconnect the same drive in the same port. Xel automatically checks the original volumes, selection, destination and retained files before continuing. Check Transfers for the next attempt."
      :"Keep the existing folder. Automatic continuation is on hold. Check the report before starting another copy.";
    q("report-summary").append(dt,dd);
  }
  for(const entry of r.mounted_manifest||[]){
    const dt=document.createElement("dt"),dd=document.createElement("dd");
    dt.textContent="Mounted manifest "+entry.revision;
    dd.textContent=entry.status+" · "+entry.entries+" "+entry.kind+" entries · "+fmtBytes(entry.logical_bytes);
    q("report-summary").append(dt,dd);
  }
  q("report-issues").replaceChildren();for(const i of r.issues)item(q("report-issues"),(i.path.join(" / ")||"General")+": "+i.detail,i.severity);
  q("report-entries").replaceChildren();
  for(const e of r.entries){
    const proof=e.publication;
    const hash=proof?" · Historical publication · SHA-256 "+proof.sha256+" · Recheck before reuse":
      e.expected_hash?" · SHA-256 "+e.expected_hash:"";
    item(q("report-entries"),e.path.join(" / ")+hash,e.status);
  }
  if(r.report_counts){
    const controls=q("report-entries");
    item(controls,"Page "+(1+r.offset/1024)+" · "+r.report_counts.entries+" total entries. Downloads contain every page.");
    if(r.offset)controls.append(actionButton("Previous report page",()=>run(()=>openReport(job,r.offset-1024))));
    if(r.next_offset!==null)controls.append(actionButton("Next report page",()=>run(()=>openReport(job,r.next_offset))));
  }
  const full=await api("jobs/"+encodeURIComponent(job)+"/report?summary=true");
  for(const d of full.duplicates)item(q("report-issues"),"Exact duplicate, retained: "+d.path.join(" / ")+" = "+d.other_path.join(" / "),"warning");
  q("resume").hidden=r.state!=="interrupted"||reviewedJob;go("report-panel");
}
async function openSampleReport(job){
  const r=await api("jobs/"+encodeURIComponent(job)+"/report");
  currentReport=null;q("report-panel").hidden=false;
  fields(q("report-summary"),[["State",r.state],["Details",r.detail],["Destination",r.destination.join(" / ")],[r.operation==="direct"?"Saved candidates":"Verified",fmtBytes(r.bytes_verified)+" · "+r.verified_files+" files"]]);
  q("report-issues").replaceChildren();q("report-entries").replaceChildren();
  if(r.operation==="direct"){
    item(q("report-issues"),r.warning);
    for(const event of r.events.filter(e=>e.kind==="candidate")){
      const [file,...source]=JSON.parse(event.detail);
      item(q("report-issues"),source.join(" / ")+" → "+file);
    }
  }
  for(const entry of r.entries)item(q("report-entries"),entry.path.join(" / ")+" · SHA-256 "+entry.sha256,entry.status);
  q("resume").hidden=true;go("report-panel");
}
q("close-report").onclick=()=>{q("report-panel").hidden=true;currentReport=null;go("history-panel",true);};
q("resume").onclick=()=>run(async()=>{
  if(!currentReport)throw new Error("Open an interrupted job report");
  const id=currentReport.id;await api("imports/"+encodeURIComponent(id)+"/resume",{connection:q("import-source").value});
  await refreshJobs();await refreshSources();await openReport(id);status("Resume queued");
});
// Publication includes independent readback. This estimates only remaining
// publication, never raw USB traffic, release, or final job completion.
const publicationSamples=new Map();
function publicationEstimate(j,now){
  const m=j.mounted_progress,total=j.estimated_bytes;
  const clear=()=>{publicationSamples.delete(j.id);return null;};
  if(!m||j.state!=="running"||j.operation!=="import"||j.request||
     j.stage!=="verifying and publishing mounted files"||
     !Number.isSafeInteger(total)||!Number.isSafeInteger(m.bytes)||m.bytes<0||
     m.bytes>=total||m.published>=m.files||!Number.isFinite(now))return clear();
  const next={at:now,bytes:m.bytes,count:m.published,total,revision:m.revision};
  const samples=publicationSamples.get(j.id)||[],last=samples.at(-1);
  if(!last||last.total!==total||last.revision!==m.revision||now<=last.at||
     now-last.at>5000||m.bytes<last.bytes||m.published<last.count){
    publicationSamples.set(j.id,[next]);return null;
  }
  if(now-last.at>=1000){
    samples.push(next);
    if(samples.length>7)samples.shift();
  }
  const first=samples[0],end=samples.at(-1),elapsed=end.at-first.at;
  if(samples.length<4||elapsed<6000)return null;
  const rate=1000*(end.bytes-first.bytes)/elapsed;
  if(!(rate>0))return null;
  for(let i=1;i<samples.length;i++){
    const a=samples[i-1],b=samples[i],speed=1000*(b.bytes-a.bytes)/(b.at-a.at);
    if(speed<rate*0.5||speed>rate*1.5)return null;
  }
  return {rate,seconds:Math.ceil((total-m.bytes)/rate)};
}
let jobsRefresh=null;
function transferName(job) {
  return driveLabel(job.source_label,job.source_port)+" → "+[job.root_id,...(job.destination||[])].filter(Boolean).join(" / ");
}
function transferFraction(job){
  if(!(job.estimated_bytes>0)||job.work_bytes==null)return "";
  return Math.min(100,Math.floor(job.work_bytes*100/job.estimated_bytes))+"% · ";
}
function dashboardTransfers(jobs){
  const active=jobs.filter(j=>["queued","running"].includes(j.state)&&j.root_id);
  q("running-summary").hidden=!active.length;
  const list=q("running-list");list.replaceChildren();
  for(const j of active.slice(0,4)){
    const row=document.createElement("li"),name=document.createElement("strong"),status=document.createElement("small");
    name.textContent=transferName(j);
    status.textContent=[j.operation,j.state,j.stage,j.speed!=null&&j.state==="running"?fmtBytes(j.speed)+"/s":null,
      j.eta_seconds!=null&&j.state==="running"?Math.ceil(j.eta_seconds/60)+" min remaining in this phase":null].filter(Boolean).join(" · ");
    const meter=document.createElement("progress");
    meter.setAttribute("aria-label",name.textContent+" "+j.work_label);
    if(j.work_bytes!=null&&j.estimated_bytes>0){meter.max=j.estimated_bytes;meter.value=j.work_bytes;}
    row.append(name,status,meter,document.createTextNode(transferFraction(j)+fmtBytes(j.work_bytes)+" "+j.work_label));
    list.append(row);
  }
}
function refreshJobs(){
  if(!jobsRefresh)jobsRefresh=refreshJobsOnce().finally(()=>{jobsRefresh=null;});
  return jobsRefresh;
}
async function refreshJobsOnce(){
  const jobs=await api("jobs");
  dashboardTransfers(jobs);
  const fragment=document.createDocumentFragment(),oldRows=new Map([...q("jobs").children].map(row=>[row.dataset.jobId,row]));
  const alerts=[];
  const now=performance.now(),seen=new Set(jobs.map(j=>j.id));
  for(const id of publicationSamples.keys())if(!seen.has(id))publicationSamples.delete(id);
  for(const j of jobs){
    const estimate=publicationEstimate(j,now);
    const li=document.createElement("li"),detail=document.createElement("div"),state=document.createElement("strong");
    li.dataset.jobId=j.id;li.dataset.state=j.state;li.dataset.operation=j.operation;
    state.className="report-status";state.textContent=j.state+" · "+j.operation+" · ";
    const phase=j.state==="running"&&j.reviewed_import&&j.stage;
    detail.append(state,document.createTextNode(phase||j.detail||j.operation));li.append(detail);
    if(["import","image","recovery","register","verify","direct"].includes(j.operation)){
      const target=document.createElement("p");target.textContent=driveLabel(j.source_label,j.reviewed_import||j.operation==="direct"?j.source_port:null)+" → "+[j.root_id,...j.destination].join(" / ");
      li.append(target);
      const progress=document.createElement("progress");if(j.estimated_bytes!==null&&j.work_bytes!=null){progress.max=Math.max(1,j.estimated_bytes);progress.value=j.work_bytes;}else if(j.work_bytes==null&&j.operation==="image"){progress.removeAttribute("value");}else if(j.state!=="running"){progress.max=1;progress.value=j.state==="completed"?1:0;}
      progress.setAttribute("aria-label",j.work_label+" bytes");
      li.append(progress,document.createTextNode(transferFraction(j)+fmtBytes(j.work_bytes)+" "+j.work_label+(j.estimated_bytes===null?"":" / "+fmtBytes(j.estimated_bytes))));
      const live=j.state==="running";
      if(j.mounted_progress){
        const m=j.mounted_progress,line=document.createElement("p");
        line.className="mounted-progress";
        line.textContent="Mounted rsync · "+m.published+" of "+m.files+" files published · "+m.pending+" awaiting publication";
        li.append(line);
      }
      const info=document.createElement("p");info.className="hint";info.textContent=[live&&!phase?j.stage:null,!live?null:estimate?fmtBytes(Math.round(estimate.rate))+"/s published":j.speed==null?"Rate unknown":fmtBytes(j.speed)+"/s "+j.work_label,j.elapsed_seconds==null?"Not started":Math.round(j.elapsed_seconds)+" s elapsed",!live?null:estimate?"Publication ≈ "+estimate.seconds+" s remaining":j.eta_seconds==null?"ETA unknown":"Hash phase ≈ "+Math.ceil(j.eta_seconds)+" s remaining",j.elapsed_seconds>0&&j.work_bytes!=null?fmtBytes(Math.round(j.work_bytes/j.elapsed_seconds))+"/s average":null,(j.errors||0)+" errors",(j.skipped||0)+" skipped",j.queue_reason,j.request?"Requested: "+j.request:null,j.local_time?j.local_time+" "+j.timezone:null].filter(Boolean).join(" · ");li.append(info);
      if(j.native_io?.active_native_processes){const io=document.createElement("p");io.className="hint";io.textContent="Live native children: "+j.native_io.active_native_processes+" · kernel read/write counters "+fmtBytes(j.native_io.read_bytes)+" / "+fmtBytes(j.native_io.write_bytes)+" (not USB speed)";li.append(io);}
      const actions=document.createElement("div");actions.className="actions";
      const add=(name,fn)=>{const b=document.createElement("button");b.className="secondary";b.textContent=name;b.onclick=()=>run(fn);actions.append(b);};
      add("View report",()=>j.operation==="import"?openReport(j.id):j.operation==="direct"?openSampleReport(j.id):openArchiveReport(j.id));
      for(const type of ["json","csv","text"]){const a=document.createElement("a");a.href="/api/jobs/"+j.id+"/report?format="+type;a.download="xel-"+j.id+"."+type;a.textContent=type.toUpperCase()+" report";actions.append(a);}
      const action=async a=>{await api("jobs/"+j.id+"/action",{action:a});await refreshJobs();};
      const disposableImport=(reviewedPhysical||j.reviewed_import)&&j.operation==="import";
      const reviewedImage=reviewedPhysical&&j.operation==="image";
      const resumeSource=deviceList.find(d=>d.reviewed_resume_job===j.id&&d.authorization==="once");
      if(j.state==="queued"){add("Move first",()=>action("first"));add("Move last",()=>action("last"));}
      if(["queued","running"].includes(j.state)){
        if(!j.request){
          if(!disposableImport&&j.operation!=="direct")add("Pause",()=>action("pause"));
          else add("Stop and keep files",()=>action("pause"));
          add("Cancel",async()=>{if(confirm("Cancel "+j.operation+" for "+transferName(j)+"? Partial output will be retained."))await action("cancel");});
        }
      }
      if(j.automatic_continuation)add("Stop automatic continuation",()=>action("stop-auto"));
      if(!disposableImport&&(!reviewedImage||resumeSource)&&j.state==="interrupted"&&["image","import"].includes(j.operation)){
        add("Resume",async()=>{await api(j.operation==="image"?"images/"+j.id+"/resume":"imports/"+j.id+"/resume",{connection:resumeSource?.id||q("import-source").value,...(j.operation==="image"?{retries:resumeSource?.reviewed_retry_budget??Number(q("image-retries").value)}:{})});await refreshJobs();});
      }
      if(!disposableImport&&!reviewedImage&&["interrupted","failed","cancelled"].includes(j.state)&&["image","import","recovery"].includes(j.operation)){
        add(j.operation==="recovery"?"Restart scan":"Retry in new folder",async()=>{const name=prompt("New destination folder (old output stays untouched)");if(!name)return;await api("jobs/"+j.id+"/retry",{name,connection:q("import-source").value||null});await refreshJobs();});
      }
      actions.setAttribute("role","group");
      actions.setAttribute("aria-label","Controls for "+transferName(j));
      for(const button of actions.querySelectorAll("button"))if(button.textContent==="Cancel")button.classList.add("cancel-job");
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
  await refreshNotifications();
  const count=jobs.filter(j=>["running","queued"].includes(j.state)).length;
  q("job-count").textContent=String(count);q("job-count").hidden=!count;
  const refreshed=await api("sources"),currentSources=importSources(refreshed);
  if(refreshed.candidate_only){const sig=JSON.stringify(refreshed);if(sig!==physicalSignature){physicalSignature=sig;renderPhysical(refreshed);await refreshRegistry();}}
  const previous=selectedDevice(),actual=currentSources.find(d=>d.id===previous?.id);
  if(currentSources.map(d=>d.id).join()!==deviceList.map(d=>d.id).join()){await refreshSources();}
  else {
    deviceList=currentSources;
    if(actual){
      if(!actual.reviewed_c_import&&!actual.reviewed_c_imaging&&!actual.reviewed_c_imaging_pending){
        q("device-info").textContent=[actual.model,actual.port,actual.serial||"No serial",fmtBytes(actual.size)+" in volumes",({once:"Allowed once",remembered:"Approved",ask:"Needs approval",blocked:"Blocked"})[actual.authorization]||actual.authorization,actual.busy?"Worker active":"Safe to release"].join(" · ");
        q("release").disabled=sourceDecisionPending||actual.busy;
      }
      // Consuming the one-use scan choice during Browse does not change
      // the selected source. Keep its freshly loaded file list and preview.
      if(previous.direct_scan!==actual.direct_scan){
        q("scan-connected").hidden=q("connected-hint").hidden=!actual.direct_scan;
        q("scan-connected").disabled=sourceDecisionPending||!actual.direct_scan;
      }
      if(sourceScopeChanged(previous,actual))clearInventory();
      if(sourceScopeChanged(previous,actual)||previous.busy!==actual.busy||previous.reviewed_c_imaging!==actual.reviewed_c_imaging||previous.reviewed_c_imaging_pending!==actual.reviewed_c_imaging_pending){invalidatePreview();renderDevice();}
    }
  }
  homeDrives(currentSources);
  const waiting=currentSources.filter(d=>!d.automatic_continuation&&!["once","remembered"].includes(d.authorization));
  q("alerts").replaceChildren();for(const [msg,state] of alerts.slice(0,8))item(q("alerts"),msg,state);
  for(const d of waiting)item(q("alerts"),d.label+(d.authorization==="blocked"?" · blocked":" · waiting for approval"),d.authorization==="blocked"?"Blocked":"Review");
  const scope=await api("performance");renderEffective(scope);
  const setup=await api("setup");
  const free=setup.roots.filter(r=>r.available).map(r=>r.label+": "+fmtBytes(r.usable_bytes)).join("; ");
  for(const r of setup.roots){if(!r.available)item(q("alerts"),r.label+" · storage unavailable","review");else if(r.usable_bytes===0)item(q("alerts"),r.label+" · free-space floor reached","review");}
  if(scope.kernel.memory_used!=null&&scope.kernel.memory_bytes&&scope.kernel.memory_used-(scope.kernel.reclaimable_cache??0)>=.8*scope.kernel.memory_bytes)item(q("alerts"),"Aggregate memory pressure","review");
  if(!q("alerts").children.length)item(q("alerts"),"No issues to review.");
  fields(q("dashboard-metrics"),[["Running",jobs.filter(j=>j.state==="running").length],["Queued",jobs.filter(j=>j.state==="queued").length],
    ["Current speed",jobs.some(j=>j.state==="running"&&j.speed!=null)?Object.entries(jobs.filter(j=>j.state==="running"&&j.speed!=null).reduce((a,j)=>(a[j.work_label]=(a[j.work_label]||0)+j.speed,a),{})).map(([k,v])=>fmtBytes(v)+"/s "+k).join(" · "):"No rate yet"],["Free space",free||"Unavailable"],
    ["Paused",jobs.filter(j=>j.state==="paused").length]]);
}
document.addEventListener("visibilitychange",()=>publicationSamples.clear());
// The server owns the queue. Keep polling independent of the current view.
setInterval(()=>{
  if(loggedIn&&!q("workspace").hidden&&!document.hidden){
    refreshJobs().then(()=>q("connection").hidden=true).catch(()=>{publicationSamples.clear();q("connection").hidden=false;});
  }
},2000);

// Run 3 imaging and detached recovery. No untrusted HTML or device path input.
let refreshingIndex=false,libraryBusy=false;
setInterval(async()=>{
  if(document.hidden||!loggedIn||refreshingIndex)return;
  refreshingIndex=true;
  try{
    if(pageId==="library-panel"&&libraryBusy)await refreshLibrary();
    if(pageId==="image-detail-panel"&&currentImage?.status==="indexing"){
      const id=currentImage.id,epoch=imageOpenEpoch;
      const i=(await api("images")).images.find(x=>x.id===id);
      if(i&&currentImage?.id===id&&epoch===imageOpenEpoch&&pageId==="image-detail-panel")await renderImage(i,epoch);
    }
  }catch(err){status(err.message);}finally{refreshingIndex=false;}
},2000);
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
  if(d.reviewed_c_imaging){
    const scope=document.createElement("p"),domain=d.reviewed_capture_domain;
    scope.textContent=domain?"Independently reviewed range: "+domain[0]+" + "+domain[1]+" bytes. Other sectors remain excluded.":"Independently reviewed whole disk.";
    q("disk-map").append(scope);
    const health=document.createElement("p");health.className="hint";
    health.textContent="SMART health unavailable. Start with the reviewed gentle first pass; avoid unnecessary retries on unstable media.";
    q("disk-map").append(health);
  }
  const list=document.createElement("ul");list.className="checks";
  for(const v of d.volumes)item(list,v.label+" · "+v.filesystem,fmtBytes(v.bytes));
  q("disk-map").append(title,list);
  if(q("image-next").disabled&&diskStep)diskPage(0,false);
}
q("image-next").onclick=()=>diskPage(1);
q("image-back").onclick=()=>diskPage(0);
q("image-edit").onclick=()=>{invalidateImage();diskPage(1);};
function imageBody(){
  const source=selectedDevice(),review=source?.reviewed_c_imaging;
  return {connection:q("import-source").value,root:selected,parts:[...parts],name:q("image-name").value,retries:Number(q("image-retries").value),chain:q("image-chain").value||null,...(review?{capture_domain:source.reviewed_capture_domain??null}:scheduled("image-schedule"))};
}
function invalidateImage(){
  imagePreviewEpoch++;
  if(diskStep===2)diskPage(1,false);
  imagePreviewPayload=null;q("image-start").disabled=true;q("image-preflight").replaceChildren();
  q("image-target").textContent="Destination: "+(roots.find(r=>r.id===selected)?.label||"No storage selected")+" / "+[...parts,q("image-name").value||"(new folder)"].join(" / ");
}
for(const id of ["image-name","image-retries","image-chain","image-schedule"])q(id).oninput=invalidateImage;
q("image-preview").onclick=()=>run(async()=>{
  invalidateImage();requireName("image-name");const epoch=imagePreviewEpoch,body=imageBody();
  let d;
  try{d=await api("images/preflight",body);}
  catch(error){if(epoch!==imagePreviewEpoch)return;throw error;}
  if(epoch!==imagePreviewEpoch||JSON.stringify(body)!==JSON.stringify(imageBody()))return;
  const domain=d.capture_domain;
  q("image-preflight").textContent=fmtBytes(d.size)+" logical disk · "+fmtBytes(domain?domain[1]:d.size)+" selected work · "+fmtBytes(d.required_bytes)+" reserved · "+d.sector+" byte sectors · "+d.engine;
  reviewTarget("image-preflight",body);imagePreviewPayload=JSON.stringify(body);q("image-start").disabled=false;
  fields(q("image-choices"),[["Scope",domain?"Reviewed byte range: "+domain[0]+" + "+domain[1]+" bytes; all other bytes excluded":"Entire disk, including unallocated sectors"],["Destination",destinationName()+" / "+body.name],["Retry passes",String(body.retries)],["After imaging",q("image-chain").selectedOptions[0].textContent],["Timing",startTime("image-schedule").slice(3)]]);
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
  libraryBusy=result.images.some(i=>i.status==="indexing");
  if(document.body.dataset.managed)await removedListings();
  const visible=result.images.filter(i=>!q("saved-only").checked||i.scan_updated);
  for(const image of visible){
    const li=document.createElement("li"),btn=document.createElement("button");
    const name=document.createElement("strong"),detail=document.createElement("span");
    name.textContent=image.label;detail.textContent=image.status+" · "+(image.availability?.state||"Current identity not checked")+" · "+fmtBytes(image.size)+(image.scan_updated?" · Search saved "+new Date(image.scan_updated*1000).toLocaleDateString():"");btn.append(icon("disk"),name,detail);btn.className="secondary";btn.onclick=()=>run(()=>openImage(image));
    li.append(btn);q("image-library").append(li);
  }
  if(!visible.length)item(q("image-library"),q("saved-only").checked?"No saved searches match.":q("library-query").value?
    "No matches. Try a different name or clear the search.":"No images yet. Register a file below or create a disk image from a connected drive.");
}
q("search-form").onsubmit=e=>{e.preventDefault();run(refreshLibrary);};
q("library-refresh").onclick=()=>run(refreshLibrary);
const tags=id=>q(id).value.split(",").map(x=>x.trim()).filter(Boolean);
q("register-image").onclick=()=>run(async()=>{
  await api("images/register-job",{root:selected,parts:[...parts],filename:q("register-file").value,label:q("register-label").value,tags:tags("register-tags"),sector:Number(q("register-sector").value)});
  jobSubmitted("Image indexing queued. Review progress in Transfers.");await refreshLibrary();await refreshJobs();
});
function updateResume(){
  q("image-resume").disabled=q("image-compare").disabled||!q("resume-retries").value;
}
q("resume-retries").onchange=updateResume;
let inspectEpoch=0,imageOpenEpoch=0;
async function openImage(i){
  // Library buttons capture their historic list row. Registration/acquisition
  // can finish between render and click. Always re-fetch the exact saved ID
  // before making any eligibility decision; never substitute a stale row.
  const epoch=++imageOpenEpoch,from=pageId;
  const result=await api("images");
  if(epoch!==imageOpenEpoch||pageId!==from)return;
  const fresh=result.images.find(x=>x.id===i.id);
  if(!fresh)throw new Error("Saved image is no longer available to this account.");
  await renderImage(fresh,epoch);
}
async function renderImage(i,openEpoch){
  resetScan();clearPreview();
  q("disk-tools").open=!["complete","registered"].includes(i.status);
  q("signature-search").textContent=i.scan_updated?"Review saved search":"Search by signature";
  const eligible=i.availability?.eligible===true;
  for(const id of ["photorec-whole","photorec-free","find-partition"]){q(id).hidden=!i.native_recovery_available;q(id).disabled=!eligible;}
  if(document.body.dataset.managed)q("unearth-search").textContent="Open Unearth recovery";
  q("unearth-search").hidden=!i.unearth_candidate_available;q("unearth-search").disabled=!eligible;
  q("unearth-options").hidden=!i.unearth_candidate_available;
  q("unearth-options").open=false;q("unearth-references").value="";q("unearth-inspection").checked=false;
  q("unearth-references").disabled=q("unearth-inspection").disabled=!eligible;
  q("search-lost").disabled=q("disk-hex").disabled=q("signature-search").disabled=!eligible;
  q("image-coverage").closest("details").open=!["complete","registered"].includes(i.status);
  inspectEpoch++;
  if(currentImage?.id!==i.id){
    q("original-actions").open=false;
    q("recovery-name").value="";q("recovery-schedule").value="";q("schedule-box").open=false;q("recover-all").checked=true;
    for(const id of ["sig-pdf","sig-png","free-only"])q(id).checked=true;
  }
  if(document.body.dataset.managed){
    q("image-actions").hidden=false;
    q("open-explorer").href="/?image="+encodeURIComponent(i.id)+"#browser";
    q("open-recovery").href="/?recover="+encodeURIComponent(i.id)+"#recovery";
    q("image-inspect").textContent="Inspect existing records";
    q("search-lost").textContent="Inspect deleted records";
    if(new URLSearchParams(location.search).get("image")!==i.id)
      history.pushState(null,"","/archive?image="+encodeURIComponent(i.id)+"#image-detail-panel");
  }
  currentImage=i;q("image-detail-panel").hidden=false;q("recovery-controls").hidden=true;imageEntries=[];selectedRecovery.clear();q("recovery-search").value="";q("recovery-mode").value="extract";q("image-title").replaceChildren(icon("disk"),i.label+" · "+fmtBytes(i.size)+" · "+i.status);go("image-detail-panel");
  await refreshCatalogSessions();
  if(currentImage?.id!==i.id||openEpoch!==imageOpenEpoch)return;
  fields(q("image-detail"),[["Name",i.label],["Historical status",i.status],["Current saved image",i.availability?.state||"Not checked"],["Original device",i.original_device||"Unknown"],["Location",[i.root_label,...i.location.slice(1)].join(" / ")],["Engine",i.engine],["Logical size",fmtBytes(i.size)],["Logical sector",i.sector+" bytes"],["SHA-256",i.sha256||"Not saved"],["Protection",i.protection_note],["Chain",i.chain&&!i.chain_job&&i.status==="complete"&&!i.chain_release_confirmed?"Review required: source release proof unavailable":i.chain_state||"None"]]);
  q("image-linked-jobs").replaceChildren();
  for(const job of i.recovery_runs){
    const li=document.createElement("li"),b=document.createElement("button");
    b.className="secondary";b.textContent=job.operation+" · "+job.state+" · View report";
    b.onclick=()=>run(()=>openArchiveReport(job.id));li.append(b);q("image-linked-jobs").append(li);
  }
  if(!i.recovery_runs.length)item(q("image-linked-jobs"),"No related jobs");
  q("image-tags").value=i.tags.join(", ");q("image-partitions").replaceChildren();q("image-coverage").replaceChildren();
  if(i.coverage){for(const [label,key] of [["Readable","readable_bytes"],["Unreadable","unreadable_bytes"],["Unresolved","untried_bytes"]])item(q("image-coverage"),label,fmtBytes(i.coverage[key]));}
  else item(q("image-coverage"),"Original coverage is unknown. A readable saved image can still be browsed.");
  q("image-inspect").disabled=!eligible;
  if(i.status==="indexing"){
    const done=i.indexed||0, speed=i.index_speed;
    q("image-title").append(document.createTextNode(" · "+(100*done/i.size).toFixed(1)+"% · "+fmtBytes(done)+" read · "+
      (speed>0?fmtBytes(speed)+"/s · "+Math.ceil((i.size-done)/speed)+" s remaining":"Calculating speed")));
  }
  if(i.status==="index interrupted"&&currentImage?.id===i.id&&document.body.dataset.managed){
    const retry=document.createElement("button");retry.textContent="Retry indexing";
    retry.onclick=()=>run(async()=>{await api("usb",{action:"retry-index",image:i.id});await refreshCurrent();});
    q("image-title").append(retry);
  }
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
  q("chain-continue").hidden=!eligible||!i.chain||!i.chain_release_confirmed||i.status!=="complete"||Boolean(i.chain_job);
  if(i.job){
    const r=await api("archive-jobs/"+encodeURIComponent(i.job));
    if(currentImage?.id!==i.id||openEpoch!==imageOpenEpoch)return;
    q("image-coverage").replaceChildren();
    if(!r.image.coverage){
      q("image-inspect").disabled=q("search-lost").disabled=q("disk-hex").disabled=q("signature-search").disabled=q("photorec-whole").disabled=q("photorec-free").disabled=q("unearth-search").disabled=q("find-partition").disabled=true;
    }
    if(r.image.coverage){for(const [label,key] of [["Readable","readable_bytes"],["Unreadable","unreadable_bytes"],["Unresolved","untried_bytes"]])item(q("image-coverage"),label,fmtBytes(r.image.coverage[key]));}
    else item(q("image-coverage"),"Coverage unknown or awaiting map validation");
    for(const range of r.ranges.filter(r=>r.status==="-")){
      const attempts=i.engine.startsWith("GNU ddrescue")?"":range.attempts+" attempt(s)";
      item(q("image-coverage"),"Unreadable offset "+range.offset+" · "+fmtBytes(range.bytes),attempts);
    }
  }
}
async function refreshCurrent(){const result=await api("images");const i=result.images.find(x=>x.id===currentImage?.id);if(i)await openImage(i);await refreshLibrary();}
q("image-close").onclick=()=>{if(document.body.dataset.managed)history.replaceState(null,"","/archive#library-panel");resetScan();inspectEpoch++;imageOpenEpoch++;q("image-detail-panel").hidden=true;currentImage=null;go("library-panel",true);};
q("image-stop").onclick=()=>run(async()=>{await api("images/"+currentImage.id+"/stop",{});status("Stop requested");await refreshCurrent();});
q("image-resume").onclick=()=>run(async()=>{
  const retries=Number(q("resume-retries").value);
  if(!confirm("Resume "+currentImage.label+" from "+selectedDevice().label+" with "+retries+" retry passes?"))return;
  await api("images/"+currentImage.id+"/resume",{connection:q("import-source").value,retries});
  jobSubmitted("Resume queued. Review progress in Transfers.");await refreshJobs();
});
q("image-verify").onclick=()=>run(async()=>{await api("images/"+currentImage.id+"/verify-job",{});jobSubmitted("Verification queued. Review checksum and map results in Transfers.");await refreshJobs();});
q("image-compare").onclick=()=>run(async()=>{
  if(!window.confirm("Read all of "+selectedDevice().label+" again to compare with "+currentImage.label+"? Only continue with healthy media."))return;
  const r=await api("images/"+currentImage.id+"/compare",{connection:q("import-source").value,confirmed:true});status(r.matches?"Source comparison matches":"Source comparison mismatch");
});
q("chain-continue").onclick=()=>run(async()=>{await api("images/"+currentImage.id+"/continue-chain",{});await refreshCurrent();});
q("tags-save").onclick=()=>run(async()=>{await api("images/"+currentImage.id+"/tags",{tags:tags("image-tags")});await refreshCurrent();});
let scanTimer,scanEpoch=0,scanSnapshot=null,previewEpoch=0;
function resetScan(){
  q("recovery-mode").querySelector('option[value="carve"]').textContent="Reconstructed files";
  clearTimeout(scanTimer);scanEpoch++;previewEpoch++;scanSnapshot=null;
  q("scan-pages").hidden=true;q("all-choice").hidden=false;q("scan-overview").hidden=true;q("recovery-layout").open=false;clearPreview();
  q("extra-filter-panel").hidden=true;q("extra-filters").setAttribute("aria-expanded","false");
  q("file-view").value="list";q("scan-switch").hidden=true;thumbnailEpoch++;
}
function setMethods(modes){
  for(const opt of q("recovery-mode").options)opt.disabled=!modes.includes(opt.value);
}
// Retry only a read that was refused before admission. Changing the open
// image or selection invalidates the pending operation without replaying it.
async function imageRead(method,body,current,note){
  const id=currentImage.id;
  while(currentImage?.id===id&&current()){
    try{return await api("images/"+id+"/"+method,body);}
    catch(error){
      if(!error.message.startsWith("Waiting for "))throw error;
      if(currentImage?.id!==id||!current())break;
      note.textContent=error.message+" Retrying automatically.";
      await new Promise(resolve=>setTimeout(resolve,1000));
    }
  }
  return null;
}
async function inspectImage(deleted,retried=false){
  const epoch=++inspectEpoch,id=currentImage.id;
  resetScan();
  q("recovery-controls").hidden=true;
  q("scan-overview").hidden=false;q("scan-state").textContent="Reading partition and directory records…";
  q("scan-progress").hidden=false;q("scan-progress").removeAttribute("value");q("scan-stats").textContent="";
  try{
    const r=await imageRead("inspect"+(!deleted&&document.body.dataset.managed?"?browse=1":""),undefined,
      ()=>epoch===inspectEpoch,q("scan-state"));
    if(!r||epoch!==inspectEpoch||currentImage?.id!==id)return;
    if(r.needs_manifest&&!retried&&document.body.dataset.managed){
      q("scan-state").textContent="Preparing this older image for browsing…";
      const task=await api("images/"+id+"/verify-job",{});
      while(epoch===inspectEpoch&&currentImage?.id===id){
        await new Promise(resolve=>setTimeout(resolve,1500));
        if(epoch!==inspectEpoch||currentImage?.id!==id)return;
        const j=(await api("jobs")).find(x=>x.id===task.job);
        if(!j||!["running","queued"].includes(j.state)){
          if(j?.state==="completed")return inspectImage(deleted,true);
          throw Error("Image verification stopped. See the report in Transfers.");
        }
        q("scan-stats").textContent=transferFraction(j)+fmtBytes(j.work_bytes||0)+" checked · "+(j.speed?fmtBytes(j.speed)+"/s":"Calculating speed")+(j.eta_seconds!=null?" · "+Math.ceil(j.eta_seconds)+" s remaining":"");
      }
      return;
    }
    q("image-partitions").replaceChildren();
    for(const p of r.partitions)item(q("image-partitions"),"Partition "+p.id+" · "+fmtBytes(p.bytes),p.status);
    item(q("image-partitions"),r.note);
    q("scan-progress").hidden=!r.supported;
    q("scan-progress").max=1;q("scan-progress").value=r.supported?1:0;
    q("scan-state").textContent=r.supported?"File search complete":"File listing unavailable";
    if(!r.supported){
      q("recovery-layout").open=true;q("scan-stats").textContent=r.note;return;
    }
    imageEntries=r.entries;selectedRecovery.clear();resetResults();setMethods(r.modes);
    const files=imageEntries.filter(e=>e.kind==="file"),lost=files.filter(e=>e.deleted).length;
    q("scan-stats").textContent=lost+" deleted · "+(files.length-lost)+" existing · "+fmtBytes(files.reduce((a,e)=>a+e.bytes,0))+
      (!lost?" · No deleted names returned. Try a signature search for files without directory records.":"");
    q("recovery-mode").value=(deleted&&lost||!r.modes.includes("extract"))&&r.modes.includes("metadata")?"metadata":"extract";
    if(!deleted&&document.body.dataset.managed){
      q("file-view").value="folder";
      const roots=imageEntries.filter(e=>e.kind==="dir"&&e.path.length===1);
      if(roots.length===1)resultFolder=[...roots[0].path];
    }
    q("recover-all").checked=q("recovery-mode").value==="extract"&&!document.body.dataset.managed;
    if(!deleted&&document.body.dataset.managed)restoreImageFolder(history.state?.imageFolder);
    q("recovery-controls").hidden=false;renderRecovery();q("found-heading").focus({preventScroll:true});
    if(narrow.matches)q("found-heading").scrollIntoView();
  }catch(error){
    if(epoch===inspectEpoch){q("scan-state").textContent="Search stopped";q("scan-progress").value=0;throw error;}
  }
}
q("image-inspect").onclick=()=>run(()=>inspectImage(false));
q("search-lost").onclick=()=>run(()=>inspectImage(true));
q("saved-only").onchange=()=>run(refreshLibrary);
q("recovery-theme").onclick=()=>{
  const on=q("image-detail-panel").classList.toggle("night");
  q("recovery-theme").setAttribute("aria-pressed",String(on));
  q("recovery-theme").textContent=on?"Light mode":"Dark mode";
};
q("scan-prev").onclick=()=>run(()=>scanAction("status",scanSnapshot.page-1));
q("scan-next").onclick=()=>run(()=>scanAction("status",scanSnapshot.page+1));
async function scanAction(action,page=scanSnapshot?.page||0){
  const id=currentImage.id,epoch=++scanEpoch;
  clearTimeout(scanTimer);inspectEpoch++;
  const options=action==="start-unearth"?{
    references:q("unearth-references").value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean),
    inspection:q("unearth-inspection").checked
  }:{};
  const s=await api("images/"+id+"/search/"+action+(page?"?page="+page:""),options);
  if(epoch!==scanEpoch||currentImage?.id!==id)return;
  const first=!scanSnapshot;
  if(first){
    resetResults("type");selectedRecovery.clear();q("recover-all").checked=false;
    q("file-view").value="list";setMethods(["carve"]);q("recovery-mode").value="carve";
    q("image-partitions").replaceChildren();q("recovery-layout").open=false;
  }
  const moved=!first&&scanSnapshot.page!==s.page;
  const changed=first||moved||imageEntries.length!==s.entries.length;
  const pages=s.total>s.page_size;
  q("scan-pages").hidden=!pages;
  q("all-choice").hidden=pages;
  if(pages){
    const start=s.page*s.page_size;
    q("scan-range").textContent=(start+1)+" to "+(start+s.entries.length)+" of "+s.total;
    q("scan-prev").disabled=!start;
    q("scan-next").disabled=start+s.entries.length>=s.total;
    q("recover-all").checked=false;
  }
  if(moved)recoveryPage=0;
  scanSnapshot=s;imageEntries=s.entries;
  const done=s.offset>=s.size,rate=s.elapsed?s.offset/s.elapsed:0;
  q("scan-overview").hidden=false;
  const unearth=s.backend==="tsk+unearth",native=s.backend==="photorec"||unearth;
  q("recovery-mode").querySelector('option[value="carve"]').textContent=unearth?"Unverified ext4 named candidates":"Reconstructed files";
  q("scan-state").textContent=s.error|| (s.limited?"Previous search paused at its result limit. Resume to continue.":done?(native?(unearth?"Unearth candidate search complete":"PhotoRec candidate search complete"):"Signature search complete"):s.running?(native?(unearth?"TSK + Unearth scanning…":"PhotoRec scanning…"):"Searching for signatures…"):(native?(unearth?"Unearth stopped; restart required":"PhotoRec stopped; restart required"):"Search paused"));
  q("scan-progress").hidden=false;q("scan-progress").max=s.size;
  if(native&&s.running)q("scan-progress").removeAttribute("value");else q("scan-progress").value=s.offset;
  q("scan-stats").textContent=(native?(unearth?"TSK-selected ext4 volume · original integrity unverified":s.native_mode==="free"?"FAT free-space scan":"Whole-image scan")+" · "+(s.running?"No reliable percentage available · ":""):
    Math.floor(s.offset/s.size*100)+"% · "+Math.floor(s.offset/s.sector).toLocaleString()+" of "+(s.size/s.sector).toLocaleString()+" sectors · ")+(s.total??s.entries.length)+" candidates · "+fmtBytes(s.candidate_bytes??s.entries.reduce((n,e)=>n+e.bytes,0))+" · "+Math.round(s.elapsed)+" s scanning"+(!native&&s.running&&rate?" · about "+Math.ceil((s.size-s.offset)/rate)+" s left":"");
  if(unearth&&done)q("scan-stats").textContent+=" · "+(s.unearth_report_only||0)+" report-only metadata candidates (not exportable) · "+
    (s.unearth_inspection===true?"Explicit unverified inspection":"No inspection opt-in")+" · "+(s.unearth_reference_count||0)+" references";
  q("scan-switch").hidden=done;q("scan-switch").textContent=s.running?(native?"Stop search":"Pause search"):(native?"Restart search":"Resume search");
  currentImage.scan_updated=true;q("signature-search").textContent="Review saved search";
  q("recovery-controls").hidden=false;
  if(changed)renderRecovery();else scopeSummary();
  if(s.running)scanTimer=setTimeout(()=>run(()=>scanAction("status")),1100);
}
q("signature-search").onclick=()=>run(()=>scanAction(currentImage.scan_updated||scanSnapshot?"status":"start"));
q("find-partition").onclick=()=>run(async()=>{
  const id=currentImage.id;
  const r=await api("images/"+id+"/discover",{});
  if(currentImage?.id!==id)return;
  status(r.note);await inspectImage(false);
});
q("photorec-whole").onclick=()=>run(()=>scanAction("start-native-whole"));
q("photorec-free").onclick=()=>run(()=>scanAction("start-native-free"));
q("unearth-search").onclick=()=>{
  // Named references stay in this tab and out of server logs and history.
  if(document.body.dataset.managed){
    const refs=q("unearth-references").value,inspection=q("unearth-inspection").checked;
    let handoff="";
    if(refs.trim()||inspection){
      try{
        sessionStorage.setItem("xel-une-options",JSON.stringify({image:currentImage.id,refs,inspection}));
        handoff="&options=1";
      }catch{
        // Preserve the original inspection route if tab storage is unavailable.
        return run(()=>scanAction("start-unearth"));
      }
    }
    location.assign("/?recover="+encodeURIComponent(currentImage.id)+"&method=unearth"+handoff+"#recovery");
    return;
  }
  return run(()=>scanAction("start-unearth"));
};
q("scan-switch").onclick=()=>run(()=>scanAction(scanSnapshot.running?"pause":scanSnapshot.backend==="tsk+unearth"?"start-unearth":scanSnapshot.backend==="photorec"?"start-native-"+scanSnapshot.native_mode:"start"));
const categories=["Pictures","Video","Audio","Documents","Archives","Other files"];
const categoryArt=["photo","film","music","file","package","copy"];
function drawFacets(entries){
  const target=q("file-facets");target.replaceChildren();
  const totals=new Map();
  for(const e of entries){const name=fileGroup(e);totals.set(name,(totals.get(name)||0)+1);}
  categories.forEach((name,index)=>{
    const count=totals.get(name)||0,active=resultType===name;
    const b=actionButton(name,()=>{
      if(q("file-view").value.startsWith("folder"))q("file-view").value="list";resultType=active?"":name;resultFolder=[];resultView="type";recoveryPage=0;renderRecovery();
    },categoryArt[index]);
    const n=document.createElement("strong");n.textContent=count.toLocaleString();
    b.append(n);b.disabled=count===0;b.setAttribute("aria-pressed",String(active));target.append(b);
  });
}
function criteria(e){
  const size=q("size-filter").value,date=q("date-filter").value,mb=e.bytes/1048576;
  if((size||date)&&e.kind==="dir")return false;
  if(size==="small"&&mb>=1||size==="medium"&&(mb<1||mb>=100)||size==="large"&&mb<100)return false;
  if(date&&(!e.mtime_ns||e.mtime_ns/1e6<Date.parse(date)))return false;
  return true;
}
function candidatesFor(mode){
  return imageEntries.filter(e=>mode==="carve"?(e.reconstructed||e.candidate_engine==="tsk+unearth"):!e.native_carved&&!e.reconstructed&&e.deleted===(mode==="metadata"));
}
for(const id of ["size-filter","date-filter","file-view"])q(id).onchange=()=>{
  if(id==="file-view"&&q(id).value.startsWith("folder")){resultView="path";resultType="";}
  recoveryPage=0;renderRecovery();
};
function clearPreview(){
  previewEpoch++;q("preview-text").hidden=q("preview-picture").hidden=true;
  q("preview-text").textContent="";q("preview-picture").width=1;
}
async function bytesFor(mode,entry,offset,current,note){
  const res=await imageRead("preview",{mode,entry,offset},current,note);
  if(!res)return {};
  return {bytes:Uint8Array.from(atob(res.data),c=>c.charCodeAt(0)),total:res.bytes};
}
async function pictureBlob(mode,id,bytes,total,current,note){
  const jpeg=bytes[0]===255&&bytes[1]===216&&bytes[2]===255;
  const png=bytes[0]===137&&bytes[1]===80&&bytes[2]===78&&bytes[3]===71;
  if(!jpeg&&!png)return;
  const blocks=[bytes];
  let pos=bytes.length;
  while(pos<total){
    const part=await bytesFor(mode,id,pos,current,note);
    if(!current())return;
    if(!part.bytes?.length||part.total!==total)throw Error("Picture changed during preview.");
    blocks.push(part.bytes);pos+=part.bytes.length;
  }
  return new Blob(blocks,{type:jpeg?"image/jpeg":"image/png"});
}
q("preview-file").onclick=()=>run(async()=>{
  clearPreview();const epoch=previewEpoch;
  q("file-guide").textContent="Checking file bytes…";
  const extension=inspected.path.at(-1).split(".").at(-1).toLowerCase();
  if("cr2 cr3 nef arw dng raf orf rw2 mov avi mp4 mkv webm mpeg mpg m4v wmv mts m2ts mp3 wav aac flac m4a ogg".split(" ").includes(extension)){
    try{
      const media=await imageRead("media-preview",{mode:q("recovery-mode").value,entry:inspected.id},
        ()=>epoch===previewEpoch,q("file-guide"));
      if(!media||epoch!==previewEpoch)return;
      if(media.data){
        const bytes=Uint8Array.from(atob(media.data),c=>c.charCodeAt(0)),bitmap=await createImageBitmap(new Blob([bytes],{type:media.media_type}));
        if(epoch!==previewEpoch){bitmap.close();return;}
        const canvas=q("preview-picture"),scale=Math.min(1,640/Math.max(bitmap.width,bitmap.height));
        canvas.width=Math.max(1,Math.round(bitmap.width*scale));canvas.height=Math.max(1,Math.round(bitmap.height*scale));canvas.getContext("2d").drawImage(bitmap,0,0,canvas.width,canvas.height);canvas.hidden=false;bitmap.close();
      }else{q("preview-text").textContent=JSON.stringify(media.metadata,null,2);q("preview-text").hidden=false;}
      q("file-guide").textContent=media.engine+" · bounded derivative from the saved file";return;
    }catch{if(epoch!==previewEpoch)return;q("file-guide").textContent="No bounded media derivative. Checking ordinary preview…";}
  }
  const {bytes,total}=await bytesFor(q("recovery-mode").value,inspected.id,0,()=>epoch===previewEpoch,q("file-guide"));
  if(!bytes||epoch!==previewEpoch)return;
  const image=await pictureBlob(q("recovery-mode").value,inspected.id,bytes,total,()=>epoch===previewEpoch,q("file-guide"));
  if(epoch!==previewEpoch)return;
  if(image){
    try{
      const bitmap=await createImageBitmap(image);
      if(epoch===previewEpoch){
        const canvas=q("preview-picture"),scale=Math.min(1,640/Math.max(bitmap.width,bitmap.height));
        canvas.width=Math.max(1,Math.round(bitmap.width*scale));canvas.height=Math.max(1,Math.round(bitmap.height*scale));
        canvas.getContext("2d").drawImage(bitmap,0,0,canvas.width,canvas.height);canvas.hidden=false;
        q("file-guide").textContent=bitmap.width+" × "+bitmap.height+" pixels";
      }
      bitmap.close();return;
    }catch{ /* Corrupt image data can still be inspected as bytes. */ }
  }
  try{
    const text=new TextDecoder("utf-8",{fatal:true}).decode(bytes.slice(0,4096),{stream:bytes.length>4096});
    if(/[\x00-\x08\x0b\x0e-\x1f]/.test(text))throw Error();
    q("preview-text").textContent=text||"(Empty file)";q("preview-text").hidden=false;
    q("file-guide").textContent=total>4096?"First 4 KiB · plain text":"Plain text";
  }catch{q("file-guide").textContent="No safe visual preview. Inspect the file in hex.";}
});
let hexTarget=null,hexEpoch=0;
async function showHex(offset){
  const epoch=++hexEpoch;
  const {bytes,total}=await bytesFor(hexTarget.mode,hexTarget.id,offset,()=>epoch===hexEpoch,
    q("hex-box").open?q("hex-label"):q("file-guide"));
  if(!bytes||epoch!==hexEpoch||!hexTarget)return;
  const lines=[];
  for(let i=0;i<Math.min(512,bytes.length);i+=16){
    const row=bytes.slice(i,i+16);
    lines.push((offset+i).toString(16).padStart(12,"0")+"  "+Array.from(row,b=>b.toString(16).padStart(2,"0")).join(" ").padEnd(47)+"  "+Array.from(row,b=>b>=32&&b<127?String.fromCharCode(b):".").join(""));
  }
  q("hex-label").textContent=hexTarget.label+" · "+fmtBytes(total);
  q("hex-output").textContent=lines.join("\n")||"Empty file";q("hex-offset").value=offset;
  q("hex-prev").disabled=offset===0;q("hex-next").disabled=offset+512>=total;
  hexTarget.offset=offset;if(!q("hex-box").open)q("hex-box").showModal();
}
function openHex(disk){
  hexTarget=disk?{mode:"disk",id:"",label:currentImage.label}:{mode:q("recovery-mode").value,id:inspected.id,label:inspected.path.at(-1)};
  run(()=>showHex(0));
}
q("hex-close").onclick=()=>q("hex-box").close();
q("hex-box").onclose=()=>{hexEpoch++;hexTarget=null;q("hex-output").textContent="";};
q("hex-prev").onclick=()=>run(()=>showHex(Math.max(0,hexTarget.offset-512)));
q("hex-next").onclick=()=>run(()=>showHex(hexTarget.offset+512));
q("hex-form").onsubmit=e=>{e.preventDefault();run(()=>showHex(Number(q("hex-offset").value)));};
q("disk-hex").onclick=()=>openHex(true);
q("file-hex").onclick=()=>openHex(false);
let resultView="path",resultFolder=[],resultType="",listed=[],inspected=null;
function fileGroup(entry){
  if(entry.kind==="dir")return "Folders";
  const ext=entry.path.at(-1).split(".").at(-1).toLowerCase();
  for(const [name,extensions] of [
    ["Pictures","jpg jpeg png gif bmp heic heif tiff tif raw webp svg cr2 cr3 nef arw dng raf orf rw2 psd"],
    ["Documents","pdf doc docx odt txt rtf ppt pptx xls xlsx csv md"],
    ["Video","mov avi mp4 mkv webm mpeg mpg m4v wmv mts m2ts braw nev"],
    ["Audio","mp3 wav aac flac m4a ogg"],
    ["Archives","zip rar tar gz 7z bz2 xz"]
  ])if(extensions.split(" ").includes(ext))return name;
  return "Other files";
}
function isFiltered(){
  return !!(q("size-filter").value||q("date-filter").value||q("recovery-search").value.trim()||resultFolder.length||resultType);
}
function resetResults(view="path",clearSearch=true){
  resultView=view;resultFolder=[];resultType="";recoveryPage=0;inspected=null;
  if(clearSearch){clearPreview();q("recovery-search").value=q("size-filter").value=q("date-filter").value="";}
}
function inspectEntry(entry){
  if(inspected!==entry)clearPreview();
  inspected=entry;
  q("preview-file").hidden=q("file-hex").hidden=!entry||entry.kind==="dir";
  q("file-details").replaceChildren();
  q("file-guide").textContent=entry?(entry.kind==="dir"?"Selecting this folder includes its contents.":"Preview text, PNG and JPEG files."):"Choose a name to inspect its location and size.";
  for(const btn of q("recovery-entries").querySelectorAll("button"))btn.setAttribute("aria-pressed",String(btn.dataset.id===entry?.id));
  q("file-more").hidden=true;q("file-more").open=false;
  if(!entry)return;
  const props=[["Name",entry.path.at(-1)],["Location",entry.path.slice(0,-1).join(" / ")||"Image root"],
    ["Type",fileGroup(entry)],["Status",entry.candidate_method==="content-correlated"?"Content-correlated · name, length and deletion unverified":entry.reconstructed?"Signature only · unverified":entry.deleted?"Deleted · may be overwritten":"Existing entry"]];
  if(entry.kind!=="dir")props.push(["Size",fmtBytes(entry.bytes)]);
  if(entry.mtime_ns)props.push(["Modified",new Date(entry.mtime_ns/1e6).toLocaleString()]);
  q("file-more").hidden=!entry.note;
  q("file-evidence").textContent=entry.note||"";
  fields(q("file-details"),props);
}
function groupResults(items){
  const groups=q("result-groups");groups.replaceChildren();
  const byType=resultView==="type";q("image-path").hidden=byType;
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
  trail(q("image-path"),"Image root",resultFolder,path=>{
    resultFolder=path;recoveryPage=0;q("recovery-search").value="";renderRecovery();
  });
  const nested=items.filter(e=>depth===0||(e.path.length>depth&&resultFolder.every((part,i)=>e.path[i]===part)));
  if(depth)link("Up one level",false,()=>{resultFolder.pop();});
  const folders=new Set();
  for(const e of nested)if(e.path.length>depth+1||e.kind==="dir")folders.add(e.path[depth]);
  for(const name of [...folders].sort())link(name,false,()=>{resultFolder.push(name);q("recovery-search").value="";q("file-view").value=q("file-view").value.includes("grid")?"folder-grid":"folder";},"folder");
  return nested;
}
// Keep paths and selections in tab history, never in a request or a shared URL.
function restoreImageFolder(state){
  if(!state||state.id!==currentImage.id||state.digest!==currentImage.sha256)return false;
  const ids=new Set(imageEntries.map(item=>item.id));
  const folder=state.folder;
  if(folder.length&&!imageEntries.some(e=>folder.every((name,i)=>name===e.path[i])))return false;
  resultFolder=folder.slice();resultType=state.type;resultView=state.view;recoveryPage=state.page;
  selectedRecovery=new Set(state.picked.filter(id=>ids.has(id)));
  q("recover-all").checked=state.all;
  for(const [id,value] of Object.entries(state.controls))q(id).value=value;
  return true;
}
function rememberImageFolder(){
  if(!document.body.dataset.managed||!currentImage||pageId!=="image-detail-panel"||
     q("recovery-controls").hidden||q("recovery-mode").value!=="extract"||scanSnapshot)return;
  const previous=history.state?.imageFolder;
  const controls={};
  for(const id of ["recovery-search","file-view","result-sort","size-filter","date-filter"])controls[id]=q(id).value;
  const next={id:currentImage.id,digest:currentImage.sha256,folder:resultFolder,
    view:resultView,type:resultType,page:recoveryPage,controls,all:q("recover-all").checked,picked:[...selectedRecovery]};
  const changing=previous&&JSON.stringify(previous.folder)!==JSON.stringify(resultFolder);
  const target=new URL(location.href);target.searchParams.set("browse","1");
  try{history[changing?"pushState":"replaceState"]({imageFolder:next},"",target);}catch{
    // A very large selection may exceed browser history storage. Keep it live.
    status("Your browser could not save this view. The current selection remains active.");
  }
}
window.addEventListener("popstate",e=>{
  if(!document.body.dataset.managed||location.hash!=="#image-detail-panel")return;
  const id=new URLSearchParams(location.search).get("image");
  if(!id)return;
  if(currentImage?.id===id&&!q("recovery-controls").hidden&&q("recovery-mode").value==="extract"&&restoreImageFolder(e.state?.imageFolder)){
    clearPreview();renderRecovery();q("found-heading").focus({preventScroll:true});return;
  }
  run(async()=>{
    await openImage({id});
    if(currentImage?.id===id&&new URLSearchParams(location.search).get("browse")==="1")await inspectImage(false);
  });
});
function renderRecovery(){
  const list=q("recovery-entries"),mode=q("recovery-mode").value;
  list.replaceChildren();q("found").hidden=mode==="deep";q("signature-controls").hidden=mode!=="deep";
  if(mode==="deep"){thumbnailEpoch++;scopeSummary();return;}
  const term=q("recovery-search").value.trim().toLocaleLowerCase();
  const candidates=candidatesFor(mode);
  drawFacets(candidates);
  const view=q("file-view").value;
  list.classList.toggle("tiles",view.includes("grid"));
  const matches=groupResults(candidates).filter(e=>criteria(e)&&(term||!view.startsWith("folder")||e.path.length===resultFolder.length+1)&&e.path.join(" / ").toLocaleLowerCase().includes(term));
  const order=q("result-sort").value;
  if(order==="size")matches.sort((a,b)=>b.bytes-a.bytes);
  else if(order==="name")matches.sort((a,b)=>a.path.at(-1).localeCompare(b.path.at(-1)));
  else matches.sort((a,b)=>a.path.join("/").localeCompare(b.path.join("/")));
  q("result-title").textContent=resultType||resultFolder.join(" / ")||(mode==="carve"?(scanSnapshot?.backend==="tsk+unearth"?"Unverified ext4 candidates":"Reconstructed"):mode==="metadata"?"Deleted entries":"Existing entries");
  if(!matches.length)item(list,!term&&view.startsWith("folder")&&q("result-groups").querySelectorAll("button").length>1+Number(resultFolder.length>0)?"Open a folder above to see its contents.":mode==="carve"&&scanSnapshot?.running?"Searching for candidates…":"No matching paths. Reset filters or change the recovery method.");
  const pages=Math.max(1,Math.ceil(matches.length/100));
  recoveryPage=Math.min(recoveryPage,pages-1);
  q("recovery-page").hidden=pages===1;
  q("recovery-page-label").textContent=(pages>1?"Page "+(recoveryPage+1)+" of "+pages+" · ":"")+matches.length+" of "+candidates.length;
  q("recovery-prev").disabled=recoveryPage===0;q("recovery-next").disabled=recoveryPage>=pages-1;
  listed=matches.slice(recoveryPage*100,(recoveryPage+1)*100);
  thumbnailEpoch++;q("thumbnail-note").hidden=true;q("load-thumbs").disabled=false;
  q("load-thumbs").hidden=!view.includes("grid")||!listed.some(canThumbnail);
  q("select-shown").disabled=!listed.some(e=>e.kind!=="dir");
  for(const e of listed){
    const li=document.createElement("li"),cb=document.createElement("input"),size=document.createElement("small");
    cb.type="checkbox";cb.checked=q("recover-all").checked||selectedRecovery.has(e.id);cb.disabled=q("recover-all").checked;
    cb.setAttribute("aria-label","Select "+e.path.join(" / "));
    cb.onchange=()=>{if(cb.checked)selectedRecovery.add(e.id);else selectedRecovery.delete(e.id);inspectEntry(e);scopeSummary();};
    const detail=actionButton(view.startsWith("folder")?e.path.at(-1):e.path.join(" / "),()=>{
      if(view.startsWith("folder")&&e.kind==="dir"){resultFolder=[...e.path];recoveryPage=0;renderRecovery();}
      else inspectEntry(e);
    },e.kind==="dir"?"folder":categoryArt[categories.indexOf(fileGroup(e))]);
    detail.dataset.id=e.id;size.textContent=e.kind==="dir"?"Folder":fmtBytes(e.bytes);
    li.append(cb,detail,size);list.append(li);
  }
  inspectEntry(listed.includes(inspected)?inspected:listed[0]);scopeSummary();
}
let thumbnailEpoch=0;
function canThumbnail(e){return e.kind==="file"&&/\.(png|jpe?g)$/i.test(e.path.at(-1));}
q("load-thumbs").onclick=()=>run(async()=>{
  const epoch=++thumbnailEpoch,mode=q("recovery-mode").value;
  q("load-thumbs").disabled=true;
  const images=listed.filter(canThumbnail).slice(0,8);
  const note=q("thumbnail-note");note.hidden=false;note.textContent="Checking up to eight images on this page…";
  let loaded=0;
  try{
    for(const entry of images){
      if(epoch!==thumbnailEpoch)return;
      const {bytes,total}=await bytesFor(mode,entry.id,0,()=>epoch===thumbnailEpoch,note);
      if(!bytes||epoch!==thumbnailEpoch)return;
      const image=await pictureBlob(mode,entry.id,bytes,total,()=>epoch===thumbnailEpoch,note);
      if(!image||epoch!==thumbnailEpoch)continue;
      let bitmap;
      try{bitmap=await createImageBitmap(image);}catch{continue;}
      try{
        if(epoch!==thumbnailEpoch)return;
        const btn=[...q("recovery-entries").querySelectorAll("button")].find(b=>b.dataset.id===entry.id);
        const thumb=document.createElement("canvas"),scale=Math.min(1,180/Math.max(bitmap.width,bitmap.height));
        thumb.width=Math.max(1,Math.round(bitmap.width*scale));thumb.height=Math.max(1,Math.round(bitmap.height*scale));
        thumb.getContext("2d").drawImage(bitmap,0,0,thumb.width,thumb.height);
        btn.firstElementChild.replaceWith(thumb);loaded++;
      }finally{bitmap.close();}
    }
  }finally{
    if(epoch===thumbnailEpoch){note.textContent=loaded+" of "+images.length+" previews loaded · up to eight per page";q("load-thumbs").disabled=false;}
  }
});
q("extra-filters").onclick=()=>{
  const panel=q("extra-filter-panel");panel.hidden=!panel.hidden;
  q("extra-filters").setAttribute("aria-expanded",String(!panel.hidden));
};
q("review-choice").onclick=()=>{q("recovery-name").focus();q("recovery-name").scrollIntoView({block:"center"});};
q("by-path").onclick=()=>{resetResults("path",false);renderRecovery();};
q("by-type").onclick=()=>{if(q("file-view").value.startsWith("folder"))q("file-view").value="list";resetResults("type",false);renderRecovery();};
q("clear-filters").onclick=()=>{q("file-view").value="list";resetResults(resultView);renderRecovery();};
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
q("recovery-mode").onchange=()=>{clearPreview();selectedRecovery.clear();resetResults();renderRecovery();};

let catalogSessions=[];
async function refreshCatalogSessions(){
  q("catalog-sessions").replaceChildren(new Option("None saved",""));catalogSessions=[];
  if(!currentImage)return;
  const image=currentImage.id,epoch=imageOpenEpoch;
  let result;
  try{result=await api("images/"+image+"/catalog/sessions");}
  catch(error){if(currentImage?.id===image&&epoch===imageOpenEpoch){q("catalog-sessions").replaceChildren(new Option("Unavailable",""));for(const id of ["catalog-session-save","catalog-session-load","catalog-session-delete"])q(id).disabled=true;}return;}
  if(currentImage?.id!==image||epoch!==imageOpenEpoch)return;
  for(const id of ["catalog-session-save","catalog-session-load","catalog-session-delete"])q(id).disabled=false;
  catalogSessions=result.sessions;
  for(const session of catalogSessions)q("catalog-sessions").append(new Option(session.name,session.id));
}
q("catalog-session-save").onclick=()=>run(async()=>{
  const name=q("catalog-session-name").value.trim();if(!name)throw new Error("Enter a saved search name.");
  await api("images/"+currentImage.id+"/catalog/sessions",{name,query:{query:q("recovery-search").value.trim()}});await refreshCatalogSessions();status("Recovery search saved");
});
q("catalog-session-load").onclick=()=>{const session=catalogSessions.find(x=>x.id===q("catalog-sessions").value);if(!session)return;q("recovery-search").value=session.query.query||"";recoveryPage=0;renderRecovery();};
q("catalog-session-delete").onclick=()=>run(async()=>{const session=q("catalog-sessions").value;if(!session)return;await api("images/"+currentImage.id+"/catalog/sessions/delete",{session});await refreshCatalogSessions();});
q("recover-start").onclick=()=>run(async()=>{
  const mode=q("recovery-mode").value;const types=["pdf","png"].filter(x=>q("sig-"+x).checked);
  requireName("recovery-name");
  if(mode!=="deep"&&q("recover-all").checked&&isFiltered()&&!confirm("Recover ALL entries, including those hidden by search or filters? Cancel to select specific paths."))return;
  if(mode==="deep"&&!types.length)throw new Error("Select at least one signature type");
  await api("images/"+currentImage.id+"/recover",{root:selected,parts:[...parts],name:q("recovery-name").value,mode,selection:mode==="carve"&&q("recover-all").checked?imageEntries.map(e=>e.id):mode==="deep"||q("recover-all").checked?null:[...selectedRecovery],types,free_only:mode==="deep"&&q("free-only").checked,...scheduled("recovery-schedule")});
  jobSubmitted("Recovery queued. Original USB is not required.");await refreshJobs();
});
async function openArchiveReport(j){
  const r=await api("archive-jobs/"+j);q("archive-report-panel").hidden=false;
  const receipt=q("recovery-receipt");receipt.replaceChildren();receipt.hidden=r.operation!=="recovery";
  if(!receipt.hidden){
    const files=r.entries.filter(e=>e.kind==="file"),title=document.createElement("h3");
    title.textContent=(r.state==="completed"?"Recovery complete"+(r.recovery_provenance?.includes("candidate")?" (candidate export only)":""):"Recovery "+r.state)+" · "+files.length+(files.length===1?" file · ":" files · ")+fmtBytes(files.reduce((n,e)=>n+e.bytes,0));
    const where=document.createElement("p");where.textContent=r.image.label+" → "+r.destination.join(" / ");
    receipt.append(title,where);
    if(r.state==="completed")receipt.append(actionButton("Open recovery folder",()=>{visitFolder(r.destination.slice(1),r.destination[0]);go("destinations");},"folder"));
  }
  const details=[["State",r.state],["Operation",r.operation],["Details",r.detail],["Output",r.destination.join(" / ")],["Image",r.image.label],["Historical image checksum",r.image.sha256||"Not saved"],["Current saved image",r.image.availability?.state||"Not checked"],["Chain",r.image.chain_state||"None"]];
  if(r.operation==="recovery"){
    details.push(["Recovery provenance",r.recovery_provenance||"Historical job; unknown"]);
    if(r.recovery_source_revision)details.push(["Unearth source revision",r.recovery_source_revision]);
    if(typeof r.recovery_inspection_opt_in==="boolean")details.push(["Unearth inspection opt-in",r.recovery_inspection_opt_in?"Yes (unverified bytes)":"No"]);
    if(r.recovery_candidate_methods?.length)details.push(["Candidate methods",r.recovery_candidate_methods.join(", ")]);
    if(r.recovery_engine)details.push(["Recovery engine",r.recovery_engine],["Search domain",r.recovery_domain==="ext4"?"TSK-selected ext4 volume":r.recovery_domain==="free"?"Clean mirrored FAT16 free space":"Whole saved image"]);
    if(r.acquisition_job)details.push(["Saved image acquisition",r.acquisition_job],["Source release receipt",r.acquisition_release_recorded?"Recorded":"Historical receipt unavailable"]);
    if(r.parent_job)details.push(["Automatic chain parent",r.parent_job]);
    if(r.retry_of)details.push(["Retry of",r.retry_of]);
  }
  if(r.operation==="image"&&r.image.coverage){
    const coverage=r.image.coverage;
    details.push(["Logical image size",fmtBytes(coverage.size)],
      ["Allocated output space",Number.isInteger(r.output_allocated_bytes)?fmtBytes(r.output_allocated_bytes):"Unknown"],
      ["Readable",fmtBytes(coverage.readable_bytes)],["Unreadable",fmtBytes(coverage.unreadable_bytes)],
      ["Unresolved",fmtBytes(coverage.untried_bytes)]);
    if(Number.isInteger(r.native_retry_passes_reserved))details.push(["GNU retry passes reserved",r.native_retry_passes_reserved+" / "+r.image.retry_passes]);
  }
  if(r.operation==="image"){
    if(!r.image.coverage)details.push(["Coverage","Unknown; review required"]);
    if(r.capture_domain)details.push(["Selected bytes",fmtBytes(r.capture_domain.bytes)],["Selected readable",fmtBytes(r.capture_domain.readable_bytes)],["Excluded bytes",fmtBytes(r.capture_domain.excluded_bytes)]);
    if(r.native_map_checkpoint){
      const map=r.native_map_checkpoint;
      details.push(["Map publication",map.publication]);
      if(map.publication==="committed"&&map.map_file_matches&&map.status_bytes){
        for(const [label,key] of [["Finished (+)","+"],["Bad sectors (-)","-"],["Non-tried (?)","?"],["Non-trimmed (*)","*"],["Non-scraped (/)","/"]])details.push([label,fmtBytes(map.status_bytes[key])]);
      }
    }
  }
  fields(q("archive-report"),details);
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
  const ioCaps=s.kernel.io_limits==null?"Unknown":Object.entries(s.kernel.io_limits).map(([device,caps])=>device+" "+Object.entries(caps).map(([key,value])=>key+" "+(key.endsWith("bps")?fmtBytes(value)+"/s":value+"/s")).join(", ")).join(" · ")||"No finite cap visible";
  fields(q("effective-limits"),[["Requested",s.requested.cpu+" CPU / "+s.requested.ram_gib+" GiB"],["Observed hard CPU cap",s.kernel.cpu??"Unavailable"],["Observed hard RAM cap",fmtBytes(s.kernel.memory_bytes)],["Aggregate CPU usage",cpuDelta==null?"Unknown":cpuDelta.toFixed(2)+" CPU equivalents"],["Aggregate RAM usage",fmtBytes(s.kernel.memory_used)],["Kernel storage I/O totals",s.kernel.io_bytes?fmtBytes(s.kernel.io_bytes.rbytes)+" read / "+fmtBytes(s.kernel.io_bytes.wbytes)+" written":"Unavailable"],["Observed device I/O caps",ioCaps],["Memory pressure events",s.kernel.memory_events?.oom==null?"Unknown":String(s.kernel.memory_events.oom)+" OOM events"],["Admission slots",s.effective_slots+(s.slot_change_pending?" (draining active jobs and previews)":"")],["Copy rate",s.requested.rate_mib==null?"Unlimited":s.requested.rate_mib+" MiB/s"]]);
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
  const activation=data.activation,isDplus=data.mode==="D+";
  setupSteps=data.setup_steps;renderSetupGuide();
  dplusEnabled=activation.effective===true;
  dplusReleasePending=activation.release_unconfirmed===true;
  q("activation-request").checked=activation.requested;
  q("activation-choice").hidden=isDplus;
  q("activation-save").hidden=isDplus;
  q("dplus-toggle").hidden=!isDplus;
  q("dplus-toggle").textContent=dplusReleasePending?"Retry disable D+":dplusEnabled?"Disable D+":"Enable D+";
  q("activation-status").textContent=activation.state+" · "+activation.note;
  q("activation-checks").replaceChildren();
  for(const check of activation.checks)item(q("activation-checks"),check.detail,check.passed?"Verified":"Not qualified");
  fields(q("diagnostics-summary"),[["Version",data.version],["Method",data.mode],["Authorized destinations",data.destinations.authorized],
    ["Available destinations",data.destinations.available],["Pending review",data.destinations.pending_review],
    ["Source approvals pending review",data.source_approvals_pending_review],
    ["Approved physical ports",data.source_access.physical_approved_ports],["Physical read-only proof",data.source_access.physical_protection],["Reviewed native import",data.reviewed_native_import],["Reviewed native imaging",data.reviewed_native_imaging],[data.mode==="D+"?"D+ authority":"Guest authority",data.source_access.inventory?.authority?.state||"Not active"],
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
q("dplus-toggle").onclick=()=>run(async()=>{
  const requested=!dplusEnabled&&!dplusReleasePending;
  const result=await api("activation",{requested});
  dplusEnabled=result.effective===true;
  await refresh();
  status(dplusReleasePending?"D+ blocked: source release unconfirmed. Keep the device attached and retry disable.":
    result.state==="unavailable"?"D+ helper unavailable; source release is not verified.":
    dplusEnabled?"D+ enabled. Connect an eligible USB device.":requested?"D+ could not be enabled.":"D+ disabled. Active device access was revoked.");
});
q("diagnostics-refresh").onclick=()=>run(refreshDiagnostics);
async function refresh(){
  try{
    const setup=await api("setup");
    loggedIn=true;
    currentMode=setup.mode;
    reviewedPhysical=currentMode==="C"||(currentMode==="D+"&&(setup.reviewed_c_import||setup.reviewed_c_imaging||setup.reviewed_c_imaging_pending));
    renderSetup(setup);
    q("registry-panel").hidden=q("devices-nav").hidden=currentMode==="D+"&&!reviewedPhysical;
    q("physical-inventory").hidden=!reviewedPhysical;
    for(const id of ["imaging-nav","image-panel"])q(id).hidden=!(setup.synthetic_test||setup.reviewed_c_imaging||setup.reviewed_c_imaging_pending);
    for(const id of ["import-nav","import-panel"])q(id).hidden=!(setup.synthetic_test||setup.reviewed_c_import);
    q("drive-start-note").hidden=!setup.reviewed_c_import;
    q("recover-connected").hidden=!setup.reviewed_c_import;
    q("library-panel").hidden=false;
    q("native-source").hidden=!setup.native_sample;
    if(setup.synthetic_test||setup.reviewed_c_import||setup.reviewed_c_imaging||setup.reviewed_c_imaging_pending){
      await refreshSources();
      q("floor").value=setup.minimum_free_bytes/2**30;
    }
    if(reviewedPhysical)await refreshPhysical(true);
    await folders();
    await Promise.all([refreshAccess(),refreshJobs(),loadPerformance(),refreshDiagnostics()]);
    q("workspace").hidden=false;
    enableWorkspace(setup);
    if(setup.managed_usb){
      document.body.dataset.managed="yes";q("logout").hidden=true;
      document.querySelector(".layout > .notice").hidden=true;
      if(!q("shared-css")){
        const css=document.createElement("link");css.id="shared-css";css.rel="stylesheet";css.href="/assets/workspace.css";document.head.append(css);
        run(managedArchive);
      }
      const routes={"dashboard":"home","registry-panel":"drives","destinations":"destination","import-panel":"browser","image-panel":"imaging","setup-panel":"devices","settings-panel":"preferences","diagnostics-panel":"diagnostics"};
      for(const a of q("sections").querySelectorAll("a")){
        const route=routes[a.hash.slice(1)];
        if(route){a.href="/#"+route;a.hidden=false;a.onclick=e=>{e.preventDefault();e.stopPropagation();location.assign(a.href);};}
      }
    }
  }catch(error){
    if(!loggedIn)q("login-panel").hidden=false;
    else if(!ready)showSetupError();
    throw error;
  }
}

let accessRefreshGeneration=0, pendingAccessSignature=null;
async function refreshAccess(){
  const generation=++accessRefreshGeneration;
  const data=await api("destination-access");
  if(generation!==accessRefreshGeneration)return;
  q("access-role").textContent=data.role==="administrator"?"Local administrator · registered roots only":"Operator · requests require independent administrator review";
  q("access-requests").replaceChildren();
  for(const entry of data.requests)item(q("access-requests"),entry.requested+(entry.root?" → "+entry.root:""),entry.status);
  if(!data.requests.length)item(q("access-requests"),"No destination requests.");
  const isAdmin=data.role==="administrator";
  q("access-review").hidden=!isAdmin;
  for(const id of ["floor","save-floor","activation-request","activation-save","dplus-toggle"])q(id).disabled=!isAdmin;
  for(const field of q("performance-form").querySelectorAll("input,select,button"))field.disabled=!isAdmin;
  q("settings-role-note").hidden=isAdmin;
  // An unchanged authoritative review snapshot must not detach a selected
  // request card while the administrator is explicitly choosing its root.
  const pendingSignature=JSON.stringify([data.role,data.pending,data.registered_roots]);
  if(pendingSignature!==pendingAccessSignature){
    pendingAccessSignature=pendingSignature;
    q("access-pending").replaceChildren();
    for(const entry of data.pending){
      const li=document.createElement("li"),title=document.createElement("p");li.className="access-review-card";title.textContent=entry.username+": "+entry.requested;li.append(title);
      const label=document.createElement("label");label.textContent="Approve exact registered root";
      const matches=data.registered_roots.filter(root=>root.path===entry.requested);
      const select=document.createElement("select"),blank=document.createElement("option");blank.value="";blank.textContent=matches.length?"Select a root":"No exact registered root";select.append(blank);select.disabled=!matches.length;
      for(const root of matches){const option=document.createElement("option");option.value=root.id;option.textContent=root.label+" · "+root.path;select.append(option);}
      label.append(select);li.append(label);
      const actions=document.createElement("div");actions.className="actions";
      const approve=document.createElement("button"),deny=document.createElement("button");approve.className="secondary";deny.className="secondary";approve.textContent="Approve";deny.textContent="Deny";approve.disabled=true;
      select.onchange=()=>{approve.disabled=!select.value;};
      approve.onclick=()=>run(async()=>{await api("destination-access/review",{request_id:entry.id,decision:"approve",root:select.value});await refreshAccess();status("Registered destination granted");});
      deny.onclick=()=>run(async()=>{await api("destination-access/review",{request_id:entry.id,decision:"deny"});await refreshAccess();status("Request denied");});
      actions.append(approve,deny);li.append(actions);q("access-pending").append(li);
    }
    if(!data.pending.length)item(q("access-pending"),"No requests from other operators.");
  }
  q("access-grants").replaceChildren();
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
  photo:"M3 4h18v16H3z M3 16l5-5 5 5 3-3 5 5 M15 9a2 2 0 1 1-4 0 2 2 0 0 1 4 0",
  film:"M3 4h18v16H3z M7 4v16 M17 4v16 M3 9h4m10 0h4M3 15h4m10 0h4M7 12h10",
  music:"M9 17V5l11-2v12 M9 17a3 3 0 1 1-6 0 3 3 0 1 1 6 0 M20 15a3 3 0 1 1-6 0 3 3 0 1 1 6 0",
  package:"M3 7l9-5 9 5v10l-9 5-9-5z M3 7l9 5 9-5 M12 12v10 M8 5l9 5",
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
  dashboard:["Dashboard"],"registry-panel":["Connected drives"],destinations:["Folders"],
  "import-panel":["Import files"],"image-panel":["Create disk image"],"library-panel":["Image library"],
  "recover-home":["Recover files"],"reports-start":["History and reports"],
  "image-detail-panel":["Image details","library-panel"],"history-panel":["Transfers"],
  "report-panel":["Import report","history-panel"],"archive-report-panel":["Archive report","history-panel"],
  "settings-panel":["Settings"],"activation-panel":["USB protection","settings-panel"],
  "setup-panel":["Setup guide"],"diagnostics-panel":["Diagnostics"],"checks-panel":["System checks","diagnostics-panel"],
  "sample-panel":["Test import","diagnostics-panel"]
};
let pageId="",returnTo=null,ready=false,dplusEnabled=false,dplusReleasePending=false;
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
  if(id!=="image-detail-panel"){clearPreview();hexEpoch++;thumbnailEpoch++;}
  // Refreshes can complete while the user is choosing a mobile destination.
  // Only an actual navigation or an unavailable view should close the menu.
  if(focus||pageId!==id)layoutMenu();
  pageId=id;q("return-image").hidden=!currentImage;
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
  if(id==="destinations")run(refreshAccess);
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
  const sig=JSON.stringify(list.map(d=>[d.id,d.label,d.size,d.authorization,d.busy,d.port,d.automatic_continuation]));
  if(container.dataset.state===sig)return;
  container.dataset.state=sig;container.replaceChildren();
  if(!list.length){item(container,reviewedPhysical?"Open Devices to review discovery and protection.":"No sample drives connected.");return;}
  for(const d of list){
    const li=document.createElement("li"),label=document.createElement("strong"),sub=document.createElement("small"),meta=document.createElement("div");
    label.textContent=d.label;sub.textContent=d.port+" · "+fmtBytes(d.size)+" in volumes";
    meta.append(label,sub);li.append(icon("drive"),meta);
    const permission=document.createElement("span");
    permission.textContent=d.automatic_continuation?"Continuing import":d.busy?"In use":({once:"Allowed once",remembered:"Approved",blocked:"Blocked"})[d.authorization]||"Needs approval";
    permission.dataset.access=d.authorization;permission.className="permission";li.append(permission);
    const b=document.createElement("button"),imaging=reviewedPhysical&&!d.reviewed_c_import&&d.reviewed_c_imaging;
    b.className="secondary";b.textContent=imaging?"Create disk image":"Import files";
    b.setAttribute("aria-label",b.textContent+" from "+d.label);
    b.onclick=()=>{q("import-source").value=d.id;q("import-source").onchange();go(imaging?"image-panel":"import-panel");};
    li.append(b);container.append(li);
  }
}
function showSetupError(){
  q("workspace").hidden=true;
  q("load-failed").hidden=false;
}
q("try-again").onclick=()=>location.reload();
function enableWorkspace(setup){
  q("home-image").hidden=!(setup.synthetic_test||setup.reviewed_c_imaging||setup.reviewed_c_imaging_pending);
  q("home-import").hidden=!(setup.synthetic_test||setup.reviewed_c_import);
  q("home-devices").closest(".panel").hidden=setup.mode==="D+";
  q("dashboard-description").setAttribute("data-mode",setup.mode);
  q("drive-heading").textContent=setup.synthetic_test?"Sample drives":"Device access";
  q("dashboard-description").textContent=setup.synthetic_test?"Use a sample drive or open a saved image.":setup.reviewed_c_import?"Select an approved drive, then choose where to save your files.":setup.mode==="D+"?"Open a saved image or check USB access in Settings.":"Open an authorized saved image to browse or recover files.";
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
    const stateHidden=filter!=="all"&&!(filter==="active"?["running","queued"].includes(s):filter==="attention"?["interrupted","failed"].includes(s):filter===s);
    row.hidden=stateHidden||(historyMatches!==null&&!historyMatches.has(row.dataset.jobId));
    if(!row.hidden)visible++;
  }
  q("empty-filter").hidden=visible>0;
}
q("job-filter").onchange=filterJobs;
for(const button of document.querySelectorAll("[data-reports]")){
  button.onclick=()=>{
    historyMatches=null;q("history-search").value="";
    q("job-filter").value=button.dataset.reports;filterJobs();go("history-panel");
    if(button.dataset.reports==="all")q("history-search").focus();
  };
}
let historyMatches=null,shownNotifications=[];
q("history-search-form").onsubmit=e=>run(async()=>{e.preventDefault();const term=q("history-search").value.trim();if(!term){historyMatches=null;filterJobs();return;}historyMatches=new Set();let offset=0,total=1;while(offset<total){const result=await api("history/search?"+new URLSearchParams({q:term,limit:"100",offset:String(offset)}));for(const job of result.jobs)historyMatches.add(job.id);total=result.total;offset+=result.jobs.length;if(!result.jobs.length)break;}filterJobs();});
q("history-search-clear").onclick=()=>{q("history-search").value="";historyMatches=null;filterJobs();};
async function refreshNotifications(){
  const result=await api("notifications?unread=true");shownNotifications=result.notifications.map(x=>x.id);q("notifications").replaceChildren();
  for(const notice of result.notifications)item(q("notifications"),notice.kind+" · "+notice.detail,new Date(notice.created*1000).toLocaleString());
  if(!result.notifications.length)item(q("notifications"),"No unread job notifications");
}
q("notifications-read").onclick=()=>run(async()=>{if(shownNotifications.length)await api("notifications/ack",{notifications:shownNotifications});await refreshNotifications();});
q("return-image").onclick=()=>go("image-detail-panel");
function scopeSummary(){
  const mode=q("recovery-mode").value,all=q("recover-all").checked;
  const group=candidatesFor(mode),count=group.length;
  const picked=group.filter(e=>all||selectedRecovery.has(e.id));
  const size=(!all&&picked.length!==selectedRecovery.size)||picked.some(e=>e.kind==="dir")?"": " · "+fmtBytes(picked.reduce((n,e)=>n+e.bytes,0));
  const term=isFiltered();
  const types=["pdf","png"].filter(t=>q("sig-"+t).checked).map(t=>t.toUpperCase());
  const scope=mode==="deep"?(types.length?"Scan for "+types.join(", ")+(q("free-only").checked?" in free space":" on the whole image"):"Choose a file type") :
    all?"All "+count+(count===1?" entry":" entries")+(term?", including any hidden by search or filters":""):selectedRecovery.size+(selectedRecovery.size===1?" selected path":" selected paths")+", including folder contents";
  const hidden=all||mode==="deep"?0:[...selectedRecovery].filter(id=>!listed.some(e=>id===e.id)).length;
  q("recovery-scope").textContent=scope+(mode==="deep"?"":size)+(mode==="carve"&&scanSnapshot?.running?" · Queued until search pauses or finishes":"")+(hidden?" ("+hidden+" outside this page)":"")+" → "+destinationName()+" / "+(q("recovery-name").value||"(new folder)")+startTime("recovery-schedule");
  q("recovery-scope").classList.toggle("caution",mode!=="deep"&&all&&!!term);
  q("extra-filters").textContent="Size & date"+(q("size-filter").value||q("date-filter").value?" •":"");
  q("review-choice").textContent=picked.length?"Choose destination ("+picked.length+")":"Choose destination";
  q("review-choice").disabled=!picked.length;
  rememberImageFolder();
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

function setAppearance(dark){
  document.documentElement.classList.toggle("dark",dark);
  q("theme").setAttribute("aria-pressed",String(dark));
}
try{setAppearance((localStorage.getItem("xel-appearance")|| (matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light"))==="dark");}catch{setAppearance(false);}
q("theme").onclick=()=>{
  const dark=!document.documentElement.classList.contains("dark");setAppearance(dark);
  try{localStorage.setItem("xel-appearance",dark?"dark":"light");}catch{}
};


// Managed archive and USB use the same persistent shell. Standalone archives
// keep their original authentication, navigation and runtime controls.
async function managedArchive(){
  if(!q("rail")){
    XelUI.shell(true);
    q("image-detail-panel").querySelector("h2").textContent="Saved disk image";
    q("recovery-theme").onclick=()=>q("rail").querySelector(".mode").click();
    const update=async()=>{if(!document.hidden)try{XelUI.update({...await api("usb"),archive:await api("jobs")});}catch{q("running-link").textContent="Reconnecting";}};
    update();setInterval(update,5000);
    q("image-remove").onclick=()=>run(async()=>{
      await api("library/"+currentImage.id+"/remove",{});
      q("image-close").click();
    });
    const dialog=q("delete-dialog");
    let pending=null;
    q("image-delete").onclick=()=>run(async()=>{
      const i=currentImage;
      const data=await api("usb");
      if(i!==currentImage)return;
      const root=data.destinations.find(d=>d.id===i.location[0]);
      q("delete-path").textContent=[root?.label||i.location[0],...i.location.slice(1)].join("/");
      q("delete-label").textContent=i.label+" · "+fmtBytes(i.size);
      pending=i.id;q("delete-error").textContent="";dialog.showModal();
    });
    q("cancel-image-delete").onclick=()=>dialog.close();
    q("confirm-image-delete").onclick=async e=>{
      const b=e.currentTarget;b.disabled=true;
      try{
        q("delete-error").textContent="Checking the image before deletion. Large images can take time.";
        await api("library/"+pending+"/delete",{});
        dialog.close();q("image-close").click();
      }catch(err){q("delete-error").textContent=err.message;}
      finally{b.disabled=false;}
    };
    const params=new URLSearchParams(location.search);
    if(params.has("image")){
      const id=params.get("image");
      showPage("library-panel");
      await openImage({id});
      if(params.get("browse")==="1"&&currentImage?.id===id)await inspectImage(false);
    }
  }
  await removedListings();
}
async function removedListings(){
  const list=q("removed-list"),rows=await api("unlisted");
  list.replaceChildren();
  q("removed-images").hidden=!rows.length;
  for(const image of rows){
    const row=document.createElement("li"),b=document.createElement("button");
    row.textContent=image.label+" · "+fmtBytes(image.size);
    b.textContent="Restore listing";b.onclick=()=>run(async()=>{
      await api("library/"+image.id+"/restore",{});await refreshLibrary();
    });
    row.append(b);list.append(row);
  }
}
