# Run 17A local browser correction and review

## RED: prior CI browser timing failure

The reported regression job `155893937706` expected `Enter a new destination` but observed `Source permission updated`. The ordering is genuine: `chooseDecision()` awaited the permission POST, then `refreshSources()`. That function rendered the newly allowed source and enabled Preview **before** awaiting `refreshRegistry()` (`GET /api/device-history`). An operator could click Preview during this interval; its name validation set the message and focused the empty field, but later permission-success feedback overwrote that message.

The new browser regression in `tests/browser_smoke.py:166-186` holds the genuine registry GET after clicking Allow once. It waits for the source to display `once`, then requires Preview to remain disabled until the registry request is released. On the prior app JS, this reproducibly failed in actual Chromium:

```text
AssertionError: Locator expected to be disabled
Actual value: enabled
```

This is not a timing sleep or a softened assertion about the old error. `xel_importer/static/app.js:167-190,301-310` now gates the source permission actions and read controls while the decision and registry refresh are outstanding. Upon completion the UI releases the gate and publishes permission-success, then the original test requires Preview to focus the empty name and show the actual destination validation error.

## GREEN: related approval and settings paths

- Exact path approval uses only registered-root options whose path equals the request. A mismatched subtree now shows a disabled `No exact registered root` selector and disabled Approve button. The browser test checks this as well as a successful exact-path approval (`tests/browser_smoke.py:456-467`, `xel_importer/static/app.js:1084-1108`). The administrator explanation in `index.html` now matches the exact-path rule.
- Both desktop and mobile browsers sign in as the non-administrator after independent approval. The test verifies performance form fields/buttons, activation controls, and global free-space reserve controls are disabled and administrator review is hidden; the operator can still see their approved request (`tests/browser_smoke.py:548-568`). This tests the UI; the server role restrictions require their independent API regression tests.

Final local run, from the working candidate (not a committed or remotely packaged exact revision):

```sh
node --check xel_importer/static/app.js
git diff --check
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. CHROMIUM=/tmp/chromium \
  XEL_SCREENSHOTS=/tmp/xel-run17a-browser-1797706941 \
  python -B -u tests/browser_smoke.py
```

Exit status 0. Playwright 1.62.0, local Chromium 158.0.8127.0 (already present in workspace dependency and extracted locally, no installation from the network). Trusted HTTPX HTTPS certificate verification and Secure session cookie passed. Chromium used the suite's isolated ephemeral context and ignored the local test CA error, as documented in the harness. Full demo desktop 1280x900 and mobile 390x844, settings/access review, C metadata-only and fixture, and D+ disconnected and generated helper fixture browser flows passed. Native filesystem/reader tools were unavailable, so conditional native browser paths and captures were not exercised. This run used temporary disposable fixtures only. No target, production USB, or native package qualification is claimed.

92 PNGs produced (46 per viewport, including C/D+ fixtures) under the temporary screenshot path above. Visually inspected the two affected destination-review panel images; both had a visible disabled mismatched selector, enabled exact-root approval and no unexpected horizontal overflow. Mobile's exact-path option is clipped to the native select width, while full requested path is separately shown wrapped above it. Other screenshots were not individually visually reviewed. Local temporary screenshots are not committed gallery evidence; remote exact-revision artifact and visual inspection remain necessary.

SHA-256 of the visually inspected local captures:

```text
e1763092c310481ca1927d48432587f232f50a6cd065192ad38a004d0b875e96  1280-28-destination-review.png
34f7fd23fa715fb7979fd4c490e8263d3e55691bb09e304f135171ecb0183025  390-28-destination-review.png
```

## Run 17B follow-up: stale asynchronous preflight UI result

Static trace, not yet dynamically reproduced or repaired: import invalidation clears `preflightPayload`, disables Start and empties the UI (`app.js:161`), but an in-flight preflight callback checks only whether its request body is still equal (`app.js:339-355`). Likewise imaging invalidates at `app.js:528-532` and only compares body at response time (`app.js:534-540`). Blocking/revoking or changing a global setting can invalidate a pending request without modifying that body. A delayed successful preflight may then paint "Ready"/enable Start again despite changed authorization. Server submission independently calls `prepare()` and rechecks source/destination and capacity (`app.py:459-465,487-493`, `importer.py:268-294`, `imaging.py:131-145`), so this is not evidence of an authorization bypass. Test it in 17B by intercepting the approved preflight response, applying Block or Revoke through the UI, waiting for completion, then releasing the genuine earlier response and requiring Start to remain disabled. Add request-epoch invalidation for both kinds of preflight and prove RED/GREEN; retain server submit checks. Include same-body settings changes and overlapping requests in test coverage.
