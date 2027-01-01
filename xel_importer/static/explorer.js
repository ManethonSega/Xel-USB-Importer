"use strict";
/* The tree uses distinct source keys. A destination click only browses.
   Changing the default is an explicit action, independent of navigation. */
const XelExplorer=(()=>{
  function source(row,type){
    return {connection:type+":"+row.id,model:row.label,[type]:row.id};
  }
  function lookup(connection){
    return latest.devices.find(d=>d.connection===connection)||
      images.map(i=>source(i,"image")).find(i=>i.connection===connection)||
      latest.destinations.map(d=>source(d,"destination")).find(d=>d.connection===connection);
  }
  function tree(entries){
    const tree=by("tree");
    tree.replaceChildren();
    function group(label,items){
      tree.append(text("small",label));
      for(const item of items){
        const {destination,image}=item;
        const go=p=>explore(item,"browse",p);
        const node=button(item.label||item.model,()=>explore(item,"browse",[],0,"",!destination));
        node.prepend(XelUI.icon(destination?"db":image?"disc":"drive"));
        node.disabled=!image&&!destination&&(!item.eligible||!item.read_only||item.released||item.blocked);
        tree.append(node);
        if(openFolder?.connection!==item.connection)continue;
        node.setAttribute("aria-current","true");
        const {path}=openFolder;
        if(!destination)tree.append(button("All volumes",()=>go([])));
        for(let i=0;i<path.length;i++){
          const branch=button(path[i],()=>go(path.slice(0,i+1)));
          branch.prepend(XelUI.icon("folder"));branch.className="branch";
          if(i===path.length-1)branch.classList.add("active");
          tree.append(branch);
        }
        for(const entry of entries.filter(e=>e.kind.startsWith("dir")&&e.path.length===path.length+1)){
          const child=button(entry.path.at(-1),()=>go(entry.path));child.className="child";
          child.prepend(XelUI.icon("folder"));tree.append(child);
        }
      }
    }
    group("CONNECTED DRIVES",latest.devices);
    if(!latest.devices.length)tree.append(text("p",latest.error||"No drives connected."));
    group("SAVED IMAGES",images.map(i=>source(i,"image")));
    tree.append(link("Image library","/archive#library-panel"));
    group("DESTINATIONS",latest.destinations.map(d=>source(d,"destination")));
    tree.append(button("Manage storage pools",manage));
  }
  async function manage(){
    const dialog=by("explorer-storage"),host=by("pool-controls"),parent=host.parentNode;
    dialog.onclose=()=>parent.prepend(host);
    dialog.append(host);
    dialog.showModal();
    await pools();
  }
  function actions(bar,item,path){
    const info=latest.destinations.find(d=>d.id===item.destination);
    if(info?.free==null){bar.append(text("small","Read only"));return;}
    const current=item.destination===root&&JSON.stringify(parts)===JSON.stringify(path);
    const description=text("small",current?"Default for new transfers":size(info.free)+" free");
    description.setAttribute("role","status");
    bar.append(description);
    if(!current){
      const use=button("Use for new transfers",async()=>{
        await chooseRoot(item.destination);
        await folders(path);
        localStorage.setItem("xel-default-folder",JSON.stringify({root,parts}));
        description.textContent="Default for new transfers";
        use.remove();
      });
      bar.append(use);
    }
    bar.append(button("New folder",()=>{
      const dialog=by("explorer-folder"),input=by("explorer-name"),error=by("folder-error");
      input.value="";error.textContent="";
      by("folder-parent").textContent=[item.model,...path].join("/");
      by("folder-create").onsubmit=async e=>{
        e.preventDefault();
        const name=input.value.trim(),submit=by("folder-submit");
        if(!name){error.textContent="Enter a folder name.";return;}
        if(submit.disabled)return;
        submit.disabled=true;
        try{
          await request("usb",{action:"mkdir",root:item.destination,parts:path,name});
          if(!dialog.open)return;
          dialog.close();
          await explore(item,"browse",[...path,name]);
        }catch(e){error.textContent=e.message;}finally{submit.disabled=false;}
      };
      dialog.showModal();
    }));
    bar.append(button("Refresh folder",()=>explore(item,"browse",path)));
    const links=text("div","");links.className="line";bar.append(links);
    async function shortcuts(action="locations",parts=[]){
      const {saved=[]}=await request("usb",{action,root:item.destination,parts});
      links.replaceChildren();
      if(path.length&&!saved.some(v=>JSON.stringify(v)===JSON.stringify(path)))
        links.append(button("Save shortcut",()=>shortcuts("save-location",path)));
      for(const entry of saved){
        const forget=button("Forget shortcut",()=>shortcuts("forget-location",entry));
        forget.setAttribute("aria-label","Forget shortcut to "+entry.join(" / "));
        links.append(button(entry.join(" / "),()=>explore(item,"browse",entry)),forget);
      }
    }
    shortcuts().catch(e=>{if(links.isConnected)links.textContent=e.message;});
  }
  async function read(id,item,args){
    const box=by("files");
    while(id===sequence&&location.hash==="#browser"){
      try{
        return await usb({...args,connection:item.connection,image:item.image,destination:item.destination});
      }catch(e){
        if(!e.message.startsWith("Waiting for ")||id!==sequence)throw e;
        box.replaceChildren(text("p",e.message+" Retrying automatically."),button("Cancel wait",()=>{
          ++sequence;
          box.replaceChildren(text("p","Waiting cancelled."),button("Open folder",()=>explore(item,"browse",openFolder.path)));
        }));
        await new Promise(resolve=>setTimeout(resolve,1500));
      }
    }
    return null;
  }
  return {tree,actions,lookup,read};
})();
