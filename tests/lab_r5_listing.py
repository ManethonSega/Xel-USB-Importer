"""Managed library actions with an unrelated partial, map and recovered output."""
import os
from playwright.sync_api import sync_playwright, expect
from lab_r5_legacy import exercise, open_image, register


def listing(page, app, output, method):
    data = b'fixture'.ljust(1024**2, b'x')
    key = register(app, output, 'Listing', data)
    image = output/'Listing.img'
    others = {output/name: name.encode() for name in (
        'sibling.img', 'disk.map', '.xel-test.partial', 'recovered.txt'
    )}
    for name, value in others.items():
        name.write_bytes(value)
    open_image(page, key)
    removed = page.locator('#removed-images summary')
    page.locator('#image-remove').click()
    expect(removed).to_be_visible(timeout=30000)
    page.reload()
    removed.click()
    assert image.read_bytes() == data
    page.get_by_role('button', name='Restore listing', exact=True).click()
    expect(removed).not_to_be_visible(timeout=30000)
    page.locator('#image-library button').first.click()
    for cancel in ('click', 'escape'):
        page.locator('#image-delete').click()
        expect(page.locator('#delete-path')).to_contain_text('Listing.img')
        if cancel == 'click':
            page.locator('#cancel-image-delete').click()
        else:
            page.keyboard.press('Escape')
        expect(page.locator('#delete-dialog')).not_to_be_visible()
        assert image.read_bytes() == data
    page.locator('#image-delete').click()
    expect(page.locator('#confirm-image-delete')).to_be_visible()
    changed = b'X' + data[1:]
    image.write_bytes(changed)
    page.locator('#confirm-image-delete').click()
    expect(page.locator('#delete-error')).to_contain_text('changed', timeout=30000)
    assert image.read_bytes() == changed
    image.write_bytes(data)
    page.locator('#confirm-image-delete').click()
    expect(page.locator('#delete-dialog')).not_to_be_visible(timeout=30000)
    assert not image.exists()
    for name, value in others.items():
        assert name.read_bytes() == value
    print('PASS', method, 'remove, reload, restore, cancel, Escape, changed image, retry and sibling bytes', flush=True)


if __name__ == '__main__':
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('TEST_CHROMIUM'))
        for mode in ('C', 'D+', 'Combined'):
            exercise(browser, mode, [listing])
        browser.close()
