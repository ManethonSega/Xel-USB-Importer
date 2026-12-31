"use strict";
const by=id=>document.getElementById(id);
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
  try{await fn();}catch(err){warn(err);}finally{target.disabled=false;}
};}
function button(label,fn,secondary=true){
  const n=text("button",label);if(secondary)n.className="secondary";n.onclick=handle(fn);return n;
}
async function request(path,data){
  const res=await fetch("/api/"+path,data?{method:"POST",headers:{"X-Xel-Request":"1","Content-Type":"application/json"},body:JSON.stringify(data)}:{});
  if(res.status===401){by("home").hidden=true;by("pairing").hidden=false;by("leave").hidden=true;throw Error("Connect this browser to continue.");}
  if(!res.ok)throw Error((await res.json().catch(()=>({}))).detail || "Xel could not finish this action.");
  return res.json();
}
const usb=data=>request("usb",data);
async function folders(path){
  const {names}=await usb({action:"folders",parts:path});
  parts=path;
  by("path").textContent=["Xel imports",...parts].join(" / ");
  by("up").hidden=!parts.length;
  by("folders").replaceChildren(...names.map(name=>button(name,()=>folders([...path,name]))));
}
async function explore(item,action,path=[],page=0){
  const id=++sequence,box=by("files"),scan=action==="deleted";
  by("browser").hidden=false;
  by("title").textContent=[item.model,...path].join(" / ");
  box.textContent=scan?"Looking for deleted files…":"Reading folders…";
  by("browser").scrollIntoView({block:"nearest"});
  const data=await usb({connection:item.connection,action,parts:path,page});
  if(id!==sequence)return;
  box.replaceChildren();
  if(path.length)box.append(button("Up",()=>explore(item,action,path.slice(0,-1))));
  if(!data.rows.length)box.append(text("p",scan?"No supported deleted entries found.":"No entries to show."));
  for(const entry of data.rows){
    const row=document.createElement("div");row.className="line";
    const name=scan?entry.path.join(" / "):entry.path.at(-1);
    row.append(["directory","dir"].includes(entry.kind)?button(name,()=>explore(item,action,entry.path)):text("span",name),text("small",entry.kind==="unreadable"?"Unreadable":size(entry.size)));
    box.append(row);
  }
  if(page)box.append(button("Previous",()=>explore(item,action,path,page-1)));
  if(data.more)box.append(button("Next",()=>explore(item,action,path,page+1)));
}
function drive(item,busy,writable){
  const n=document.createElement("article");
  n.append(text("h3",item.model+" · "+size(item.bytes)),text("p","USB port "+item.port.split("/").pop()+" · "+(item.eligible && item.read_only?"Read-only protection verified":"Waiting for protection or release")));
  if(!item.eligible||!item.read_only||busy)return n;
  const group=document.createElement("div");group.className="actions";
  group.append(button("Browse",()=>explore(item,"browse")),button("Find deleted files",()=>explore(item,"deleted")));
  if(writable)for(const [action,label] of [["copy","Copy all files"],["image","Create disk image"],["recover","Recover deleted files"]]){
    group.append(button(label,async()=>{
      if(!confirm(label+" to "+by("path").textContent+"?"))return;
      await usb({action,parts,connection:item.connection});await refresh();
    },false));
  }
  n.append(group);return n;
}
function job(row){
  const n=document.createElement("article"),progress=document.createElement("progress");
  n.append(text("h3",row.model+" · "+row.action),text("p",row.stage));
  if(row.total){progress.max=row.total;progress.value=row.done;n.append(progress);}
  n.append(text("p",row.files+" files verified · "+size(row.done)+" copied · "+row.skipped+" skipped"),text("small",row.folder));
  if(row.running)n.append(button("Stop",()=>usb({action:"stop",connection:row.connection,job:row.job})));
  if(row.image){const a=text("a","Open image library");a.href="/archive#library-panel";n.append(document.createElement("br"),a);}
  return n;
}
let resources;
function showLimits(data,fill){
  resources=data;
  const k=data.kernel,p=data.requested,cap=data.maximum;
  by("actual").textContent="Active now · "+(k.cpu??"Unknown")+" CPU · "+(k.memory_bytes?size(k.memory_bytes):"Unknown RAM")+" · "+p.slots+" transfer slots";
  by("budget").textContent="Available to Xel in this VM · "+cap.cpu+" CPU · "+cap.ram_gib+" GiB";
  by("saved").textContent=data.pending?"Waiting for the server to apply the requested limits.":"Active limits verified.";
  if(!fill)return;
  by("cpu").max=cap.cpu;by("ram").max=cap.ram_gib;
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
    const data=await usb(),writable=data.free!==null;
    const init=by("home").hidden;
    by("home").hidden=by("leave").hidden=false;by("pairing").hidden=true;
    by("health").textContent=data.error || (data.devices.length?"Only protected drives can be read.":"Connect a spare USB drive to any of the four ports on the expansion card.");
    const running=data.jobs.filter(j=>j.running).map(j=>j.connection);
    const stamp=JSON.stringify([data.devices,running,writable]);
    if(stamp!==last){
      by("drives").replaceChildren(...data.devices.map(d=>drive(d,running.includes(d.connection),writable)));
      last=stamp;
    }
    by("space").textContent=writable?size(data.free)+" free. Choose a folder or create one below.":"No storage connected. Open the installer and choose 2, Add storage. You can still browse drives.";
    by("folderBox").hidden=!writable;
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
by("close").onclick=()=>{sequence++;by("browser").hidden=true;};
by("leave").onclick=handle(async()=>{await request("logout",{});location.replace("/");});
by("signin").onsubmit=handle(async()=>{
  await request("login",{username:"xel",password:by("code").value.trim()});by("code").value="";await refresh();
});
(async()=>{
  const key=new URLSearchParams(location.hash.slice(1)).get("pair");
  if(key){history.replaceState(null,"","/");try{await request("pair",{key});}catch(e){warn(e);}}
  try{await refresh();}catch(e){if(by("pairing").hidden)warn(e);}
  setInterval(()=>{if(!by("home").hidden&&!document.hidden)refresh().catch(warn);},5000);
})();
