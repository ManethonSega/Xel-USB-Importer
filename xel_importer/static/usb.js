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
  if(!res.ok)throw Error((await res.json().catch(()=>({}))).detail || "Xel could not finish this action.");
  return res.json();
}
let root=localStorage.getItem("xel-root")||"archive",poolStamp="";
const usb=data=>request("usb",data?{...data,root}:undefined);
async function chooseRoot(key){
  root=key;localStorage.setItem("xel-root",key);
  parts=[];by("locations").replaceChildren();by("path").textContent="";
  poolStamp="";await refresh();await folders([]);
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
  if(!key)throw Error("Choose a writable pool in Settings.");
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
const sourcesToggle=by("sources-toggle");
function showSources(open){
  sourcesToggle.setAttribute("aria-expanded",String(open));
}
sourcesToggle.onclick=()=>showSources(sourcesToggle.getAttribute("aria-expanded")!=="true");
async function explore(item,action,path=[],page=0,query="",openFirst=false){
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
  try{data=await usb({connection:item.connection,action,parts:path,page,query});}
  catch(e){if(id===sequence)box.textContent=e.message;return;}

  if(id!==sequence)return;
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
  const copy=button(scan?"Recover selected":"Copy selected",async()=>{
    if(!selected.size)throw Error("Select at least one file or folder first.");
    if(!await start(item,scan?"recover":"copy",[...selected.values()]))return;
    selected.clear();update();box.querySelectorAll("input[type=checkbox]").forEach(el=>el.checked=false);
  },false);
  function update(){
    try{sessionStorage.setItem("items-"+basket,JSON.stringify([...selected].map(([key,value])=>[key,value,lengths.get(key)])));}catch{}
    copy.textContent=(scan?"Recover selected":"Copy selected")+(selected.size?" ("+selected.size+")":"");
    copy.disabled=!selected.size;
  }
  update();
  if(data.rows.length||selected.size)tools.append(copy);
  tools.prepend(text("strong",data.rows.length+(data.more?"+":"")+(data.rows.length===1&&!data.more?" entry":" entries")));
  const head=text("div","");head.className="file-row columns";
  for(const key of ["","Name","Type","Size",""])head.append(text("span",key));
  box.append(head);
  renderTree(data.rows);
  for(const entry of data.rows){
    const row=document.createElement("div");row.className="line";
    const name=((scan||query)?entry.path.join(" / "):entry.path.at(-1))+(entry.filesystem?" · "+entry.filesystem:"");
    if(entry.kind!=="unreadable"){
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
const providerName=id=>id==="C"?"Card":id==="D+"?"Standard USB":"";
function sourceLine(item){
  return [providerName(item.provider),"USB port "+item.port.split("/").pop(),item.link_mbps&&item.link_mbps+" Mbit/s link",item.driver].filter(Boolean).join(" · ");
}
function drive(item,busy,writable){
  const n=document.createElement("article");
  n.append(text("h3",(item.label||item.model)+" · "+size(item.bytes)),text("p",sourceLine(item)+" · "+(item.eligible && item.read_only?"Read-only protection verified":"Waiting for protection or release")));
  if(busy)n.append(text("small","In use. New transfers queue automatically. Browse when the current read finishes."));
  else if(!item.eligible||!item.read_only)n.append(text("small",item.reason||"Waiting for read-only access."));
  const group=document.createElement("div");group.className="actions";
  group.append(button("Browse",()=>explore(item,"browse",[],0,"",true)),button("Find deleted files",()=>explore(item,"deleted")));
  for(const [action,label] of [["copy","Copy all files"],["image","Create disk image"],["recover","Recover deleted files"]]){
    group.append(button(label,async()=>{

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
  n.append(text("h3",row.model+" · "+({image:"Disk image",copy:"File copy",recover:"Recovery"}[row.action]||row.action)),text("p",row.stage));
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
  const overall=phase&&row.total&&row.phase_total!==row.total;
  if(overall){
    const saved=document.createElement("progress");
    saved.setAttribute("aria-label","Saved image data");
    saved.max=row.total;saved.value=row.done||0;
    n.append(text("h4","Saved image data"),saved,
      text("p",size(row.done||0)+" / "+size(row.total)+" · "+(100*(row.done||0)/row.total).toFixed(1)+"%"));
    progress.setAttribute("aria-label",row.phase);
  }
  const total=phase?row.phase_total:row.total,done=phase?row.phase_done:row.done;
  n.append(text("h4",row.action==="image"?active?row.phase:"Image progress":"Overall progress"));
  if(total){progress.max=total;progress.value=done;n.append(progress);}
  n.append(text("p",size(done)+(total?" / "+size(total)+" · "+(done/total*100).toFixed(1)+"%":" · Total unknown")));
  const speed=active&&Date.now()/1000-row.updated<4?row.speed:0;
  if(row.phase)n.append(text("p",(active?rate(speed)+" now · ":"")+rate(row.average)+" average · "+duration(row.elapsed)+" elapsed"+
    (active?" · "+(speed&&total?duration((total-done)/speed):"Calculating")+" remaining":"")));
  if(row.action==="image")n.append(text("p",(row.engine==="ddrescue"?"GNU ddrescue":"Xel reader")+" · "+(row.read_errors||0)+" read errors · "+size(row.missing_bytes||0)+" missing"));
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
  const control=(label,action)=>button(label,async()=>{await usb({action,connection:row.connection,job:row.job});await refresh();});
  if(row.running)n.append(control("Pause","pause"));
  if(row.stage==="Queued")n.append(control("Move first","first"));
  if(!row.running&&(row.paused||row.retry||row.resume||(row.cancelled&&row.partial_found&&!row.revoked&&!row.image)))n.append(control("Resume","resume"));
  if(row.running||row.resume||row.paused)n.append(control("Stop","stop"));
  if(row.image){const a=text("a","Browse saved image");a.href="/archive?image="+encodeURIComponent(row.image)+"#library-panel";n.append(a);}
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
  if(latest.reader_vm)by("budget").textContent+=" · Separate card reader VM uses "+latest.reader_vm[0]+" vCPU / "+latest.reader_vm[1]+" GiB.";
  by("system").textContent=(latest.combined?"Combined":latest.method||"C")+" · "+(latest.error||"USB service connected")+" · "+(latest.devices||[]).length+" drives · "+size(k.memory_used||0)+" memory in use";
  if(latest.smb)by("system").textContent+=" · "+latest.smb;
  if(Number.isFinite(k.cpu_usage_usec)){
    const now=performance.now();
    if(lastCPU&&now>lastCPU.time&&k.cpu_usage_usec>=lastCPU.count){
      const inUse=(k.cpu_usage_usec-lastCPU.count)/(1000*(now-lastCPU.time));
      by("system").textContent+=" · "+inUse.toFixed(2)+" CPU in use";
    }
    lastCPU={count:k.cpu_usage_usec,time:now};
  }
  by("usage").textContent=by("system").textContent;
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
    data.archive=await request("jobs").catch(()=>null);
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
        el.append(text("span",d.label+" · "+d.access+(d.free!=null?" · "+size(d.free)+" free of "+size(d.capacity):"")+(d.quota?" · Dataset quota at setup "+size(d.quota):"")),
          button(d.id===root?"Selected":"Use for new transfers",()=>chooseRoot(d.id)));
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
    const stamp=JSON.stringify([data.devices,running,writable,providerFilter,data.providers]);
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
      renderTools();renderTree();last=stamp;
    }
    by("space").textContent=writable?size(current.free)+" free. Choose a folder or create one below.":"No writable storage selected. Choose a pool in Settings. You can still browse drives.";
    by("folderBox").hidden=!writable;
    const now=Date.now()/1000;
    by("throughput").textContent=running.length?rate(data.jobs.reduce((s,j)=>s+(j.running&&j.stage===j.phase&&now-j.updated<4?j.speed||0:0),0))+" · combined active speed":"";
    renderJobs();
    if(init||["#home","","#browser"].includes(location.hash))await loadLibrary();
    if(init||location.hash==="#preferences")await pools();
    dashboard();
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
by("close").onclick=()=>{showSources(true);sequence++;selected.clear();sessionStorage.removeItem("items-"+selectionKey);openFolder=null;sessionStorage.removeItem("xel-browser");
  by("files").replaceChildren();location.hash="#drives";};
let openFolder=null,images=[],filter=sessionStorage.getItem("job-filter")||"All",poolRows="",imageStamp="",lastView="";
const link=(name,url)=>{const a=text("a",name);a.href=url;return a;};
function renderTree(entries=[]){
  const tree=by("tree");tree.replaceChildren(text("small","CONNECTED DRIVES"));
  for(const item of latest.devices){
    const node=button(item.label||item.model,()=>explore(item,"browse",[],0,"",true));
    node.prepend(XelUI.icon("drive"));
    node.disabled=!item.eligible||!item.read_only||item.released||item.blocked;
    tree.append(node);
    if(openFolder?.connection!==item.connection)continue;
    const {path,action}=openFolder;
    const go=p=>explore(item,action,p);
    tree.append(button("All volumes",()=>go([])));
    for(let i=0;i<path.length;i++){
      const branch=button(path[i],()=>go(path.slice(0,i+1)));
      branch.prepend(XelUI.icon("folder"));branch.className="branch";
      if(i===path.length-1)branch.classList.add("active");
      tree.append(branch);
    }
    for(const entry of entries.filter(e=>e.kind.startsWith("dir"))){
      const child=button(entry.path.at(-1),()=>go(entry.path));child.className="child";
      child.prepend(XelUI.icon("folder"));tree.append(child);
    }
  }
  if(!latest.devices.length)tree.append(text("p",latest.error||"No drives connected."));
  tree.append(text("small","SAVED IMAGES"));
  for(const i of images)tree.append(link(i.label,"/archive?image="+encodeURIComponent(i.id)+"&browse=1#library-panel"));
  tree.append(link("Image library","/archive#library-panel"),text("small","DESTINATIONS"));
  for(const d of latest.destinations)tree.append(button(d.label,async()=>{await chooseRoot(d.id);location.hash="#destination";}));
}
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
      ["arrows","Active or queued",data.archive?active.length+other.length:"Unavailable","#jobs"],["library","Image library",imageStamp?images.length:"Unavailable","/archive#library-panel"]]){
    const tile=link("",target);tile.append(XelUI.icon(k),text("span",name),text("strong",number));tiles.append(tile);
  }
  const split=text("div","");split.className="split";
  const current=text("article",""),storage=text("article","");
  current.append(text("h2","Transfer activity"),text("p",by("throughput").textContent||(other.length?"Image jobs running":data.archive?"No transfers running":"Image job status unavailable")));
  for(const j of active){
    current.append(link([j.model,j.current_file||j.action,j.stage].join(" · "),"#jobs"));
    if(j.total){const bar=text("progress","");bar.max=j.total;bar.value=j.done;bar.setAttribute("aria-label",j.model);current.append(bar);}
  }
  for(const j of other)current.append(link(j.operation+" · "+j.state,"/archive#history-panel"));
  current.append(link("Open file explorer","#browser"));
  storage.append(text("h2","Storage"));
  for(const d of data.destinations)storage.append(text("p",d.label+(d===rootRow?" · Selected":"")),text("small",d.free==null?d.access:size(d.free)+" free"));
  storage.append(link("Manage pools","#preferences"));split.append(current,storage);
  const recent=text("article","");recent.append(text("h2","Recent activity"));
  for(const row of data.jobs.slice(0,4))recent.append(text("p",row.model+" · "+row.action+" · "+row.stage));
  recent.append(link("All reports","#reports"));list.append(tiles,split,recent);
}
function renderTools(){
  for(const id of ["import","imaging","recovery"]){
    const list=by(id+"-actions");list.replaceChildren();
    if(id==="recovery")list.append(link("Recover from a saved image","/archive#library-panel"));
    if(id==="imaging")list.append(text("p","Xel reader reads in order. GNU ddrescue prioritizes readable areas on damaged drives. Both create raw images."));
    for(const d of latest.devices){
      const n=text("article","");n.append(text("h2",d.model+" · "+size(d.bytes)),text("p",d.port));
      const tools=text("div","");tools.className="actions";
      if(id==="import")tools.append(button("Choose files",()=>explore(d,"browse",[],0,"",true)),button("Copy all files",()=>start(d,"copy"),false));
      if(id==="imaging")tools.append(button("Create disk image",()=>start(d,"image"),false),button("Image first, then recover",()=>start(d,"image",[],true)));
      if(id==="recovery")tools.append(button("Find deleted files",()=>explore(d,"deleted")),button("Recover deleted files",()=>start(d,"recover"),false));
      if(!d.eligible||!d.read_only||d.released||d.blocked){
        for(const b of tools.children)b.disabled=true;
        n.append(text("p",d.reason||"Check this drive in Connected drives."));
      }
      n.append(tools);list.append(n);
    }
    if(!latest.devices.length)list.append(text("article",latest.error||"Connect a USB drive to begin."));
    list.append(link("Connected drives","#drives"));
  }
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
  updateCount();
  const hidden=new Set(latest.transfer_history?.hidden||[]);
  const category=j=>j.running?(j.scheduled>Date.now()/1000?"Scheduled":"Active"):j.errors?.length||j.cancelled||j.release==="pending"||j.paused||j.resume||j.retry||j.skipped||j.missing_bytes?"Needs attention":"Completed";
  const list=latest.jobs.filter(j=>!hidden.has("usb:"+j.job)&&(filter==="All"||category(j)===filter));
  const focus=document.activeElement,jobId=focus.closest("[data-job]")?.dataset.job;
  by("transfers").replaceChildren(...(list.length?list.map(j=>historyCard(job(j),"usb:"+j.job)):[text("p","No transfers yet.")]));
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
    [...(same?.querySelectorAll("button,a,input")||[])].find(el=>el.textContent===focus.textContent)?.focus({preventScroll:true});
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
  const image=action==="image",selectedCopy=selection.length>0;
  const suffix=new Date().toISOString().replace(/[-:.TZ]/g,"").slice(0,14)+"-"+crypto.getRandomValues(new Uint32Array(1))[0].toString(16);
  by("copy-title").textContent=chain?"Image first, then recover":({image:"Create disk image",recover:"Recover deleted files",copy:"Copy to TrueNAS"})[action];
  const description=by("copy-source");
  description.replaceChildren(text("strong",item.model+" · "+(selectedCopy?selection.length+" selected":image?size(item.bytes):"All files")));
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
      await request("usb",{action,root:chooser.value,parts:path,folder:name.value.trim(),direct:selectedCopy&&!by("keep-tree").checked,
        connection:item.connection,selection,when:when?Math.floor(new Date(when).getTime()/1000):0,chain,
        engine:dialog.querySelector("[name=reader]:checked").value,retries:Number(by("copy-retries").value)});
      submitted=true;by("when").value="";dialog.close();filter="All";sessionStorage.removeItem("job-filter");
      for(const tab of by("filters").children)tab.setAttribute("aria-pressed",tab.textContent==="All");
      location.hash="#jobs";await refresh();
    }catch(err){error.textContent=err.message;if(submitted)warn(err);}
    finally{busy=submit.disabled=false;}
  };
  dialog.showModal();load(parts.slice());
  return new Promise(resolve=>{dialog.onclose=()=>{ticket++;resolve(submitted);};});
}
function navigate(restore=true){
  const current=location.hash.slice(1)||"home",views=[...document.querySelectorAll("[data-view]")];
  const view=views.find(el=>el.dataset.view===current)||views[0];
  if(lastView&&lastView!==view.dataset.view)sessionStorage.setItem("scroll-"+lastView,String(window.scrollY));
  for(const el of views)el.hidden=el!==view;
  lastView=view.dataset.view;
  for(const a of document.querySelectorAll("#rail nav a")){
    if(a.hash==="#"+lastView)a.setAttribute("aria-current","page");else a.removeAttribute("aria-current");
  }
  const heading=view.querySelector("h1");document.title=heading.textContent+" · Xel";
  heading.focus({preventScroll:true});window.scrollTo(0,Number(sessionStorage.getItem("scroll-"+lastView)||0));
  if(lastView==="preferences")pools();
  if(lastView==="browser"&&restore){
    const key=history.state?.folder||sessionStorage.getItem("xel-browser");
    if(key){
      const o=JSON.parse(key),item=latest.devices.find(d=>d.connection===o.connection);
      if(!item){showSources(true);by("files").textContent="This connection has ended. Select a current source.";return;}
      if(JSON.stringify(openFolder)!==key)explore(item,o.action,o.path,o.page,o.query);
    }
  }
}
window.addEventListener("hashchange",()=>navigate());
window.addEventListener("popstate",()=>{if(location.hash==="#browser")navigate();});
let ready=false;
async function tick(){
  try{
    await refresh();
    if(!ready){navigate();ready=true;}
    if(by("error").dataset.connection){by("error").hidden=true;delete by("error").dataset.connection;}
  }catch(e){warn(Error("Reconnecting. Displayed information may be out of date. "+e.message));by("error").dataset.connection="1";}
}
tick();setInterval(()=>{if(!document.hidden)tick();},2000);
