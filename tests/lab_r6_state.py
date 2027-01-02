"""Destructive actions apply only to a newly generated disposable test listing and bytes."""
import os
from playwright.sync_api import sync_playwright,expect
from lab_r5_legacy import exercise,ORIGIN,register,open_image,raw_fixture,until


def extra(page,app,output,method):
    item=page.locator
    page.goto(ORIGIN+'/#browser')
    page.set_viewport_size(dict(width=390,height=844))
    toggle=item('#sources-toggle')
    expect(toggle).to_be_visible()
    if toggle.get_attribute('aria-expanded')=='true':
        toggle.click()
    expect(toggle).to_have_attribute('aria-expanded','false')
    toggle.click()
    item('#tree').get_by_text('Xel imports',exact=True).click()
    expect(toggle).to_have_attribute('aria-expanded','false')
    new=page.get_by_role('button',name='New folder',exact=True)
    new.click()
    item('#explorer-name').fill('Never')
    item('#folder-cancel').click()
    assert not (output/'Never').exists()
    new.click()
    item('#explorer-name').fill('Receipts')
    item('#folder-submit').click()
    expect(item('#explorer-folder')).not_to_be_visible()
    expect(item('#title')).to_contain_text('Receipts')
    assert (output/'Receipts').is_dir() and page.url.endswith('#browser')
    page.set_viewport_size(dict(width=1440,height=960))
    page.goto(ORIGIN+'/#preferences/folders')
    item('#folders').get_by_text('Receipts',exact=True).click()
    item('#bookmark').click()
    expect(item('#locations')).to_contain_text('Receipts')
    item('#up').click()
    expect(item('#path')).not_to_contain_text('Receipts')
    item('#locations').get_by_text('Receipts',exact=True).click()
    expect(item('#path')).to_contain_text('Receipts')
    item('#locations').get_by_text('Forget shortcut').click()
    expect(item('#locations')).to_be_empty()
    page.goto(ORIGIN+'/#preferences')
    item('#rescan').click()
    expect(item('#rescan')).to_be_enabled()
    assert (output/'Receipts').is_dir()
    print('PASS folder cancel, make, bookmark, up, forget, rescan',method,flush=True)
    payload=raw_fixture.whole_disk('fixture-a')
    key=register(app,output,'Removable',payload)
    target=output/'Removable.img'
    keep=output/'Receipts/keep.txt'
    keep.write_bytes(b'other data')
    page.goto(ORIGIN+'/#jobs')
    pick=item('#transfers input[type=checkbox]').first
    pick.check()
    item('#remove-selected').click()
    expect(item('#history-result')).to_contain_text('1 removed')
    item('#undo-history').click()
    expect(item('#history-result')).to_contain_text('1 restored')
    item('#clear-history').click()
    expect(item('#history-result')).to_contain_text('removed')
    item('#undo-history').click()
    expect(item('#history-result')).to_contain_text('restored')
    assert target.read_bytes()==payload
    print('PASS transfer selection, hide, undo, clear and undo, bytes preserved',method,flush=True)
    open_image(page,key)
    item('#image-remove').click()
    item('#removed-images summary').click()
    item('#removed-list').get_by_text('Restore listing').click()
    expect(item('#removed-images')).not_to_be_visible()
    assert target.read_bytes()==payload
    open_image(page,key)
    item('#image-delete').click()
    item('#cancel-image-delete').click()
    assert target.read_bytes()==payload
    item('#image-delete').click()
    expect(item('#delete-path')).to_contain_text('Removable.img')
    item('#confirm-image-delete').click()
    until(target.exists,lambda b:not b,10)
    assert keep.read_bytes()==b'other data'
    print('PASS restore listing, cancel, delete only generated image',method,flush=True)


if __name__=='__main__':
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('TEST_CHROMIUM'))
        for method in ('C','D+','Combined'):
            exercise(browser,method,[extra])
        browser.close()
