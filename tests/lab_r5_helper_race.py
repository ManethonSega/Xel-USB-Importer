"""Interleave inventory and a standard-port change on generated USB providers."""
import os
from unittest.mock import patch
from playwright.sync_api import sync_playwright, expect
import lab_r5_drive_actions as drives


def exercise(client, output, method, service):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('TEST_CHROMIUM'))
        page = browser.new_page()
        # Trigger the normal poll explicitly so the stale reply lands last.
        page.add_init_script('window.setInterval = () => 0')
        held, writes = [], []
        delay = False

        def serve(route):
            r = route.request
            if r.post_data and r.post_data_json.get('action') == 'helper':
                writes.append(r.post_data_json['enabled'])
            response = client.request(r.method, r.url, content=r.post_data_buffer,
                                      headers={'content-type': 'application/json'} if r.post_data else {})
            args = dict(status=response.status_code, body=response.content,
                        headers={'content-type': response.headers.get('content-type', '')})
            if delay and r.url.endswith('/api/usb') and r.method == 'GET':
                held.append((route, args))
                return
            route.fulfill(**args)

        page.route('https://testserver/**', serve)
        page.goto('https://testserver/#preferences')
        page.wait_for_function('ready && !loading', timeout=45000)
        helper = page.locator('#helper')
        if method == 'C':
            expect(helper).to_be_hidden()
            assert not writes
            print('PASS C dedicated controller has no standard-port toggle', flush=True)
        else:
            expect(helper).to_be_checked()
            for enabled in (False, True):
                delay = True
                with page.expect_request(lambda r: r.url.endswith('/api/usb') and r.method == 'GET'):
                    page.evaluate('() => { window.pendingTick = tick(); }')
                helper.click()
                expect(helper).to_be_enabled(timeout=20000)
                assert service['enabled'] == enabled
                delay = False
                route, args = held.pop()
                route.fulfill(**args)
                page.evaluate('window.pendingTick')
                assert helper.is_checked() == enabled, ('late inventory replaced acknowledged state', enabled)
                page.evaluate('tick()')
                expect(helper).to_be_checked(checked=enabled)
            assert writes == [False, True], writes
            print('PASS', method, 'off then on, stale inventory ignored, exactly two commands', flush=True)
        page.unroute_all(behavior='wait')
        browser.close()


if __name__ == '__main__':
    with patch.object(drives, 'browser', exercise):
        for mode in ('D+', 'Combined', 'C'):
            drives.DriveActions().exercise(mode)
