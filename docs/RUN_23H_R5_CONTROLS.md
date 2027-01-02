# What each control does | Run 23H-R5

Applies to the managed TrueNAS app. C and Combined use a VM for the dedicated USB card. Standard USB on D+ and Combined uses the host helper. The table groups buttons with the same effect, including controls that appear only during a job. A label shown in multiple places has the effect for its own row. None of the workflows writes back to the original USB drive.

[2 January checklist by mode](evidence/run23hr5/january-buttons.tsv) · [Recorded browser events](evidence/run23hr5/january-clicks.tsv) · [Outcomes and scope](R5_CHECKS.md)

**Recovery destination and filters.** The most recent choice wins. Check the displayed output path before selecting **Recover selected**. The **Create folder** action writes the named folder immediately. Leave the field blank to use the folder shown.

**Use standard USB ports.** In D+ and Combined, wait for the service to confirm the setting. If a change is refused, Xel restores the previous checkbox and explains why. The dedicated controller remains separate.

### Previous evidence

[105 named controls](evidence/run23hr5/button-ids.tsv) · [Other button labels by context](evidence/run23hr5/button-labels.tsv) · [Browser events](evidence/run23hr5/control-events.tsv) · [Checked outcomes](evidence/run23hr5/control-results.txt)

The two tables show the expected action, click counts by mode and test suites. Names of sample folders and images identify examples. Zero clicks can reflect a different mode. For example, Card and Standard USB filters only appear together in Combined. The [acceptance audit](R5_ACCEPTANCE.md) explains exceptions and the difference between clicking and checking the resulting data.

## Navigation and live jobs

| Control | Visible result and saved effect |
| --- | --- |
| Dashboard → Jobs on TrueNAS | Shows server receipts for USB and recovery work. A lost connection leaves the last readings visible with a reconnect warning. |
| View transfer | Opens the matching entry in Transfers. The single image bar includes previously accepted bytes and switches to read-back progress during verification. |
| View results | Reopens the selected scan or export report, even when a newer export exists. Opening the report creates no job. |
| Running on TrueNAS | Switches between active recovery jobs. A different source can start its own search. Leaving the view keeps work running. |
| Old Import files and Disk imaging bookmarks | Open Connected drives without submitting anything. Use Browse for a selection or Copy all files for the whole drive. |
| Old Storage destinations bookmark | Opens File explorer. Save shortcut stores a location. Forget shortcut removes the bookmark and retains the folder. |
| Settings | Storage pools, Folders, Device history, Performance, Transfer defaults, Diagnostics and Setup guide each replace the settings panel. The job list stays in Transfers. Archive settings and Performance share resource controls. |
| Setup guide links | Open the named task only when you follow a link. Selecting Setup guide itself keeps the submenu visible. |

## Copy existing files

| Where | Button or control | Expected result and scope of change |
| --- | --- | --- |
| App navigation | Menu, workspace name, Transfers, Setup guide, Back, Forward | Open the named workspace or history entry. Navigation starts no job. |
| App navigation | Dark mode, Light mode | Change this browser’s theme. |
| Dashboard and Connected drives | Refresh, All, Card, Standard USB | Read status or filter the list. Combined shows both sources. |
| Connected drives | Repair USB service, Reconnect provider | Ask the local service to check the selected connection. Check the returned state before disconnecting. |
| Connected drives | Edit label, Cancel, Block, Unblock, Reopen, Revoke access, Release drive | Change only the selected device’s label or access. Cancel leaves it intact. Block also releases the drive. After Unblock, choose Reopen to use it again. Revoke stops its active access. Wait for release confirmation before unplugging. |
| Connected drives, Import files | Browse, Choose files | Open that source in File explorer. |
| Connected drives | Find deleted files, Recover deleted files | Open Deleted-file recovery with Fast or Advanced selected. Check the source and click Start scan. |
| Connected drives | Copy all files, Create disk image, Image first, then recover | Open a destination review. The third action requests imaging followed by recovery. |
| File explorer | Drives, images and destinations, Choose a source, All volumes, tree row, breadcrumb, folder, Up, Refresh folder | Show the tree or requested folder in the same workspace. Opening a destination leaves the default intact. |
| File explorer | Search, sorting, Previous, Next | Filter, reorder or page through entries. Searching across a source can read its full tree. |
| File explorer | Select row, Preview, Previous, Next, Back to folder, Close | Toggle selection or inspect data. Preview arrows move through the file. Close leaves the browser view. |
| File explorer | Cancel wait, Open folder | Cancel this pending display or retry it. Neither stops another job. |
| File explorer | Copy selected, Copy to… | Review the selected USB or image files. No output before confirmation. |
| Destination dialog | Pool, folder, Up, new folder, start time | Choose the output for this job only. Blank folder uses the displayed path. Blank time means now. |
| Image dialog | Xel reader, GNU ddrescue, extra attempts | Select sequential imaging or map-based damage recovery and the retry policy. |
| Destination dialog | Cancel, Start copying, Create disk image, start recovery chain | Cancel discards the dialog. Confirm queues the selected action once at the reviewed destination. Existing files are preserved. |

## Storage and service controls

| Where | Button or control | Expected result and scope of change |
| --- | --- | --- |
| File explorer | New folder, Create folder, Cancel | Create a child of the displayed writable folder. Cancel creates nothing. |
| File explorer | Use for new transfers | Remember this exact pool and folder for future jobs in this browser. |
| File explorer, Settings | Manage storage pools, Scan pools, Done | Show or refresh pool status. Done closes the inline panel in Explorer. |
| Storage pools | Set up, Reconnect | Request a private Xel area or reconnect the existing one on this pool. Allow time for the service to reconnect. |
| Storage pools | Selected | A status label. Your chosen subfolder stays in effect. |
| Storage pools | Use pool root | Replace the default subfolder with the root of this pool for new jobs. Existing jobs and files stay where they are. |
| Storage pools | Use for new transfers, Create and use destination | Explicitly change the default or create and select a child. |
| Settings → Folders | Import location, folder, Up, Save this destination, Forget shortcut, Create folder | Select the working path, manage shortcuts or create a subfolder. Forgetting a shortcut keeps its folder. |
| Settings | Standard USB switch, Repair USB service | Control the host helper or ask for a connection check. Dedicated card access is independent of the switch. |
| Settings → Performance | Profile, CPU, memory, transfers, priority, shared speed, Apply settings | Review and apply app limits. Blank speed is unlimited. Check whether a restart is planned. |
| Settings → Performance | VM allocation, Use current values, Resize VM and restart when idle | Inspect or reset the proposed topology without writing it. Resize explicitly schedules the displayed change after work finishes. Available only with a VM. |
| Portal | Try again | Retry the same URL after a service restart. Does not resubmit a transfer. |
| Reports, Diagnostics | Download report, Download diagnostics, verified paths and checksums | Download the displayed information or the selected job’s verification record. |

## Deleted-file recovery

| Control | Expected result and scope of change |
| --- | --- |
| Source, Fast recovery, Advanced recovery | Choose a protected drive or saved image and the search strategy. Nothing is recovered by choosing a strategy. |
| Start scan, Scan again | Start a new search and store its findings in Xel. Fast uses deleted records. Advanced also evaluates available recovery tools. |
| Methods and scan details | Show what ran, what was skipped and why. |
| Manual method, Run this method | Select and launch the named tool. Changing the dropdown alone displays help. |
| File signatures | Search for recognizable file data when names or paths are missing. |
| PhotoRec, whole source | Look for file contents across the source. May include intact files or duplicates. |
| PhotoRec, FAT16 free space | Search unused areas on a supported FAT16 layout. |
| Find lost FAT16 partition | Look for evidence of a missing FAT16 volume in a saved image. Does not modify the partition table. |
| Unearth, deleted file records | Examine FAT12, FAT16, FAT32, exFAT, NTFS and ext4 volumes in a saved image. References and inspection apply to ext4 only. |
| Known file references, Include unverified ext4 content | Optional for the manual Unearth scan. Enter one relative path, byte count and SHA-256 per line as `path:size:sha256`. Inspection can include unrelated data. Preview findings before relying on them. |
| Inspect source sectors, Go to byte, Previous sector, Next sector | After opening results, read the sector containing the requested position on this source. Display its starting byte and hex data. Boundaries reflect source length. |
| Stop, Resume scan | Stop an active scan or export. Retain prior results and completed files. Resume scan retries an incomplete scan using its saved state. |
| Recent scans, Open saved results, result list, Open results | List unsaved or named sessions for this source. Reopen the chosen session, without starting a scan. |
| Save results, Result name, Save | Save a named snapshot for the registered image including the selection and filter. Earlier lists remain available. |
| Saved filters, Save filter, Load filter, Delete filter | Remember the search, category, ranges, view and sort in this result list. Deleting a filter retains the findings and source. |
| Review selected paths | Inspect the chosen paths, including items outside this page. The count on Recover selected shows the size of the selection. |
| Search, Previous, Next | Filter and page through candidate rows. Other selections persist. |
| Checkbox, Select folder, Select matches, Clear selection | Toggle one result, add matching folder contents, add matching rows across pages or deselect everything. |
| Clear search results | Cancel keeps this view. Confirm empties this page and resets the selection and filter. Saved lists, recent scans, recovered files and source data remain. Clear selection only unticks the files. |
| Previous part, Next part | Page through a long preview or its hexadecimal bytes. |
| Preview, Hex view, File preview, Close preview | Inspect bytes or supported content without exporting a file. |
| Destination, Up, folder, New folder, Create folder | Browse an authorized root and show the exact path. Create folder writes a directory immediately. A typed name can also be created at recovery time. |
| Recover selected | Write selected candidates only into the reviewed location. Report progress, errors and skipped names on this page. Existing files remain in place. |

### Reviewing results

| Control | Visible result and saved effect |
| --- | --- |
| Pictures, Video, Audio, Documents, Archives, Other files | Filter across pages. Counts refer to the unfiltered result set. All file types removes only the category filter. |
| Folder, list or thumbnail view, sort, Size & date | Change the display or narrow results. The selected count includes items outside the current page. Reset filters clears name, category, dates and size. |
| Folder heading, Select folder | Expand or collapse the group. Select folder adds matching descendants across pages. Unknown paths stay separate from known directories. |
| Preview, Cancel wait, Close preview | Request content or cancel a waiting preview. Closing restores focus to the originating button if it is still displayed. |
| Show destination, Hide destination | Expand or collapse destination controls on small screens. No job starts. |
| Stop export, Retry unfinished files | Stop the chosen export and retain completed output. Retry the remaining selection in the original destination. Conflicts stay untouched. |

See the [current audit](R5_ACCEPTANCE.md) for browser and server checks, observed failures and their corrections.

## Transfers and retained Image library tools

| Where | Control | Expected result and scope of change |
| --- | --- | --- |
| Transfers | All, Active, Scheduled, Completed, Needs attention, details | Filter or inspect jobs. |
| Transfers | Retry recovery from saved image | If the automatic recovery could not start, use the registered image. The verified image is left intact. An accepted follow-up has its own job ID. |
| Transfers | Pause, Move first, Resume, Stop | Change the selected job only. Stopping a resumable image preserves its partial and map. Wait for release confirmation. |
| Transfers | Browse saved image, Image details | Open ordinary files in File explorer or open their image record in the library. |
| Transfers | Remove from history, row selection, Remove selected, Clear all history, Undo | Change the shared transfer display. Clear spans filters. Active work, output and reports stay intact. |
| Image library | Search, open image, Back to images, registration, Retry | Find an item, inspect it, return to the list or register and verify an existing image. |
| Image library | Browse and copy in File Explorer, recovery shortcut | Open the chosen source in the indicated workspace. |
| Image library | Remove from library, Restore listing | Hide or restore the listing. Keep the file. |
| Image library | Delete image only, Cancel, confirmation | Recheck the selected file. Confirmation permanently deletes that image only. Cancel leaves everything intact. Reports, maps and exported files remain. |
| Individual tools | Inspect existing records, Inspect deleted records | Show ordinary directory records or records marked deleted. Use File explorer for normal copying and Deleted-file recovery for the guided search. |
| Individual tools | Search by signature, Pause search, Resume search, Review saved search | Identify files by content. Pause and continue a scan, or view the existing results. Names may be missing. |
| Individual tools | PhotoRec whole image or FAT16 free space, Stop search, Restart search | Scan all readable bytes or only space marked free on a FAT16 volume. Restart repeats a stopped PhotoRec search. |
| Individual tools | Find lost FAT16 partition | Look for a missing volume using an older Windows disk format. Inspect files without changing the partition table. |
| Individual tools | TSK + Unearth, Optional Unearth recovery settings | Search Linux ext4 metadata. A reference name, size and digest can help identify a known file. Review inspection results before export. |
| Individual tools | Path, Type, search, sort, view, size and date, reset, thumbnails, page arrows, select listed files, clear | Change the displayed matches or selection. |
| Individual tools | Save search, Load, Delete | Manage the older saved search filters. Use Save results on Deleted-file recovery for a complete result list. |
| Individual tools | Preview contents, Hex and ASCII, Hex viewer, Go to byte, previous or next sector, close | Inspect image or candidate data. No export. |
| Individual tools | Choose destination, Change folder, Start recovery | Review a destination and explicitly export selected findings. |
| Image details | Verify saved checksum, Retry indexing | Recheck the stored data or rebuild an interrupted image index. |
| Image details | Stop at checkpoint | Interrupt the active imaging job and retain its partial data. Use Resume in Transfers for a managed image. |
| Image details | Retry recovery chain | Retry the recovery step of an existing completed image after a failed handoff. This does not start a second imaging pass. |
| Image details | Tags, properties and coverage | Review the image, its partitions and related jobs, or update searchable tags. |
| Archive destination | Up, Back, Forward, filter, Icons, split view, swap, create folder, Use this folder | Navigate, compare or create folders. Select the destination and return to the pending archive selection. Creating a folder by itself leaves the parent selected. |
| Archive unavailable | Close, Try again | Dismiss feedback or reload the archive after a failed start. |
| Archive queue | Move first, Move last, Pause, Cancel, Restart scan | Reorder a waiting job. Pause retains progress. Cancel asks for confirmation. Restart scan asks for a new folder for the retry. |
| Historical import | Stop and keep files, Stop automatic continuation | Interrupt a managed import or stop the pending automatic retry for this job only. |
| Archive reports | View report, JSON, CSV, TEXT, Open recovery folder | Read a job record, download the selected report or open the recovered files from the completed job. |
| Archive reports | Search, clear, history filters, mark shown as read, return to image, close report | Review records and update read state. No media deletion. |

## Audit evidence

[Additional three-mode checks](evidence/run23hr5/legacy-browser.txt) · [Browser and focused test record](evidence/run23hr5/corrective-browser.txt) · [32 requirements and package checks](R5_ACCEPTANCE.md) · [Current journeys](evidence/run23hr5/server-journeys.txt)

Each row below passed for C, D+ and Combined on generated media. The tests check effects, such as which file was published, which view remained open or which action was refused. A check of a dialog that ends in Cancel proves cancellation only.

| Workflow | What was exercised |
| --- | --- |
| [Drive controls](../tests/lab_r5_drive_actions.py) | Both recovery shortcuts, three cancel paths, labels, block and unblock, release and reopen, service failure and repair, report and diagnostic downloads. Standard USB enable and disable apply to D+ and Combined. Provider filters apply to Combined. Disposable folder permissions removed and restored. |
| [Explorer](../tests/lab_r5_explorer.py) | Image preview, return, copy, check output bytes, destination navigation, creation, explicit default, Scan pools, Create and use destination, Done, save and reopen a shortcut, forget it and verify its folder remains. Keep folders on and off, cancel folder creation, collapse and reopen the mobile tree. |
| [Managed transfers](../tests/lab_23hr_browser.py) | Automatic inventory without provisioning, reconnect, selected copy, GNU imaging, blank folder, disconnected browsing, Back and reload, history removal and Undo. The **Image first, then recover** confirmation produced an exact disk image and a separate recovered text file matching the deleted original. Separate queue and revoke journeys exercise Move first, Pause, Resume, Stop, interrupted partial reuse, refusal to publish after revocation and no automatic restart of a revoked job. Deletion checks keep adjacent recovered files and maps. |
| [Recovery](../tests/lab_r5_recovery.py) and [additional controls](../tests/lab_r5_controls.py) | Slow startup, Fast and Advanced, source selection, manual submission, method explanations, stop and resume, filter, selection, preview, paging, recent sessions, saved results, reload, destination navigation, folder creation, recovery and conflicting output. Checked the page stays on recovery. |
| [Checkpoint and chain](../tests/lab_r5_legacy.py) | Stop while a reader is active. Force one failed handoff after imaging, click Retry recovery chain, check one recovery job and compare the recovered bytes. |
| [Prior jobs and reports](../tests/lab_r5_legacy.py) | Open a related recovery report and its output folder. Test both queue directions, cancel dismissal and confirmation, pause, restart and three report downloads over HTTPS. On a seeded historical import, interrupt the job, turn off automatic continuation and close its report. |
| [Archive controls](../tests/lab_r5_legacy.py) | Register a raw image, change sector size, search by tag, refresh and filter, reopen, switch theme in both places, reload, follow both shortcuts, dismiss a startup error and try again. |
| [Saved image searches](../tests/lab_r5_legacy.py) | Pause and resume a signature search. Page through 501 matches, switch views, inspect thumbnails, preview a picture and reopen the search. Use the folder picker, split view, schedule and clear a time, then compare the exported files. |
| [Manual recovery](../tests/lab_r5_legacy.py) | Open a lost FAT16 volume, browse its folder, stop and restart PhotoRec, search free space, submit an ext4 reference and export the exact deleted text. |
| [Archive](../tests/lab_r5_archive.py) | Image and file hex, sector navigation, tags after reload, layout, path and type, sorting, views, filters, saved search, select and clear, search deleted records, checksum and retry indexing. The report follow-up used the archive history URL, exercised all job filters, search and clear, notifications, report, close and return to the image. Ordinary Transfers uses the managed page. |
| [Performance](../deployment/truenas/capture.py) | Browser checks with a simulated host controller. CPU topology, explicit resize, stale-plan and memory protections are also checked in [resource tests](../tests/test_r5_resources.py). |
| [Native tools](../tests/lab_r5_packaged.py) | Generated FAT16, missing partition and deleted ext4 file fixtures. Correct mode selection, availability, combined evidence, reopened result and exact PNG export checked inside the packaged Linux runtime. |

The manual browser run connected test fixtures to local command-line tools. It checked the request made for each method and the messages for an inappropriate filesystem or an intact partition table. The separate installed test exercises the packaged worker restrictions. A scheduled pause in the browser lab allows Stop and Resume to run against an active search. For retry indexing, the fixture puts the disposable catalog into the interrupted state, then checks the reindexed image digest.

### Additional acceptance checks

* [Drive actions](../tests/lab_r5_drive_actions.py) with `--live` covers the default engine, retry count, start time, override and cancellation. Fast and Advanced both progress from Connected drives to preview and byte-checked recovery. Combined uses each provider separately.
* [Recovery](../tests/lab_r5_recovery.py) checks selection review, filter save, change, reload, delete, manual method fields, exact source offsets and next and previous sectors. [Reference-assisted recovery](../tests/lab_r5_legacy.py) also checks the actual submitted settings and resulting file.
* [Image handoff](../tests/lab_23hr_browser.py) with `--r3-only --chain --retry-chain` injects a startup error. The retry leaves the image timestamp and bytes intact. The separate `--offline-chain` test closes Chromium before releasing the image writer and checks the recovered bytes before reopening.
* [Controller form](../deployment/truenas/capture.py) previews and resets the topology, changes the memory and socket values and inspects the exact submitted before and after values. D+ omits the dedicated card VM.

### Coverage boundary

The table records managed workflows and the actions exercised in each one. The two previously identified gaps, Stop at checkpoint and Retry recovery chain, were exercised in all three modes using a controlled pause and an injected failure. An actual USB controller reset or failing disk was not induced. The browser test drives the UI against generated sources and local native tools. The packaged test separately checks the installed worker. A successful export from a generated volume does not predict recoverability on a damaged one.

The original source comparison and original sample Resume inside the hidden demo section are outside managed TrueNAS. In C, D+ and Combined use **Transfers** for Resume. Desktop and sample setup controls are outside this run.

### Additional acceptance cases

- [Library removal and deletion](../tests/lab_r5_listing.py) uses a generated image, a second image, a partial, a recovery map and recovered output. After restore and cancellation, changing just one byte blocks deletion. Restoring those bytes allows the requested deletion. All four neighboring files remained unchanged.
- [Sort and profiles](../tests/lab_r5_sort_profiles.py) checks name, size and type ordering and verifies the four presets and Custom fields. The separate controller test checks submission.
- [Dashboard](../tests/lab_r5_dashboard.py) checks all three tiles, storage and report links while the worker runs. [Mobile navigation](../tests/lab_r5_mobile.py) checks both menus, Escape, File explorer and the top transfer link. Holding the first server response also tests focus on an open menu link and after Escape.
- [Historical archive rows](../tests/lab_r5_prior_image.py) verify a partial resume with no sample picker, a different drive, a revoked grant, a cancelled retry and a separate output. For a current USB image, open **Transfers** and choose **Resume** on the original job. Keep its partial file and map in place. **Retry in new folder** creates a separate job.
- [Current acceptance record](R5_ACCEPTANCE.md) lists the tested outcomes and the boundaries of the generated media tests.
