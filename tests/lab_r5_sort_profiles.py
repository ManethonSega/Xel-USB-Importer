"""Exercise the Explorer sort selector and every Performance profile without applying a VM change."""
from lab_r5_legacy import ORIGIN,exercise,sync_playwright,expect,os


def choices(page,app,output,mode):
    for name,size in [('Apple.txt',7),('Berry.txt',999)]:
        (output/name).write_bytes(b'x'*size)
    page.goto(ORIGIN+'/#browser')
    page.locator('#tree').get_by_text('Xel imports',exact=True).click()
    listing=page.locator('#files')
    expect(listing).to_contain_text('Apple.txt',timeout=30000)
    for choice,first in [('Size','Berry.txt'),('Type','Apple.txt'),('Name','Apple.txt')]:
        page.locator('#order').select_option(choice)
        expect(listing).to_contain_text('Berry.txt',timeout=20000)
        content=listing.inner_text()
        assert content.index(first)==min(content.index('Apple.txt'),content.index('Berry.txt')),content
        assert page.url.endswith('#browser')
    page.locator('#rail a[href="#preferences"]').click()
    page.locator('#settings-menu a[href="#preferences/limits"]').click()
    expect(page.locator('#cpu')).not_to_have_value('',timeout=30000)
    presets=page.evaluate("fetch('/api/performance').then(r=>r.json()).then(r=>r.profiles)")
    assert set(presets)=={'Eco','Balanced','Performance','Intensive'}
    for choice,values in presets.items():
        page.locator('#profile').select_option(choice)
        for key in ('cpu','ram','slots'):
            assert float(page.locator('#'+key).input_value())==values['ram_gib' if key=='ram' else key]
    page.locator('#profile').select_option('Custom')
    page.locator('#slots').fill('5')
    expect(page.locator('#profile')).to_have_value('Custom')
    assert all((output/n).stat().st_size==size for n,size in [('Apple.txt',7),('Berry.txt',999)])
    print('PASS',mode,'size, type, name, four presets and custom values',flush=True)

if __name__=='__main__':
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('TEST_CHROMIUM'))
        for mode in ('C','D+','Combined'):exercise(browser,mode,[choices])
        browser.close()
