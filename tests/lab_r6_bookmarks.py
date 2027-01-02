"""Old bookmarks on a disposable application only, never touch host devices."""
import os
from playwright.sync_api import sync_playwright,expect
from lab_r5_legacy import exercise,ORIGIN,SyntheticAdapter


def bookmarks(page, app, output, method):
    def go(id_):
        page.goto(ORIGIN+'/archive#'+id_)
        expect(page.locator('#'+id_)).to_be_visible()
    def hit(key, endpoint):
        with page.expect_response(lambda r:r.url.endswith('/api/'+endpoint)) as event:
            page.locator('#'+key).click()
        assert event.value.ok,event.value.text()
        return event.value.json()
    go('dashboard')
    assert hit('refresh','setup')['managed_usb']
    go('setup-panel')
    title=page.locator('#setup-title')
    expect(page.locator('#setup-progress')).to_contain_text('Check 1 of')
    before=title.inner_text()
    page.locator('#setup-next').click()
    expect(title).not_to_have_text(before)
    page.locator('#setup-back').click()
    expect(title).to_have_text(before)
    assert hit('setup-refresh','diagnostics')['setup_steps'][0]['title']==before
    go('diagnostics-panel')
    check=hit('diagnostics-refresh','diagnostics')
    expect(page.locator('#diagnostics-tools')).to_contain_text(next(iter(check['dependencies'])))
    print('PASS',method,'dashboard refresh, setup navigation and diagnostics',flush=True)
    go('activation-panel')
    button='activation-save' if method!='D+' else 'dplus-toggle'
    before=check['activation']['requested']
    if method!='D+':
        page.locator('#activation-request').set_checked(not before)
    result=hit(button,'activation')
    assert result['requested']!=before,result
    with app.state.db.connect() as db:
        assert bool(db.execute('SELECT activation_requested FROM deployment WHERE id=1').fetchone()[0])!=before
    print('PASS',method,'activation preference persisted in disposable database',flush=True)
    if method=='C':
        SyntheticAdapter(app.state.db).discover()
        go('registry-panel')
        devices=hit('registry-refresh','device-history')['connections']
        assert devices
        page.locator('#registry-label').fill('R6 lab label')
        assert hit('registry-save','device-label')['label']=='R6 lab label'
        expect(page.locator('#registry-feedback')).to_contain_text('Label saved')
        page.reload()
        expect(page.locator('#registry')).to_contain_text('R6 lab label')
        print('PASS',method,'registry label survived reload',flush=True)


if __name__=='__main__':
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('TEST_CHROMIUM'))
        for method in ('C','D+','Combined'):
            exercise(browser,method,[bookmarks])
        browser.close()
