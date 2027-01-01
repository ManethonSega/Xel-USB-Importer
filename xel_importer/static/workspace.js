"use strict";
const XelUI=(()=>{
  const paths={
  "dash": "M3 3H10V10H3Z M14 3H21V10H14Z M3 14H10V21H3Z M14 14H21V21H14Z",
  "drive": "M2 14L5 5H19L22 14V20H2Z M2 14H22 M6 17H7 M10 17H11",
  "folder": "M2 6Q2 4 4 4H10L12 7H20Q22 7 22 9V18Q22 20 20 20H4Q2 20 2 18Z M2 10H22",
  "copy": "M9 8H21V21H9Z M15 5V3H3V15H6",
  "arrows": "M3 7H21L16 2 M21 17H3L8 22",
  "disc": "M22 12A10 10 0 1 1 2 12A10 10 0 1 1 22 12 M15 12A3 3 0 1 1 9 12A3 3 0 1 1 15 12 M5 11Q5 7 10 5 M19 13Q18 18 14 19",
  "library": "M3 4H7V20H3Z M10 4V20 M14 5L18 4L22 19L18 20Z",
  "history": "M3 4V10H9 M3 10A9 9 0 1 1 5 18 M12 7V12L16 14",
  "db": "M3 6C3 1 21 1 21 6C21 11 3 11 3 6V18C3 23 21 23 21 18V6 M3 12C3 17 21 17 21 12",
  "report": "M5 2H14L20 8V22H5Z M14 2V8H20 M9 13H16 M9 17H14",
  "tune": "M3 6H8 M12 6H21 M3 17H13 M17 17H21 M8 3H12V9H8Z M13 14H17V20H13Z",
  "pulse": "M2 12H7L10 3L14 21L17 12H22",
  "perf": "M3 18A10 10 0 1 1 21 18Z M12 15L17 9 M6 12L7 12 M9 8L10 9",
  "guide": "M12 5Q7 2 2 4V19Q7 17 12 20Q17 17 22 19V4Q17 2 12 5V20",
  "moon": "M21 14A9 9 0 1 1 10 3A9 9 0 0 0 21 14Z",
  "arrow": "M3 12H21M14 5L21 12L14 19",
  "chev": "M9 6L15 12L9 18",
  "down": "M6 9L12 15L18 9",
  "up": "M5 11L12 4L19 11M12 4V21",
  "plus": "M4 12H20M12 4V20",
  "srch": "M17 10A7 7 0 1 1 3 10A7 7 0 1 1 17 10 M15 15L22 22",
  "check": "M4 12L9 17L20 6",
  "close": "M5 5L19 19 M5 19L19 5",
  "pause": "M8 5V19M16 5V19",
  "stop": "M5 5H19V19H5Z",
  "zip": "M5 2H15L20 7V22H5Z M15 2V7H20 M10 3H12M9 6H11M10 9H12M9 12H11M9 15H12V18H9Z",
  "trash": "M3 6H21 M9 3H15 M5 6L6 21H18L19 6 M10 10V17M14 10V17",
  "eye": "M1 12Q12 -3 23 12Q12 27 1 12Z M15 12A3 3 0 1 1 9 12A3 3 0 1 1 15 12",
  "lock": "M5 10H19V21H5Z M8 10V7A4 4 0 1 1 16 7V10 M12 14V17",
  "usb": "M12 21V2 M9 5L12 2L15 5 M12 17L5 12V8 M12 14L19 10V7 M18 6H20V8H18Z M11 20H13V22H11Z",
  "download": "M12 2V15M6 9L12 15L18 9 M3 16V21H21V16",
  "menu": "M3 6H21M3 12H21M3 18H21",
  "alert": "M12 3L22 20H2Z M12 9V13M12 16V17",
  "clock": "M22 12A10 10 0 1 1 2 12A10 10 0 1 1 22 12 M12 6V12L16 14"
};
  const sections=[["WORKSPACE", null, ""], ["Dashboard", "dash", "home"], ["Connected drives", "drive", "drives"], ["File explorer", "folder", "browser"], ["Transfers", "arrows", "jobs"], ["TOOLS", null, ""], ["Import files", "copy", "import"], ["Disk imaging", "disc", "imaging"], ["Image library", "library", "library"], ["Deleted-file recovery", "history", "recovery"], ["Storage destinations", "db", "destination"], ["SYSTEM", null, ""], ["Device history", "clock", "devices"], ["Reports", "report", "reports"], ["Performance", "perf", "limits"], ["Settings", "tune", "preferences"], ["Diagnostics", "pulse", "diagnostics"], ["Setup guide", "guide", "guide"]];
  const icon=key=>{
    const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");
    svg.setAttribute("viewBox","0 0 24 24");svg.setAttribute("aria-hidden","true");svg.classList.add("symbol");
    const path=document.createElementNS(svg.namespaceURI,"path");
    path.setAttribute("d",paths[key]);svg.append(path);return svg;
  };
  function theme(){
    const html=document.documentElement;
    const dark=(localStorage.getItem("xel-mode")||localStorage.getItem("xel-appearance")||
      (matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light"))==="dark";
    html.dataset.theme=dark?"dark":"light";
    const toggle=document.querySelector("#rail .mode");
    const action=dark?"Light mode":"Dark mode";
    toggle.replaceChildren(icon("moon"),action);
    const recovery=document.getElementById("recovery-theme");
    if(recovery){
      recovery.textContent=action;
      recovery.setAttribute("aria-pressed",String(dark));
    }
    toggle.onclick=()=>{
      for(const key of ["xel-mode","xel-appearance"])localStorage.setItem(key,dark?"light":"dark");
      theme();
    };
  }
  function shell(archive=false){
    const rail=document.createElement("aside");rail.id="rail";
    rail.innerHTML='<strong><b>X</b> Xel <span>USB Importer</span></strong><nav aria-label="Workspace"></nav><button class="mode"></button>';
    const nav=rail.querySelector("nav");
    for(const [name,key,id] of sections){
      const el=document.createElement(id?"a":"small");el.textContent=name;
      if(id){
        el.href=id==="library"?"/archive#library-panel":(archive?"/":"")+"#"+id;
        el.prepend(icon(key));
        if(archive && id==="library")el.setAttribute("aria-current","page");
      }
      nav.append(el);
    }
    const bar=document.createElement("div");bar.id="serverbar";
    bar.innerHTML='<button id="open-menu" aria-label="Menu" aria-expanded="false" aria-controls="rail"></button><strong></strong><span id="method"></span><a href="/#jobs" id="running-link">Transfers</a>';
    bar.querySelector("strong").textContent=location.hostname;
    const menu=bar.querySelector("button");
    if(!archive)menu.id="menu";
    menu.append(icon("menu"));
    const close=()=>{rail.classList.remove("expanded");menu.setAttribute("aria-expanded","false");};
    menu.onclick=()=>{if(rail.classList.contains("expanded"))return close();
      rail.classList.add("expanded");menu.setAttribute("aria-expanded","true");
      (rail.querySelector("[aria-current]")||rail.querySelector("a")).focus();};
    nav.addEventListener("click",close);
    document.addEventListener("keydown",event=>{if(event.key==="Escape"&&rail.classList.contains("expanded")){close();menu.focus();}});
    document.body.prepend(bar,rail);theme();
  }
  function update(data){
    document.getElementById("method").textContent=data.combined?"Combined  /  Card + Standard USB":data.method==="D+"?"D+  /  Standard USB ports":"C  /  Dedicated USB card";
    const count=data.jobs.filter(j=>j.running).length+(data.archive||[]).filter(j=>["running","queued"].includes(j.state)).length;
    document.getElementById("running-link").textContent=count?count+" active or queued":"Transfers";
  }
  return {shell,icon,update};
})();
