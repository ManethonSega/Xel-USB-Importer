# Application screenshot galleries

**[Latest 0.15.0 gallery (106 captures)](run15/README.md)** · [0.14.0 gallery (106 captures)](run14/README.md) · [0.13.0 gallery (106 captures)](run13/README.md) · [0.12.0 gallery (102 captures)](run12/README.md) · [0.11.1 recovery gallery](recovery-0.11.1/README.md) · [Run 11](run11/README.md) · [Run 10](run10/README.md) · [Pre-Run 10 gallery](pre-run10/README.md) · [Run 9, 0.9.0 (57 actual captures)](run9/README.md). [Run 8 gallery](run8/README.md). Historical captures below are preserved.

## Historical 0.5.1 gallery

[Repository home](../../README.md) · [44-function audit](../OPEN_ENDED_AUDIT.md) · [Successful CI run](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50350476002)

**These are real browser screenshots, not mockups.** Captured by Playwright Chromium from the source-checkout application's live HTTPS demo on GitHub Actions, tested commit `90cf3b42730bea1acfd6e6170570b725e80099b9`. The test uses disposable synthetic device and file fixtures; no real user data, TrueNAS host, USB drive or private credentials were used. All 74 regression tests and both browser sizes passed. The separate bundled-runtime and independent offline reload jobs also passed, including actual known-fixture recovery tools. The browser test runner itself is not the Docker image, so missing native tools and unverified CPU/RAM caps in screenshots are expected. Physical USB is deliberately disabled.

The historical 0.5.1 application used one scrollable dashboard with sections, not distinct routes for every panel. This gallery captures all visible panels and representative functional states (including scheduling, recovery and reports), plus mobile layouts. Administrative CLI-only operations and unimplemented live features do not have browser screenshots.

## Desktop (21 screenshots, 1280 × 900 viewport)


### 01. Sign in

Local account login. No password is shown.

![Sign in](1280-01-sign-in.png)

### 02. USB archive dashboard

System overview, queue metrics, available storage, alerts and explicit physical USB safety notice.

![USB archive dashboard](1280-02-dashboard.png)

### 03. System checks

Mode, HTTPS, schema, visible CPU/RAM and tool presence. The source-checkout runner does not bundle recovery executables.

![System checks](1280-03-system-checks.png)

### 04. Authorized destinations

Permitted folder tree, folder creation and request for another destination.

![Authorized destinations](1280-04-destinations.png)

### 05. Disposable setup import

Built-in sample test for safe copy and read-back.

![Disposable setup import](1280-05-setup-test.png)

### 06. Setup test report

Actual verified synthetic setup output, byte count and hash.

![Setup test report](1280-06-setup-report.png)

### 07. File import and source approval

Two fixture volumes, browsing and selection, remembered approval, block, revoke, release and scheduling controls.

![File import and source approval](1280-07-import-selection.png)

### 08. Import preflight

Selected destination, estimated allocation and explicit metadata limitations before submitting.

![Import preflight](1280-08-import-preflight.png)

### 09. Verified import report

Actual completed fixture import, manifest, hashes and exceptions.

![Verified import report](1280-09-import-report.png)

### 10. Performance and resource profiles

Requested CPU, RAM, concurrent-job, queue priority, rate controls and effective kernel values.

![Performance and resource profiles](1280-10-performance.png)

### 11. Manual USB activation request

Request saved; physical source checks explicitly not qualified. This is not an override.

![Manual USB activation request](1280-11-manual-activation.png)

### 12. Diagnostics and support

Redacted support report, version, mode, capacity, tool inventory and corrective guidance.

![Diagnostics and support](1280-12-diagnostics.png)

### 13. Complete disk image

Whole fixture acquisition, retry passes, chains, scheduling, logical allocation and sector size.

![Complete disk image](1280-13-image-preflight.png)

### 14. Image library

Actual completed disk image, search and authorized existing raw image registration.

![Image library](1280-14-library.png)

### 15. Image details and file extraction

Saved SHA-256, coverage, partition inventory, tags and selected path search.

![Image details and file extraction](1280-15-image-extraction.png)

### 16. Deleted metadata recovery

Known deleted fixture entry, recovered names/path limitations and destination.

![Deleted metadata recovery](1280-16-metadata-recovery.png)

### 17. Archive job report

Actual completed metadata recovery, image checksum, recovered file and provenance.

![Archive job report](1280-17-recovery-report.png)

### 18. Signature recovery

PDF/PNG and free-space-only options. This is the fixture interface, not arbitrary disk support.

![Signature recovery](1280-18-signature-recovery.png)

### 19. Scheduled job and queue controls

Actual queued future recovery, move first/last, pause and cancel, together with earlier completed jobs.

![Scheduled job and queue controls](1280-19-queue-and-scheduling.png)

### 20. Job history and retained cancellation

Actual cancelled job with restart-scan option and completed fixture jobs with JSON/CSV/text reports.

![Job history and retained cancellation](1280-20-history.png)

### 21. Device registry

Synthetic device and medium connections and associated job counts.

![Device registry](1280-21-device-registry.png)

## Mobile (5 screenshots, 390 × 844 viewport)

### Sign in on mobile

![Sign in mobile](390-01-sign-in.png)

### USB archive dashboard on mobile

![USB archive dashboard mobile](390-02-dashboard.png)

### File import and source approval on mobile

![File import and source approval mobile](390-07-import-selection.png)

### Performance and resource profiles on mobile

![Performance and resource profiles mobile](390-10-performance.png)

### Image details and file extraction on mobile

![Image details and file extraction mobile](390-15-image-extraction.png)

## Reproduce the screenshots

The browser regression captures each view after the relevant action or state is verified. From the repository root on a developer machine with matching Playwright Chromium:

```sh
XEL_SCREENSHOTS=evidence/screenshots PYTHONPATH=. python tests/browser_smoke.py
```

Each push's regression-evidence artifact contains screenshots captured by that run. The PNG files here are the verified screenshots from the audit revision. Capture dimensions and hashes are recorded in [MANIFEST.md](MANIFEST.md).

**Latest:** [Run 7 gallery (41 actual captures)](run7/README.md). [Run 6 gallery](run6/README.md). Historical captures above remain tied to their tested release.
