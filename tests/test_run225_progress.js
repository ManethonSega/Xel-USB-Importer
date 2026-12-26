"use strict";
const assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm");
const code=fs.readFileSync("xel_importer/static/app.js","utf8");
const first=code.indexOf("const publicationSamples="),end=code.indexOf("let jobsRefresh=",first);
assert(first>0&&end>first);
const estimate=vm.runInNewContext(code.slice(first,end)+"\npublicationEstimate");
function sample(id,t,n,extra={},revision=1){
  return estimate({id,operation:"import",state:"running",stage:"verifying and publishing mounted files",
    estimated_bytes:10000,mounted_progress:{revision,bytes:n,files:10,published:Math.floor(n/1000)},...extra},t);
}
for(let i=0;i<3;i++){
  assert.equal(sample("A",2000*i,1000*i),null);
  assert.equal(sample("B",2000*i,0),null);
}
// Source changes and manual refreshes may sample more often than the 2s poll.
for(let i=0;i<6;i++)assert.equal(sample("quick",1000*i,500*i),null);
assert.equal(sample("quick",6000,3000).rate,500);
const result=sample("A",6000,3000);
assert.equal(result.rate,500);
assert.equal(result.seconds,14);
assert.equal(sample("B",6000,4000),null);
assert.equal(sample("A",8000,3000),null);
for(const [i,change] of [{request:"pause"},{stage:"releasing mounted source"},{state:"interrupted"},
  {operation:"image"},{estimated_bytes:null},{estimated_bytes:4000},{mounted_progress:null}].entries()){
  for(let k=0;k<4;k++)sample(i,2000*k,1000*k);
  assert.equal(sample(i,8000,4000,change),null);
  assert.equal(sample(i,10000,5000),null);
}
for(const id of ["revision","gap","clock","regression","unstable"]){
  for(let k=0;k<4;k++)sample(id,2000*k,1000*k);
}
assert.equal(sample("revision",8000,4000,{},2),null);
assert.equal(sample("gap",14000,5000),null);
assert.equal(sample("clock",3000,4000),null);
assert.equal(sample("regression",8000,500),null);
assert.equal(sample("unstable",8000,9000),null);
console.log("PASS: publication rates are isolated by job, stable, bounded and reset on interruption.");

const loader=code.slice(code.indexOf("async function reviewedListing("),code.indexOf("let inventoryRequest="));
const token="a".repeat(64),body={connection:"one"};
const load=api=>vm.runInNewContext(loader+"\nreviewedListing",{api});
const page=(from,length,next)=>({connection:"one",inventory_revision:"rev",entry_count:257,
  next_cursor:next,entries:Array.from({length},(_,i)=>({id:from+i})),volumes:[]});
(async()=>{
  const listing=await load(async(path,input)=>{
    assert.equal(path,"imports/inventory");
    assert.equal(input.page_size,256);
    return input.cursor===null?page(1,256,token):page(257,1,null);
  })(body,()=>true);
  assert.equal(listing.entries.length,257);
  assert.equal(await load(async()=>page(1,256,token))(body,()=>false),null);
  for(const tail of [page(256,1,null),page(257,0,null),page(257,1,token),
                     {...page(257,1,null),connection:"another"},{...page(257,1,null),inventory_revision:"new"}]){
    await assert.rejects(load(async(_,input)=>input.cursor?tail:page(1,256,token))(body,()=>true),/inventory/i);
  }
  console.log("PASS: reviewed pages reject stale, missing, repeated and cross-source entries.");
})().catch(error=>{console.error(error);process.exitCode=1;});

(async()=>{
  const elements={},q=id=>elements[id]??={};
  const source={id:"one",authorization:"once"},messages=[];
  let release,fail;
  const context=vm.createContext({q,loggedIn:true,reviewedPhysical:true,selectedPaths:new Map(),
    selectedDevice:()=>source,run:fn=>fn(),requestBody:()=>body,requireName:()=>{},sourceDecisionPending:false,
    refreshSources:async()=>{},invalidatePreview:()=>{},renderSelection:()=>{},renderDevice:()=>{},
    status:msg=>messages.push(msg),inventoryRows:[],sourcePath:[],
    api:async(path,params)=>{
      if(path==="sources/decision"){source.authorization=params.decision;return;}
      assert.equal(path,"imports/inventory");
      return new Promise((resolve,reject)=>{release=resolve;fail=reject;});
    }});
  vm.runInContext(code.slice(code.indexOf("function clearInventory("),code.indexOf('q("all-files").onchange=')),context);
  for(const staleError of [false,true]){
    const pending=q("inventory").onclick();
    await q("revoke").onclick();
    await q("once").onclick();
    if(staleError)fail(new Error("obsolete response"));
    else release({...page(1,1,null),entry_count:1});
    await pending;
    assert.equal(context.inventoryRows.length,0);
    assert.equal(messages.at(-1),"Source permission updated");
  }
  console.log("PASS: renewed permission discards old inventory replies and errors.");
})().catch(error=>{console.error(error);process.exitCode=1;});
