# Interface critique and corrections before Run 10

[Original 0.9.0 screens](screenshots/run9/README.md) | [Updated desktop and mobile screens](screenshots/pre-run10/README.md) | [Test evidence](evidence/pre-run10/README.md) | [Run 10](RUN_10.md)

## Review

I reviewed the archive as a single operator preparing to copy a drive, image a disk or recover files from a saved image. The original interface had useful safeguards, including explicit approval, a preview, read-back reports and clear physical restrictions. The main obstacle was finding the controls that belong together. Different tasks shared one long scrolling page, and decisions made near its top affected operations several screens below.

## How the six reference workflows shaped the app

The first revision separated tasks but still put imaging decisions side by side, treated Folders as a single list and made users read long paths to find recovered files. Those choices made it hard to compare locations, see the order of decisions or narrow a search. The revised screens take their interaction patterns from the six references below. They use the importer's own artwork and local assets.

| Reference and source | Adaptation to the importer | See it |
| --- | --- | --- |
| [KDE Dolphin](https://apps.kde.org/dolphin/) and its [Places panel](https://docs.kde.org/stable_kf6/en/dolphin/dolphin/panels.html) | Places lists authorized storage roots. The toolbar gives history, parent navigation, breadcrumbs, filtering, icon/list views and a second independent location. Only the main pane sets the output. | [Split browser](screenshots/pre-run10/1280-41-split-browser.png) |
| [Rescuezilla backup walkthrough](https://www.galaxus.at/en/page/open-source-tip-rescuezilla-the-versatile-backup-solution-34552) | Source, destination and final review have separate steps. Going back retains edits. The importer always images the whole disk. Review lists the scope, reserved space, retries, follow-up task and schedule. | [Source](screenshots/pre-run10/1280-42-imaging-source.png), [destination](screenshots/pre-run10/1280-43-imaging-destination.png), [review](screenshots/pre-run10/1280-13-image-preflight.png) |
| [EaseUS Data Recovery Wizard](https://www.easeus.com/tutorial/drw-free-user-guide.html) | Search results, inspect their details, choose files and review the save location. The details pane reads metadata only. | [Filtered selection](screenshots/pre-run10/1280-38-filtered-selection.png) |
| [Stellar Data Recovery](https://support.stellarinfo.com/kb/index.php/article/recover-data-using-stellar-data-recovery-software) | A three-pane view separates categories, results and details. Existing and deleted entries have separate modes. | [Deleted entries](screenshots/pre-run10/1280-32-native-deleted-preview.png) |
| [Disk Drill](https://www.cleverfiles.com/help/find-specific-lost-item-in-disk-drill.html) | File categories and counts narrow found items. Selection remains independent of filters. The summary flags selected items outside the current page. | [Category browser](screenshots/pre-run10/1280-44-recovery-file-types.png) |
| [MiniTool Power Data Recovery](https://www.minitool.com/help-pdr/recover-from-removable-disk-drive.html) | Switch between Path and Type, search and sort by name, size or path, then choose a separate recovery folder. | [Mobile results](screenshots/pre-run10/390-44-recovery-file-types.png) |

File types are inferred from filename extensions. No content renderer, recovery odds, new signature engine, destructive file operations or disk restore were added. The original source stays outside the recovery workflow. The app uses the saved image.

Impeccable informed the layout critique and visual hierarchy. UI UX Pro Max informed control states, keyboard navigation and feedback. [Web Design Guidelines](https://github.com/vercel-labs/web-interface-guidelines) informed focus, labels, responsive layouts and overflow checks. This is an expert review with automated workflow tests. No human usability study was performed.

## Findings and changes

Locations below refer to [the pre-review revision](https://github.com/ManethonSega/Xel-USB-Importer/tree/a985d7956a84a6cdd5d0901d86656196dbb866af/xel_importer/static).

| Priority | Observed location | Effect | Applied correction |
| --- | --- | --- | --- |
| High | index.html lines 17 to 29, 42 to 55 | All tools share a long page. Imaging depends on a selector in Import. Library and Recovery initially lead to the same section. | Focused views with an active sidebar or mobile menu. Overview provides direct task links. Import and imaging both contain the same drive selector and permission controls. Images and recovery share one named entry. |
| High | index.html lines 23 to 27 and 63 to 68, app.js folders and renderRecovery | The destination can be several screens away. Searching while all entries are selected can include unseen paths. | Show the selected location beside each task. Provide clickable folder ancestors, a return action, selection counts and a warning with confirmation for all-entry recovery under a filter. |
| High | app.js refreshJobsOnce and index.html line 108 | Polling replaces focused controls. The message area is below the last panel, so failed actions can look unresponsive. | Keep action nodes for unchanged controls. Announce results, focus invalid new-folder fields, and open Jobs after submission. Preserve evidence of missing connections. |
| Medium | index.html lines 30 to 50 | Approval, release, reset, scheduling and retries compete with the action needed next. | Separate optional device and scheduling controls, contextual approval guidance and a preview with source, output and timing. |
| Medium | app.js refreshJobsOnce and style.css lines 17 to 23 | Completed work keeps showing unknown rates and ETA. Long hashes can exceed narrow status columns. | Separate active rates from completed results, provide job filters and wrap archive report digests below their paths. |
| Medium | index.html lines 53 to 62 and 74 to 91 | Catalog details push browsing and recovery below long metadata. CPU and RAM requests can be mistaken for active caps. | Make browsing prominent, disclose image properties on demand and distinguish administrator-applied limits from immediate settings. |

## Visual and keyboard checks

The comparison used a 1280 × 900 desktop viewport and a 390 × 844 phone viewport. The latter exposed a short-lived queue message that could cover job controls. Submission confirmations now appear within Jobs. At narrow widths the sidebar becomes a menu, source and destination columns stack and long file paths and digests can wrap. The browser test checks for horizontal overflow during navigation and each main demo capture.

Spot checks of the CSS colors using sRGB relative luminance gave the following contrast ratios. These checks cover selected pairs only. They do not establish accessibility conformance.

| Element | Foreground on background | Contrast |
| --- | --- | ---: |
| Main text | `#192e35` on `#ffffff` | 14.16:1 |
| Secondary text | `#506671` on `#f3f6f7` | 5.56:1 |
| Primary action | `#ffffff` on `#066b58` | 6.46:1 |
| USB warning | `#794408` on `#fff5e3` | 7.35:1 |
| Active navigation | `#c5f8e6` on `#25554f` | 7.20:1 |
| Focus outline | `#1766bc` on `#f3f6f7` | 5.28:1 |

## Operating limits

This interface review keeps version 0.9.0 and the existing APIs. Physical controls stay gated. The browser test uses a real HTTPS app with disposable sources, saved images and generated controller metadata. The gallery includes full application views and individual panels. A mobile viewport cannot establish physical phone, screen reader or target TrueNAS behavior. The Run 9 audit remains at 16 implemented within the tested scope, 25 partial, 3 missing. Run 10 retains all unresolved work.

## How to use the revised interface

- **Folders.** Select an authorized place, then use **Split view** to browse another location. **Swap locations** brings the second folder into the main pane. The main pane is always the destination. On narrow screens the second location appears below the main one.
- **Import files.** Pick a drive from Overview or Import files. Allow the sample for one job. Leave all accessible files selected to preserve the directory tree, or clear the checkbox and select paths. Change folder opens the authorized folder browser. Choose **Use this folder** to return to the task. Name a new folder, preview the copy and review the source, path and capacity before starting.
- **Create disk image.** Choose the source, approve reading it and select **Next: destination**. Enter a new folder, then choose **Preview image**. Review disk size and reserved space. Retry settings, optional follow-up recovery and scheduling are grouped together. Select **Start imaging** to open Jobs. Inspect the coverage and checksum separately. A matching checksum cannot establish that every source sector was readable.
- **Recover files.** Open Images & recovery, choose a saved image and select Browse image. Choose a method and a new folder. Use **Path** to browse folders or **Type** to group similar files. **Select listed files only** replaces the selection with the files on this page, excluding directories and other pages. Search filters what you see. To recover just one result, clear **All entries for this method** and select that path. A folder includes its contents. Review the summary before submitting.
- **Compare or resume.** A separate section in image details identifies the sample and its read permission. Comparison requires confirmation because it reads the source again. A partial acquisition requires a higher retry budget and stops offering retries at the limit. Browsing the saved image alone needs no original.
- **Check results.** Jobs can show active work or items needing attention. Use View report to inspect warnings and verification. Settings separates requested resource limits from observed limits. Diagnostics lists missing prerequisites. A live access request still cannot override a failed protection check.

## Review and retest

The [first browser run](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50397799415) stopped at an ambiguous recovery control. An explicit label now identifies that selector by accessible role and name. The first captures also exposed compressed status values and a sticky header crossing tall panel crops. Status values now have reserved width. Full-panel screenshots exclude the stationary header and temporary notification layer. Viewport captures retain the application chrome.

The [first split-browser run](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50403154845) passed desktop checks but a mobile click failed to switch back to all entries after a filtered selection. The control now occupies a full-width row above the list. The retest uses both a direct checkbox action and a click on its larger label. The screenshots also showed a volume total being presented as a disk size. The source step now identifies volumes separately. The review step uses the full disk size from the imaging preflight.

A separate local JavaScript check used 233 synthetic entries and a minimal DOM stub to exercise three pages, selection replacement, exclusion of directory rows from the listed-files action, counts outside the current page, nested folders, uppercase JPG names and switching to deleted entries. This supplemental check is separate from the 112 Python tests and the real browser suite.

The regression suite exercises independent folder panes and swapping, history navigation, source browsing, imaging step reversal and review invalidation, recovery groups and selection across filters, task navigation, mobile menu dismissal and focus return, invalid destination focus, folder round trips, approval on the imaging page, selection under search, cancellation of an unintended full recovery, signature selection, queued-job focus through polling, reconnect, saved-image recovery and blocked physical modes. See the [verification record](evidence/pre-run10/README.md) for precise scope and results.
