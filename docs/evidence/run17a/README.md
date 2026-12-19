# Run 17A evidence (development candidate 0.17.1)

Input exact GitHub 22530624ce53cf0af5df9e774f90177a8433e7b0:
[Run 17 CI](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50523529476).
Prior regression 205 tests; real isolated CIFS and native import/imaging/
saved recovery passed; actual browser failed at line 167 ("Enter a new
destination" expected vs late "Source permission updated"); bundled runtime
passed, independent offline archive reload skipped. Do not treat this as all-green.

| Actual local checks | Result |
|---|---|
| Full regression | [218 run, 216 passed, two AF_UNIX executor skips](regression.txt) |
| Publication baseline and fixes | [3 RED](red-publication.txt), [40 focused GREEN](green-publication.txt), [7 packaged-path tests GREEN on source](green-packaged-publication.txt) |
| Independent authority | [RED/GREEN, packaging and operational limits](authority.md) |
| Settings/approval | 3 new tests passed, including atomic rollback fault; existing 9 Run 7 tests passed |
| Browser | Real Chromium 158, 92 screenshots at 1280 and 390 widths, demo and C/D+ metadata/fixture flows; no native tools here. [Browser review and evidence](browser-review.md) |
| HTTPS install smoke | [Source-checkout smoke](source-https.txt) passed with native presence bypassed; includes durable settings audit. Not an image build/reload. |
| Syntax and deps | compileall, node check, shell syntax, pip check and git diff --check passed |
| Updated CIFS lab | BLOCKED locally, no Samba, CIFS tools or mount privileges; exact CI required, true quota remains unqualified |
| Target / H tests | 0/12 per method; no originals or physical activation |
| New exact Actions run | Pending when source/evidence commit prepared. Check [Actions](https://github.com/ManethonSega/Xel-USB-Importer/actions) for the exact candidate. |

Two actual local screenshots visually spot-checked: desktop destination
review (unregistered subtree cannot be approved) and mobile import preflight
(labels and controls visible, readable copy/verification limitations).
Not an audit of every captured state. Full native gallery, independent
DFTT, bundle and offline reload require exact CI. Historical galleries
remain unchanged. Strict 4 S / 40 P / 0 M; gated by [17B](../../RUN_17B.md).

## Exact CI result retrieved on Run 17B intake

[Commit 3cee12c](https://github.com/ManethonSega/Xel-USB-Importer/commit/3cee12c0547a81fbb4f7a569db940edbe8d549d3), [Actions 50527725009](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50527725009): Python/browser regression, bundled runtime and independent load/retest all completed successfully. 218 regression tests; 106 screenshot log entries (not a fresh visual audit); actual native/CIFS import and imaging, scoped sibling/child ACL, permission loss, revoke/restart, unmount no fallback and saved recovery passed. Actual independent quota remained explicitly unavailable in that CIFS lab. New [virtual laboratory](../../VIRTUAL_LAB.md) separately targets this and actual emulated guest USB. Original 17B gates transferred without waiver to [Run 17C](../../RUN_17C.md).
