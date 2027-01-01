"use strict";
window.XelRecovery=(()=>{
  const el=k=>by("rs-"+k), source=()=>el("source").value, isDrive=()=>source().startsWith("usb:");
  const binding=()=>isDrive()?{connection:source().slice(4)}:{image:source()};
  const chosen=new Set();
  let run="", waiting=false, pending="", ticket=0, timer, page=0, version=0, path=[], prefix="", listing, preview=0, browsing=0;
  const call=(action,args={})=>request("recovery",{action,session:run,...args});
  const label=(k,v)=>el(k).textContent=v??"";
  function error(e){el("error").hidden=!e;label("error",e?.message);}
  function bind(k,fn,event="onclick"){
    el(k)[event]=async()=>{
      if(el(k).dataset.lock)return;
      el(k).dataset.lock="1";error();
      try{await fn();}catch(e){error(e);}
      finally{delete el(k).dataset.lock;controls();}
    };
  }
  function controls(){
    for(const k of ["scan","run","open","recent","load","confirm","save","all","recover","resume"])
      el(k).disabled=waiting||!source();
    el("scan").textContent=run?"Scan again":"Start scan";
    el("source").disabled=waiting;
    el("open").disabled||=isDrive();
    el("save").disabled||=!run||isDrive();
    el("all").disabled||=!run;
    el("recover").disabled||=!chosen.size||!prefix;
    el("up").disabled=!path.length;
    el("create").disabled=!prefix||!el("folder").value.trim();
    el("stop").hidden=!waiting;
    el("resume").hidden=waiting||!run||!listing||listing.complete;
    label("selected",chosen.size+" selected");
    label("output",prefix?[prefix,...path,el("folder").value.trim()].filter(Boolean).join("/"):"Choose a writable destination.");
  }
  async function folders(parts){
    const stamp=++browsing,root=el("root").value;
    prefix="";controls();label("folders","");label("path","");
    if(!root)return;
    const r=await request("usb",{action:"folders",root,parts});
    if(stamp!==browsing)return;
    path=parts;prefix=r.prefix||el("root").selectedOptions[0].text;
    label("path",[prefix,...path].join("/"));
    el("folders").replaceChildren(...r.names.map(name=>button(name+"  ›",()=>folders([...parts,name]))));
    if(!r.names.length)label("folders","No subfolders here.");
    controls();
  }
  bind("up",()=>folders(path.slice(0,-1)));
  bind("root",()=>folders([]),"onchange");
  el("folder").oninput=controls;
  bind("create",async()=>{
    const root=el("root").value,name=el("folder").value.trim(),parts=path;
    await request("usb",{action:"mkdir",root,name,parts});
    if(root===el("root").value&&parts===path){el("folder").value="";await folders([...parts,name]);}
  });
  const help={
    signature:"Look for recognizable data such as PDF or PNG files. Names may be missing.",
    photorec:"Search the entire source for file contents. May include files that are still present.",
    free:"Search unused areas on FAT16, an older disk format. Leaves existing files alone.",
    partition:"Look for a missing FAT16 volume in an image, then search its records. This does not repair or change the image.",
    unearth:"Use ext4 filesystem history to look for deleted files in a Linux disk image."
  };
  el("manual").onchange=()=>label("help",help[el("manual").value]);el("manual").onchange();
  function reset(){
    clearTimeout(timer);version++;ticket++;preview++;run="";page=0;listing=null;chosen.clear();
    el("filter").value=el("name").value="";
    for(const id of ["naming","saved","preview","meter","pages"])el(id).hidden=true;
    for(const id of ["count","methods","files","note"])label(id,"");
    label("status",source()?"Choose Fast or Advanced, then start a scan.":"Choose a source to begin.");
    controls();
  }
  function drive(item,mode){
    pending="usb:"+item.connection;
    document.querySelector('input[name=rmode][value="'+mode+'"]').checked=true;
    location.hash="recovery";
  }
  async function enter(){
    try{
      const pick=pending||new URLSearchParams(location.search).get("recover")||source();
      if(waiting&&pick!==source())throw Error("Finish or stop the running search before changing sources.");
      pending="";
      const old=source(),dest=el("root").value;
      const options=latest.devices.filter(d=>d.eligible&&d.read_only&&!d.blocked)
        .map(d=>new Option("USB · "+(d.label||d.model)+" · "+d.port,"usb:"+d.connection));
      await loadLibrary();
      for(const i of images)options.push(new Option("Image · "+i.label+" · "+size(i.size),i.id));
      el("source").replaceChildren(...options);
      if(pick)el("source").value=pick;
      if(pick&&!source()){reset();error(Error("Original source unavailable. Choose a connected drive or saved image."));}
      if(new URLSearchParams(location.search).has("recover"))history.replaceState(null,"","/#recovery");
      if(source()!==old||!run)reset();
      el("root").replaceChildren(...latest.destinations.filter(d=>d.free!=null).map(d=>new Option(d.label+" · "+size(d.free)+" free",d.id)));
      if([...el("root").options].some(o=>o.value===(dest||root)))el("root").value=dest||root;
      if(!prefix||dest!==el("root").value)await folders([]);
      controls();
    }catch(e){error(e);}
  }
  bind("source",reset,"onchange");
  async function select(folder){
    const old=run,r=await call("select",{query:el("filter").value,folder});
    if(old!==run)return;
    for(const id of r.ids)chosen.add(id);
    rows();controls();
  }
  async function inspect(entry){
    const token=++preview;
    let r;
    while(token===preview){
      try{r=await call("preview",{entry:entry.id});break;}
      catch(e){
        if(!e.message.startsWith("Waiting for "))throw e;
        label("note",e.message);await new Promise(resolve=>setTimeout(resolve,1300));
      }
    }
    if(token!==preview)return;
    label("note","");label("title",entry.name);label("evidence",[r.note,...(r.locations||[])].join(" · "));
    const bytes=Uint8Array.from(atob(r.data),c=>c.charCodeAt(0));
    const picture=el("picture"),kind=r.data.startsWith("iVBOR")?"png":r.data.startsWith("/9j/")?"jpeg":"";
    let hex=false,decoded=false;
    if(kind){
      try{
        const bitmap=await createImageBitmap(new Blob([bytes],{type:"image/"+kind}),{resizeWidth:420});
        if(token!==preview){bitmap.close();return;}
        picture.width=bitmap.width;picture.height=bitmap.height;
        picture.getContext("2d").drawImage(bitmap,0,0);bitmap.close();decoded=true;
      }catch{hex=true;}
    }
    function draw(){
      picture.hidden=hex||!decoded;

      label("text",hex?Array.from(bytes,b=>b.toString(16).padStart(2,"0")).join(" "):
        decoded?"":new TextDecoder().decode(bytes));
      label("hex",hex?"File preview":"Hex view");
    }
    el("hex").onclick=()=>{hex=!hex;draw();};
    el("preview").hidden=false;draw();
    el("preview").scrollIntoView({block:"nearest"});
  }
  bind("close",()=>{preview++;el("preview").hidden=true;});
  function rows(){
    const list=el("files");list.replaceChildren();
    if(!listing)return;
    for(const e of listing.entries){
      const row=text("div",""),name=text("label",""),tick=text("input",""),parent=e.path.slice(0,-1);
      row.className="rs-row";tick.type="checkbox";tick.checked=chosen.has(e.id);
      tick.onchange=()=>{if(tick.checked)chosen.add(e.id);else chosen.delete(e.id);controls();};
      name.append(tick," "+e.name,text("small",e.methods.join(" + ")+" · "+size(e.size)));
      name.title=e.note||"";
      if(e.note)name.append(text("small",e.note));
      const folder=parent.length?button(parent.join("/")+" · Select folder",()=>select(parent)):text("span","Root");
      const show=button("Preview",()=>inspect(e));show.disabled=waiting;folder.disabled=waiting;
      row.append(name,folder,show);list.append(row);
    }
    if(!listing.entries.length)label("files",waiting?"Looking for matches…":"No matching files.");
  }
  async function update(load=false){
    clearTimeout(timer);
    const stamp=++ticket;
    const r=await call("results",{query:el("filter").value,page});
    if(stamp!==ticket)return;
    if(load){
      const mode=document.querySelector('input[name=rmode][value="'+r.mode+'"]');
      if(mode)mode.checked=true;
      else el("manual").value=r.mode;
      chosen.clear();for(const id of r.selected)chosen.add(id);
      label("note",r.name?"Saved results opened. No new scan.":"Scan reopened.");
      if(r.query){el("filter").value=r.query;return update();}
    }
    listing=r;waiting=r.busy;
    label("status",[r.stage,r.files?r.files+" files recovered":"",...(r.skipped||[]).map(s=>"Skipped "+s),r.error].filter(Boolean).join(" · "));
    el("methods").replaceChildren(...Object.entries(r.methods||{}).map(([m,v])=>text("div",m+" · "+v)));
    el("meter").hidden=!waiting;
    if(r.progressTotal){el("meter").max=r.progressTotal;el("meter").value=r.done||0;}
    else el("meter").removeAttribute("value");
    label("count","("+r.total+")");label("page","Page "+(page+1));
    el("pages").hidden=!page&&!r.more;el("next").disabled=!r.more;el("prev").disabled=!page;
    rows();controls();
    if(!waiting&&r.methods&&Object.values(r.methods).some(v=>String(v).startsWith("Incomplete")))el("tools").open=true;
    if(waiting)timer=setTimeout(poll,1000);
  }
  async function poll(){
    try{await update();error();}
    catch(e){error(e);if(waiting){if(e.terminal){waiting=false;controls();}else timer=setTimeout(poll,2400);}}
  }
  async function start(action,args){
    if(waiting)return;
    waiting=true;controls();
    try{
      const r=await call(action,args);
      if(action==="scan")reset();
      run=r.session;waiting=true;controls();await poll();
    }catch(e){waiting=false;throw e;}
  }
  bind("scan",()=>start("scan",{...binding(),mode:document.querySelector("input[name=rmode]:checked").value}));
  bind("run",()=>start("scan",{...binding(),mode:el("manual").value}));
  bind("resume",()=>start("resume",{}));bind("stop",()=>call("stop"));
  bind("recover",()=>start("recover",{root:el("root").value,parts:path,folder:el("folder").value.trim(),selected:[...chosen]}));
  bind("prev",()=>{page--;return update();});bind("next",()=>{page++;return update();});
  el("filter").oninput=()=>{if(run){page=0;poll();}};
  bind("clear",()=>{chosen.clear();rows();});bind("all",()=>select());
  bind("save",()=>{el("naming").hidden=false;el("name").focus();});
  bind("confirm",async()=>{
    const prior=run;
    const snapshot=await call("save",{name:el("name").value,query:el("filter").value,selected:[...chosen]});
    if(run!==prior)return;
    run=snapshot.session;
    label("note","Saved with this image · "+el("name").value);el("naming").hidden=true;
  });
  async function historyList(kind){
    const old=source(),r=await call(kind,binding());
    if(old!==source())return;
    el("list").replaceChildren(...r.sessions.map(s=>new Option((s.name||"Unsaved scan")+" · "+s.mode+" · "+new Date(s.created*1000).toLocaleString(),s.session)));
    el("saved").hidden=!r.sessions.length;
    label("note",r.sessions.length?"":kind==="saved"?"No results saved for this image yet.":"No recent unsaved scans for this source.");
  }
  bind("open",()=>historyList("saved"));
  bind("recent",()=>historyList("recent"));
  bind("load",async()=>{const id=el("list").value;reset();run=id;await update(true);});
  controls();
  if(lastView==="recovery"&&latest.devices)enter();
  return {enter,drive};
})();
