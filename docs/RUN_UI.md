# Run UI | C, D+, W and L

[Main includes the complete Run UI merge](https://github.com/ManethonSega/Xel-USB-Importer/commit/a26daf89aeae7e073748bb2eec89d8f9bcddaf99) from `feature/run-ui-unified`. Development began with the Windows and Linux work at [59b4e44](https://github.com/ManethonSega/Xel-USB-Importer/tree/59b4e445946b5e7f3692a56b1c015d640dcd1cde), which includes the existing server baseline. This run changes the interface and Windows delivery. The earlier Run 23 software decision, Run 24 hardware work and remaining W/L device qualifications keep their own evidence.

[Current gallery](screenshots/run-ui/README.md) · [Instructions](../README.md) · [Desktop setup](../deployment/desktop/README.md)

## GitHub Actions maintenance

The [merged code passed all 17 jobs](https://github.com/ManethonSega/Xel-USB-Importer/actions?query=branch%3Amain+sha%3Aa26daf89aeae7e073748bb2eec89d8f9bcddaf99), including the [offline reload](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52356134739/job/161958267458). GitHub warned that the actions requested Node.js 20. The workflows now pin the following releases whose action manifests specify Node.js 24.

- [actions/checkout v7.0.1](https://github.com/actions/checkout/blob/3d3c42e5aac5ba805825da76410c181273ba90b1/action.yml)
- [actions/setup-python v7.1.0](https://github.com/actions/setup-python/blob/6d4fd22b20465ccc0f7354476588e8df7c9ca0e0/action.yml)
- [actions/upload-artifact v7.0.2](https://github.com/actions/upload-artifact/blob/cf430e030ddbb5b0abf93d22962f4752f3646cd9/action.yml)
- [actions/download-artifact v8.0.2](https://github.com/actions/download-artifact/blob/9000827ccba6bdab643e8b6fd33ac0654aef8333/action.yml)

The [main branch checks](https://github.com/ManethonSega/Xel-USB-Importer/actions?query=branch%3Amain) are the live record for the updated workflows. Verify all seven workflows and check the job logs for runtime warnings. The application, installer, test commands, permissions and device protections are unchanged.

The maintenance review used `using-agent-skills`, `context-engineering`, `planning-and-task-breakdown` and `git-workflow-and-versioning` to check branch ancestry and scope. `source-driven-development`, `deprecation-and-migration` and `security-and-hardening` guided the upstream manifest checks and revision pins. `incremental-implementation`, `test-driven-development`, `code-simplification`, `doubt-driven-development` and `code-review-and-quality` guided the before and after comparison of all 29 workflow definitions. `documentation-and-adrs` guided the updated pointers to main. `ci-cd-and-automation` and `verification-before-completion` guided the job and log checks.

## Software decision

**Run UI passed for C, D+, W and L on the integration branch.** The application code is identical in the Windows build, the screenshot revision and the final regression revision. The original hardware and release decisions remain separate.

| Check | Result | Evidence |
| --- | --- | --- |
| Python regression suite | 842 passed, 0 failed, 0 skipped | [Complete log](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52280063274/job/161677879600) |
| Browser UI | Desktop and narrow browser journeys passed | [C and D+](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52277455492) |
| Desktop UI, packaging and fresh installs | Four jobs passed, including the standalone Windows trial | [W and L](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52277455602) |
| Desktop device protection | Windows and Linux virtual disks passed | [Drive safety trials](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52277455586) |
| Server virtual laboratory | Virtual USB, SMB and ZFS jobs passed | [Final virtual tests](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52280063277) |
| Server packaging and independent offline installation | All three jobs passed, including simultaneous transfers and crash recovery | [Full package workflow](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52280063274) |

The final [test configuration](https://github.com/ManethonSega/Xel-USB-Importer/commit/a4c30aa79a6995733ee5778c205286e09723459b) installs the pinned desktop parser, FFmpeg and QEMU utilities on the test runner. The earlier discovery job skipped seven desktop cases and two media and format cases. All nine ran successfully in the final suite. The VHDX check tests a metadata probe on a synthetic disk. It does not enable VHDX import.

An earlier emulated USB trial timed out waiting for an acquisition reply. The service refused to infer a successful release. [The retry](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52277455523) passed at the same revision, and the final virtual run passed on its first attempt. No timeout or source protection was relaxed. The cause of the one timeout was not isolated.

## Decisions and implementation

When two similar drives are connected, the operator needs to identify the right source, check its destination, follow the copy and explain which files were verified. A saved image should also be usable without connecting the original. The interface should make the scope of each action visible before starting it.

| Task | Operator outcome | Implementation and review |
| --- | --- | --- |
| UI01 | Tell a cancelled copy from a verified one | Critical. In xel_desktop/jobs.py, report now checks final job and item states from the same snapshot. A cancelled image with zero checkpoints previously inherited successful wording. Recovery reports distinguish exported bytes from original completeness. |
| UI02 | Recognize the same product | Teal navigation, light and dark states, text labels for status and a distinct action style in xel_desktop/ui.py and xel_importer/static/style.css. |
| UI03 | Find a task without understanding installation terms | Dashboard, Connected drives, Import files, Create disk image, Recover files, Image library, Transfers, History and reports and Settings. The server keeps Folders, Setup guide and Diagnostics. Unavailable device controls follow server permissions. |
| UI04 | Start safely | XelSetup separates ordinary installation and administrator approval. Approval is limited to the selected serial and port. Installation starts disabled. The main window pairs with a private receipt. Portable Windows can start without setup. |
| UI05 | Copy exactly the intended selection | High. Previous and Next preserve selection across 256-row pages, filters and folders, scoped to source and mode. Desktop search and queue creation run in the background. The copy dialog shows the source, target, delay and scope. |
| UI06 | Image or recover | Separate saved-image and connected-source guidance. Open an image, review deleted records or scan for signatures. A browser route initially duplicated the recovery button ID. The corrected route and a unique-ID check protect the export action. |
| UI07 | Control the right job | High. A row identifies source, destination, operation and ID. Desktop controls target a single selection. Cancellation names the transfer. Rate and time appear only when progress can be measured. A checkpoint is distinct from final verification. |
| UI08 | Understand an incomplete result | Inspect history, filters, reports, diagnostics and settings. Desktop saves JSON summaries or CSV entries without replacing existing files. The browser also offers text reports. |
| UI09 | Operate by keyboard, in dark mode or on a narrow browser | Keyboard focus and status feedback, mobile navigation, saved theme, desktop text enlargement, numbered Alt shortcuts, folder navigation and selection. |
| UI10 | Reproduce and inspect the product | Grouped workflows, fresh installations, generated drive checks, standalone Windows trial, screenshot gallery and updated instructions. |

## Design methods and review

The two UI UX Pro Max resources were used for interaction status, error feedback and focus. Maker Design Methods mapped the task from identifying a drive through confirming the result. Web Design Guidelines informed the browser keyboard, feedback and responsive checks. Impeccable informed the hierarchy and reduction of technical detail on the dashboard. The implementation used the repository's Agent Skills workflow for context, planning, source inspection, incremental changes, test-driven debugging, frontend review and verification.

The consolidated check compared the original selection, reporting and two-job behavior with the revised UI, reviewed the actual hosted captures, and used separate native and browser jobs for expected results. No human accessibility study, independent human sign-off or screen-reader certification is claimed.

## Regression evidence

The UI and screenshot revision is [9611830](https://github.com/ManethonSega/Xel-USB-Importer/tree/9611830b5bb2269bec1246cd5dd69d01dec45cf3). The [portable Windows download](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52266447505) uses the same application source from 800c372. The changes between those two revisions are workflow and test files only.

The [previous imaging lab](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52266447478) failed after it searched the page for the internal state name ask. The revised check requires the screen to show Needs approval and the server to report ask for the same selected source. It then verifies Allowed once and the corresponding server state before renewing the lease. The original acquisition, retained data and resume checks remain in place. The packaged simultaneous import and crash recovery checks also run on this branch.

- [C and D+ browser journeys](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52277455492) exercised HTTPS sign-in, permission and capacity changes, import, imaging, recovery, cancellation, history, native FAT samples and the separate C and D+ fixtures at 1280 and 390 pixels. The two approval checks now require the visible labels Allowed once and Needs approval.
- [Native desktop builds and fresh installations](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52277455602) cover the same Tk application on Windows and Linux. The GUI journey uses disposable images and generated catalogue rows for selection. The portable Windows trial copies only the executable into a clean directory, removes Python from PATH, opens the GUI sample, verifies independent expected bytes and exercises the background worker.
- [Virtual disk trials](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52277455586) used disposable drives. A generated Windows VHD and Linux loop devices rejected writes. The trials also covered independent concurrent imports, imaging, deleted-file recovery and reopening the image.
- [Server virtual laboratory](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52277455523) and [broader packaging and regression workflow](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52277455643) are separate from graphical acceptance.
- A local synthetic SQLite catalogue of 1,000,001 rows showed approximately 3.33 seconds before the indexed selection change and 0.002 seconds after it for preparing one selected file. This is a local observation about queue preparation only. Folder expansion and full imports still examine their applicable entries.

## Boundaries

The images and virtual devices contain disposable data. No production service was installed, no target USB device was connected and no original media was touched. No release signing, production deployment, NAS qualification or damaged-media certification is implied. The portable executable is for Windows x64. Windows can mount a drive before protection. The optional helper requires an administrator and a verified package. See [remaining desktop work](evidence/run-w/STATUS.md) and [server hardware plan](RUN_24.md).

