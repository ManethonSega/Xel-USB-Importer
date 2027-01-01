# Xel on TrueNAS 25.10 | Run 23H-R5

Choose a view to open the full screenshot. Chromium used disposable images, folders and browser state. Performance views use a simulated controller. Values illustrate the controls and do not describe your server.

| USB method | File explorer | Storage | Deleted-file recovery | Performance | Mobile |
| --- | --- | --- | --- | --- | --- |
| C | [Copy from image](C-explorer.png) | [Open destination](C-destination.png) | [Reopen results](C-recovery.png) | [App and server](C-resources.png) | [Phone](C-phone.png) |
| D+ | [Copy from image](D-explorer.png) | [Open destination](D-destination.png) | [Reopen results](D-recovery.png) | [App and server](D-resources.png) | [Phone](D-phone.png) |
| Combined | [Copy from image](Combined-explorer.png) | [Open destination](Combined-destination.png) | [Reopen results](Combined-recovery.png) | [App and server](Combined-resources.png) | [Phone](Combined-phone.png) |

## Image library in dark mode

Both theme buttons offer **Light mode** after reloading the image. Select the image or use either theme button without changing the current recovery selection.

[C](C-library-dark.png) · [D+](D-library-dark.png) · [Combined](Combined-library-dark.png)

## Included in the corrected download

This is section 5 of **Open me first.html** opened directly from the [checked R5 package](../../RUN_23H_R5.md). The accompanying **TRUENAS.md** includes the method table and update instructions.

![Browser view of the R5 instructions for copying, recovering and reopening results](R5-guide.png)

## Installed package on isolated hardware

These earlier R5 views came from the original build in the [C and Combined boot test](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53125848580/job/164514543634) and the [D+ installation test](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53125848580/job/164514543744). The drives and addresses belong to the virtual lab.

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

![C with a VM allocation preview](C-resources.png)

[Run record](../../RUN_23H_R5.md) · [Setup](../../TRUENAS.md) · [Resume an image](../run23hr4/README.md)
