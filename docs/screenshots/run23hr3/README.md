# Xel on TrueNAS 25.10

[Setup and recovery](../../TRUENAS.md) · [Test record](../../RUN_23H_R3.md) · [Back to the project](../../../README.md)

## Choose a source

In **Combined**, open **Connected drives**. **All** shows both readers. Select **Card** or **Standard USB** to show just those drives. Each drive lists the source and port. The installed screens below use generated USB disks on a hosted test system.

[![Combined drive list with both providers](Combined-sources-1280.png)](Combined-sources-1280.png)

[Combined on a phone](Combined-sources-390.png)

| Installed view | Card (C) | Standard USB (D+) |
| --- | --- | --- |
| Browse the original | [Desktop](C-browser-1280.png) · [Phone](C-browser-390.png) | [Desktop](D-browser-1280.png) · [Phone](D-browser-390.png) |
| Track an image job | [Transfer](C-transfer-1280.png) | [Transfer](D-transfer-1280.png) |
| Browse the saved image | [Desktop](C-library-1280.png) · [Phone](C-library-390.png) | [Desktop](D-library-1280.png) · [Phone](D-library-390.png) |

## Pick a destination

The following browser captures use a local test instance with a generated hybrid disk and simulated storage inventory. Click a picture for the full view.

[![Reconnect an existing Trial location](C-reconnect.png)](C-reconnect.png)

For a normal import, choose a folder and review the destination before starting. During the copy, the active file and full output path appear on the transfer card.

[![Copy to a selected destination](D-copy.png)](D-copying.png)

## Create an image in the current folder

Leave **New image folder (optional)** blank. Check the preview and start imaging. Choose a different folder if it already contains a disk image you want to keep.

[![Using the current folder in Trial](C-blank-image-folder.png)](C-blank-image-folder.png)

## Stop work and clear history

[Confirmed drive release](C-stopped-confirmed.png) · [Release still being checked](C-stopped-unconfirmed.png)

Choose **Remove from history** on a row, **Remove selected**, or **Clear all history**. This changes the shared list across browsers. Use **Undo** to restore the removed rows. Check **Connected drives** for unresolved release warnings.

[![Empty history with Undo](C-history-cleared.png)](C-history-cleared.png)

## Delete only an image

Use the separate **Delete image only** action in the image library. Check the path before confirming. Recovered files and reports stay in place.

[![Check which image will be deleted](C-delete-image-only.png)](C-delete-image-only.png)
