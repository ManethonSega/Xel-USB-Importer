# Install Xel USB Importer on TrueNAS 25.10

**Development build for a test server. Keep original drives disconnected.** You install Xel once on TrueNAS. Xel sets up a small Linux virtual machine and the TrueNAS App that opens it. Use any browser on your local network. You do not need a second computer running Xel, a Linux installer, a driver disc or a docking station.

## Resume after the private connection warning

If the first DHCP installer stopped at **Checking the private network** after you typed INSTALL, keep the existing installer and all Xel folders. Leave DHCP enabled and keep the separate USB card empty.

1. Open [Resume-Xel.txt](Resume-Xel.txt) on GitHub and use **Copy raw file** at the top right of the file.
2. In TrueNAS, open **System → Shell**, paste with **Shift + Insert** and press **Enter**. Enter the administrator password if asked.
3. Type **INSTALL** when asked. Leave the window open. Save the login privately and open the name shown on screen. If you already see the maintenance menu, setup finished. Choose **6** to display the original login privately.

This one-line command works only with the [first DHCP download](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52834304999/artifacts/18277338815). It verifies the complete installer and the corrected installer code in memory. It leaves the downloaded file untouched. Keep using the resume command with that file. Do not edit network settings during setup. [Test results](RUN_23G_DHCP.md).

## Before you begin

- Leave the ports on the separate Renesas USB card empty. Keep the keyboard and any other devices on the built-in ports.
- Keep your normal network settings. Xel accepts automatic addresses (DHCP) and manually assigned private IPv4 addresses. No router reservation is needed. Use a TrueNAS 25.10 administrator account with Apps configured, 44 GiB of free Apps storage, 4 CPU threads and 8 GiB available for the VM.
- Xel looks for a single dedicated Renesas µPD720201, ID `1912:0014`. Its address and isolation group can change. They are checked each time setup runs. A shared card or reset path stops installation. This check cannot predict how the controller will behave after a restart.
- You can open Xel before choosing where to save imports. Setup never creates a pool, partitions a physical disk or requires a particular number of drives.
- Use a private test server with a current TrueNAS configuration backup and local console access. Adding a private network link commits network configuration and may interrupt access. Keep the card empty for startup, shutdown and maintenance. Hardware protection has not been demonstrated.

## Install

1. Sign in to GitHub. Download **Xel-USB-Importer-TrueNAS-25.10-test** from the [corrected main build](https://github.com/ManethonSega/Xel-USB-Importer/actions/workflows/standalone.yml) once verification has passed. Extract the ZIP.
2. Copy **Xel-USB-Importer.pyz** to your existing private shared folder. If you have the old one there, choose **Replace**. The launcher checks the contents and can also find a second download ending in `(1)` or a copy one level deeper.
3. On your computer, open **Start-Xel.txt** from the same ZIP. Copy the whole line. Only use the command from a trusted download. An old command checks for the old installer.
4. Sign in to TrueNAS. Open **System → Shell**, paste with **Shift + Insert**, then press **Enter**. Enter the TrueNAS administrator password if asked. It stays invisible as you type. The launcher verifies the file in memory before running it. The first screen waits for confirmation. [Check the matching installer record](RUN_23G_DHCP.md).
5. Check the displayed server address and card. On the observed Lenovo the card was `pci_0000_06_00_0`. Type **INSTALL** to continue. Keep the window open. The installer uses the local TrueNAS API and checks the guest and portal before enabling automatic VM startup.
6. Save the private password and certificate fingerprint shown on screen. Bookmark the displayed name, for example `https://truenas.local:8765/xel/`. The certificate is generated locally. Compare the SHA-256 fingerprint in the browser's certificate details with the one in setup. Stop on any mismatch. Never share the password or screenshots of the final installer screen.
7. Choose **Open Xel USB Importer**, sign in as **xel**, and open **Setup guide**. A successful sign-in proves that the web app responds. It says nothing about USB write protection. Do not connect any valuable drive.

## If the server address changes

Leave DHCP on. Xel follows the new private IPv4 address on the same network adapter. It checks every two seconds. If the connection drops, wait for the server to reconnect and refresh the bookmark. The guest keeps running. The old numeric address may belong to another device. Do not keep using it.

The name ending in `.local` depends on TrueNAS advertising its name and your computer finding it on the local network. If the name does not open, use the current TrueNAS address with `:8765/xel/` after it and HTTPS. The locally issued certificate includes the original IP and the advertised name. A changed numeric IP can trigger an additional name warning. Check the saved fingerprint before entering any password. If you cannot verify it, stop.

A fresh TrueNAS system can have an automatic address without a saved network configuration. Setup records DHCP on the active connection before adding the private link. It checks the original connection, router and DNS settings before accepting that change. The Xel portal uses host networking to follow one adapter. It has no administrator access, and does not change your router settings.

If your Shell window closes, open it again and paste the same line. Setup can resume. If you see the maintenance menu, choose **6** to display the original login privately.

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
