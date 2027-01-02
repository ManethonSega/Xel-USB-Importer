# Xel on TrueNAS 25.10 | Run 23H-R5

Choose a view to open the full screenshot. Chromium used disposable images, folders and browser state. Performance views use a simulated controller. Values illustrate the controls and do not describe your server.

| USB method | File explorer | Storage | Deleted-file recovery | Performance | Mobile |
| --- | --- | --- | --- | --- | --- |
| C | [Copy from image](C-explorer.png) | [Open destination](C-destination.png) | [Reopen results](C-recovery.png) | [App and server](C-resources.png) | [Phone](C-phone.png) |
| D+ | [Copy from image](D-explorer.png) | [Open destination](D-destination.png) | [Reopen results](D-recovery.png) | [App and server](D-resources.png) | [Phone](D-phone.png) |
| Combined | [Copy from image](Combined-explorer.png) | [Open destination](Combined-destination.png) | [Reopen results](Combined-recovery.png) | [App and server](Combined-resources.png) | [Phone](Combined-phone.png) |

## Preview a recovered picture

These views use a generated JPEG whose first frame begins beyond the first request. **Hex view** switches to the underlying data. **Close preview** returns to the list. Choose **Clear search results** to start over on the same page. Confirming keeps saved results, recent scans and recovered files.

[C](C-preview.png) · [D+](D-preview.png) · [Combined](Combined-preview.png) · [Recovery update](../../R5_RECOVERY_FIXES.md)

![Chromium showing the test JPEG](C-preview.png)

## Review the recovery folder

These screens show the application extracted from the setup archive. The test switched between two destinations while the earlier request was still pending. The selected file went to **Archive/Right**. Its original path is unknown because the scan found a file signature.

[C](C-review.png) · [D+](D-review.png) · [Combined](Combined-review.png) · [Audit](../../R5_CHECKS.md)

![Recovery review for a saved image in Combined](Combined-review.png)

## Keep or change the default subfolder

**Selected** identifies the current pool. **Use pool root** changes where future transfers start. See the [C](C-pool.png), [D+](D-pool.png) and [Combined](Combined-pool.png) examples.

## Work continues on the server

Each dashboard was opened by a fresh Chromium process while four generated drives were imaging. The fifth job waited and then started automatically. The second column shows distinct recovery reports, including a name conflict. See the [32-item audit](../../R5_ACCEPTANCE.md) for the test boundaries.

| Method | Imaging | Recovery |
| --- | --- | --- |
| C | [Active and queued](C-live.png) | [Reports](C-jobs.png) |
| D+ | [Active and queued](D-live.png) | [Reports](D-jobs.png) |
| Combined | [Active and queued](Combined-live.png) | [Reports](Combined-jobs.png) |

![Dashboard showing four independent images and one waiting job](Combined-live.png)

[Drive actions](Combined-drives.png) · [Image options](Combined-image-settings.png) · [Blank folder](Combined-blank-image-folder.png) · [Resume check](Combined-checking-saved.png) · [Selected files](Combined-browser.png) · [Copy review](Combined-copy.png) · [Copy progress](Combined-copying.png)

## Image library in dark mode

Both theme buttons offer **Light mode** after reloading the image. Select the image or use either theme button without changing the current recovery selection.

[C](C-library-dark.png) · [D+](D-library-dark.png) · [Combined](Combined-library-dark.png)

## Included in the corrected download

This is section 6 of **Open me first.html** opened directly from the [checked R5 package](../../R5_ACCEPTANCE.md). The accompanying **TRUENAS.md** includes the method table and update instructions.

![Browser view of the R5 instructions for leaving jobs running on TrueNAS](R5-guide.png)

## Installed package on isolated hardware

These views came from the 2 January R5 package in the [C and Combined boot test](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53214758064/job/164794056444) and the [D+ installation test](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53214758064/job/164794056494). The drives and addresses belong to the virtual lab.

| Source | Desktop | Phone |
| --- | --- | --- |
| C | [Browse a protected drive](C-browser-1280.png) | [Browse on phone](C-browser-390.png) |
| D+ | [Browse a protected drive](D-browser-1280.png) | [Browse on phone](D-browser-390.png) |
| Combined | [See both providers](Combined-sources-1280.png) | [Drives on phone](Combined-sources-390.png) |

## Open a saved image

Select an image in the tree. Open its folders, select files and choose **Copy to…**.

![C with one file selected inside the saved image](C-explorer.png)

## Check a destination

Open a folder in the tree. Only **Use for new transfers** changes the default.

![D+ destination showing a file and a folder](D-destination.png)

## Return to a saved scan

The selection and filter return with the results. Create a folder or leave the name blank. Check the path at the bottom before recovering.

![Combined with one PDF selected after reopening saved results](Combined-recovery.png)

## Check CPU and memory

The left side sets app limits. On C and Combined, expand **VM allocation** to see how the dedicated card VM is configured. Standalone D+ has no VM.

![C with the shared Performance controls](C-resources.png)

[Run record](../../R5_ACCEPTANCE.md) · [Setup](../../TRUENAS.md) · [Resume an image](../run23hr4/README.md)
