# Run 23H-R2 in pictures

[Setup instructions](../../TRUENAS.md) · [Repair register](../../RUN_23H_R2.md) · [Repository](../../../README.md)

[Reinstall menu for C](setup-C.png) · [Reinstall menu for D+](setup-D.png). These two views show installer output from simulated TrueNAS configurations after app removal.

## Installed software

These pages were captured in a fresh browser connected to the software from the [setup package](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52991785827/artifacts/18340134740). C used a virtual USB controller. D+ used a container and emulated devices. The repeated letters in source names are generated drive labels.

| Screen | Dedicated card | Standard USB |
| --- | --- | --- |
| Connected drive | [C desktop](C-browser-1280.png) · [C phone](C-browser-390.png) | [D+ desktop](D-browser-1280.png) · [D+ phone](D-browser-390.png) |
| Concurrent jobs | [C transfers](C-transfer-1280.png) | [D+ transfers](D-transfer-1280.png) |
| Saved image | [C desktop](C-library-1280.png) · [C phone](C-library-390.png) | [D+ desktop](D-library-1280.png) · [D+ phone](D-library-390.png) |

## Guided workflow

These captures show the running web app in Chromium with a generated hybrid ISO, simulated USB transport and a simulated TrueNAS inventory. The app wrote disposable files to actual temporary folders. Trial is a test destination. The [connection screen](reconnecting.png) uses controlled service responses.

| Task | Dedicated card | Standard USB |
| --- | --- | --- |
| Dashboard | [C](C-dashboard.png) | [D+](D-dashboard.png) |
| Connected drives | [C](C-drives.png) | [D+](D-drives.png) |
| Explorer inside a hybrid USB volume | [C](C-hybrid-drive.png) | [D+](D-hybrid-drive.png) |
| Choose Trial before copying | [C](C-copy.png) | [D+](D-copy.png) |
| Current file and overall progress | [C](C-copying.png) | [D+](D-copying.png) |
| Completed copy | [C](C-verified.png) | [D+](D-verified.png) |
| Reconnect Trial or set up a new pool | [C](C-reconnect.png) | [D+](D-reconnect.png) |
| Connected storage in Settings | [C](C-settings.png) | [D+](D-settings.png) |
| Choose a default folder | [C](C-destination.png) | [D+](D-destination.png) |
| Disk imaging | [C](C-imaging.png) | [D+](D-imaging.png) |
| Engine and image destination | [C](C-image-settings.png) | [D+](D-image-settings.png) |
| Image library | [C](C-library.png) | [D+](D-library.png) |
| Preview from the saved image with USB disconnected | [C](C-hybrid-image.png) | [D+](D-hybrid-image.png) |
| Review one image for permanent deletion | [C](C-delete-image-only.png) | [D+](D-delete-image-only.png) |
| Deleted-file recovery | [C](C-recovery.png) | [D+](D-recovery.png) |
| Reports | [C](C-reports.png) | [D+](D-reports.png) |
| Performance | [C](C-limits.png) | [D+](D-limits.png) |
| Diagnostics | [C](C-diagnostics.png) | [D+](D-diagnostics.png) |
| Setup guide | [C](C-guide.png) | [D+](D-guide.png) |
| Tablet transfer | [C](C-tablet.png) | [D+](D-tablet.png) |
| Phone file explorer | [C](C-mobile-files.png) | [D+](D-mobile-files.png) |
| Phone destination window | [C](C-mobile-copy.png) | [D+](D-mobile-copy.png) |
| Phone progress | [C](C-mobile-transfer.png) | [D+](D-mobile-transfer.png) |
| Phone image browser | [C](C-mobile-image.png) | [D+](D-mobile-image.png) |

![Review the copy destination](C-copy.png)

![Check the item and both progress bars](D-copying.png)

![Remove only the selected image](C-delete-image-only.png)
