"""Legacy navigation only. Simulate advertised availability, never a scan result."""
import os
from unittest.mock import patch
from playwright.sync_api import sync_playwright,expect
from lab_r5_legacy import exercise,register,open_image
from xel_importer import native_recovery,raw_fixture,unearth_recovery


def handoff(page,app,output,method):
    reference="test.txt:100:"+("f"*64)
    key=register(app,output,'Link',raw_fixture.whole_disk('fixture-a'))
    starts=[]
    page.on('request',lambda r: starts.append(1) if '/search/start' in r.url or
            (r.url.endswith('/api/recovery') and r.post_data_json.get('action')=='scan') else None)
    open_image(page,key)
    page.locator('#unearth-options summary').click()
    page.locator('#unearth-references').fill(reference)
    page.locator('#unearth-inspection').check()
    page.locator('#unearth-search').click()
    expect(page.locator('#rs-source')).to_have_value(key,timeout=5000)
    expect(page.locator('#rs-manual')).to_have_value('unearth')
    expect(page.locator('#rs-references')).to_have_value(reference)
    expect(page.locator('#rs-inspection')).to_be_checked()
    assert reference not in page.url
    page.go_back()
    expect(page.locator('#image-title')).not_to_be_empty()
    page.locator('#unearth-search').click()
    expect(page.locator('#rs-source')).to_have_value(key)
    expect(page.locator('#rs-references')).to_have_value('')
    expect(page.locator('#rs-inspection')).not_to_be_checked()
    page.reload()
    expect(page.locator('#rs-source')).to_be_visible()
    assert not starts,starts
    print('PASS',method,'legacy handoff, explicit options, Back, default options, refresh, no automatic scan')


if __name__=='__main__':
    with (sync_playwright() as pw,patch.object(native_recovery,'available',return_value=True),
          patch.object(unearth_recovery,'available',return_value=True)):
        browser=pw.chromium.launch(executable_path=os.getenv('TEST_CHROMIUM'))
        for method in ('C','D+','Combined'):
            exercise(browser,method,[handoff])
        browser.close()
