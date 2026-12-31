"""Capture console prompts using disposable state and the simulated TrueNAS service."""
import contextlib
import html
import io
import os
from pathlib import Path
import runpy
from types import SimpleNamespace
from unittest.mock import patch

from playwright.sync_api import sync_playwright
from test_setup import Install, TestPayload

here=Path(__file__).parent
run=runpy.run_path(str(here/'__main__.py'))['run']
output=Path('docs/screenshots/run23h')
output.mkdir(exist_ok=True,parents=True)
examples={}

def record(label,items):
    responses=iter(items)
    def answer(prompt):
        result=next(responses,None)
        print(prompt+(result or ''))
        if result is None:raise EOFError
        return result
    stream=io.StringIO()
    with contextlib.redirect_stdout(stream),patch('builtins.input',answer):
        try:run(case.server,SimpleNamespace(check=False),TestPayload())
        except EOFError:pass
    lines=stream.getvalue().splitlines()
    examples[label]='\n'.join(line for line in lines if 'Certificate' not in line).strip('\n')

case=Install()
case.setUp()
try:
    record("D+ installation",["D+","1"])
    record("C installation",["C","INSTALL","1"])
    record("Update",["3","UPDATE"])
finally:
    case.doCleanups()

with sync_playwright() as pw:
    browser=pw.chromium.launch(**({'executable_path':os.environ['XEL_CHROMIUM']} if os.environ.get('XEL_CHROMIUM') else {}))
    for title,log in examples.items():
        page=browser.new_page(viewport=dict(width=970,height=250))
        page.set_content("""<style>body{margin:0;color:#e1eff0;background:#101e24}
          header{background:#15323a;display:flex;justify-content:space-between;font:600 19px system-ui;color:#98f5db;padding:20px 30px}
          small{color:#d8e6e5}pre{padding:10px 24px 24px;font:16px/1.53 monospace;white-space:pre-wrap}
          </style><header>"""+html.escape(title)+"""<small>Setup preview · Simulated server</small></header><pre>"""+html.escape(log)+"</pre>")
        page.screenshot(path=str(output/('setup-'+title.split()[0].replace('+','')+'.png')),full_page=True)
        page.close()
    browser.close()
