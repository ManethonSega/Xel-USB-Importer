# Xel USB Importer on TrueNAS 25.10

## Run 23H-R6 recovery and imaging

Use **Deleted-file recovery** with a saved image or connected drive. Fast looks for filesystem records. Advanced adds compatible signature and lost volume searches. Under **Methods and scan details**, select a single method to check its findings. Free space requires readable allocation records. A signature can belong to an existing file. Generated names indicate missing name evidence.

Use **Save results** on an image before clearing the current view. Keep the image and private Xel state together. Use **Open saved results** to return. Clear results requires confirmation and leaves named lists and exported files alone. Use **Preview** for photos and **Hex view** for bytes.

For new images Xel offers Xel reader, GNU ddrescue and Unearth. Use the original job to resume with its recorded engine. Xel verifies Unearth output in segments and records unreadable sectors. Keep the partial, job state and map files. A nonzero missing-byte count means the image contains gaps.

A continuous PhotoRec scan can need extra private space as large as the source, plus recovered candidates. Check method warnings about incomplete coverage, especially if private storage fills up. The full qualification record is in [the R6 register](https://github.com/ManethonSega/Xel-USB-Importer/blob/main/docs/RUN_23H_R6.md).

## Start here

This R6 update overlaps reading, writing and verification for file copies and recovery exports. Keep your preferred performance settings. Extra CPUs can help with verification, but the drive or the destination can still set the speed. If Xel is reconnecting, check the portal logs for the adapter state before changing VM settings. The portal waits for the configured private adapter to return.

**Run 23H-R6** keeps interrupted images. Leave existing drives in their original ports, keep the same USB method and keep the original destination. If the image is already interrupted, leave it in Transfers. Pause other active transfers or let them finish. Update with option **3** and **UPDATE**. Never rename the hidden partial or delete its folder.

Open **Transfers → All**. Find the original job by its destination. Allow an interrupted job to reconnect, or click **Resume** on that entry. A paused or stopped job needs an explicit Resume. If you cleared its history, look in **History and reports**. Select the same source and destination by using the existing job, without starting a new image. A temporary drop in speed while checking saved data is expected. The Xel reader compares the saved prefix to the drive before appending. GNU ddrescue uses its original map. Keep both the partial image and app state. Missing data, changed media or a missing original job cannot be reconstructed by setup.

**Combined** supports the expansion card and standard USB ports together. The host app writes directly to your selected Xel storage. A private VM reads the dedicated card. The standard USB switch in Settings affects only standard ports. Standalone C uses SMB 3.1.1 and follows server encryption policy. This permits unencrypted SMB on the private bridge if the server allows it. Server-wide settings stay unchanged.

**If you saw “Only stopped Xel guests can change versions” or “No complete managed installation”**, keep your VM, startup entry, shares, accounts and both storage folders. Finish transfers. Use this installer and choose **6** then **REINSTALL**. It checks recorded disks before switching and keeps surviving data. If a VM will not stop, leave it in place, let it shut down normally and retry. Setup never force-stops it.

**To use both sets of ports**, update with **3** and **UPDATE** first if you have the old version. Run the same command again. Choose **7**, type **Combined**, then **SWITCH**. Allow Xel to restart. Open **Connected drives** and choose **All**, **Card** or **Standard USB**. The private network can pause briefly during setup. To return to a single method, use 7 again and enter C or D+.

**For images**, leave **New image folder** empty to use the exact directory shown in the preview. If disk.img, disk.map or an unfinished image is already there, choose another folder or enter a new name. **Transfers** lets you remove a row, remove selected rows or clear shared history across all filters. Undo restores those rows. This never deletes files, images, reports or device history. If release is unconfirmed, check Connected drives before unplugging.

Use the same **Xel-USB-Importer-TrueNAS-25.10-Setup.zip** for an update or a fresh installation. Keep a private copy for later. You need a TrueNAS administrator account, an Apps pool and a shared folder you can open from your computer. Leave automatic network addressing (DHCP) enabled if you use it.

**Who can use Xel?** Anyone who can reach the Xel address can read connected files, start jobs, choose pools, create Xel storage, change settings and permanently delete a saved image. Use a trusted private network. Keep the address off the public internet. TrueNAS still requires administrator access to run the installer.

1. Finish any running transfers. Keep your original drives disconnected during installation. Back up the TrueNAS configuration.
2. On your computer, open the ZIP and choose **Extract all**. Copy **Xel-USB-Importer.pyz** to your private TrueNAS share. Replace the old installer file there if needed. Keep your app, virtual machine, images and storage.
3. Open **Open me first.html** from that same ZIP. Click **Copy setup command**. If your browser cannot copy, open **Start-Xel.txt** and copy the whole line.
4. Sign in to TrueNAS. In the left menu choose **System**, then **Shell**. Paste with **Shift + Insert** and press **Enter**. If asked, type your TrueNAS administrator password and press **Enter**. The password stays invisible.

## Reinstall after removing an app or VM

Run the command above. Choose **6, Clean reinstall and keep my data**. Read the detected locations. If the correct import dataset is present, type **REINSTALL**. Setup keeps your method. C recreates a missing VM from retained state. D+ uses its saved database and direct dataset mount. Leave existing shares, startup entries and private folders in place. Reinstall cannot recover files you have already deleted. If a location is offline, bring its original pool or dataset online. Do not create a replacement folder with the same name.

[View the C reinstall menu](screenshots/run23hr/setup-C.png) · [View the D+ reinstall menu](screenshots/run23hr/setup-D.png)

**If the previous setup said another installer was running**, use the new ZIP and its matching command. Close any other active setup first. Keep the existing Xel startup entry. **If Check and repair said the VM was missing**, choose **6**. Setup can rebuild the VM from the private state disk. If the private state itself is missing, keep all remaining folders and restore the missing state from backup. If only a destination is offline, you can still browse connected drives. Choose **1** after the original storage is online.

## Update a working installation

Choose **3** for **Update**, then type **UPDATE** when asked. Setup detects the installed method. If you already have storage, the existing destination stays selected. Leave the existing app installed. After setup finishes, open **Apps → Xel USB Importer → Web UI**.

## Xel, install on a new server

1. Choose **C** for the separate Renesas USB card, **D+** for standard USB ports or **Combined** for both. C sets up its own virtual machine. D+ runs as a custom app. Neither requires Windows.
2. Follow the prompts for **INSTALL** and storage. Choose the number beside the pool you want to use, or **0** to browse first. Setup uses a dedicated file account and a separate dataset. C creates a private SMB share. D+ reads the dataset directly and preserves existing shares. It never formats disks.
3. Open **Apps → Xel USB Importer → Web UI**. For a certificate warning, compare the SHA-256 fingerprint with the one printed by setup before trusting the page. Bookmark the local name shown by setup so changes to the server address are easier to handle.

## Use Xel

- Choose **File explorer → Manage storage pools** or **Settings → Storage pools**. Xel checks TrueNAS every few seconds. For a pool already added with option 2, choose **Reconnect** if needed. For a new pool, choose **Set up**. This creates a private Xel area only on the chosen pool. Xel may restart after active work finishes. Select **Use for new transfers** when the location shows read and write access. Option 2 remains available.
- Open **File explorer** and select a drive or image. Open folders, preview content and select files. For an entire drive use **Connected drives → Copy all files**. In the copy window select the destination and navigate to the folder. Enter a new folder name if needed. Review the path and choose **Start copying**. Cancel creates nothing. Current jobs keep their destinations.
- For a healthy drive, **Xel reader** reads in order. **GNU ddrescue** prioritizes readable regions and revisits difficult areas. Choose either under **Connected drives → Create disk image**. Keep the drive connected until verification finishes. **Transfers** shows the stage, rate, progress, destination and read errors. A verified file can still have gaps where sectors were unreadable.
- Choose a saved image in File explorer, or select **Browse and copy in File Explorer** in Image library. The drive can stay disconnected. **Remove from library** keeps the file. Use **Restore listing** to bring it back. **Delete image only** checks the selected file against its checksum and removes that file permanently. Check the displayed name, path and size. Recovered files, reports, maps and neighboring files stay in place. Large files can take time to check and snapshots can retain space.
- In **File explorer**, open any authorized destination to see its contents. **New folder** creates a folder here. **Use for new transfers** changes the default. Opening a folder leaves the default alone.
- In **Deleted-file recovery**, choose a protected USB drive or an image. Use **Fast recovery** for deleted names or **Advanced recovery** for all compatible searches. Select **Start scan**. Check **Methods and scan details** for progress and skipped tools. Filter and preview the results. Choose a folder or create one here, check the path and click **Recover selected**.
- For an image use **Save results → Save**. Keep the original image in place. Choose it again, click **Open saved results**, select a list and choose **Open results**. A list can be reopened without rescanning. Keep space for search data in Xel’s private state. A deleted name alone does not establish that the contents can be recovered.
- Under **Settings → Performance**, compare **App limits** with **Live resources**. C and Combined also have **VM allocation** for a separate resize. Check the topology and restart preview. **Use current values** resets the form. Standalone D+ has no VM. Check the active values after applying a change. A pending setting has yet to take effect. Larger settings can restart Xel. **Settings** also lets D+ owners turn USB access off and on.
- For disconnected USB service, click **Repair USB service** in Settings. If the service stays offline, open setup and choose **1**. Choose **4** to return to a retained previous version where available. **5** removes the application. Do not select it for an update.

## Which search should I use?

| Control | What Xel does |
| --- | --- |
| Fast recovery | Checks the filesystem for deleted records. Names and folders may survive. Preview a file before relying on its contents. |
| Advanced recovery | Checks the available methods for the selected source. Open **Methods and scan details** to see what ran and why another method was skipped. |
| File signature | Looks for familiar file headers and endings. Original names may be missing. The file may still exist on the source. |
| PhotoRec, whole image | Searches for recognizable supported file contents even when the directory is lost. |
| PhotoRec, FAT16 free space | Looks in unused clusters on a compatible FAT16 volume. This can reduce duplicates of existing files. |
| Find lost FAT16 partition | Checks a saved image for a missing FAT16 volume, including gaps beside readable partitions. FAT16 is an older filesystem used on some small drives and cards. This leaves the partition table untouched. |
| TSK and Unearth | Checks a saved Linux ext4 image for deleted files and compares findings with existing paths. |
| Hex viewer | Shows raw bytes for inspection. It does not write or recover files. |

Keep your original image and any incomplete jobs. The native tools use a private temporary area for each search window. They cannot read arbitrary files from the NAS. Review partial results and tool errors before assuming a search found everything. A saved list needs the matching original image. Clearing transfer history leaves the files intact.

## Current development build

Check the [Run 23H-R6 delivery record](https://github.com/ManethonSega/Xel-USB-Importer/blob/main/docs/RUN_23H_R6.md) before using this build. The installer adds a local startup entry for the Xel resource controller and the D+ USB helper. Removal deletes that entry. Choose **7** in setup to switch between C, D+ and Combined. Finish or pause transfers first. The switch copies private Xel state and reuses the same import folder. The old VM is kept stopped when changing to D+. Switching back needs the dedicated card. Retain all original files and partial output. This switch has not been validated on a real NAS. No physical hardware qualification has been performed.

## If you get stuck

| What you see | What to do |
| --- | --- |
| The command asks for the new installer | Copy the extracted .pyz file into the shared folder, then copy the entire line from the same ZIP. |
| You see the setup menu | Choose 3 for a working installation or [6 for a partially removed one](screenshots/run23hr/setup-C.png). On first installation you will see [C](screenshots/run23h/setup-C.png) or [D+](screenshots/run23h/setup-D.png) prompts. |
| The address changed | Open Apps, select Xel and click Web UI again. You can also use the current server address followed by port 8765 and /xel/. Keep HTTPS. |
| A drive shows no readable folders | Check the message beside the volume. A drive can have unreadable partitions and still allow a whole-disk image. Keep the original unchanged. |
| A saved image says Indexing | Keep the image. Xel reads the old file in the background. Reopen Image library and use Retry if an error is shown. |
| A job says Waiting for the original drive | Reconnect the matching source. Xel checks existing output before continuing. |
| The requested CPU or RAM is pending | Let active jobs finish. The server may restart Xel. The active values show what actually took effect. |


## R6 server jobs

Use **Settings → Performance → Concurrent transfers** to set four or more slots. Start each image from **Connected drives**, one per drive and destination folder. You can also mix imaging, scanning and selected recovery on independent sources. A job waiting for a slot starts automatically. Leave the USB sources attached and TrueNAS, Xel and storage online.

When all jobs appear under **Dashboard → Jobs on TrueNAS**, you can disconnect the browser or shut down the client computer. Return through the TrueNAS Web UI. Use **View transfer** for images and **View results** for searches and recovery reports. If a submission loses its reply, check the dashboard before starting again. A server shutdown is a separate interruption. Preserve partial files and use Resume where offered.

Open **Deleted-file recovery** and use the six category filters to narrow results. A generated name means the original path was unavailable. A file signature alone cannot establish deletion or integrity. Search results stay on the server. Select **Recover selected** explicitly to export. The dashboard lists each export separately. **Settings → Transfer defaults** controls the schedule, reader and retries for new jobs.

## Keep and resume recovery work

* **Saved filters** remembers a search within a result list. **Save results** preserves a separate named list linked to the image. Keep the image and the Xel database. Removing a filter leaves the findings intact.
* Use **Review selected paths** to check selections across filters and pages. Recovering a selection from an incomplete search leaves the scan available to resume. Check which methods failed or were skipped in **Methods and scan details**. Restore access to the original source before resuming.
* **Inspect source sectors** reads the sector containing a byte position. For a saved ext4 image, the manual **Unearth** option accepts known file references. Review any unverified content separately.
* **Image first, then recover** starts a search and automatic export from filesystem records. Use **Create disk image** if you want to choose individual files first. If recovery could not start after imaging, open **Transfers** and choose **Retry recovery from saved image**. Xel reuses the saved image.
* If an export stops, reconnect the original source and destination and retry the remaining items. Keep partial files and maps where they are. A new search can produce different names or findings.
