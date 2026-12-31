# Xel USB Importer | Run 23H-R2

**Historical record.** [Run 23H-R3](RUN_23H_R3.md) supersedes the deferral of simultaneous C and D+ in repair F01. Choose Combined in the current installer.

31 December 2026 · TrueNAS 25.10 · [Setup and recovery](TRUENAS.md) · [Screenshots](screenshots/run23hr2/README.md) · [Development rules](../AGENTS.md)

## Delivery

- [Offline setup ZIP](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52991785827/artifacts/18340134740) · [Exact software revision](https://github.com/ManethonSega/Xel-USB-Importer/tree/b053bc461876c58cf9035e9146ff2d61fd80d6ed) · [Baseline](https://github.com/ManethonSega/Xel-USB-Importer/tree/b1ac0bc01b129df4e5e84b889c3129aa14bf318a)
- ZIP SHA-256 `5d8a66a41c428fa2f45fca0d25b402078fa12ff03fcece61adb8489fdef3cdea`
- Installer SHA-256 `a66bb761f85a121139149d653bdce0c0c16f24d9eac17a0aa0a590e6467df1cc`
- [Build and installed tests](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52991785827) · [Browser tests](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52991785877) · [Integration](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52991785867) · [Virtual lab](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52991785878)

**If Trial was missing**, open Settings and look under Storage pools. Choose Reconnect Trial when it is already recorded, or Set up Trial for a new pool. After it shows read and write access, choose Use for new transfers. Current transfers keep their destinations. The default pool belongs to this browser. The previous screenshot proved setup had recorded Trial. It did not establish which binding or service had failed on that server.

**If you removed Xel or its VM**, keep the remaining state, datasets and shares. Choose setup option 6 and check the listed locations before typing REINSTALL. For a working installation choose 3 and type UPDATE. Option 4 switches to a retained previous version when available. Reinstall cannot reconstruct erased files or history without a surviving copy.

## Decisions and access

The owner approved the redesign and two permission changes before development. Anyone who can reach the open managed app can see pool names, state and capacity, choose a pool for Xel storage and permanently remove a selected saved image. The browser does not receive a general TrueNAS administrator credential. The local service provisions only the Xel area on the selected pool. C uses a private SMB share. D+ mounts the dataset directly and leaves existing shares alone. A restart can follow the end of active work. Scanning alone creates nothing.

Deleting an image checks its identity and checksum and removes one file. This can take time on large disks. A missing, changed, busy or unverified file can prevent the operation. Remove from library is reversible. Neither action sweeps a folder. A filesystem snapshot may still hold space. New managed image browsing starts with individual entries selectable and retains the all-files control.

The [44 original product requirements and 16 tasks](RUN_23H_RESULTS.md) and [earlier 23 repairs](RUN_23H_R.md) carry forward. The IDs below belong to the repair register. Simultaneous ownership by C and D+ remains deferred under F01. Option 7 switches methods. No physical qualification is required during setup or use.

## Repair register

Each column states the evidence for that method. **Browser** means a real Chromium session with a generated source, simulated USB transport, a temporary folder and a controlled pool feed. **Host simulation** uses real installer and controller code against test responses. **Installed** uses the package on virtual hardware or test services. Shared checks exercise code common to C and D+. These results do not certify a particular NAS, disk or disk image.

| ID | Repair | C | D+ | Observed behavior and evidence |
| --- | --- | --- | --- | --- |
| F24 | Connection page | Shared portal | Shared portal | [Simulated outage](../deployment/truenas/capture.py) followed by automatic GET to the original library URL including query and fragment. Shows last check. Copy and delete requests are never resubmitted by the page. |
| F25 | Missing destination | Guest seed and SMB simulation | Dataset binding simulation | [Trial reconciliation](../deployment/truenas/test_repair_workflows.py) restored the recorded location. Both browser sessions selected it, wrote known bytes and checked the reported path. |
| F26 | New pools | Host simulation + browser | Host simulation + browser | Studio appeared after launch. Repeated scans left storage untouched. A failed runtime access check restored the previous settings and a retry reused the existing destination. No boot pool was provisioned. |
| F27 | Delete image only | Browser + interruption tests | Browser + interruption tests | Cancel retained the image. A same-size edit prevented deletion. Only the original image was removed after restoring the expected content. The map, extracted copy and a nested recovered file survived byte comparison. [Three interruption points](../tests/lab_r2_interruption.py) reconciled correctly. |
| F28 | Remove listing | Browser | Browser | Removed one listing, refreshed, restored it and compared the original bytes. Listing state lives in the catalog. A separate machine reboot during this sequence was not tested. |
| F29 | Browse sources | Browser | Browser | [Hybrid disk journey](../tests/lab_23hr_browser.py) opened DOCS/HELLO.TXT directly, then previewed and extracted the same bytes from an image with USB absent. |
| F30 | Review copies | Browser | Browser | Copy all and Copy selected opened a destination window. Escape and Cancel submitted no jobs. Starting by keyboard produced one job. The submit handler guards repeated clicks. |
| F31 | Choose a destination | Browser | Browser | Selected Trial for one file, changed the default while copying, verified the job remained on Trial and checked that the other destination stayed empty. |
| F32 | Create a folder inline | Browser + worker | Browser + worker | Cancel left no draft folder. Start created Album and its verified file. Existing names survived a collision. Directory and grant identity are checked again by the worker. |
| F33 | Identify current item | Browser + worker | Browser + worker | Copy showed the source filename. Shared worker changed the item number across Unicode and empty files. Imaging shows drive, image, engine and stage. |
| F34 | Inspect paths | Browser | Browser | Compared displayed source and target with a real output path and the downloadable per-file report. Verified source, relative path and SHA-256. |
| F35 | Separate progress | Browser + worker | Browser + worker | Two counters matched the bytes written. A [mixed copy](../tests/lab_r2_progress.py) reset the individual counter, kept the overall count monotonic, verified an empty file and skipped an existing file without overwriting. Damaged-sector and resumed image reports stayed separate. |
| F36 | Separate workspaces | Browser | Browser | Opened individual routes. Explorer excluded drive controls, transfer cards, performance and settings panels from layout and keyboard order. |
| F37 | Retain state | Browser | Browser | Back, Forward and reload restored drive and image folders. Reload retained selection and job filter. Changed connections do not reuse old USB selections. History capacity depends on the browser. |
| F38 | Common shell | Browser | Browser | The managed workspace and archive share navigation, theme and running-job state. Legacy archive URLs, detailed job reports and advanced recovery actions remain available. |
| F39 | Visual hierarchy | Browser | Browser | Reviewed dashboard, empty lists, storage repair, copy window, transfer card, image review and deletion prompt. [Gallery](screenshots/run23hr2/README.md). |
| F40 | Alignment and focus | Browser + reflow | Browser + reflow | Checked long multilingual names, Escape, keyboard selection and menu focus. [All 14 managed views](../tests/lab_r2_reflow.py) fit an effective 640 by 450 CSS pixel viewport at device scale 2 in both themes. |
| F41 | Dashboard | Browser | Browser | Session inventory, running and queued jobs, images, free space and recent activity feed linked workspaces. Service errors and unavailable data have distinct text. |
| F42 | File manager | Browser | Browser | Drive tree, nested folders, breadcrumbs, search, preview, sortable rows and selection. The destination prompt retained selection on cancel. Saved images use their own directory and recovery controls inside the same shell. |
| F43 | Transfer manager | Browser + outage | Browser + outage | Active, scheduled, completed and attention filters. [Two-drive interruption](../tests/lab_23hr_disconnect.py) let one copy finish, rejected a writable source, resumed the matching image job and compared the final image. Detailed archive controls open from their transfer card. |
| F44 | Settings | VM simulation | App simulation | Tested a 12 CPU and 18 GiB change waiting for active work, form refresh, service repair, storage repair and upgrade retention. Actual host allocation and pool permissions remain unverified. |
| F45 | Responsive design | Browser | Browser | Desktop, tablet and phone layouts, dark and light themes, phone menu, keyboard submission, copy progress and image navigation. Narrow screens use an expandable source list. |

## Development rules and deviations

| Rules | Audit |
| --- | --- |
| 1, 2 | Retained both engines, direct launch, advanced archive tools, editable resources, scheduling, reports and option 2. No new login, activation, lab prerequisite or artificial data-size ceiling. The deletion check refuses a changed file as requested. |
| 3, 4 | Choosing a destination is part of the task. Reconnecting a recorded pool and setting up a new pool are distinct. A full, disconnected, locked or unwritable location can still prevent a transfer. |
| 5, 6 | Resource settings remain configurable. The host ultimately controls real allocations. Hardware exercises stay outside the operator workflow. |
| 7, 8 | Retained read-only sources, disk exclusions, no overwrite and verification. The two expanded permissions and copy workflow were reviewed before implementation. |
| 9, 10 | Separate live-source and saved-image tests used generated media. The owner's original USB drive and image were not available. No physical TrueNAS test, USB card, live ACL change, live VM resize or hardware reboot is claimed. |
| 11, 12 | Earlier requirements and repair IDs remain separate. New pool discovery supersedes the older instruction requiring option 2. No requirement was dropped based on a test environment. |
| 13, 14 | The screenshot gallery records actual screens. The installer includes the plain-language guide. The user can update, reinstall or start fresh from the same package. |

The approved preview used illustrative layouts. In the implementation, the archive retains its advanced result tree and destination review, and the theme switch remains in the sidebar. The narrow-width test approximates desktop 200% zoom. It did not operate a physical phone or change every browser's zoom setting. Exact scroll and focus restoration across every browser, every search mode, repeated rapid input and every combination of pause, schedule, retry and recovery were not exhaustively tested.

## Reproducing the focused checks

The [HTTPS browser test](../tests/lab_23hr_browser.py) uses the application, a generated hybrid disk and an actual GNU ddrescue process. The test pauses the tiny copy briefly to capture the progress card. The [outage test](../tests/lab_23hr_disconnect.py) exercises independent transfers. Run from the repository root with the locked browser dependencies, Chromium, native reader and rescue adapter installed. These exercises do not touch real USB drives.

```sh
PYTHONPATH=. python tests/lab_23hr_browser.py evidence/r2
PYTHONPATH=. python tests/lab_23hr_disconnect.py
PYTHONPATH=.:deployment/truenas python tests/lab_r2_interruption.py
PYTHONPATH=. python tests/lab_r2_progress.py
python tests/lab_r2_reflow.py
```

## Verification and release

One consolidated review raised changed-image deletion, recovery after interruption, conflicting names and storage retry concerns. Corrections were checked with targeted fixtures. A later history check exposed a missing saved-image folder restore. The [first build](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52990435427) was superseded. The interface correction required another package and triggered the repository's automatic checks again. Only the corrected installer is linked here. Both commits used reduced testing. No physical qualification, benchmark loop or new approval step was added.

The corrected revision passed 848 discovered tests, 19 setup checks, 29 installer lifecycle checks and 3 device-event checks. The independent browser, integration and virtual lab workflows passed. Simulated clean reinstall covered missing app and guest, missing share, retained private state, retry and failed upgrade rollback. The software tests used disposable files and a simulated NAS for the control plane.

The installed C guest passed four UEFI boots, actual Linux bridge and SMB connectivity, an address change, a fresh start and operation with two emulated sources. D+ used the packaged helper and app with emulated drives. Both exercised parallel jobs, direct recovery, image creation and verified independent extraction and deleted-file recovery after source release. The [gallery](screenshots/run23hr2/README.md) includes desktop and mobile captures from the installed services.

Independent verification downloaded and reassembled the exact GitHub ZIP. The ZIP hash matched both the artifact metadata and the hosted download log. ZIP integrity, SHA256SUMS, the revision, the matching launch commands and the installer verification passed. The installer Python files and corresponding extracted app files from the D+ payload matched the checkout. The C guest was checked through its installed workflow.

| Corrected build job | Wait to first log | Logged duration | Outcome |
| --- | ---: | ---: | --- |
| [Python and browser regression](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52991785827/job/164075913656) | 74 s | 314 s | Passed |
| [Change method and preserve private state with a simulated NAS](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52991785827/job/164075914105) | 233 s | 6 s | Passed |
| [Build and test bundled runtime](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52991785827/job/164075914134) | 124 s | 216 s | Passed |
| [Build the shared offline TrueNAS installer](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52991785827/job/164078763408) | 89 s | 206 s | Passed |
| [Boot packaged Xel twice and open the TrueNAS portal](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52991785827/job/164081219690) | 53 s | 212 s | Passed |
| [Preserve exact download for independent offline verification](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52991785827/job/164081219730) | 191 s | 58 s | Passed |
| [Exercise packaged D+ with emulated USB drives and disposable storage](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52991785827/job/164081219784) | 22 s | 90 s | Passed |

The corrected release took 901 seconds from the code commit to the last job log. Durations overlap. Wait includes scheduling and time between dependencies, measured from the commit or the preceding build’s last log line to the first timestamp in each job. GitHub did not report separate queue events in this view.

The final documentation and evidence commit does not change the installer. VERSION.txt identifies the software revision, which precedes this record.
