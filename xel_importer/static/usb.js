"use strict";
const by=id=>document.getElementById(id);
const selected=new Map();let selectionKey="";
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
  if(!res.ok)throw Error((await res.json().catch(()=>({}))).detail || "Xel could not finish this action.");
  return res.json();
}
let root=localStorage.getItem("xel-root")||"archive",poolStamp="";
const usb=data=>request("usb",data?{...data,root}:undefined);
async function chooseRoot(key){
  root=key;localStorage.setItem("xel-root",key);
  parts=[];by("locations").replaceChildren();by("path").textContent="";
  poolStamp="";await refresh();by("destination").scrollIntoView();
}
by("destinations").onchange=handle(()=>chooseRoot(by("destinations").value));
async function folders(path){
  const key=root;
  const {names,prefix}=await usb({action:"folders",parts:path});
  if(root!==key)return;
  parts=path;
  by("path").textContent=[prefix||"Xel imports",...parts].join("/");
  by("bookmark").hidden=!parts.length;
  if(!by("locations").children.length)await locations();
  by("up").hidden=!parts.length;
  by("folders").replaceChildren(...names.map(name=>button(name,()=>folders([...path,name]))));
}
async function locations(action="locations",path=[]){
  const key=root;
  const {saved=[]}=await usb({action,parts:path});
  if(root!==key)return;
  const list=by("locations"); list.replaceChildren();
  for(const entry of saved){
    const row=document.createElement("div");row.className="line";
    row.append(button(entry.join(" / "),()=>folders(entry)),button("Forget shortcut",()=>locations("forget-location",entry)));
    list.append(row);
  }
}
by("add-destination").onsubmit=handle(async()=>{
  const key=by("choose-pool").value,name=by("new-destination").value.trim();
  if(!key)throw Error("Choose a writable pool. To add storage, choose 2 in setup.");
  if(!name)throw Error("Name your destination folder.");
  await request("usb",{action:"mkdir",root:key,parts:[],name});
  await request("usb",{action:"save-location",root:key,parts:[name]});
  await chooseRoot(key);
  await folders([name]);
  by("new-destination").value="";
  by("destination-status").textContent="New transfers go to "+by("path").textContent;
});
by("bookmark").onclick=handle(()=>locations("save-location",parts));
async function preview(item,entry,offset=0){
  const id=++sequence,box=by("files");
  const data=await usb({action:"preview",connection:item.connection,parts:entry.path,offset});
  if(id!==sequence)return;
  const bytes=Uint8Array.from(atob(data.content),c=>c.charCodeAt(0));
  const content=new TextDecoder().decode(bytes);
  const close=button("Back to folder",()=>explore(item,"browse",entry.path.slice(0,-1)));
  const pre=text("pre",content.includes("\0")?Array.from(bytes,b=>b.toString(16).padStart(2,"0")).join(" "):content);
  box.replaceChildren(close,text("p",entry.path.join(" / ")+" · "+size(data.size)),pre);
  if(offset)box.append(button("Previous",()=>preview(item,entry,Math.max(0,offset-65536))));
  if(offset+bytes.length<data.size)box.append(button("Next",()=>preview(item,entry,offset+bytes.length)));
}
async function explore(item,action,path=[],page=0,query="",openFirst=false){
  const id=++sequence,box=by("files"),scan=action==="deleted";
  by("browser").hidden=false;
  by("title").textContent=[item.model,...path].join(" / ");
  box.textContent=scan?"Looking for deleted files…":"Reading folders…";
  by("browser").scrollIntoView({block:"nearest"});
  by("query").value=query;
  by("search").onsubmit=handle(()=>explore(item,action,path,0,by("query").value));
  let data;
  try{data=await usb({connection:item.connection,action,parts:path,page,query});}
  catch(e){if(id===sequence)box.textContent=e.message;return;}

  if(id!==sequence)return;
  if(openFirst&&!data.more){
    const readable=data.rows.filter(e=>e.kind==="directory");
    if(readable.length===1)return explore(item,action,readable[0].path);
  }
  box.replaceChildren();
  if(path.length)box.append(button("Up",()=>explore(item,action,path.slice(0,-1))));
  if(!data.rows.length)box.append(text("p",scan?"No supported deleted entries found.":"No entries to show."));
  const basket=item.connection+":"+action;
  if(selectionKey!==basket){selectionKey=basket;selected.clear();}
  const copy=button(scan?"Recover selected":"Copy selected",async()=>{
    if(!selected.size)throw Error("Select at least one file or folder first.");
    await start(item,scan?"recover":"copy",[...selected.values()]);
    selected.clear();update();box.querySelectorAll("input[type=checkbox]").forEach(el=>el.checked=false);
  },false);
  function update(){
    copy.textContent=(scan?"Recover selected":"Copy selected")+(selected.size?" ("+selected.size+")":"");
    copy.disabled=!selected.size;
  }
  update();
  if(data.rows.length||selected.size)box.append(copy);
  for(const entry of data.rows){
    const row=document.createElement("div");row.className="line";
    const name=((scan||query)?entry.path.join(" / "):entry.path.at(-1))+(entry.filesystem?" · "+entry.filesystem:"");
    if(entry.kind!=="unreadable"){
      const pick=document.createElement("input");pick.type="checkbox";pick.setAttribute("aria-label","Select "+name);
      const key=JSON.stringify(entry.path);
      pick.checked=selected.has(key);
      pick.onchange=()=>{if(pick.checked)selected.set(key,entry.path);else selected.delete(key);update();};
      row.append(pick);
    }
    row.append(["directory","dir"].includes(entry.kind)?button(name,()=>explore(item,action,entry.path)):text("span",name),text("small",entry.kind==="unreadable"?(entry.reason||"Unreadable"):size(entry.size)));
    if(entry.kind==="file"&&!scan)row.append(button("Preview",()=>preview(item,entry)));
    box.append(row);
  }
  if(page)box.append(button("Previous",()=>explore(item,action,path,page-1,query)));
  if(data.more)box.append(button("Next",()=>explore(item,action,path,page+1,query)));
}
async function start(item,action,selection=[],chain=false){
  const when=by("when").value?Math.floor(by("when").valueAsNumber/1000+new Date(by("when").value).getTimezoneOffset()*60):0;
  await usb({action,parts,connection:item.connection,selection,when,chain,engine:by("engine").value,retries:Number(by("retries").value)});
  by("when").value="";await refresh();by("jobs").scrollIntoView();
}
function drive(item,busy,writable){
  const n=document.createElement("article");
  n.append(text("h3",(item.label||item.model)+" · "+size(item.bytes)),text("p","USB port "+item.port.split("/").pop()+" · "+(item.eligible && item.read_only?"Read-only protection verified":"Waiting for protection or release")));
  if(busy)n.append(text("small","In use. New transfers queue automatically. Browse when the current read finishes."));
  else if(!item.eligible||!item.read_only)n.append(text("small",item.reason||"Waiting for read-only access."));
  const group=document.createElement("div");group.className="actions";
  group.append(button("Browse",()=>explore(item,"browse",[],0,"",true)),button("Find deleted files",()=>explore(item,"deleted")));
  for(const [action,label] of [["copy","Copy all files"],["image","Create disk image"],["recover","Recover deleted files"]]){
    group.append(button(label,async()=>{
      if(!confirm(label+" to "+by("path").textContent+"?"))return;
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
  n.append(group,controls);return n;
}
function duration(n){
  if(!Number.isFinite(n))return "Calculating";
  n=Math.max(0,Math.round(n));
  return Math.floor(n/3600)+"h "+Math.floor(n/60%60)+"m "+n%60+"s";
}
const rate=n=>((n||0)/1e6).toFixed(1)+" MB/s";
function job(row){
  const n=document.createElement("article"),progress=document.createElement("progress");
  n.append(text("h3",row.model+" · "+({image:"Disk image",copy:"File copy",recover:"Recovery"}[row.action]||row.action)),text("p",row.stage));
  const active=row.running&&row.stage===row.phase;
  const total=active?row.phase_total:row.total,done=active?row.phase_done:row.done;
  if(total){progress.max=total;progress.value=done;n.append(progress);}
  n.append(text("p",size(done)+(total?" / "+size(total)+" · "+(done/total*100).toFixed(1)+"%":" · Total unknown")));
  const speed=active&&Date.now()/1000-row.updated<4?row.speed:0;
  if(row.phase)n.append(text("p",(row.running?rate(speed)+" now · ":"")+rate(row.average)+" average · "+duration(row.elapsed)+" elapsed"+
    (row.running?" · "+(speed&&total?duration((total-done)/speed):"Calculating")+" remaining":"")));
  if(row.action==="image")n.append(text("p",(row.engine==="ddrescue"?"GNU ddrescue":"Xel reader")+" · "+(row.read_errors||0)+" read errors · "+size(row.missing_bytes||0)+" missing"));
  if(row.action!=="image")n.append(text("p",row.files+" files verified · "+row.skipped+" skipped"));
  n.append(text("small",(row.folder||"Waiting for destination")+" · "+(row.errors||[]).length+" errors"));
  if(row.verified_bytes||row.files&&row.action!=="image"&&row.verified_bytes===0){
    const a=text("a","Download verified file paths and checksums");a.href="/api/usb/report/"+row.job;n.append(a);
  }
  if(row.read_errors)n.append(text("p",row.read_errors+" unreadable sectors · "+size(row.missing_bytes)+" missing · See disk.map"));
  if(row.errors?.length)n.append(text("small",row.errors.at(-1)));
  if(row.reused)n.append(text("small",size(row.reused)+" reused"));
  const control=(label,action)=>button(label,async()=>{await usb({action,connection:row.connection,job:row.job});await refresh();});
  if(row.running)n.append(control("Pause","pause"));
  if(row.stage==="Queued")n.append(control("Move first","first"));
  if(!row.running&&(row.paused||row.retry||row.resume))n.append(control("Resume","resume"));
  if(row.running||row.resume||row.paused)n.append(control("Stop","stop"));
  if(row.image){const a=text("a","Browse saved image");a.href="/archive#library-panel";n.append(a);}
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
      control.textContent=data.enabled===false?"Connected · USB is off":data.error||"Connected · "+data.devices.length+" drives";
    }finally{setTimeout(()=>control.textContent="Repair USB service",4000);}
  });
}
by("helper").onchange=handle(async()=>{await usb({action:"helper",enabled:by("helper").checked});await refresh();});
let resources,lastCPU;
function showLimits(data,fill){
  resources=data;
  const k=data.kernel,p=data.requested,cap=data.maximum;
  by("actual").textContent="Active now · "+(k.cpu??"Unknown")+" CPU · "+(k.memory_bytes?size(k.memory_bytes):"Unknown RAM")+" · "+p.slots+" transfer slots";
  by("budget").textContent="Available · "+cap.cpu+" logical processors · "+Number(cap.ram_gib.toFixed(2))+" GiB";
  if(data.physical)by("budget").textContent+=" · "+data.physical+" physical cores";
  if(data.guest)by("budget").textContent+=" · VM now "+data.guest.cpu+" vCPU / "+data.guest.ram_gib.toFixed(2)+" GiB. Increasing beyond this restarts the Xel VM after active jobs finish.";
  else if(latest.method==="D+")by("budget").textContent+=" · CPU and RAM changes restart the app after active jobs finish.";
  by("system").textContent=(latest.method||"C")+" · "+(latest.error||"USB service connected")+" · "+(latest.devices||[]).length+" drives · "+size(k.memory_used||0)+" memory in use";
  if(Number.isFinite(k.cpu_usage_usec)){
    const now=performance.now();
    if(lastCPU&&now>lastCPU.time&&k.cpu_usage_usec>=lastCPU.count){
      const inUse=(k.cpu_usage_usec-lastCPU.count)/(1000*(now-lastCPU.time));
      by("system").textContent+=" · "+inUse.toFixed(2)+" CPU in use";
    }
    lastCPU={count:k.cpu_usage_usec,time:now};
  }
  by("saved").textContent=data.pending?"Waiting for the server to apply the requested limits.":"Active limits verified.";
  if(!fill)return;

  for(const key of ["cpu","slots","profile","priority"])by(key).value=p[key];
  by("ram").value=p.ram_gib;by("rate").value=p.rate_mib??"";
}
for(const key of ["cpu","ram","slots"])by(key).oninput=()=>{by("profile").value="Custom";};
by("profile").onchange=()=>{
  const p=resources.profiles[by("profile").value];
  if(p){by("cpu").value=p.cpu;by("ram").value=p.ram_gib;by("slots").value=p.slots;}
};
by("limits").onsubmit=handle(async()=>{
  const data=await request("performance",{profile:by("profile").value,cpu:Number(by("cpu").value),
    ram_gib:Number(by("ram").value),slots:Number(by("slots").value),
    priority:by("priority").value,rate_mib:by("rate").value?Number(by("rate").value):null});
  showLimits(data,true);
});
async function refresh(){
  if(loading)return;
  loading=true;
  try{
    const data=await usb();
    const destinations=data.destinations||[{id:"archive",label:"Xel imports",free:data.free}];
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
        el.append(text("span",d.label+" · "+d.access+(d.free!=null?" · "+size(d.free)+" free of "+size(d.capacity):"")+(d.quota?" · Dataset quota at setup "+size(d.quota):"")),
          button(d.id===root?"Selected":"Use for new transfers",()=>chooseRoot(d.id)));
        return el;
      }));
    }
    const init=by("home").hidden;
    by("home").hidden=false;latest=data;
    by("method").textContent="TRUENAS  /  "+(data.method||"C");
    by("helper-row").hidden=data.method!=="D+";
    by("helper").checked=data.enabled!==false;
    by("summary").textContent=data.jobs.filter(j=>!j.running).length+" past transfers · "+data.jobs.filter(j=>j.running).length+" active or queued";
    by("seen").replaceChildren(...[...new Set([...(data.history||[]).map(d=>(d.label||d.model)+" · "+d.port+" · "+new Date(d.seen*1000).toLocaleString()),...data.devices.map(d=>d.model+" · "+size(d.bytes)),...data.jobs.map(j=>j.model+" · "+new Date(j.started*1000).toLocaleString())])].map(v=>text("p",v)));
    if(!by("seen").children.length)by("seen").textContent="No drives recorded yet.";
    by("health").textContent=data.error || (data.devices.length?"Only protected drives can be read.":"Connect a USB drive to begin.");
    const running=data.jobs.filter(j=>j.running).map(j=>j.connection);
    const stamp=JSON.stringify([data.devices,running,writable]);
    if(stamp!==last){
      by("drives").replaceChildren(...data.devices.map(d=>drive(d,running.includes(d.connection),writable)));
      last=stamp;
    }
    by("space").textContent=writable?size(current.free)+" free. Choose a folder or create one below.":"No storage connected. Open the installer and choose 2, Add storage. You can still browse drives.";
    by("folderBox").hidden=!writable;
    const now=Date.now()/1000;
    by("throughput").textContent=running.length?rate(data.jobs.reduce((s,j)=>s+(j.running&&j.stage===j.phase&&now-j.updated<4?j.speed||0:0),0))+" · combined active speed":"";
    by("transfers").replaceChildren(...(data.jobs.length?data.jobs.map(job):[text("p","No transfers yet.")]));
    showLimits(await request("performance"),!resources);
    if(writable && (init||!by("path").textContent))await folders([]);
  }finally{loading=false;}
}
by("refresh").onclick=handle(refresh);
by("up").onclick=handle(()=>folders(parts.slice(0,-1)));
by("mkdir").onsubmit=handle(async()=>{
  const name=by("new").value.trim();await usb({action:"mkdir",parts,name});
  by("new").value="";await folders([...parts,name]);
});
by("close").onclick=()=>{sequence++;selected.clear();by("browser").hidden=true;};
function navigate(){
  const target=location.hash||"#home";
  for(const a of document.querySelectorAll("nav a"))a.toggleAttribute("aria-current",a.getAttribute("href")===target);
  if(["#browser","#imaging","#recovery"].includes(target)){
    by("guide").textContent=target==="#browser"?"Choose Browse under a connected drive.":target==="#imaging"?"Choose Create disk image under the drive you want to save.":"Choose Find deleted files or open Image library.";
    by("drives").scrollIntoView({block:"center"});
  }else {by("guide").textContent="";by(target.slice(1))?.scrollIntoView();}
}
window.addEventListener("hashchange",navigate);
document.documentElement.dataset.theme=localStorage.getItem("xel-mode")||"";
by("theme").onclick=()=>{
  const mode=getComputedStyle(document.documentElement).colorScheme==="dark"?"light":"dark";
  document.documentElement.dataset.theme=mode;localStorage.setItem("xel-mode",mode);
};
(async()=>{
  try{await refresh();if(location.hash)navigate();}catch(e){warn(e);}
  setInterval(()=>{if(!document.hidden)refresh().catch(warn);},2000);
})();
