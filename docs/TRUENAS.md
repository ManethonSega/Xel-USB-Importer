# Install Xel USB Importer on TrueNAS 25.10

**Development build for a test server. Keep original drives disconnected.** You install Xel once on TrueNAS. Xel sets up a small Linux virtual machine and the TrueNAS App that opens it. Use any browser on your local network. You do not need a second computer running Xel, a Linux installer, a driver disc or a docking station.

## Before you begin

- Leave the ports on the separate Renesas USB card empty. Keep the keyboard and any other devices on the built-in ports.
- Use an administrator account on a test TrueNAS 25.10 system with Apps already configured, one configured private IPv4 address, 44 GiB of free Apps storage, 4 CPU threads and 8 GiB of available memory (16 GiB total minimum). Automatic addresses without a configured stable address do not pass setup. Xel leaves existing physical network interfaces alone.
- Xel looks for a single dedicated Renesas µPD720201, ID `1912:0014`. Its address and isolation group can change. They are checked each time setup runs. A shared card or reset path stops installation. This check cannot predict how the controller will behave after a restart.
- You can open Xel before choosing where to save imports. Setup never creates a pool, partitions a physical disk or requires a particular number of drives.
- Use a private test server with a current TrueNAS configuration backup and local console access. Adding a private network link commits network configuration and may interrupt access. Keep the card empty for startup, shutdown and maintenance. Hardware protection has not been demonstrated.

## Install

1. Sign in to GitHub. Open [the build list](https://github.com/ManethonSega/Xel-USB-Importer/actions/workflows/standalone.yml). Select a successful main build that includes **Boot packaged Xel twice and sign in through the TrueNAS portal**. Download **Xel-USB-Importer-TrueNAS-25.10-test** under **Artifacts**. Extract the ZIP. The archive is temporary and unsigned.
2. Copy only **Xel-USB-Importer.pyz** directly into an existing private shared folder on the test NAS. For example, a share pointing to `/mnt/Apps/Private` works. Do not put it inside another folder. Keep just one copy at that level.
3. Open the **Build the TrueNAS Option C installer** job in that GitHub run. Expand **Build Linux guest and self-contained installer**. Copy the complete line starting with `sudo /usr/bin/python3` after **Launch verified installer on TrueNAS**. The identical command is in **Start-Xel.txt**. Check it against the trusted log before running it. It checks the exact file in memory before execution. Never use a command from a shared folder or unknown build.
4. Sign in to the TrueNAS web interface. Open **System → Shell**, paste that line and press Enter. Enter your administrator password if asked. To check only, append a space and `--check` before pressing Enter. Read-only checks do not install anything.
5. Check the displayed server address and card. On the observed Lenovo the card was `pci_0000_06_00_0`. Type **INSTALL** to continue. Keep the window open. The installer uses the local TrueNAS API and checks the guest and portal before enabling automatic VM startup.
6. Save the private password and certificate fingerprint shown on screen. Open the displayed address, usually `https://YOUR-SERVER-IP:8765/xel/`. The certificate is generated locally. Compare the SHA-256 fingerprint in the browser's certificate details with the one in setup. Stop on any mismatch. Never share the password or screenshots of the final installer screen.
7. Choose **Open Xel USB Importer**, sign in as **xel**, and open **Setup guide**. A successful sign-in proves that the web app responds. It says nothing about USB write protection. Do not connect any valuable drive.

## What you will see

These are browser captures of the actual portal with simulated connection responses. The TrueNAS administration screens and physical server are not pictured.

![Waiting for the web app](screenshots/run23g/starting-1140.png)

![Application connection verified](screenshots/run23g/ready-1140.png)

[Phone view](screenshots/run23g/ready-390.png) · [Inside Xel](screenshots/run-ui/1280-45-setup-guide.png)

## Test destination and maintenance

Rerun the same verified installer command for maintenance. No routine command or manual VM configuration is needed after a successful install.

- **Check and repair** checks the existing installation and starts a stopped guest or portal. If setup stopped partway through, rerun setup with the same package. Keep all Xel folders. Never delete a journal or reset an existing VM to get past a warning.
- **Add test destination** is optional. Only on a disposable NAS, choose an existing online pool for a new private test folder. SMB file sharing must already be running and enabled at boot. Xel creates a separate account, hidden share and dataset limited to 16 GiB for trials. Check what other shares permit ordinary SMB users to access first. A hidden share alone does not provide isolation. Use this trial only with disposable data and after checking permissions. No files are saved in the guest as a fallback.
- **Update** uses the new verified package. Finish work, release all drives and unplug them first. Keep free space for another disk set. **Return to previous version** reopens the prior private disks, including the older job database. It cannot undo files already written to the destination. Back up current state before changing versions.
- **Remove application** removes the managed App and VM. It retains the private disk files, receipt, bridge, images and imported data. Xel disables the recorded test share and locks its account after confirming identity. Removal does not erase the retained files or allow automatic reassignment of them to another installation.

If setup stops, record just the step and error. Do not change the BIOS, format disks, disable protection, grant broad device access or edit TrueNAS system files. Installation and physical read-only testing remain separate. See [the Run 23G record](RUN_23G.md).
