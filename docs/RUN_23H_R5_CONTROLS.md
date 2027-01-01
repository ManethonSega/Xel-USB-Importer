# What each control does | Run 23H-R5

Applies to the managed TrueNAS app. C and Combined use a VM for the dedicated USB card. Standard USB on D+ and Combined uses the host helper. The table groups buttons with the same effect, including controls that appear only during a job. A label shown in multiple places has the effect for its own row. None of the workflows writes back to the original USB drive.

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
| Connected drives, Import files, Disk imaging | Copy all files, Create disk image, Image first, then recover | Open a destination review. The third action requests imaging followed by recovery. |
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
| File explorer, Settings | Manage storage pools, Scan pools, Done | Show or refresh pool status. Done closes the dialog in Explorer. |
| Storage pools | Set up, Reconnect | Request a private Xel area or reconnect the existing one on this pool. Allow time for the service to reconnect. |
| Storage pools | Selected, Use for new transfers, Create and use destination | Show the current choice, explicitly change the default or create and select a child. |
| Storage destinations | Import location, folder, Up, Save this destination, Forget shortcut, Create folder | Select the working path, manage shortcuts or create a subfolder. Forgetting a shortcut keeps its folder. |
| Settings | Standard USB switch, Repair USB service | Control the host helper or ask for a connection check. Dedicated card access is independent of the switch. |
| Performance | Profile, CPU, memory, transfers, priority, shared speed, Apply settings | Review and apply app limits. Blank speed is unlimited. Check whether a restart is planned. |
| Performance | VM allocation, Use current values, Resize VM and restart when idle | Inspect or reset the proposed topology without writing it. Resize explicitly schedules the displayed change after work finishes. Available only with a VM. |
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
| Unearth for ext4 | Examine supported Linux image metadata for deleted files. |
| Stop, Resume scan | Stop an active scan or export. Retain prior results and completed files. Resume scan retries an incomplete scan using its saved state. |
| Recent scans, Open saved results, result list, Open results | List unsaved or named sessions for this source. Reopen the chosen session, without starting a scan. |
| Save results, Result name, Save | Save a named snapshot for the registered image including the selection and filter. Earlier lists remain available. |
| Search, Previous, Next | Filter and page through candidate rows. Other selections persist. |
| Checkbox, Select folder, Select matches, Clear selection | Toggle one result, add matching folder contents, add matching rows across pages or deselect everything. |
| Preview, Hex view, File preview, Close preview | Inspect bytes or supported content without exporting a file. |
| Destination, Up, folder, New folder, Create folder | Browse an authorized root and show the exact path. Create folder writes a directory immediately. A typed name can also be created at recovery time. |
| Recover selected | Write selected candidates only into the reviewed location. Report progress, errors and skipped names on this page. Existing files remain in place. |

## Transfers and retained Image library tools

| Where | Control | Expected result and scope of change |
| --- | --- | --- |
| Transfers | All, Active, Scheduled, Completed, Needs attention, details | Filter or inspect jobs. |
| Transfers | Pause, Move first, Resume, Stop | Change the selected job only. Stopping a resumable image preserves its partial and map. Wait for release confirmation. |
| Transfers | Browse saved image, Image details | Open ordinary files in File explorer or open their image record in the library. |
| Transfers | Remove from history, row selection, Remove selected, Clear all history, Undo | Change the shared transfer display. Clear spans filters. Active work, output and reports stay intact. |
| Image library | Search, open image, Back to images, registration, Retry | Find an item, inspect it, return to the list or register and verify an existing image. |
| Image library | Browse and copy in File Explorer, recovery shortcut | Open the chosen source in the indicated workspace. |
| Image library | Remove from library, Restore listing | Hide or restore the listing. Keep the file. |
| Image library | Delete image only, Cancel, confirmation | Recheck the selected file. Confirmation permanently deletes that image only. Cancel leaves everything intact. Reports, maps and exported files remain. |
| Individual tools | Search for lost files, Browse image, Search by signature, Review saved search, PhotoRec, lost partition, TSK + Unearth, Pause search | Retain legacy inspection, search and checkpoint actions. Use Deleted-file recovery for the unified workflow. |
| Individual tools | Path, Type, search, sort, view, size and date, reset, thumbnails, page arrows, select listed files, clear | Change the displayed matches or selection. |
| Individual tools | Save search, Load, Delete | Manage the older saved search filters. Use Save results on Deleted-file recovery for a complete result list. |
| Individual tools | Preview contents, Hex and ASCII, Hex viewer, Go to byte, previous or next sector, close | Inspect image or candidate data. No export. |
| Individual tools | Choose destination, Change folder, Start recovery | Review a destination and explicitly export selected findings. |
| Image details | Verification tools, checksum, compare source, stop at checkpoint, retry chain, resume, tags, properties and coverage | Inspect or verify data, continue the indicated job or save tags. Comparing the original reads it again. |
| Archive reports | Search, clear, history filters, mark shown as read, return to image, close report | Review records and update read state. No media deletion. |

## Audit evidence

- [Explorer journey](../tests/lab_r5_explorer.py), [Recovery journey](../tests/lab_r5_recovery.py) and [additional controls](../tests/lab_r5_controls.py) use Chromium in all three modes. The last test uses a generated FAT16 image, one row per page and a controlled pause during a real signature scan to exercise paging, stop and resume.
- [Drive actions](../tests/lab_r5_drive_actions.py) covered both recovery shortcuts, all three confirmation dialogs with cancel, browse and close, report and diagnostics downloads, drive label, block, unblock, reopen and release in C, D+ and Combined. Combined also exercised all provider filters. Confirmed no transfer files were created.
- [Managed journeys](../tests/lab_23hr_browser.py) cover C and D+ dialogs, cancel, phone, back and reload, history, stopped jobs, image deletion and preservation of adjacent files. [Resource browser checks](../deployment/truenas/capture.py) cover all three modes with a simulated controller.
- [Additional regression cases](../tests/test_r5_audit.py) exercise interrupted reads, changed image identity, separate named snapshots and cross-window data. See the [register](RUN_23H_R5.md) for what was observed and what remains unverified.

Coverage varies by control and installation. All nested archive tools, provider-offline controls, real permission failures and device-specific dialogs do not have exhaustive per-button browser evidence. Developer sample controls and desktop-only tools are outside the managed TrueNAS workspace.
