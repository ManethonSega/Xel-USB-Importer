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
run(refresh);
