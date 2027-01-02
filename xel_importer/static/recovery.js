"use strict";
window.XelRecovery=(()=>{
  const el=k=>by("rs-"+k), source=()=>el("source").value, isDrive=()=>source().startsWith("usb:");
  const binding=()=>isDrive()?{connection:source().slice(4)}:{image:source()};
  const chosen=new Set(), collapsed=new Set(), send=submission();
  let report="",category="",pendingJob=null,opening=0;
  bind("expand",()=>{
    const target=el("target");
    target.hidden=!target.hidden;
    el("expand").setAttribute("aria-expanded",!target.hidden);
    label("expand",target.hidden?"Show destination":"Hide destination");
  });
  const shifted=()=>{if(innerWidth>880&&el("target").hidden)el("expand").click();};
  window.addEventListener("resize",shifted);
  let measure="",previewOwner;
  const filters=()=>({query:el("filter").value,category,sort:el("sort").value,view:el("view").value,
    after:el("after").valueAsNumber,before:el("before").valueAsNumber+86400000,minimum:el("minimum").valueAsNumber,maximum:el("maximum").valueAsNumber});
  function clearFilters(){
    category="";
    for(const id of ["filter","minimum","maximum","after","before"])el(id).value="";
    el("range").hidden=true;
  }
  function change(){page=0;if(run)return poll();}
  for(const id of ["sort","view"])bind(id,change,"onchange");
  for(const id of ["minimum","maximum","after","before"])bind(id,change,"oninput");
  bind("more",()=>{el("range").hidden=!el("range").hidden;});
  bind("types-reset",()=>{category="";return change();});
  bind("reset",()=>{clearFilters();return change();});
  const shapes={
    Pictures:"M3 4H21V20H3Z M3 16L9 10L14 15L17 12L21 16 M15 8H16",
    Video:"M2 4H22V20H2Z M6 4V20 M18 4V20 M2 12H22",
    Audio:"M9 17V6L21 3V14 M9 17a3 3 0 1 1-3-3H9 M21 14a3 3 0 1 1-3-3H21",
    Documents:"M5 2H14L20 8V22H5Z M14 2V8H20 M9 13H16 M9 17H16",
    Archives:"M3 7L12 2L21 7V17L12 22L3 17Z M3 7L12 12L21 7 M12 12V22 M7 5L16 10",
    "Other files":"M8 3H21V16H17 M3 7H16V21H3Z M6 14H12 M9 11L12 14L9 17"
  };
  function cards(counts){
    const box=el("types");
    box.hidden=false;
    if(!box.children.length)for(const [title,shape] of Object.entries(shapes)){
      const b=button("",()=>{category=category===title?"":title;return change();});
      const icon=XelUI.icon("folder");icon.firstChild.setAttribute("d",shape);
      b.append(icon,text("strong",""),text("span",title));b.dataset.kind=title;
      b.title="Show "+title.toLowerCase()+" across all pages";box.append(b);
    }
    for(const b of box.children){
      b.querySelector("strong").textContent=counts[b.dataset.kind].toLocaleString();
      b.setAttribute("aria-pressed",category===b.dataset.kind);
    }
  }
  let run="", waiting=false, pending="", ticket=0, timer, page=0, version=0, path=[], prefix="", listing, preview=0, browsing=0;
  const call=(action,args={})=>request("recovery",{action,session:run,...args});
  const label=(k,v)=>el(k).textContent=v??"";
  function error(e){el("error").hidden=!e;label("error",e?.message);}
  function bind(k,fn,event="onclick"){
    el(k)[event]=async()=>{
      // Lock commands against duplicate submission. Changes to live fields
      // must always issue a new request and invalidate the preceding reply.
      const command=event==="onclick";
      if(command&&el(k).dataset.lock)return;
      if(command)el(k).dataset.lock="1";
      error();
      try{await fn();}catch(e){error(e);}
      finally{if(command)delete el(k).dataset.lock;controls();}
    };
  }
  function controls(){
    for(const k of ["scan","run","open","recent","load","confirm","save","all","recover","resume"])
      el(k).disabled=waiting||!source();
    el("match").hidden=!run||!listing?.total;
    el("compare").disabled=waiting;
    el("scan").textContent=run?"Scan again":"Start scan";
    el("source").disabled=false;
    for(const input of document.querySelectorAll("input[name=rmode]"))input.disabled=waiting;
    el("stop").textContent=listing?.kind==="export"?"Stop export":"Stop scan";
    el("open").disabled||=isDrive();
    el("save").disabled||=!run||isDrive();
    el("dismiss").hidden=!run||!listing;
    el("dismiss").disabled=waiting;
    el("all").disabled||=!run;
    el("recover").disabled||=!chosen.size||!prefix;
    el("up").disabled=!prefix||!path.length;
    el("create").disabled=!prefix||!el("folder").value.trim();
    el("stop").hidden=!waiting;
    el("resume").hidden=waiting||!run||!listing||listing.scanComplete;
    for(const k of ["go","save-filter","load-filter","delete-filter"])el(k).disabled=waiting||!run;
    for(const k of ["load-filter","delete-filter"])el(k).disabled||=!el("filter-list").value;
    el("review").hidden=!chosen.size;
    el("recover").textContent=chosen.size?"Recover selected ("+chosen.size+")":"Recover selected";
    const hidden=chosen.size-(listing?.entries||[]).filter(e=>chosen.has(e.id)).length;
    label("selected",chosen.size+" selected"+(hidden>0?" · "+hidden+" outside this page":""));
    const signature=JSON.stringify([run,...chosen]);
    if(measure!==signature){
      measure=signature;label("bytes","");label("paths","");
      if(chosen.size)call("selection-info",{selected:[...chosen]}).then(r=>{
        if(measure===signature){
          label("bytes",size(r.size)+" selected");
          const list=el("paths");
          for(const path of r.paths)list.append(text("li",path.join("/")));
        }
      }).catch(()=>{});
    }
    const ex=listing?.export;
    el("retry").hidden=waiting||!ex||ex.processed>=ex.selected.length||!listing.error;
    label("output",prefix?[prefix,...path,el("folder").value.trim()].filter(Boolean).join("/"):"Choose a writable destination.");
  }
  async function folders(parts){
    const stamp=++browsing,root=el("root").value;
    prefix="";controls();label("folders","");label("path","");
    if(!root)return;
    const current=()=>stamp===browsing&&root===el("root").value;
    let r;
    try{r=await request("usb",{action:"folders",root,parts});}
    catch(e){if(current())throw e;return;}
    if(!current())return;
    path=parts;prefix=r.prefix||el("root").selectedOptions[0].text;
    label("path",[prefix,...path].join("/"));
    el("folders").replaceChildren(...r.names.map(name=>button(name+"  ›",()=>folders([...parts,name]))));
    if(!r.names.length)label("folders","No subfolders here.");
    controls();return true;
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
    photorec:"Search the entire source for all enabled PhotoRec file types. May include existing files. Original names and folders are unknown.",
    free:"Search unused areas on FAT16, an older disk format. Leaves existing files alone.",
    partition:"Look for a missing FAT16 volume in an image, then search its records. This does not repair or change the image.",
    records:"Search deleted directory records with The Sleuth Kit. Surviving names and paths may be incomplete.",
    ue_scan:"Search all source bytes with Unearth. Includes existing files. A full pass can take hours.",
    ue_free:"Search only unallocated ranges on readable volumes with an allocation map. Names may be missing.",
    ue_lost:"Find missing volumes on 1 MiB boundaries. Verify each candidate before reading records. No partition changes.",
    unearth:"Search a drive or image for deleted records on FAT12, FAT16, FAT32, exFAT, NTFS, ext2, ext3, ext4 and HFS+. The options below apply only to ext4."
  };
  el("manual").onchange=()=>{
    label("help",help[el("manual").value]);
    el("photo-options").hidden=!["photorec","free"].includes(el("manual").value);
    el("carve-options").hidden=!["ue_free","ue_scan"].includes(el("manual").value);
    el("reference-options").hidden=el("manual").value!=="unearth";
  };el("manual").onchange();
  let offset=0,width=0;
  async function sector(pos){
    const stamp=version,session=run;
    const r=await call("sector",{offset:pos});
    if(stamp!==version||session!==run)return;
    width=r.sector;offset=r.start;
    el("offset").value=offset;
    el("back-sector").disabled=!offset;
    el("next-sector").disabled=offset+width>=r.total;
    label("location","Sector "+(offset/width)+" · starts at byte "+offset);
    label("dump",r.hex.match(/.{1,48}/g).join("\n"));
  }
  bind("go",()=>sector(el("offset").valueAsNumber));
  bind("back-sector",()=>sector(offset-width));
  bind("next-sector",()=>sector(offset+width));
  function listFilters(searches){
    const box=el("filter-list"),prev=box.value;
    box.replaceChildren(...Object.keys(searches).map(k=>new Option(k,k)));
    if(!box.options.length)box.append(new Option("No saved filters",""));
    if(Object.hasOwn(searches,prev))box.value=prev;
  }
  function applyFilters(f){
    page=0;category=f.category||"";el("filter").value=f.query||"";
    for(const key of ["minimum","maximum"])el(key).value=f[key]??"";
    el("after").valueAsNumber=f.after??NaN;el("before").valueAsNumber=f.before==null?NaN:f.before-86400000;
    el("range").hidden=f.minimum==null&&f.maximum==null&&f.after==null&&f.before==null;
    el("sort").value=f.sort||"found";el("view").value=f.view||"folders";
  }
  async function editFilter(action,name){
    const old=run,r=await call(action,{name,...filters()});
    if(run!==old)return;
    listing.searches=r.searches;
    listFilters(r.searches);
    if(action==="save-filter"){el("filter-list").value=name;el("filter-name").value="";}
    label("note",action==="save-filter"?"Filter saved.":"Filter deleted. Results kept.");
  }
  bind("save-filter",()=>editFilter("save-filter",el("filter-name").value.trim()));
  bind("load-filter",()=>{applyFilters(listing.searches[el("filter-list").value]);return poll();});
  bind("delete-filter",()=>editFilter("delete-filter",el("filter-list").value));
  function reset(){
    previewOwner=null;el("earlier").onclick=el("later").onclick=el("hex").onclick=null;el("picture").width=0;
    for(const id of ["title","text","evidence","list"])label(id,"");
    listFilters({});label("dump","");label("location","");
    el("back-sector").disabled=el("next-sector").disabled=true;
    el("offset").value=0;
    el("manifest").value=el("ue-types").value=el("photo-types").value="";
    el("nested").checked=false;
    label("matches","");
    el("references").value=el("filter-name").value="";
    el("inspection").checked=false;
    report="";clearTimeout(timer);waiting=false;clearFilters();collapsed.clear();version++;ticket++;preview++;run="";page=0;listing=null;chosen.clear();
    el("filter").value=el("name").value="";
    for(const id of ["naming","saved","preview","meter","pages","types"])el(id).hidden=true;
    for(const id of ["count","methods","files","note"])label(id,"");
    label("status",source()?"Choose Fast or Advanced, then start a scan.":"Choose a source to begin.");
    controls();
  }
  function drive(item,mode){
    pendingJob=null;pending="usb:"+item.connection;
    document.querySelector('input[name=rmode][value="'+mode+'"]').checked=true;
    location.hash="recovery";
  }
  function openJob(job){
    pending=job.source;pendingJob=job;
    if(lastView==="recovery")return enter();
    location.hash="recovery";
  }
  function jobs(data){
    const box=el("jobs");
    const active=data.filter(j=>j.working);
    box.hidden=!active.length;
    const stamp=active.map(j=>j.job).join();
    if(stamp===box.dataset.stamp)return;
    box.dataset.stamp=stamp;box.replaceChildren(text("strong","Running on TrueNAS"));
    for(const j of active)box.append(button((j.kind==="export"?"Recover files":j.mode)+" · "+j.label,()=>openJob(j)));
  }
  async function enter(){
    const token=++opening,job=pendingJob;pendingJob=null;
    try{
      const params=new URLSearchParams(location.search);
      const pick=pending||params.get("recover")||source();

      pending="";
      const old=source(),dest=el("root").value;
      const options=latest.devices.filter(d=>d.eligible&&d.read_only&&!d.blocked)
        .map(d=>new Option("USB · "+(d.label||d.model)+" · "+d.port,"usb:"+d.connection));
      await loadLibrary();
      if(token!==opening)return;
      for(const i of images)options.push(new Option("Image · "+i.label+" · "+size(i.size),i.id));
      el("source").replaceChildren(...options);
      if(pick)el("source").value=pick;
      if(pick&&!source()){reset();error(Error("Original source unavailable. Choose a connected drive or saved image."));}
      if(new URLSearchParams(location.search).has("recover"))history.replaceState(null,"","/#recovery");
      if(source()!==old||!run||job)reset();
      if(params.get("recover")===source()&&params.get("method")==="unearth"){
        el("tools").open=true;
        el("manual").value="unearth";
        el("manual").onchange();
        if(params.get("options")==="1"){
          const raw=sessionStorage.getItem("xel-une-options");
          sessionStorage.removeItem("xel-une-options");
          const opts=raw&&JSON.parse(raw);
          if(opts?.image===source()&&typeof opts.refs==="string"){
            el("references").value=opts.refs;
            el("inspection").checked=opts.inspection===true;
          }else error(Error("The prior options expired. Check your references before starting."));
        }
        label("note","Review your Unearth options and choose Run this method.");
      }
      el("root").replaceChildren(...latest.destinations.filter(d=>d.free!=null).map(d=>new Option(d.label+" · "+size(d.free)+" free",d.id)));
      if([...el("root").options].some(o=>o.value===(dest||root)))el("root").value=dest||root;
      if(!prefix||dest!==el("root").value)await folders([]);
      if(token!==opening)return;
      const match=job||(!run&&latest.recoveries?.find(j=>j.working&&j.source===source()));
      if(match&&match.source===source()){report=match.job;run=match.session;await update(true);}
      controls();
    }catch(e){error(e);}
  }
  bind("source",async()=>{
    ++opening;reset();
    const active=latest.recoveries?.find(j=>j.working&&j.source===source());
    if(active){report=active.job;run=active.session;await update(true);}
  },"onchange");
  async function select(folder){
    const old=run,r=await call("select",{...filters(),folder});
    if(old!==run)return;
    for(const id of r.ids)chosen.add(id);
    rows();controls();
  }
  const unpack=data=>Uint8Array.from(atob(data),c=>c.charCodeAt(0));
  function imageType(data){
    if(data.startsWith("/9j/"))return "jpeg";
    if(data.startsWith("iVBOR"))return "png";
    if(data.startsWith("R0lGOD"))return "gif";
    if(data.startsWith("UklGR")&&atob(data.slice(0,16)).slice(8)==="WEBP")return "webp";
    return "";
  }
  async function renderPicture(entry,first,canvas,maxSide,current,read=offset=>call("preview",{entry:entry.id,offset})){
    const type=imageType(first.data);
    if(!type)return false;
    const blocks=[unpack(first.data)];
    let offset=blocks[0].length;
    const total=first.size??entry.size;
    while(offset<total){
      if(!current())return false;
      const r=await read(offset);
      if(!current())return false;
      if(r.offset!==offset||r.size!==total||!r.data)throw Error("Preview changed. Try again.");
      const next=unpack(r.data);
      blocks.push(next);offset+=next.length;
    }
    if(offset!==total)throw Error("Incomplete picture.");
    const bitmap=await createImageBitmap(new Blob(blocks,{type:"image/"+type}));
    try{
      if(!current())return false;
      const scale=Math.min(1,maxSide/Math.max(bitmap.width,bitmap.height));
      canvas.width=Math.max(1,Math.round(bitmap.width*scale));
      canvas.height=Math.max(1,Math.round(bitmap.height*scale));
      canvas.getContext("2d").drawImage(bitmap,0,0,canvas.width,canvas.height);
      return true;
    }finally{bitmap.close();}
  }
  async function inspect(entry,trigger){
    previewOwner={trigger,top:el("files").scrollTop,x:window.scrollX,y:window.scrollY};
    const token=++preview;
    let r;
    while(token===preview){
      try{r=await call("preview",{entry:entry.id});break;}
      catch(e){
        // A retry can return after Cancel, a source change or another preview.
        if(token!==preview)return;
        if(!e.message.startsWith("Waiting for "))throw e;
        el("note").replaceChildren(text("span",e.message),button("Cancel wait",()=>{
          if(token!==preview)return;
          preview++;label("note","Preview cancelled.");
          if(trigger?.isConnected)trigger.focus({preventScroll:true});
        }));
        await new Promise(resolve=>setTimeout(resolve,1300));
      }
    }
    if(token!==preview)return;
    label("note","");label("title",entry.name);label("evidence",[r.note,...(r.locations||[])].join(" · "));
    let bytes=unpack(r.data),position=0;
    const picture=el("picture"),step=bytes.length;
    el("parts").hidden=true;
    const isPicture=imageType(r.data)||entry.category==="Pictures";
    let hex=false,decoded=false;
    const unavailable="No picture preview available. The file may be incomplete, damaged or in an unsupported format. Use Hex view to inspect its bytes.";
    picture.hidden=true;
    label("hex","Hex view");el("hex").onclick=null;
    label("text",isPicture?"Loading picture…":"");
    el("preview").hidden=false;
    if(isPicture){
      try{decoded=await renderPicture(entry,r,picture,960,()=>token===preview);}
      catch(e){if(token===preview&&e.name!=="InvalidStateError")error(e);}
      if(token!==preview)return;
    }
    function draw(){
      picture.hidden=hex||!decoded;
      el("parts").hidden=!(hex||!isPicture)||step>=r.size||!step;
      el("earlier").disabled=!position;
      el("later").disabled=position+bytes.length>=r.size;
      label("position",size(position)+" to "+size(position+bytes.length)+" of "+size(r.size));

      label("text",hex?Array.from(bytes,b=>b.toString(16).padStart(2,"0")).join(" "):
        decoded?"":isPicture?unavailable:new TextDecoder().decode(bytes));
      label("hex",hex?"File preview":"Hex view");
    }
    async function move(to){
      el("earlier").disabled=el("later").disabled=true;
      try{
        const part=await call("preview",{entry:entry.id,offset:to});
        if(token!==preview)return;
        if(part.offset!==to||part.size!==r.size)throw Error("Preview changed.");
        position=to;bytes=unpack(part.data);
        draw();el("text").scrollTop=0;
      }catch(e){if(token===preview){error(e);draw();}}
    }
    el("earlier").onclick=()=>move(Math.max(0,position-step));
    el("later").onclick=()=>move(position+bytes.length);
    el("hex").onclick=()=>{hex=!hex;draw();};
    el("preview").hidden=false;draw();el("close").focus({preventScroll:true});
    el("preview").scrollIntoView({block:"nearest"});
  }
  bind("close",()=>{
    preview++;el("preview").hidden=true;
    if(previewOwner?.trigger.isConnected){
      el("files").scrollTop=previewOwner.top;
      previewOwner.trigger.focus({preventScroll:true});
      window.scrollTo(previewOwner.x,previewOwner.y);
    }else el("filter").focus();
    previewOwner=null;
  });
  async function thumbnails(queue){
    for(const [e,node] of queue){
      if(!node.isConnected)return;
      try{
        const r=await call("preview",{entry:e.id});
        if(!node.isConnected)return;
        const canvas=document.createElement("canvas");
        if(await renderPicture(e,r,canvas,96,()=>node.isConnected)){
          canvas.setAttribute("aria-hidden","true");node.append(canvas);
        }
      }catch{node.title="Use Preview to inspect this file.";}
    }
  }
  function rows(){
    const queue=[];
    const list=el("files");list.replaceChildren();
    if(!listing)return;
    const groups=new Map();
    for(const e of listing.entries){
      const row=text("div",""),name=text("label",""),tick=text("input",""),parent=e.path.slice(0,-1);
      let host=list;
      if(el("view").value==="folders"){
        const key=JSON.stringify(parent);
        if(!groups.has(key)){
          const group=text("section",""),head=text("div",""),body=text("div","");
          head.className="rs-line folder-head";body.hidden=collapsed.has(key);
          const title=parent.length?parent.join(" / "):"Unknown original path";
          const toggle=button(title,()=>{
            body.hidden=!body.hidden;
            if(body.hidden)collapsed.add(key);else collapsed.delete(key);
            toggle.setAttribute("aria-expanded",!body.hidden);
          });
          toggle.setAttribute("aria-expanded",!body.hidden);
          toggle.prepend(XelUI.icon("folder"));head.append(toggle);
          if(parent.length)head.append(button("Select folder",()=>select(parent)));
          group.append(head,body);list.append(group);groups.set(key,body);
        }
        host=groups.get(key);
      }
      row.className="rs-row";tick.type="checkbox";tick.checked=chosen.has(e.id);
      tick.onchange=()=>{if(tick.checked)chosen.add(e.id);else chosen.delete(e.id);controls();};
      name.append(tick," "+e.name,text("small",e.methods.join(" + ")+" · "+size(e.size)));
      if(e.modified)name.append(text("small",new Date(e.modified/1e6).toLocaleString()));
      if(!waiting&&el("view").value==="thumbs"&&e.category==="Pictures")queue.push([e,name]);
      name.title=e.note||"";
      if(e.note)name.append(text("small",(e.generated?"Generated name · ":"")+e.note));
      const folder=parent.length?button(parent.join("/")+" · Select folder",()=>select(parent)):text("span","Unknown original path");
      const show=button("Preview",()=>inspect(e,show));show.disabled=waiting;folder.disabled=false;
      row.append(name,host===list?folder:text("span",e.category),show);host.append(row);
    }
    if(queue.length)thumbnails(queue);
    if(!listing.entries.length)label("files",waiting?"Looking for matches…":"No matching files.");
  }
  async function update(load=false){
    clearTimeout(timer);
    const stamp=++ticket;
    let r;
    try{r=await call("results",{...filters(),page,job:report});}
    catch(e){if(stamp===ticket)throw e;return;}
    if(stamp!==ticket)return;
    if(load){
      const mode=document.querySelector('input[name=rmode][value="'+r.mode+'"]');
      if(mode)mode.checked=true;
      else el("manual").value=r.mode;
      const options=r.scanOptions||{};
      el("ue-types").value=r.mode.startsWith("ue_")?options.types||"":"";
      el("photo-types").value=["photorec","free"].includes(r.mode)?options.types||"":"";
      el("nested").checked=!!options.nested;
      el("references").value=(options.references||[]).join("\n");
      el("inspection").checked=!!options.inspection;
      chosen.clear();for(const id of r.selected)chosen.add(id);
      label("note",r.name?"Saved results opened. No new scan.":"Scan reopened.");
      applyFilters({...r.filters,query:r.query});
      el("manual").onchange();
      if(report&&r.export){
        chosen.clear();for(const id of r.export.selected)chosen.add(id);
        label("note","Last output · "+r.destination);
      }
      return update();
    }
    listing=r;waiting=r.busy;cards(r.counts);listFilters(r.searches||{});
    const measured=r.progressTotal>0;
    const pct=measured?percent(r.done,r.progressTotal,waiting||!!r.error||r.kind==="scan"&&!r.complete):"";
    const detail=measured?(r.kind==="export"?"Export ":"Scan ")+pct+" · "+size(r.done||0)+" / "+size(r.progressTotal):"";
    label("status",[r.stage,detail,r.current||"",r.kind==="export"?r.destination:"",r.files===1?"1 file recovered":r.files?r.files+" files recovered":"",...(r.skipped||[]).map(s=>"Skipped "+s),r.error].filter(Boolean).join(" · "));
    el("methods").replaceChildren(...Object.entries(r.methods||{}).map(([m,v])=>text("div",m+" · "+v)));
    el("meter").hidden=!waiting&&!measured;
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
    waiting=true;controls();const stamp=version;
    try{
      const r=await send("recovery",{action,session:run,...args});
      if(stamp!==version)return;
      if(action==="scan"){
        reset();
        if(args.extend)for(const id of args.selected)chosen.add(id);
      }
      report=r.job;run=r.session;waiting=true;controls();await poll();
    }catch(e){if(stamp===version)waiting=false;throw e;}
  }
  bind("scan",()=>{
    const mode=document.querySelector("input[name=rmode]:checked").value;
    const extend=mode==="advanced"&&listing?.mode==="fast"&&listing.scanComplete&&run;
    return start("scan",{...binding(),mode,...(extend?{extend:run,selected:[...chosen]}:{})});
  });
  bind("run",()=>{
    const mode=el("manual").value;
    const opts=mode==="unearth"?{references:el("references").value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean),inspection:el("inspection").checked}:{};
    if(["photorec","free"].includes(mode))opts.types=el("photo-types").value.replace(/\s/g,"");
    if(["ue_scan","ue_free"].includes(mode))Object.assign(opts,{types:el("ue-types").value.replace(/\s/g,""),nested:el("nested").checked});
    return start("scan",{...binding(),mode,...opts});
  });
  bind("resume",()=>start("resume",{}));bind("stop",()=>call("stop",{job:report||listing?.job||""}));
  bind("retry",async()=>{
    const ex=listing.export;
    if(![...el("root").options].some(o=>o.value===ex.root))throw Error("Reconnect the original destination first.");
    el("root").value=ex.root;
    const loaded=await folders(ex.parts);
    if(!loaded||listing?.export!==ex||!prefix)return;
    el("folder").value=ex.folder;
    chosen.clear();
    for(const id of ex.selected.slice(ex.processed||0))chosen.add(id);
    rows();controls();
    await start("recover",{root:ex.root,parts:ex.parts,folder:ex.folder,selected:[...chosen]});
  });
  bind("recover",()=>start("recover",{root:el("root").value,parts:path,folder:el("folder").value.trim(),selected:[...chosen]}));
  bind("prev",()=>{page--;return update();});bind("next",()=>{page++;return update();});
  el("filter").oninput=()=>{if(run){page=0;poll();}};
  bind("dismiss",()=>{
    if(waiting||!run||!window.confirm("Clear the current search results and selection from this page? Saved results, recent scans, recovered files and source data will be kept."))return;
    ++opening;reset();el("scan").focus();
  });
  bind("clear",()=>{chosen.clear();rows();});bind("all",()=>select());
  bind("compare",async()=>{
    const file=el("manifest").files[0],session=run,stamp=version;
    if(!file||!session)throw Error("Choose a reference manifest first.");
    let lines=[],buffer="",count=0;
    async function flush(){
      if(stamp!==version||session!==run)throw Error("Search changed. Comparison stopped.");
      if(lines.length){
        await call("compare",{lines});
        count+=lines.length;lines=[];
        if(stamp===version)label("matches",count+" references checked");
      }
    }
    const stream=file.stream().pipeThrough(new TextDecoderStream("utf-8",{fatal:true})).getReader();
    try{
      while(true){
        const {value,done}=await stream.read();
        const parts=(buffer+(value||"")).split(/\r?\n/);
        buffer=done?"":parts.pop();
        for(const line of parts){
          if(line.trim())lines.push(line);
          if(lines.length===64)await flush();
        }
        if(done)break;
      }
      await flush();
      if(stamp===version)await update();
    }finally{await stream.cancel();}
  });
  bind("save",()=>{el("naming").hidden=false;el("name").focus();});
  bind("confirm",async()=>{
    const prior=run;
    const snapshot=await call("save",{name:el("name").value,...filters(),selected:[...chosen]});
    if(run!==prior)return;
    if(snapshot.session!==run)report="";run=snapshot.session;
    label("note","Saved with this image · "+el("name").value);el("naming").hidden=true;
  });
  async function historyList(kind){
    const old=source(),stamp=version,r=await call(kind,binding());
    if(old!==source()||stamp!==version)return;
    el("list").replaceChildren(...r.sessions.map(s=>new Option((s.name||"Unsaved scan")+" · "+s.mode+" · "+new Date(s.created*1000).toLocaleString(),s.session)));
    el("saved").hidden=!r.sessions.length;
    label("note",r.sessions.length?"":kind==="saved"?"No results saved for this image yet.":"No recent unsaved scans for this source.");
  }
  bind("open",()=>historyList("saved"));
  bind("recent",()=>historyList("recent"));
  bind("load",async()=>{const id=el("list").value;reset();run=id;await update(true);});
  controls();
  if(lastView==="recovery"&&latest.devices)enter();
  return {enter,drive,jobs,openJob,imageType,renderPicture};
})();
