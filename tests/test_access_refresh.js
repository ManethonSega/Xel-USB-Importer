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
})().catch(err=>{console.error(err);process.exitCode=1;});
