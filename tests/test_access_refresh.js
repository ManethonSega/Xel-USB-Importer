/* Focused UI state contract, no browser/DOM dependency or network.
 * Full actual two-actor Playwright/CIFS workflows remain required. */
const assert=require("node:assert/strict"), fs=require("node:fs"), vm=require("node:vm");
const code=fs.readFileSync("xel_importer/static/app.js","utf8");
const start=code.indexOf("let accessRefreshGeneration="), end=code.indexOf('q("native-source").onclick=',start);
assert(start>=0&&end>start,"Actual access refresh must exist");
class Element {
  constructor(tag){this.tag=tag;this.children=[];this.value="";this.disabled=false;}
  append(...children){this.children.push(...children);}
  replaceChildren(...children){this.children=children;}
  querySelectorAll(){return [];}
}
const elements=new Map(), queue=[];
const q=id=>{if(!elements.has(id))elements.set(id,new Element(id));return elements.get(id);};
const context=vm.createContext({q,document:{createElement:tag=>new Element(tag)},api:()=>new Promise(resolve=>queue.push(resolve)),
  item:(el,text)=>el.append(text),run:()=>{},status:()=>{}});
vm.runInContext(code.slice(start,end),context);
const refresh=()=>vm.runInContext("refreshAccess()",context);
const request={id:1,requested:"/isolated",created:1,username:"operator"};
const root={id:"root",path:"/isolated",label:"isolated",kind:"cifs"};
const value=(pending=[request],registered_roots=[root])=>({role:"administrator",requests:[],pending,registered_roots,grants:[]});
function card(){return q("access-pending").children[0];}
function select(){return card().children[1].children[0];}
function approve(){return card().children[2].children[0];}
(async()=>{
  let p=refresh();queue.shift()(value());await p;
  const initialCard=card(),initialSelect=select(),initialApprove=approve();
  // Navigation fetch started while a previously loaded card is actionable.
  p=refresh();initialSelect.value="root";initialSelect.onchange();
  assert.equal(initialApprove.disabled,false);
  queue.shift()(value());await p;
  assert.equal(card(),initialCard,"identical reply must not replace the card");
  assert.equal(select(),initialSelect);assert.equal(approve(),initialApprove);
  assert.equal(select().value,"root");assert.equal(approve().disabled,false);
  // A changed registered root list must invalidate the explicit selection.
  p=refresh();queue.shift()(value([request],[]));await p;
  assert.notEqual(card(),initialCard);assert.equal(select().disabled,true);assert.equal(approve().disabled,true);
  // An out-of-order stale response cannot resurrect a reviewed request.
  const old=refresh(),newer=refresh();const deliverOld=queue.shift(),deliverNew=queue.shift();
  deliverNew(value([],[]));await newer;deliverOld(value());await old;
  assert.equal(card(),"No requests from other operators.");
  console.log("PASS: unchanged destination review retains explicit choice; changed or stale data cannot revive a request.");
  // The actual saved-image click handler must obtain the current exact
  // identity rather than treating stale indexing availability as final.
  const a=code.indexOf("let inspectEpoch=0,imageOpenEpoch=0;"),b=code.indexOf("async function renderImage(",a);
  assert(a>=0&&b>a);
  const responses=[],rendered=[];
  const imageContext=vm.createContext({pageId:"library-panel",api:()=>new Promise(resolve=>responses.push(resolve)),
    renderImage:(i,epoch)=>rendered.push({i,epoch})});
  vm.runInContext(code.slice(a,b),imageContext);
  const open=id=>vm.runInContext("openImage({id:"+JSON.stringify(id)+",status:'indexing',availability:{eligible:false}})",imageContext);
  let click=open("registered");responses.shift()({images:[{id:"registered",status:"registered",availability:{eligible:true}}]});await click;
  assert.equal(rendered[0].i.availability.eligible,true);
  const slow=open("old"),fast=open("new");const oldReply=responses.shift(),newReply=responses.shift();
  newReply({images:[{id:"new",availability:{eligible:false}}]});await fast;
  oldReply({images:[{id:"old",availability:{eligible:true}}]});await slow;
  assert.equal(rendered.length,2);assert.equal(rendered[1].i.id,"new");assert.equal(rendered[1].i.availability.eligible,false);
  click=open("missing");responses.shift()({images:[]});await assert.rejects(click,/no longer available/);
  assert.equal(rendered.length,2);
  console.log("PASS: saved-image click refreshes exact identity, refuses missing records and ignores stale responses.");
})().catch(err=>{console.error(err);process.exitCode=1;});

// The same source can receive a new folder or lose its destination grant.
// Exercise the same refresh a user invokes with Refresh devices.
(async()=>{
  const base={id:"attached",authorization:"once",reviewed_c_import:true,reviewed_folder:"A"};
  let next=base,clears=0;
  const control={value:base.id};
  const scope=vm.createContext({deviceList:[base],q:()=>control,api:async()=>({sources:[next]}),
    reviewedPhysical:true,options:()=>{},driveLabel:()=>"",renderDevice:()=>{},invalidatePreview:()=>{},
    clearInventory:()=>{clears++},homeDrives:()=>{},refreshRegistry:async()=>{}});
  const get=(first,last)=>code.slice(code.indexOf(first),code.indexOf(last,code.indexOf(first)));
  vm.runInContext(get('function selectedDevice()', 'function renderDevice()')+
                  get('async function refreshSources()', 'function importSources(')+
                  get('function importSources(', '\n}')+'\n}',scope);
  const reload=()=>vm.runInContext("refreshSources()",scope);
  await reload();assert.equal(clears,0);
  next={...base,reviewed_folder:"B"};await reload();assert.equal(clears,1);
  next={...base,reviewed_folder:undefined};await reload();assert.equal(clears,2);
  next={...next,reviewed_c_import:false};await reload();assert.equal(clears,3);
  console.log("PASS: manual refresh clears old inventory on approved folder or grant changes.");
})().catch(err=>{console.error(err);process.exitCode=1;});

// A scoped successor does not need (or grant) another source approval.
{
  const elements=new Map();
  const control=id=>{if(!elements.has(id))elements.set(id,new Element(id));return elements.get(id);};
  const source={id:"drive",reviewed_c_import:true,authorization:"unknown",volumes:[]};
  const ctx=vm.createContext({q:control,selectedDevice:()=>source,reviewedPhysical:true,
    sourceDecisionPending:false,fmtBytes:String,diskInventory(){},updateResume(){},
    invalidateImage(){},clearInventory(){},targetText(){}});
  vm.runInContext(code.slice(code.indexOf("function sourceScopeChanged("),code.indexOf("let sourcePath=[];")),ctx);
  ctx.renderDevice();
  assert.equal(control("once").hidden,false);
  const old={...source};
  source.automatic_continuation=true;
  assert.equal(ctx.sourceScopeChanged(old,source),true);
  ctx.renderDevice();
  assert.equal(control("once").hidden,true);
  assert.match(control("approval-hint").textContent,/automatically/);
  assert.equal(control("inventory").disabled,true);
  assert.equal(control("revoke").disabled,false);
  console.log("PASS: continuing imports hide duplicate approval and retain revoke.");
}

const jobsHelp=fs.readFileSync("xel_importer/static/index.html","utf8").split('id="history-panel"')[1].split('<form')[0];
assert.match(jobsHelp,/automatically/i);
assert.match(jobsHelp,/selected volumes/i);
assert.doesNotMatch(jobsHelp,/single volume|approve .* again/i);
