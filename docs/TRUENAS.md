# Xel USB Importer on TrueNAS 25.10

## Start here

Use the same **Xel-USB-Importer-TrueNAS-25.10-Setup.zip** for an update or a fresh installation. Keep a private copy for later. You need a TrueNAS administrator account, an Apps pool and a shared folder you can open from your computer. Leave automatic network addressing (DHCP) enabled if you use it.

**Who can use Xel?** Anyone who can reach the Xel address can read connected files, start jobs and change Xel settings. Use a trusted private network. Keep the address off the public internet. TrueNAS still requires administrator access to run the installer.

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

1. Choose **C** for the separate Renesas USB card or **D+** for standard USB ports. C sets up its own virtual machine. D+ runs as a custom app. Neither requires Windows.
2. Follow the prompts for **INSTALL** and storage. Choose the number beside the pool you want to use, or **0** to browse first. Setup creates a separate folder, a private SMB share and a file-sharing account for either method. D+ reads the dataset directly. It never formats disks.
3. Open **Apps → Xel USB Importer → Web UI**. For a certificate warning, compare the SHA-256 fingerprint with the one printed by setup before trusting the page. Bookmark the local name shown by setup so changes to the server address are easier to handle.

## Use Xel

- Use **Connected drives → Browse** to open a folder. Select files or use **Copy all files**. Choose the destination under **Storage destinations**. Use **Settings → Choose a destination** to open a folder, then **Save this destination** to keep a shortcut. Choose **2** in setup to add another pool. Select the location in **Settings → Storage destinations**. To add a folder on that dataset, enter its name and choose **Create and use destination**. Current transfers keep their original folder.
- Choose **Xel reader** or **GNU ddrescue** under Transfers. **Create disk image** saves a raw copy of the drive. Watch **Transfers** for copy and verification progress. Keep the drive connected until work finishes. Open **Image library** to browse a verified image later, even without the drive. Previously saved images may need a one-time index.
- **Find deleted files** lists candidates. Recover them to another folder. A deleted name alone does not establish that the contents can be recovered.
- Under **Performance**, check the active values after applying a change. A pending setting has yet to take effect. Larger settings can restart Xel. **Settings** also lets D+ owners turn USB access off and on.
- For disconnected USB service, click **Repair USB service** in Settings. If the service stays offline, open setup and choose **1**. Choose **4** to return to a retained previous version where available. **5** removes the application. Do not select it for an update.

## Current development build

Check the [Run 23H-R delivery record](RUN_23H_R.md) before using this build. The installer adds a local startup entry for the Xel resource controller and the D+ USB helper. Removal deletes that entry. Choose **7** in setup to switch between C and D+. Finish or pause transfers first. The switch copies private Xel state and reuses the same import folder. The old VM is kept stopped when changing to D+. Switching back needs the dedicated card. Retain all original files and partial output. This switch has not been validated on a real NAS. No physical hardware qualification has been performed.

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
