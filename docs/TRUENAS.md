# Xel USB Importer for TrueNAS 25.10

[Download the ZIP for both updates and new installations](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52913733873/artifacts/18310112864) · [Test record](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52913733873)

Sign in to GitHub before downloading. Save the original ZIP somewhere private for the next installation. GitHub removes these downloads after a limited time. Unplug any drives from the USB expansion card during setup. Keep your normal network settings. Before changing the server, have a current TrueNAS configuration backup and access to the console in case the web connection pauses.

## Before you start

You need a TrueNAS administrator account and a private shared folder you can open from your computer. The server needs Apps storage and the dedicated USB card described under Requirements. You can leave automatic addressing (DHCP) enabled. No separate Windows installation is needed.

## Start here

1. On your computer, extract the ZIP. Copy **Xel-USB-Importer.pyz** to your private shared folder on TrueNAS. Replace the old installer file if prompted. Keep the installed Xel app and virtual machine.
2. Open **Start-Xel.txt** from the new ZIP and copy the whole line.
3. In TrueNAS, open **System → Shell**. Paste with **Shift + Insert** and press **Enter**. If prompted, type the TrueNAS administrator password and press **Enter**. The password stays invisible.

## If Xel is already installed

Enter **3** for **Update**. If asked, enter the number next to the pool where the imported files should go. Type **UPDATE** when prompted. Xel keeps your VM, certificate and database, replaces the initial browser code and signs out earlier sessions.

## If this is the first installation

Type **INSTALL**, then enter the number next to the pool where the imported files should go. Xel creates the VM and its private connection automatically. If you already have a working Xel installation and unexpectedly see this prompt, check that you opened the correct server.

## Open Xel

Wait for the private link. Open the complete link in your own browser within 30 minutes. Keep it private. If your browser shows a certificate warning, compare the SHA-256 fingerprint with the one in setup. Stop on any mismatch.

After that, open **TrueNAS → Apps → xel-usb-importer → Web UI** in the same browser. For someone else using the same installed server, use option **6** privately on the server to connect another browser. They do not need to install a second copy. Xel remembers each paired browser for 90 days. If you sign out, switch browsers or miss the first link, run the same installer line and choose **6 Show browser code**. Enter that code in Xel. You do not need to reinstall or enter your TrueNAS password in Xel.

## Which storage number should I choose?

Choose the pool where you want the copied files to live. A complete image requires at least the full size of the source disk, even if it is almost empty. Leave extra free space for other work. **0** allows browsing only. Choose **2 Add storage** later if you started without a destination.

Xel creates a separate dataset named `xel_` followed by a random identifier on the chosen pool, a hidden SMB share and a dedicated account. Choosing storage can start file sharing and enable it at boot. The folder belongs to the Xel account. Access by other accounts is separate. No drives are formatted. New destinations have no Xel quota. Existing TrueNAS quotas, free space and filesystem limits still apply. The private share where you placed the installer is separate from the import folder.

## Try a spare USB drive

1. Connect a spare drive containing copies of a few known files to the dedicated Renesas card. Look for **Read-only protection verified** on its card. If the USB service is unavailable, leave important drives disconnected. The legacy activation checkbox is unnecessary.
2. Under **Save to TrueNAS**, create a folder for the test. Choose **Browse** to check the source. Choose **Copy all files** and wait for **Verified** under **Transfers**. Every job uses a new folder. Incomplete files stay separate. A failed transfer can be started again in a new folder.
3. To copy an entire disk including unused space, choose **Create disk image**. Xel checks the saved bytes and registers the raw image in **Image library**. Wait for indexing to finish before browsing or extracting files. An unreadable sector stops this managed image job. Keep partial output separate.
4. Use **Find deleted files** to look for recoverable entries on the connected drive. **Recover deleted files** saves available entries to a new folder. For a deeper scan, use **Image library** and **Search for lost files** on the saved image. Recovery depends on which bytes survived.

[![Connected drives and performance controls using simulated data](screenshots/run23g/managed-1140.png)](screenshots/run23g/managed-390.png)

## Adjust speed, CPU or memory

Open **Performance settings** at the bottom of **Connected drives**. Select a profile or edit the numbers, then choose **Apply settings**. Check **Active now** and wait for **Active limits verified**. Xel reserves resources for the guest and shows the maximum available to the app. Lower memory after current transfers finish. This screen controls the app inside the VM. The VM's allocation in TrueNAS stays unchanged.

Concurrent transfers controls how many jobs can run together. Priority affects new jobs. A blank speed allows full speed. To test two drives, connect each to a separate port, choose two concurrent transfers and start one job per drive.

## Requirements

TrueNAS 25.10 with Apps set up, a private IPv4 address, 44 GiB of free Apps storage, 4 CPU threads, 8 GiB available for the VM and one dedicated, isolated Renesas µPD720201 USB controller (`1912:0014`). Xel checks the controller and reset path. It never creates a storage pool or requires a specific number of drives.

## If the server address changes

Leave DHCP on. Xel follows the new private IPv4 address on the same network adapter. It checks every two seconds. If the connection drops, wait for the server to reconnect and refresh the bookmark. The guest keeps running. The old numeric address may belong to another device. Do not keep using it.

The name ending in `.local` depends on TrueNAS advertising its name and your computer finding it on the local network. If the name does not open, use the current TrueNAS address with `:8765/xel/` after it and HTTPS. The locally issued certificate includes the original IP and the advertised name. A changed numeric IP can trigger an additional name warning. Check the saved fingerprint before entering any password. If you cannot verify it, stop.

A fresh TrueNAS system can have an automatic address without a saved network configuration. Setup records DHCP on the active connection before adding the private link. It checks the original connection, router and DNS settings before accepting that change. The Xel portal uses host networking to follow one adapter. It has no administrator access, and does not change your router settings.

If your Shell window closes, open it again and paste the same line. Xel checks what has already finished automatically. If you see the maintenance menu, choose **6** to display the current browser code privately.

## Maintenance

Rerun the same verified installer line. **Check and repair** can restart a stopped guest or portal. A failed switch attempts to restore the previous disks. **Return to previous version** requires an available previous version and cannot undo files already saved. Adding a new destination during an update disables manual rollback to the old configuration. **Remove application** retains the private disk files and imports. It disables the recorded share and account.

If setup stops, record just the failing step and error. Keep your Xel folders and never post a password, private link or screenshot containing one. Testing on a virtual controller does not establish read-only behavior on your physical card. Use spare test media until that is verified.
