"""Log user controls activated by an existing disposable Chromium test.

Run with a lab_r5_* script path and its usual arguments. Only synthetic tests.
Set R5_TRACE_FILE to the desired tab-separated output. A click is evidence of
interaction. Refer to the originating test's assertions for the outcome.
"""
import json
import os
from pathlib import Path
import re
import runpy
import sys
from unittest.mock import patch

from playwright.sync_api import Browser, BrowserContext


SCRIPT = r"""
(() => {
  function tag(e) {
    return [e.tagName.toLowerCase(), e.id || e.name || '',
      e.matches('input,select,textarea') ? e.type :
        (e.getAttribute('aria-label') || e.textContent.trim()).slice(0,65)];
  }
  function report(kind, e) {
    const panel = e.closest('dialog[id],section[id],form[id],[role="dialog"],nav');
    console.debug('R5TRACE '+JSON.stringify([location.pathname, location.hash.split('?')[0],
      panel ? panel.id || panel.tagName : '',kind,...tag(e)]));
  }
  for(const kind of ['click','change','submit']) {
    document.addEventListener(kind, ev=>{
      const e=ev.target.closest('a,button,summary,input,select,textarea,form,[role="button"],[role="tab"]');
      if(!e || kind==='click' && e.matches('form,select,textarea,input:not([type=checkbox],[type=radio],[type=submit])'))return;
      report(kind,e);
    },true);
  }
})();
"""


def observe(original):
    def create(*args, **kwargs):
        page = original(*args, **kwargs)
        if getattr(page, '_xel_seen', False):
            return page
        page._xel_seen = True
        frame = sys._getframe(1)
        mode = None
        while frame and not mode:
            for field in ('method', 'mode'):
                val = frame.f_locals.get(field)
                if isinstance(val, str) and val in ('C', 'D+', 'Combined'):
                    mode = val
            frame = frame.f_back
        del frame

        def log(message):
            if not message.text.startswith('R5TRACE '):
                return
            values = [Path(sys.argv[0]).stem, mode or '?', *json.loads(message.text[8:])]
            text = '\t'.join(re.sub('[a-f0-9]{24,}', '{id}', ' '.join(v.split())) for v in values)
            with open(os.environ['R5_TRACE_FILE'], 'a', encoding='utf8') as target:
                target.write(text+'\n')

        page.on('console', log)
        page.add_init_script(SCRIPT)
        return page
    return create


if __name__ == '__main__':
    sys.argv.pop(0)
    with patch.object(Browser, 'new_page', observe(Browser.new_page)), patch.object(
            BrowserContext, 'new_page', observe(BrowserContext.new_page)):
        runpy.run_path(sys.argv[0], run_name='__main__')
