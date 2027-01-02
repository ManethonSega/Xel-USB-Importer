"""Log availability of legacy buttons through managed deep links in a disposable app."""
import os
from playwright.sync_api import sync_playwright,expect
from lab_r5_legacy import exercise,ORIGIN


def routes(page, app, output, method):
    page.goto(ORIGIN+'/archive#library-panel')
    expect(page.locator("body")).to_have_attribute("data-managed","yes")
    expect(page.locator('#rail')).to_be_visible()
    for width in (1440,390):
        page.set_viewport_size(dict(width=width,height=890))
        for route in page.evaluate("Object.keys(views)"):
            outcome=page.evaluate("""async id=>{
                if(location.hash!=='#'+id){
                  const done=new Promise(resolve=>window.addEventListener('hashchange',resolve,{once:true}));
                  location.hash=id;
                  await done;
                }
                await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
                const visible=Array.from(document.querySelectorAll('button[id]')).filter(
                    b=>b.getClientRects().length && getComputedStyle(b).visibility!=='hidden');
                return [pageId, visible.map(b=>b.id+(b.disabled?'(disabled)':'')).sort().join(',')];
            }""",route)
            print(method,width,route,*outcome,sep='\t',flush=True)
        page.goto(ORIGIN+'/archive#library-panel')
        expect(page.locator('#rail')).to_be_attached()


if __name__=='__main__':
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('TEST_CHROMIUM'))
        print('mode','width','fragment','active','visible controls',sep='\t')
        for method in ('C','D+','Combined'):
            exercise(browser,method,[routes])
        browser.close()
