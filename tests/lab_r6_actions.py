"""Instrument generated browser exercises. Log control identities, never user input."""
from collections import Counter
import inspect
import json
from pathlib import Path
import runpy
import sys
import re
from unittest.mock import patch

from playwright.sync_api import Browser

HOOK = """
(() => {
  for(const name of ["click","change","submit","keydown"]){
    document.addEventListener(name,e=>{
      if(!e.isTrusted)return;
      if(name==="keydown"&&!["Enter","Escape","Space","Tab"].includes(e.code))return;
      const n=e.target.closest('button,a,input,select,textarea,form,summary,[role="button"]');
      if(!n)return;
      const owner=n.parentElement?.closest('[id]');
      const label=n.matches('button,a,summary')?(n.textContent||"").trim():"";
      console.debug("R6-control "+JSON.stringify([
         location.pathname,location.hash.split("?")[0],innerWidth<600?"mobile":"desktop",
         name==="keydown"?e.code:name,n.localName,n.id||"",owner?.id||"",label.slice(0,48)]));
    },true);
  }
})();
"""


def replay(path,out,args):
    counts=Counter()
    original=Browser.new_page
    def track(browser,*a,**kw):
        method=next((f.frame.f_locals['method'] for f in inspect.stack()
                     if f.frame.f_locals.get('method') in ('C','D+','Combined')),None)
        if not method:raise AssertionError('No mode for this page')
        page=original(browser,*a,**kw)
        def record(msg):
            if msg.type!='debug' or not msg.text.startswith('R6-control '):
                return
            route,hash_,width,event,kind,key,parent,label=json.loads(msg.text[11:])
            label=re.sub(r'[0-9a-f]{12,}','<id>',label)
            counts[method,route,hash_,width,event,kind,key,parent,' '.join(label.split())]+=1
        page.on('console',record)
        page.add_init_script(HOOK)
        return page
    with patch.object(Browser,'new_page',track),patch.object(sys,'argv',[path,*args]):
        runpy.run_path(path,run_name='__main__')
    assert all(any(k[0]==m for k in counts) for m in ['C','D+','Combined'])
    with Path(out).open('w',encoding='utf-8') as f:
        for record,n in sorted(counts.items()):
            print(Path(path).stem+('-live' if args else ''),*record,n,sep='\t',file=f)


if __name__=='__main__':
    replay(*sys.argv[1:3],sys.argv[3:])
