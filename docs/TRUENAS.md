# Install Xel USB Importer on TrueNAS 25.10

[Download Xel for TrueNAS 25.10](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52860546506/artifacts/18288775667) · [Test record](RUN_23G_DHCP.md)

**One installer for every setup.** Xel creates the virtual machine and browser app automatically. If setup has already started, keep the Xel folders. Use the same steps below.

## Install

1. Leave the separate Renesas USB card empty. Keep your normal network settings, including DHCP. Have a current TrueNAS configuration backup and access to the server console in case the web connection is briefly interrupted.
2. Sign in to GitHub. Download the ZIP above and extract it on your computer.
3. Copy only **Xel-USB-Importer.pyz** to your private shared folder. Choose **Replace** if you see the same filename.
4. Open **Start-Xel.txt** from the new ZIP on your computer. Copy its entire line. Use the command from this trusted download, since each build checks its own file.
5. Sign in to TrueNAS as administrator. Open **System → Shell**, paste with **Shift + Insert** and press **Enter**. If prompted, type the administrator password and press **Enter**. Your password stays invisible.
6. When asked, type **INSTALL** and press **Enter**. Keep the window open. The installer checks what has already finished and sets up the rest. Leave your network settings alone while it works.
7. Wait for **Installation complete**. Save the private login and certificate fingerprint. Open the displayed link, choose **Open Xel USB Importer** and sign in as **xel** with the generated password. Keep the final screen private. For a certificate warning, compare the SHA-256 fingerprint with the one in setup. Stop on any mismatch.

**Use expendable test drives only.** Physical USB protection still needs testing on the target server. You can open the app without an import destination.

## Requirements

TrueNAS 25.10 with Apps set up, a private IPv4 address, 44 GiB of free Apps storage, 4 CPU threads, 8 GiB available for the VM and one dedicated, isolated Renesas µPD720201 USB controller (`1912:0014`). Xel checks the controller and reset path. It never creates a storage pool or requires a specific number of drives.

## If the server address changes

Leave DHCP on. Xel follows the new private IPv4 address on the same network adapter. It checks every two seconds. If the connection drops, wait for the server to reconnect and refresh the bookmark. The guest keeps running. The old numeric address may belong to another device. Do not keep using it.

The name ending in `.local` depends on TrueNAS advertising its name and your computer finding it on the local network. If the name does not open, use the current TrueNAS address with `:8765/xel/` after it and HTTPS. The locally issued certificate includes the original IP and the advertised name. A changed numeric IP can trigger an additional name warning. Check the saved fingerprint before entering any password. If you cannot verify it, stop.

A fresh TrueNAS system can have an automatic address without a saved network configuration. Setup records DHCP on the active connection before adding the private link. It checks the original connection, router and DNS settings before accepting that change. The Xel portal uses host networking to follow one adapter. It has no administrator access, and does not change your router settings.

If your Shell window closes, open it again and paste the same line. Xel checks what has already finished automatically. If you see the maintenance menu, choose **6** to display the original login privately.

## What you will see

These are browser captures of the actual portal with simulated connection responses. The TrueNAS administration screens and physical server are not pictured.

![Waiting for the web app](screenshots/run23g/starting-1140.png)

![Application connection verified](screenshots/run23g/ready-1140.png)

[Phone view](screenshots/run23g/ready-390.png) · [Inside Xel](screenshots/run-ui/1280-45-setup-guide.png)

## Test destination and maintenance

Rerun the same verified installer command for maintenance. No routine command or manual VM configuration is needed after a successful install.

- **Check and repair** checks the existing installation and starts a stopped guest or portal. If setup stopped partway through, rerun setup with the same package. Keep all Xel folders. Never delete a journal or reset an existing VM to get past a warning.
- **Add test destination** is optional. Only on a disposable NAS, choose an existing online pool for a new private test folder. SMB file sharing must already be running and enabled at boot. Xel creates a separate account, hidden share and dataset limited to 16 GiB for trials. Check what other shares permit ordinary SMB users to access first. A hidden share alone does not provide isolation. Use this trial only with disposable data and after checking permissions. No files are saved in the guest as a fallback.
- **Update** upgrades the earlier fixed-address version while its original address is active. It keeps its original certificate. New installs include the advertised name when available. Update uses the new verified package. Finish work, release all drives and unplug them first. Keep free space for another disk set. **Return to previous version** reopens the prior private disks, including the older job database. It cannot undo files already written to the destination. Back up current state before changing versions.
- **Remove application** removes the managed App and VM. It retains the private disk files, receipt, bridge, images and imported data. Xel disables the recorded test share and locks its account after confirming identity. Removal does not erase the retained files or allow automatic reassignment of them to another installation.

If setup stops, record just the step and error. Do not change the BIOS, format disks, disable protection, grant broad device access or edit TrueNAS system files. Installation and physical read-only testing remain separate. See [the Run 23G record](RUN_23G.md).
