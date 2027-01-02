"use strict";
const by=id=>document.getElementById(id);
XelUI.shell();
const selected=new Map(),lengths=new Map();let selectionKey="";
let parts=[],last="",loading=false,sequence=0;
function text(tag,value){const n=document.createElement(tag);n.textContent=value;return n;}
function size(n){
  let i=0;
  while(n>=1024 && i<6){n/=1024;i++;}
  return n.toFixed(i?1:0)+" "+["B","KiB","MiB","GiB","TiB","PiB","EiB"][i];
}
function warn(e){by("error").hidden=false;by("error").textContent=e.message;by("error").scrollIntoView({block:"nearest"});}
function handle(fn){return async e=>{
  e.preventDefault();by("error").hidden=true;
  const target=e.currentTarget;
  target.disabled=true;
  try{await fn();}catch(err){warn(err);}finally{if(target.isConnected)target.disabled=false;}
};}
function button(label,fn,secondary=true){
  const n=text("button",label);if(secondary)n.className="secondary";n.onclick=handle(fn);return n;
}
async function request(path,data){
  const res=await fetch("/api/"+path,data?{method:"POST",headers:{"X-Xel-Request":"1","Content-Type":"application/json"},body:JSON.stringify(data)}:{});
  if(!res.ok)throw Object.assign(Error((await res.json().catch(()=>({}))).detail || "Xel could not finish this action."),{terminal:res.status>=400&&res.status<500});
  return res.json();
}
let root=localStorage.getItem("xel-root")||"archive",poolStamp="";
const usb=data=>request("usb",data?{...data,root}:undefined);
function submission(){
  let body="",id="";
  return async (url,payload)=>{
    const value=JSON.stringify(payload);
    if(body!==value){
      id=Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,"0")).join("");
      body=value;
    }
    let result;
    try{result=await request(url,{...payload,requestId:id});}
    catch(e){
      if(e.terminal)throw e;
      result=await request(url,{action:"lookup",requestId:id});
      if(!result.job)throw Error("Start unconfirmed. Check Jobs on TrueNAS before trying again.");
    }
    body="";
    return result;
  };
}
async function chooseRoot(key){
  root=key;localStorage.setItem("xel-root",key);localStorage.removeItem("xel-default-folder");
  parts=[];by("locations").replaceChildren();by("path").textContent="";
  poolStamp="";await refresh();await folders([]);
}
by("destinations").onchange=handle(()=>chooseRoot(by("destinations").value));
let folderRequest=0,shortcutRequest=0;
async function folders(path,refreshLinks=false){
  const key=root,ticket=++folderRequest;
  const {names,prefix}=await usb({action:"folders",parts:path});
  if(root!==key||ticket!==folderRequest)return;
  parts=path;
  by("path").textContent=[prefix||"Xel imports",...parts].join("/");
  by("bookmark").hidden=!parts.length;

  by("up").hidden=!parts.length;
  by("folders").replaceChildren(...names.map(name=>button(name,()=>folders([...path,name]))));
  if(refreshLinks||!by("locations").children.length)await locations();
}
async function locations(action="locations",path=[]){
  const key=root,ticket=++shortcutRequest;
  const {saved=[]}=await usb({action,parts:path});
  if(root!==key||ticket!==shortcutRequest)return;
  const list=by("locations"); list.replaceChildren();
  for(const entry of saved){
    const row=document.createElement("div");row.className="line";
    row.append(button(entry.join(" / "),()=>folders(entry)),button("Forget shortcut",()=>locations("forget-location",entry)));
    list.append(row);
  }
}
by("add-destination").onsubmit=handle(async()=>{
  const key=by("choose-pool").value,name=by("new-destination").value.trim();
  if(!key)throw Error("Choose a writable pool in Settings.");
  if(!name)throw Error("Name your destination folder.");
  await request("usb",{action:"mkdir",root:key,parts:[],name});
  await request("usb",{action:"save-location",root:key,parts:[name]});
  await chooseRoot(key);
  await folders([name]);
  localStorage.setItem("xel-default-folder",JSON.stringify({root,parts}));
  by("new-destination").value="";
  by("destination-status").textContent="New transfers go to "+by("path").textContent;
});
by("bookmark").onclick=handle(()=>locations("save-location",parts));
async function preview(item,entry,offset=0){
  const id=++sequence,box=by("files");
  const data=await XelExplorer.read(id,item,{action:"preview",parts:entry.path,offset});
  if(!data||id!==sequence)return;
  const bytes=Uint8Array.from(atob(data.content),c=>c.charCodeAt(0));
  const content=new TextDecoder().decode(bytes);
  const close=button("Back to folder",()=>explore(item,"browse",entry.path.slice(0,-1)));
  if(!offset&&window.XelRecovery?.imageType(data.content)){
    const canvas=document.createElement("canvas"),note=text("p","Loading picture…");
    box.replaceChildren(close,text("p",entry.path.join(" / ")+" · "+size(data.size)),note);
    try{
      const current=()=>id===sequence&&location.hash==="#browser";
      const read=async offset=>{
        const part=await XelExplorer.read(id,item,{action:"preview",parts:entry.path,offset});
        return {offset,size:part?.size,data:part?.content};
      };
      if(await XelRecovery.renderPicture(entry,{data:data.content,size:data.size},canvas,960,current,read)){
        canvas.setAttribute("aria-label","File preview");
        canvas.style.maxWidth="100%";
        box.replaceChildren(close,text("p",entry.path.join(" / ")+" · "+size(data.size)),canvas);
      }
    }catch{if(id===sequence)note.textContent="Picture unavailable. The file may be incomplete or damaged.";}
    return;
  }
  const pre=text("pre",content.includes("\0")?Array.from(bytes,b=>b.toString(16).padStart(2,"0")).join(" "):content);
  box.replaceChildren(close,text("p",entry.path.join(" / ")+" · "+size(data.size)),pre);
  if(offset)box.append(button("Previous",()=>preview(item,entry,Math.max(0,offset-65536))));
  if(offset+bytes.length<data.size)box.append(button("Next",()=>preview(item,entry,offset+bytes.length)));
}
const sourcesToggle=by("sources-toggle");
function showSources(open){
  sourcesToggle.setAttribute("aria-expanded",String(open));
}
sourcesToggle.onclick=()=>showSources(sourcesToggle.getAttribute("aria-expanded")!=="true");
async function explore(item,action,path=[],page=0,query="",openFirst=false,initial=null){
  showSources(false);
  const id=++sequence,box=by("files"),scan=action==="deleted";
  const state={connection:item.connection,action,path,page,query};
  const key=JSON.stringify(state);
  if(location.hash!=="#browser"||history.state?.folder!==key){
    history.pushState({folder:key},"","#browser");
  }
  sessionStorage.setItem("xel-browser",key);
  openFolder=state;renderTree();navigate(false);
  by("search").hidden=false;
  by("title").replaceChildren();
  [item.model,...path].forEach((part,i)=>{
    if(i)by("title").append(" / ");
    by("title").append(button(part,()=>explore(item,action,path.slice(0,i))));
  });
  box.textContent=scan?"Looking for deleted files…":"Reading folders…";

  by("query").value=query;
  by("search").onsubmit=handle(()=>explore(item,action,path,0,by("query").value));
  let data;
  by("query").placeholder=item.destination?"Search this folder":"Name or path";
  try{data=initial||await XelExplorer.read(id,item,{action,parts:path,page,query,openFirst});}
  catch(e){if(id===sequence)box.textContent=e.message;return;}

  if(!data||id!==sequence)return;
  if(openFirst&&data.opened)return explore(item,action,data.opened,0,"",false,data);
  if(openFirst&&!data.more){
    const readable=data.rows.filter(e=>e.kind==="directory");
    if(readable.length===1)return explore(item,action,readable[0].path);
  }
  box.replaceChildren();
  by("order").value=sessionStorage.getItem("xel-order")||"Name";
  by("order").onchange=()=>{sessionStorage.setItem("xel-order",by("order").value);explore(item,action,path,page,query);};
  const sort=by("order").value;
  data.rows.sort((a,b)=>Number(b.kind.startsWith("dir"))-Number(a.kind.startsWith("dir"))||
    (sort==="Size"?b.size-a.size:sort==="Type"?a.kind.localeCompare(b.kind):0)||
    a.path.join("/").localeCompare(b.path.join("/"),undefined,{numeric:true}));
  const tools=text("div","");tools.className="filetools";box.append(tools);
  if(path.length)tools.append(button("Up",()=>explore(item,action,path.slice(0,-1))));
  if(!data.rows.length)box.append(text("p",scan?"No supported deleted entries found.":"No entries to show."));
  const basket=item.connection+":"+action;
  if(selectionKey!==basket){
    selectionKey=basket;selected.clear();lengths.clear();
    for(const [key,value,len] of JSON.parse(sessionStorage.getItem("items-"+basket)||"[]")){
      selected.set(key,value);lengths.set(key,len);
    }
  }
  const copyLabel=scan?"Recover selected":item.image?"Copy to…":"Copy selected";
  const copy=button(copyLabel,async()=>{
    if(!selected.size)throw Error("Select at least one file or folder first.");
    if(!await start(item,scan?"recover":"copy",[...selected.values()]))return;
    selected.clear();update();box.querySelectorAll("input[type=checkbox]").forEach(el=>el.checked=false);
  },false);
  copy.title="Select files or folders, then choose where to save copies. Existing files are kept.";
  function update(){
    try{sessionStorage.setItem("items-"+basket,JSON.stringify([...selected].map(([key,value])=>[key,value,lengths.get(key)])));}catch{}
    copy.textContent=copyLabel+(selected.size?" ("+selected.size+")":"");
    copy.disabled=!selected.size;
  }
  update();
  if(item.destination)XelExplorer.actions(tools,item,path);
  else if(data.rows.length||selected.size)tools.append(copy);
  tools.prepend(text("strong",data.rows.length+(data.more?"+":"")+(data.rows.length===1&&!data.more?" entry":" entries")));
  const head=text("div","");head.className="file-row columns";
  for(const key of ["","Name","Type","Size",""])head.append(text("span",key));
  box.append(head);
  renderTree(data.rows);
  for(const entry of data.rows){
    const row=document.createElement("div");row.className="line";
    const name=((scan||query)?entry.path.join(" / "):entry.path.at(-1))+(entry.filesystem?" · "+entry.filesystem:"");
    if(!item.destination&&["file","dir","directory","deleted"].includes(entry.kind)){
      const pick=document.createElement("input");pick.type="checkbox";pick.setAttribute("aria-label","Select "+name);
      const key=JSON.stringify(entry.path);
      lengths.set(key,entry.kind==="file"?entry.size:null);pick.checked=selected.has(key);
      pick.onchange=()=>{if(pick.checked)selected.set(key,entry.path);else selected.delete(key);update();};
      row.append(pick);
    }
    row.className="file-row";
    const dir=entry.kind.startsWith("dir");
    const cell=dir?button(name,()=>explore(item,action,entry.path)):text("span",name);
    cell.className="filename";cell.prepend(XelUI.icon(dir?"folder":"report"));
    if(!row.children.length)row.append(text("span",""));
    row.append(cell,text("small",dir?"Folder":entry.kind),text("small",entry.kind==="unreadable"?(entry.reason||"Unreadable"):dir?"":size(entry.size)));
    if(entry.kind==="file"&&!scan)row.append(button("Preview",()=>preview(item,entry)));
    box.append(row);
  }
  if(page)box.append(button("Previous",()=>explore(item,action,path,page-1,query)));
  if(data.more)box.append(button("Next",()=>explore(item,action,path,page+1,query)));
  box.scrollTop=Number(sessionStorage.getItem("pos-"+key)||0);
  box.onscroll=()=>sessionStorage.setItem("pos-"+key,String(box.scrollTop));
}
let providerFilter="All";
const providerName=id=>id==="C"?"Card":id==="D+"?"Standard USB":id==="Image"?"Saved image":"";
function sourceLine(item){
  return [providerName(item.provider),"USB port "+item.port.split("/").pop(),item.link_mbps&&item.link_mbps+" Mbit/s link",item.driver].filter(Boolean).join(" · ");
}
function drive(item,busy,writable){
  const n=document.createElement("article");
  n.append(text("h3",(item.label||item.model)+" · "+size(item.bytes)),text("p",sourceLine(item)+" · "+(item.eligible && item.read_only?"Read-only protection verified":"Waiting for protection or release")));
  if(busy)n.append(text("small","In use. New transfers queue automatically. Browse when the current read finishes."));
  else if(!item.eligible||!item.read_only)n.append(text("small",item.reason||"Waiting for read-only access."));
  const group=document.createElement("div");group.className="actions";
  group.append(button("Browse",()=>explore(item,"browse",[],0,"",true)),button("Find deleted files",()=>XelRecovery.drive(item,"fast")));
  for(const [action,label] of [["copy","Copy all files"],["image","Create disk image"],["recover","Recover deleted files"]]){
    group.append(button(label,async()=>{

      if(action==="recover")return XelRecovery.drive(item,"advanced");
      await start(item,action);
    },false));
  }
  group.append(button("Image first, then recover",()=>start(item,"image",[],true)));
  if(!writable)n.append(text("small","Choose storage to copy, image or recover files."));
  [...group.children].forEach((el,i)=>el.disabled=(busy&&i<2)||!item.eligible||!item.read_only||(i>1&&!writable));
  if(item.blocked||item.released) {
    for(const el of group.children)el.disabled=true;
    n.append(text("small",item.blocked?"Blocked by owner":busy?"Finishing release":"Released. You can disconnect this drive."));
  }
  const act=(label,action)=>button(label,async()=>{
    let value;
    if(action==="label"){value=prompt("Drive label",item.label||"");if(value===null)return;}
    await usb({action,connection:item.connection,label:value});await refresh();
  });
  const controls=document.createElement("div");controls.className="actions";
  controls.append(act("Edit label","label"),item.blocked?act("Unblock","unblock"):act("Block","block"));
  if(!item.blocked)controls.append(item.released?act("Reopen","reopen"):busy?act("Revoke access","revoke"):act("Release drive","release"));
  n.querySelector("h3").prepend(XelUI.icon("drive"));n.append(group,controls);return n;
}
function duration(n){
  if(!Number.isFinite(n))return "Calculating";
  n=Math.max(0,Math.round(n));
  return Math.floor(n/3600)+"h "+Math.floor(n/60%60)+"m "+n%60+"s";
}
const rate=n=>n>0&&n<1e5?size(n)+"/s":((n||0)/1e6).toFixed(1)+" MB/s";
function job(row){
  const n=document.createElement("article"),progress=document.createElement("progress");n.dataset.job=row.job;
  n.append(text("h3",row.model+" · "+({image:"Disk image",copy:"File copy",recover:"Recovery"}[row.action]||row.action)),text("p",[row.stage,row.waiting_for].filter(Boolean).join(" · ")));
  if(row.provider)n.append(text("small",providerName(row.provider)+(row.port?" · "+row.port:"")));
  const active=row.running&&row.stage===row.phase;
  if(row.current_file){
    const file=text("h4",(row.file_number&&row.file_count?"File "+row.file_number+" of "+row.file_count+"   ·   ":"")+row.current_file);
    n.append(file);
    if(row.action!=="image"){
      const fileMeter=text("progress","");
      fileMeter.max=row.file_size||1;
      fileMeter.value=row.file_size?row.file_done||0:row.files>=row.file_number?1:0;
      fileMeter.setAttribute("aria-label","Current file");
      n.append(fileMeter,text("small",size(row.file_done||0)+" / "+size(row.file_size||0)));
    }
  }
  progress.setAttribute("aria-label","Overall progress");
  const phase=active&&row.action==="image";
  const verifying=phase&&row.phase==="Verifying image";
  const total=verifying?row.phase_total:row.total,done=(verifying?row.phase_done:row.done)||0;
  if(row.action==="image")progress.setAttribute("aria-label",verifying?"Verified image data":"Saved image data");
  n.append(text("h4",row.action==="image"?active?row.phase:"Image progress":"Overall progress"));
  if(total){progress.max=total;progress.value=done;n.append(progress);}
  n.append(text("p",size(done)+(total?" / "+size(total)+" · "+percent(done,total):" · Total unknown")));
  const speed=active&&Date.now()/1000-row.updated<4?row.speed:0;
  if(row.phase)n.append(text("p",(active?rate(speed)+" now · ":"")+rate(row.average)+" average · "+duration(row.elapsed)+" elapsed"+
    (active?" · "+(speed&&total?duration((phase?row.phase_total-row.phase_done:total-done)/speed):"Calculating")+" remaining":"")));
  if(row.action==="image")n.append(text("p",(row.engine==="ddrescue"?"GNU ddrescue":row.engine==="unearth"?"Unearth":"Xel reader")+" · "+(row.read_errors||0)+" read errors · "+size(row.missing_bytes||0)+" missing"));
  if(row.action!=="image")n.append(text("p",row.files+" files verified · "+row.skipped+" skipped"));
  const dest=[row.destination||row.root,row.folder,row.output_path].filter(Boolean).join("/");
  n.append(text("p","From   "+[row.model,row.source_path!==row.model&&row.source_path].filter(Boolean).join(" / ")),
    text("p","To   "+dest),text("small",(row.errors||[]).length+" errors"+(row.scheduled?" · Scheduled "+new Date(row.scheduled*1000).toLocaleString():"")));
  if(row.skipped||row.missing_bytes||row.errors?.length)n.classList.add("problem");
  if(row.verified_bytes||row.files&&row.action!=="image"&&row.verified_bytes===0){
    const a=text("a","Download verified file paths and checksums");a.href="/api/usb/report/"+row.job;n.append(a);
  }
  if(row.read_errors)n.append(text("p",row.read_errors+" unreadable sectors · "+size(row.missing_bytes)+" missing · See disk.map"));
  if(row.errors?.length)n.append(text("small",row.errors.at(-1)));
  if(row.reused)n.append(text("small",size(row.reused)+" reused"));
  if(row.timings){
    const timings=document.createElement("details");
    timings.className="stage-times";
    timings.append(text("summary","Transfer timings"));
    const stages={read:"Reading the source",hash:"Calculating the checksum",write:"Writing the destination",
      writer_wait:"Waiting for writes",hash_wait:"Waiting for checksums",flush:"Saving buffered data",
      verify:"Verifying the output",verification_read:"Reading back the output"};
    for(const [key,label] of Object.entries(stages)){
      const seconds=row.timings[key];
      if(Number.isFinite(seconds))timings.append(text("p",label+" · "+(seconds<.01?"< 0.01":seconds.toFixed(2))+" s"));
    }
    timings.append(text("small","Stages can overlap. Verification includes reading back the output."));
    n.append(timings);
  }
  const control=(label,action)=>button(label,async()=>{await usb({action,connection:row.connection,job:row.job});await refresh();});
  if(row.running)n.append(control("Pause","pause"));
  if(row.stage==="Queued")n.append(control("Move first","first"));
  if(!row.running&&(row.paused||row.retry||row.resume||(row.cancelled&&row.partial_found&&!row.revoked&&!row.image)))n.append(control("Resume","resume"));
  if(row.running||row.resume||row.paused)n.append(control("Stop","stop"));
  if(row.image){
    const id=encodeURIComponent(row.image),actions=text("div","");
    actions.className="actions";
    actions.append(link("Browse saved image","/?image="+id+"#browser"),
      link("Image details","/archive?image="+id+"#library-panel"));
    if(row.chain&&!row.running&&!row.recovery_job){
      actions.append(button("Retry recovery from saved image",async()=>{
        await request("usb",{action:"retry-handoff",job:row.job});
        await refresh();
      }));
    }
    n.append(actions);
  }
  return n;
}
let latest={};
function download(name,data){
  const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:"application/json"}));
  a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
}
by("export").onclick=()=>download("Xel-transfers.json",latest.jobs);
by("support").onclick=handle(async()=>download("Xel-diagnostics.json",await request("diagnostics")));
for(const control of document.querySelectorAll(".repairUSB")){
  control.onclick=handle(async()=>{
    control.textContent="Checking USB service…";
    try{
      const data=await usb({action:"repair"});await refresh();
      control.textContent=data.enabled===false&&!data.combined?"Connected · USB is off":data.error||"Connected · "+data.devices.length+" drives";
    }finally{setTimeout(()=>control.textContent="Repair USB service",4000);}
  });
}
let helperRevision=0;
by("helper").onchange=handle(async()=>{
  const helper=by("helper"),enabled=helper.checked;
  // A poll may already hold the old inventory when the operator clicks.
  ++helperRevision;
  try{await usb({action:"helper",enabled});}
  catch(e){helper.checked=!enabled;throw e;}
  finally{++helperRevision;}
  await refresh();
});
let resources,lastCPU,vmBefore,vmEditing=false;
const vmKeys=["vcpus","cores","threads","memory"];
const vmCPU=v=>v.vcpus*v.cores*v.threads;
const vmValues=()=>Object.fromEntries(vmKeys.map(key=>[key,Number(by("vm-"+key).value)]));
const vmLabel=v=>v.vcpus+" × "+v.cores+" × "+v.threads+" = "+vmCPU(v)+" vCPU · "+v.memory+" MiB";
function previewVM(){
  const target=vmValues();
  by("vm-plan").textContent=vmLabel(target)+(vmCPU(target)>resources.maximum.cpu?
    " · More virtual processors than host logical processors.":"");
}
function currentVM(v){
  vmBefore=v;
  vmEditing=false;
  for(const key of vmKeys)by("vm-"+key).value=v[key];
  previewVM();
}
function previewLimits(){
  if(!resources)return;
  const cpu=Number(by("cpu").value),ram=Number(by("ram").value);
  const {vm,guest,requested}=resources;
  let plan="These app limits apply live. To resize the VM separately, use VM allocation.";
  if(guest && (cpu>guest.cpu||ram>guest.ram_gib)){
    if(vm){
      const adjusted={...vm,cores:Math.max(vm.cores,Math.ceil(cpu/(vm.vcpus*vm.threads))),
        memory:vm.memory+Math.max(0,Math.ceil(ram*1024)-Math.floor(guest.ram_gib*1024))};
      plan="VM restart after active work finishes. Planned VM · "+vmLabel(adjusted)+". The page reconnects automatically.";
    }else plan="The VM will grow and restart after active work finishes. This page reconnects automatically.";
  }else if(!guest&&latest.method==="C"){
    plan="Waiting for the VM allocation. Limits above the current VM capacity may require a restart.";
  }else if(!guest){
    plan=cpu!==requested.cpu||ram!==requested.ram_gib?
      "Xel restarts after active work finishes. This page reconnects automatically.":"Transfer settings apply without a restart.";
  }
  by("limits-plan").textContent=plan;
}
function showLimits(data,fill){
  resources=data;
  const k=data.kernel,p=data.requested,cap=data.maximum,v=data.vm;
  by("actual").textContent="Active now · "+(k.cpu??"Unknown")+" CPU · "+(k.memory_bytes?size(k.memory_bytes):"Unknown RAM")+" · "+p.slots+" transfer slots";
  by("budget").textContent=cap.cpu+" logical processors"+(data.physical?" · "+data.physical+" physical cores":"")+" · "+
    Number((cap.ram_gib+(latest.reader_vm?.[1]||0)).toFixed(2))+" GiB";
  by("vm-box").hidden=!v;
  for(const control of by("vm-form").elements)control.disabled=!!data.vm_request;
  by("vm-status").hidden=!(v||data.guest||latest.reader_vm);
  if(v){
    by("vm-status").textContent=(latest.combined?"Card reader VM · ":"VM · ")+vmLabel(v);
    if(!vmEditing)currentVM(data.vm_request?.after||v);
    by("vm-note").textContent=latest.combined?
      "Resizing the card reader restarts the reader and updates the app after active jobs finish.":
      "This restarts the VM after active jobs finish. Allow memory for the guest system in addition to the app limit.";
  }else if(data.guest)by("vm-status").textContent="VM · "+data.guest.cpu+" vCPU · "+data.guest.ram_gib.toFixed(2)+" GiB usable";
  else if(latest.reader_vm)by("vm-status").textContent="Card reader VM · "+latest.reader_vm[0]+" vCPU · "+latest.reader_vm[1]+" GiB";
  by("system").textContent=(latest.combined?"Combined":latest.method||"C")+" · "+(latest.error||"USB service connected")+" · "+(latest.devices||[]).length+" drives";
  if(latest.smb)by("system").textContent+=" · "+latest.smb;
  const usage=[k.memory_used==null?"Memory use unavailable":size(k.memory_used)+" in use"];
  if(Number.isFinite(k.cpu_usage_usec)){
    const now=performance.now();
    if(lastCPU&&now>lastCPU.time&&k.cpu_usage_usec>=lastCPU.count){
      const inUse=(k.cpu_usage_usec-lastCPU.count)/(1000*(now-lastCPU.time));
      usage.unshift(inUse.toFixed(2)+" CPU in use");
    }
    lastCPU={count:k.cpu_usage_usec,time:now};
  }
  by("usage").textContent=usage.join(" · ");
  if(data.vm_request)by("saved").textContent="VM change queued · "+vmLabel(data.vm_request.after)+". Xel will restart when transfers and previews finish, then reconnect here.";
  else if(data.vm_feedback?.error)by("saved").textContent=data.vm_feedback.message;
  else if(data.pending)by("saved").textContent=data.guest&&!data.vm_growth&&(p.cpu>data.guest.cpu||p.ram_gib>data.guest.ram_gib)?
    "The VM is smaller than the saved app limits. Review the plan before applying the settings.":"Waiting for the server to apply the requested limits.";
  else by("saved").textContent="Active limits verified.";
  if(fill){
    for(const key of ["cpu","slots","profile","priority"])by(key).value=p[key];
    by("ram").value=p.ram_gib;by("rate").value=p.rate_mib??"";
  }
  previewLimits();
}
by("vm-form").oninput=()=>{vmEditing=true;previewVM();};
by("vm-reset").onclick=()=>currentVM(resources.vm);
by("vm-form").onsubmit=handle(async()=>{
  const desired=vmValues();
  const data=await request("performance/vm",{before:vmBefore,after:desired});
  vmEditing=false;
  showLimits(data,false);
});
for(const key of ["cpu","ram","slots"])by(key).oninput=()=>{by("profile").value="Custom";previewLimits();};
by("profile").onchange=()=>{
  const p=resources?.profiles[by("profile").value];
  if(p){by("cpu").value=p.cpu;by("ram").value=p.ram_gib;by("slots").value=p.slots;}
  previewLimits();
};
by("limits").onsubmit=handle(async()=>{
  const data=await request("performance",{profile:by("profile").value,cpu:Number(by("cpu").value),
    ram_gib:Number(by("ram").value),slots:Number(by("slots").value),
    priority:by("priority").value,rate_mib:by("rate").value?Number(by("rate").value):null});
  showLimits(data,true);
});
async function refresh(){
  if(loading||helperRevision%2)return;
  const revision=helperRevision;
  loading=true;
  try{
    const data=await usb();
    data.recoveries=(await request("recovery",{action:"monitor"})).jobs;
    data.archive=await request("jobs").catch(()=>null);
    if(revision!==helperRevision)return;
    const destinations=data.destinations||[{id:"archive",label:"Xel imports",free:data.free}];
    data.destinations=destinations;
    const current=destinations.find(d=>d.id===root);
    const writable=current?.free!=null;
    const poolKey=JSON.stringify([root,destinations.map(d=>[d.id,d.access,d.label,d.quota])]);
    if(poolKey!==poolStamp){
      poolStamp=poolKey;
      by("destinations").replaceChildren(...destinations.map(d=>new Option(d.label,d.id)));
      by("destinations").value=root;
      const chooser=by("choose-pool"),previous=chooser.value;
      chooser.replaceChildren(...destinations.filter(d=>d.free!=null).map(d=>new Option(d.label,d.id)));
      if([...chooser.options].some(o=>o.value===previous))chooser.value=previous;
      else if(writable)chooser.value=root;
      by("pools").replaceChildren(...destinations.map(d=>{
        const el=document.createElement("div");el.className="line";
        el.append(text("span",d.label+" · "+d.access+(d.free!=null?" · "+size(d.free)+" free of "+size(d.capacity):"")+(d.quota?" · Dataset quota at setup "+size(d.quota):"")));
        if(d.id===root){
          el.append(text("strong","Selected"));
          const reset=button("Use pool root",()=>chooseRoot(d.id));
          reset.title="Use this pool’s top folder for new transfers and clear the saved subfolder.";
          el.append(reset);
        }else el.append(button("Use for new transfers",()=>chooseRoot(d.id)));
        return el;
      }));
    }
    const init=by("home").hidden;
    by("home").hidden=false;latest=data;
    XelUI.update(data);
    by("helper-row").hidden=data.method!=="D+";
    by("helper").checked=data.enabled!==false;
    by("seen").replaceChildren(...[...new Set([...(data.history||[]).map(d=>(d.label||d.model)+" · "+d.port+" · "+new Date(d.seen*1000).toLocaleString()),...data.devices.map(d=>d.model+" · "+size(d.bytes)),...data.jobs.map(j=>j.model+" · "+new Date(j.started*1000).toLocaleString())])].map(v=>text("p",v)));
    if(!by("seen").children.length)by("seen").textContent="No drives recorded yet.";
    by("health").textContent=data.error || (data.devices.length?"Only protected drives can be read.":"Connect a USB drive to begin.");
    const warnings=data.jobs.filter(j=>j.release==="pending"&&!j.running);
    by("release-warning").hidden=!warnings.length;
    by("release-warning").textContent=warnings.map(j=>"Check drive release · "+j.model+" · Refresh or use Repair USB service before disconnecting.").join("  ");
    const running=data.jobs.filter(j=>j.running).map(j=>j.connection);
    const stamp=JSON.stringify([data.devices,running,writable,providerFilter,data.providers,poolStamp]);
    if(stamp!==last){
      const sources=by("source-filters");
      sources.hidden=!data.combined;
      if(data.combined){
        sources.replaceChildren(...["All","C","D+"].map(id=>{
          const b=button(id==="All"?"All":providerName(id),async()=>{providerFilter=id;await refresh();});
          b.setAttribute("aria-pressed",id===providerFilter);return b;
        }));
        for(const [id,state] of Object.entries(data.providers))if(state==="offline"){
          sources.append(button("Reconnect "+providerName(id),async()=>{await usb({action:"repair",provider:id});await refresh();}));
        }
      }
      by("drives").replaceChildren(...data.devices.filter(d=>!data.combined||providerFilter==="All"||d.provider===providerFilter).map(d=>drive(d,running.includes(d.connection),writable)));
      renderTree();last=stamp;
    }
    by("space").textContent=writable?size(current.free)+" free. Choose a folder or create one below.":"No writable storage selected. Choose a pool in Settings. You can still browse drives.";
    by("folderBox").hidden=!writable;
    const now=Date.now()/1000;
    by("throughput").textContent=running.length?rate(data.jobs.reduce((s,j)=>s+(j.running&&j.stage===j.phase&&now-j.updated<4?j.speed||0:0),0))+" · combined active speed":"";
    renderJobs();
    if(init||["#home","","#browser"].includes(location.hash))await loadLibrary();
    if(init||location.hash==="#preferences"||by("explorer-storage").open)await pools();
    dashboard();

    window.XelRecovery?.jobs(data.recoveries);
    showLimits(await request("performance"),!resources);
    if(writable && (init||!by("path").textContent)){
      const saved=JSON.parse(localStorage.getItem("xel-default-folder")||"null");
      if(saved?.root===root){
        try{await folders(saved.parts);}
        catch{localStorage.removeItem("xel-default-folder");await folders([]);warn(Error("Default folder unavailable. Check the destination before copying."));}
      }else await folders([]);
    }
  }finally{
    loading=false;
    // Replay the read once the setting has settled. Never replay the command.
    if(revision!==helperRevision&&helperRevision%2===0)await refresh();
  }
}
by("refresh").onclick=handle(refresh);
by("up").onclick=handle(()=>folders(parts.slice(0,-1)));
by("mkdir").onsubmit=handle(async()=>{
  const name=by("new").value.trim();await usb({action:"mkdir",parts,name});
  by("new").value="";await folders([...parts,name]);
});
by("close").onclick=()=>{showSources(true);sequence++;selected.clear();sessionStorage.removeItem("items-"+selectionKey);openFolder=null;sessionStorage.removeItem("xel-browser");
  by("files").replaceChildren();location.hash="#drives";};
let openFolder=null,images=[],filter=sessionStorage.getItem("job-filter")||"All",poolRows="",imageStamp="",lastView="";
const link=(name,url)=>{const a=text("a",name);a.href=url;return a;};
function renderTree(entries=[]){XelExplorer.tree(entries);}
by("folder-cancel").onclick=()=>by("explorer-folder").close();
async function loadLibrary(){
  try{
    const rows=(await request("images")).images;
    const key=JSON.stringify(rows.map(i=>[i.id,i.status,i.label]));
    if(key!==imageStamp){images=rows;imageStamp=key;renderTree();}
  }catch{images=null;imageStamp="";images=[];}
}
function dashboard(){
  const data=latest,active=data.jobs.filter(j=>j.running),other=(data.archive||[]).filter(j=>["running","queued"].includes(j.state)),rootRow=data.destinations.find(d=>d.id===root);
  const list=by("overview");list.replaceChildren();
  const tiles=text("div","");tiles.className="tiles";
  for(const [k,name,number,target] of [["drive","Connected drives",data.error?"Check service":data.devices.length,"#drives"],
      ["arrows","Active or queued",data.archive?active.length+other.length+data.recoveries.filter(r=>r.working).length:"Unavailable","#jobs"],["library","Image library",imageStamp?images.length:"Unavailable","/archive#library-panel"]]){
    const tile=link("",target);tile.append(XelUI.icon(k),text("span",name),text("strong",number));tiles.append(tile);
  }
  const jobs=text("article","");
  const visible=data.jobs.filter(j=>!data.transfer_history?.hidden?.includes("usb:"+j.job));
  const rows=[...visible,...data.recoveries].sort((a,b)=>Number(!!(b.running||b.working))-Number(!!(a.running||a.working))||b.started-a.started);
  list.append(tiles,jobs);
  serverRows(jobs,rows);
  for(const j of other)jobs.append(link(j.operation+" · "+j.state,"/archive#history-panel"));
  const storage=text("article","");
  storage.append(text("h2","Storage"));
  for(const d of data.destinations)storage.append(text("p",d.label+(d===rootRow?" · Selected":"")),text("small",d.free==null?d.access:size(d.free)+" free"));
  storage.append(link("Manage destinations","#browser"));list.append(storage);
}
function serverRows(host,all,filtered=false){
  const rows=filtered?all.filter(r=>filter==="All"||filter===(r.working?"Active":r.error||/conflict|interrupt|stopped/i.test(r.stage)||r.kind==="scan"&&!r.complete?"Needs attention":"Completed")):all;
  host.hidden=filtered&&!rows.length;
  const header=text("div","");header.className="line";
  header.append(text("h2",filtered?"Recovery jobs":"Jobs on TrueNAS"),text("small","Updated "+new Date().toLocaleTimeString()));
  host.replaceChildren(header);
  if(!rows.length)host.append(text("p","No USB or recovery jobs yet."));
  const list=text("div","");list.className="server-list";host.append(list);
  for(const item of rows){
    const r=item.running&&item.stage==="Verifying image"?{...item,done:item.phase_done,total:item.phase_total}:item;
    const row=text("div","");row.className="server-job";
    const title=r.session?(r.kind==="export"?"Recover files":r.mode+" scan"):r.action==="image"?"Disk image":"File copy";
    const src=r.session?r.label:r.model;
    const desc=text("div","");
    desc.append(text("strong",title+" · "+src),text("small",new Date(r.started*1000).toLocaleString()));
    desc.title="Job "+r.job;
    const info=text("div","");
    info.append(text("strong",r.stage),text("small",r.waiting_for||r.error||r.errors?.at(-1)||r.destination||""));
    const progress=text("div","");
    if(r.total){
      const meter=text("progress","");
      meter.setAttribute("aria-label",title);meter.max=r.total;meter.value=r.done||0;
      progress.append(text("small",percent(r.done,r.total,r.working||!!r.error||r.kind==="scan"&&!r.complete)+" · "+size(r.done||0)+" / "+size(r.total)),meter);
    }
    const view=button(r.session?"View results":"View transfer",()=>{
      if(r.session)return XelRecovery.openJob(r);
      filter="All";sessionStorage.setItem("job-filter","All");
      for(const tab of by("filters").children)tab.setAttribute("aria-pressed",tab.textContent==="All");
      renderJobs();location.hash="jobs";
      setTimeout(()=>[...by("transfers").querySelectorAll("[data-job]")].find(n=>n.dataset.job===r.job)?.scrollIntoView({block:"center"}),80);
    });
    row.append(desc,info,progress,view);list.append(row);
  }
  if(filtered)host.className="panel";
}
function percent(done,total,unfinished=false){
  if(!total)return "";
  return (!unfinished&&(done||0)>=total?100:Math.min(99.9,100*(done||0)/total)).toFixed(1)+"%";
}
let reportStamp="";
const marked=new Set();
let lastRemoval=null;
function updateCount(){
  const ids=latest.transfer_history?.eligible||[];
  for(const key of marked)if(!ids.includes(key))marked.delete(key);
  by("entry-count").textContent=marked.size+" selected · "+ids.length+" removable across all filters";
  by("remove-selected").disabled=!marked.size;
  by("clear-history").disabled=!ids.length;
}
async function removeRows(ids,undo){
  const res=await request("usb",{action:"transfer-history",ids,undo});
  lastRemoval=undo?null:res;
  by("undo-history").hidden=!lastRemoval?.ids.length;
  by("history-result").textContent=res.ids.length+(undo?" restored.":" removed from Transfers.");
  marked.clear();
  await refresh();
  updateCount();
}
by("clear-history").onclick=handle(()=>removeRows(latest.transfer_history.eligible));
by("remove-selected").onclick=handle(()=>removeRows([...marked]));
by("undo-history").onclick=handle(()=>removeRows(lastRemoval.ids,lastRemoval.token));
function historyCard(card,key){
  if(!(latest.transfer_history?.eligible||[]).includes(key))return card;
  const line=text("div",""),pick=document.createElement("input"),label=text("label"," Select");
  pick.type="checkbox";pick.checked=marked.has(key);line.className="line";
  pick.setAttribute("aria-label","Select "+card.querySelector("h3").textContent);
  pick.onchange=()=>{if(pick.checked)marked.add(key);else marked.delete(key);updateCount();};
  label.prepend(pick);line.append(label,button("Remove from history",()=>removeRows([key])));card.append(line);
  return card;
}
function renderJobs(){
  if(latest.recoveries)serverRows(by("server-recovery"),latest.recoveries,true);
  updateCount();
  const hidden=new Set(latest.transfer_history?.hidden||[]);
  const category=j=>j.running?(j.scheduled>Date.now()/1000?"Scheduled":"Active"):j.errors?.length||j.cancelled||j.release==="pending"||j.paused||j.resume||j.retry||j.skipped||j.missing_bytes?"Needs attention":"Completed";
  const list=latest.jobs.filter(j=>!hidden.has("usb:"+j.job)&&(filter==="All"||category(j)===filter));
  const focus=document.activeElement,jobId=focus.closest("[data-job]")?.dataset.job;
  const expanded=new Set([...by("transfers").querySelectorAll(".stage-times[open]")].map(el=>el.closest("[data-job]").dataset.job));
  by("transfers").replaceChildren(...(list.length?list.map(j=>historyCard(job(j),"usb:"+j.job)):[text("p","No transfers yet.")]));
  for(const el of by("transfers").querySelectorAll(".stage-times"))el.open=expanded.has(el.closest("[data-job]").dataset.job);
  if(!latest.archive)by("transfers").append(text("p","Image job status unavailable. Reconnecting…"));
  for(const j of latest.archive||[]){
    if(hidden.has("archive:"+j.id))continue;
    const group=j.state==="running"?"Active":j.state==="queued"?(j.not_before>Date.now()/1000?"Scheduled":"Active"):j.state==="completed"?"Completed":"Needs attention";
    if(filter!=="All"&&filter!==group)continue;
    const card=text("article","");
    card.append(text("h3",(j.source_label||"Image library")+" · "+j.operation),text("p",j.state+" · "+(j.stage||j.detail||j.work_label)));
    if(j.estimated_bytes&&j.bytes_verified!=null){
      const bar=text("progress","");bar.max=j.estimated_bytes;bar.value=j.bytes_verified;
      bar.setAttribute("aria-label",j.work_label);card.append(bar,text("p",size(j.bytes_verified)+" / "+size(j.estimated_bytes)));
    }
    if(j.speed)card.append(text("p",rate(j.speed)));
    card.append(link("Job controls and report","/archive#history-panel"));
    if(!by("transfers").querySelector("article"))by("transfers").replaceChildren();
    card.dataset.job=j.id;by("transfers").append(historyCard(card,"archive:"+j.id));
  }
  if(jobId&&!focus.isConnected){
    const same=[...by("transfers").children].find(a=>a.dataset.job===jobId);
    [...(same?.querySelectorAll("button,a,input,summary")||[])].find(el=>el.textContent===focus.textContent)?.focus({preventScroll:true});
  }
  const reports=by("summary"),stamp=JSON.stringify(latest.jobs.filter(j=>!j.running));
  if(stamp===reportStamp)return;
  reportStamp=stamp;
  const opened=[...reports.querySelectorAll("details[open] article")].map(el=>el.dataset.job);
  reports.replaceChildren();
  for(const row of latest.jobs.filter(j=>!j.running)){
    const detail=text("details","");detail.open=opened.includes(row.job);detail.append(text("summary",row.model+" · "+row.action+" · "+row.stage),job(row));reports.append(detail);
  }
  if(!reports.children.length)reports.append(text("p","No finished jobs yet."));
}
for(const label of ["All","Active","Scheduled","Completed","Needs attention"]){
  const b=button(label,()=>{filter=label;sessionStorage.setItem("job-filter",filter);for(const tab of by("filters").children)tab.setAttribute("aria-pressed",tab===b);renderJobs();});
  b.setAttribute("aria-pressed",label===filter);by("filters").append(b);
}
async function pools(){
  const status=by("pool-message");
  try{
    const data=await request("storage-pools");
    const fresh=data.time&&Date.now()/1000-data.time<30;
    status.textContent=fresh?(data.message||"Pools refresh automatically. Scanning creates nothing."):"Waiting for the local storage controller. Already connected destinations remain available.";
    const key=JSON.stringify([data.pools,data.pending,poolStamp,fresh]);
    if(key===poolRows)return;
    poolRows=key;const list=by("inventory");list.replaceChildren();
    for(const p of data.pools){
      const current=latest.destinations.find(d=>d.label===p.location);
      if(current?.free!=null)continue;
      const row=text("article","");
      row.append(text("h3",p.name),text("p",p.location||"New pool · Xel will create its own import folder here."),
        text("small",p.status!=="ONLINE"?p.status:current?.access||(p.location?"Saved by setup. Missing from this session.":"Online")));
      if(Number.isFinite(p.free))row.append(text("p",size(p.free)+" available"+(Number.isFinite(p.size)?" of "+size(p.size):"")));
      if(p.status==="ONLINE"){
        const b=button((p.location?"Reconnect ":"Set up ")+p.name,async()=>{
          await request("storage-pools",{pool:p.name});
          status.textContent="Connecting "+p.name+" after active jobs finish. Xel may restart. Select the destination when it appears.";
          await pools();
        },false);
        if(data.pending===p.name)b.textContent="Connecting "+data.pending+"…";
        row.append(b);
      }
      list.append(row);
    }
  }catch{status.textContent="Storage controller unavailable. Retrying automatically.";}
}
by("rescan").onclick=handle(async()=>{poolRows="";await pools();});
async function start(item,action,selection=[],chain=false){
  const dialog=by("copy-dialog"),chooser=by("copy-pool"),name=by("copy-folder"),submit=by("copy-start"),error=by("copy-error");
  let path=[],ticket=0,busy=false,submitted=false;
  const send=submission();
  const image=action==="image",selectedCopy=selection.length>0;
  const suffix=new Date().toISOString().replace(/[-:.TZ]/g,"").slice(0,14)+"-"+crypto.getRandomValues(new Uint32Array(1))[0].toString(16);
  by("copy-title").textContent=chain?"Image first, then recover":({image:"Create disk image",recover:"Recover deleted files",copy:"Copy to TrueNAS"})[action];
  const description=by("copy-source");
  description.replaceChildren(text("strong",item.model+" · "+(selectedCopy?selection.length+" selected":image?size(item.bytes):"All files")));
  if(chain)description.append(text("small","After imaging, automatically recover all deleted files found in filesystem records. Use Create disk image alone to review files first."));
  for(const entry of selection){
    const len=lengths.get(JSON.stringify(entry));
    description.append(text("small",entry.join(" / ")+(len!=null?" · "+size(len):"")));
  }
  by("engines").hidden=!image;by("copy-retries").value=by("retries").value;
  for(const r of dialog.querySelectorAll("[name=reader]"))r.checked=r.value===by("engine").value;
  by("hierarchy").hidden=!selectedCopy;
  by("keep-tree").checked=new Set(selection.map(p=>p.slice(0,-1).join("/"))).size>1;
  name.value=selectedCopy?"":"Xel-"+suffix;name.required=false;
  by("copy-folder-label").firstChild.textContent=image?"New image folder (optional)":"New folder (optional)";
  by("copy-when").value=by("when").value;
  submit.textContent=image?"Create disk image":action==="recover"?"Start recovery":"Start copying";
  const choices=latest.destinations.filter(d=>d.free!=null);
  chooser.replaceChildren(...choices.map(d=>new Option(d.label+" · "+size(d.free)+" free",d.id)));
  chooser.value=root;
  if(chooser.selectedIndex<0)chooser.prepend(new Option("Choose a destination","",true,true));
  const destination=()=>choices.find(d=>d.id===chooser.value);
  const update=()=>{
    const d=destination();
    const leaf=action==="copy"&&selection.length===1?(by("keep-tree").checked?selection[0].join("/"):selection[0].at(-1)):"";
    by("final-path").textContent=d?"Save to "+[d.label,...path,name.value.trim(),image?"disk.img":leaf].filter(Boolean).join("/"):"Select a writable destination in Settings.";
    if(d&&chain)by("final-path").append(text("small","Recovered files · "+[d.label,...path,name.value.trim()?name.value.trim()+"-recovered":"Image-<job ID>-recovered"].join("/")));
  };
  const load=async parts=>{
    const seq=++ticket;
    submit.disabled=true;error.textContent="";by("copy-folders").replaceChildren();
    by("copy-path").textContent="";by("final-path").textContent="";
    if(!destination()){update();return;}
    try{
      const data=await request("usb",{action:"folders",root:chooser.value,parts});
      if(ticket!==seq)return;
      path=parts;
      by("copy-path").textContent=[destination().label,...path].join("/");
      by("copy-up").disabled=!path.length;
      for(const folder of data.names) {
        const b=button(folder,()=>load([...path,folder]));b.type="button";b.prepend(XelUI.icon("folder"));by("copy-folders").append(b);
      }
      if(!data.names.length)by("copy-folders").textContent="No subfolders here.";
      update();submit.disabled=false;
    }catch(e){if(seq===ticket)error.textContent=e.message;}
  };
  chooser.onchange=()=>load([]);name.oninput=update;by("keep-tree").onchange=update;
  by("copy-up").onclick=()=>load(path.slice(0,-1));
  by("copy-cancel").onclick=()=>{if(!busy)dialog.close();};
  dialog.oncancel=e=>{if(busy)e.preventDefault();};
  by("copy-form").onsubmit=async e=>{
    e.preventDefault();if(busy||submit.disabled)return;
    busy=submit.disabled=true;
    try{
      const when=by("copy-when").value;
      await send("usb",{action,root:chooser.value,parts:path,folder:name.value.trim(),direct:selectedCopy&&!by("keep-tree").checked,
        connection:item.connection,image:item.image,selection,when:when?Math.floor(new Date(when).getTime()/1000):0,chain,
        engine:dialog.querySelector("[name=reader]:checked").value,retries:Number(by("copy-retries").value)});
      submitted=true;by("when").value="";dialog.close();filter="All";sessionStorage.removeItem("job-filter");
      for(const tab of by("filters").children)tab.setAttribute("aria-pressed",tab.textContent==="All");
      if(item.image)by("files").prepend(text("p","Copy queued. See Transfers for progress."));
      else location.hash="#jobs";
      await refresh();
    }catch(err){error.textContent=err.message;if(submitted)warn(err);}
    finally{busy=submit.disabled=false;}
  };
  dialog.showModal();load(parts.slice());
  return new Promise(resolve=>{dialog.onclose=()=>{ticket++;resolve(submitted);};});
}
const settingPanels={pools:by("preferences"),defaults:by("transfer-defaults")};
by("settings-content").append(settingPanels.defaults);
for(const name of ["destination","limits","devices","diagnostics","guide"]){
  const node=document.querySelector('[data-view="'+name+'"]');
  node.removeAttribute("data-view");node.querySelector("h1").outerHTML="<h2>"+node.querySelector("h1").textContent+"</h2>";
  settingPanels[name==="destination"?"folders":name]=node;
  by("settings-content").append(node);
}
function settings(name){
  name=Object.hasOwn(settingPanels,name)?name:"pools";
  for(const [key,panel] of Object.entries(settingPanels))panel.hidden=key!==name;
  for(const a of by("settings-menu").querySelectorAll("a")){
    if(a.hash===(name==="pools"?"#preferences":"#preferences/"+name))a.setAttribute("aria-current","page");
    else a.removeAttribute("aria-current");
  }
}
function navigate(restore=true,initial=false){
  const hash=location.hash.slice(1)||"home";
  const aliases={"preferences/archive":"preferences/limits",import:"drives",imaging:"drives",destination:"browser",devices:"preferences/devices",limits:"preferences/limits",diagnostics:"preferences/diagnostics",guide:"preferences/guide"};
  const route=Object.hasOwn(aliases,hash)?aliases[hash]:hash;
  if(route!==hash)history.replaceState(null,"","#"+route);
  const [current,sub]=route.split("/"),views=[...document.querySelectorAll("[data-view]")];
  const view=views.find(el=>el.dataset.view===current)||views[0];
  if(lastView&&lastView!==view.dataset.view)sessionStorage.setItem("scroll-"+lastView,String(window.scrollY));
  for(const el of views)el.hidden=el!==view;
  if(lastView==="browser"&&view.dataset.view!=="browser"){sequence++;openFolder=null;}
  lastView=view.dataset.view;
  for(const a of document.querySelectorAll("#rail nav a")){
    if(a.hash==="#"+lastView)a.setAttribute("aria-current","page");else a.removeAttribute("aria-current");
  }
  const heading=view.querySelector("h1");document.title=heading.textContent+" · Xel";
  // An initial status response can arrive while a keyboard user is in the menu.
  if(!initial||document.activeElement===document.body)heading.focus({preventScroll:true});
  window.scrollTo(0,Number(sessionStorage.getItem("scroll-"+lastView)||0));
  if(lastView==="preferences"){
    settings(sub);
    if(!sub)pools();
    if(ready&&sub==="folders"&&!by("folderBox").hidden){
      folders(parts.slice(),true).catch(e=>{if(location.hash==="#preferences/folders")warn(e);});
    }
  }
  else settings("pools");
  if(lastView==="recovery"&&latest.devices)window.XelRecovery?.enter();
  if(lastView==="browser"&&restore&&(ready||!loading)){
    if(hash==="destination"){
      const dest=XelExplorer.lookup("destination:"+root);
      if(dest){explore(dest,"browse",parts);return;}
    }
    const requested=new URLSearchParams(location.search).get("image");
    if(requested){
      const item=XelExplorer.lookup("image:"+requested);
      history.replaceState(null,"","/#browser");
      if(item)explore(item,"browse",[],0,"",true);
      else by("files").textContent="Saved image unavailable. Choose a listed image.";
      return;
    }
    const key=history.state?.folder||sessionStorage.getItem("xel-browser");
    if(key){
      const o=JSON.parse(key),item=XelExplorer.lookup(o.connection);
      if(!item){showSources(true);by("files").textContent="This connection has ended. Select a current source.";return;}
      if(JSON.stringify(openFolder)!==key)explore(item,o.action,o.path,o.page,o.query);
    }
  }
}
window.addEventListener("hashchange",()=>navigate());
window.addEventListener("popstate",()=>{if(location.hash==="#browser")navigate();});
let ready=false;
async function tick(){
  if(loading)return;
  try{
    await refresh();
    if(!ready){navigate(true,true);ready=true;}
    if(by("error").dataset.connection){by("error").hidden=true;delete by("error").dataset.connection;}
  }catch(e){warn(Error(resources?.vm_request||resources?.pending?
      "Xel is reconnecting after the resource change. Your current view will reopen automatically.":
      "Reconnecting. Displayed information may be out of date. "+e.message));by("error").dataset.connection="1";}
}
tick();setInterval(()=>{if(!document.hidden)tick();},2000);
