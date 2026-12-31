# Xel on TrueNAS 25.10

[Setup instructions](../../TRUENAS.md) · [Repair report](../../RUN_23H_R.md) · [Project home](../../../README.md)

## Reinstall after removing the app

[Open me first](guide.png) shows the first steps. The menus below come from the installer with a simulated TrueNAS system after deletion of the managed software. The paths in these examples belong to disposable installations. Review your own locations before typing **REINSTALL**.

| Dedicated USB card (C) | Standard ports (D+) |
| --- | --- |
| [![Reinstall C](setup-C.png)](setup-C.png) | [![Reinstall D+](setup-D.png)](setup-D.png) |

## Installed application

These are browser captures from [the packaged software tests](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52959300484) with emulated drives. Choose a picture to enlarge it. Open **DOCS** to see **HELLO.TXT**. The first pair shows the source browser. The last pair shows the saved copy in the image library.

| Task | C | D+ |
| --- | --- | --- |
| Browse the drive | [![C drive](C-browser-1280.png)](C-browser-1280.png) | [![D+ drive](D-browser-1280.png)](D-browser-1280.png) |
| Track an image job | [![C imaging](C-transfer-1280.png)](C-transfer-1280.png) | [![D+ imaging](D-transfer-1280.png)](D-transfer-1280.png) |
| Browse the image | [![C image](C-library-1280.png)](C-library-1280.png) | [![D+ image](D-library-1280.png)](D-library-1280.png) |

**Phone views** · [C drive](C-browser-390.png) · [C image](C-library-390.png) · [D+ drive](D-browser-390.png) · [D+ image](D-library-390.png)

## Hybrid boot media and settings

These captures use a second generated disk with four boot entries and an ISO 9660 directory tree. The browser test supplies a simulated USB connection and reads real sample bytes. The saved image is opened with the source disconnected. The displayed resources are examples from the test environment.

| Task | C | D+ |
| --- | --- | --- |
| Browse the USB source | [Drive folders](C-hybrid-drive.png) | [Drive folders](D-hybrid-drive.png) |
| Open the saved image | [Image folders](C-hybrid-image.png) | [Image folders](D-hybrid-image.png) |
| Change settings | [Settings](C-settings.png) | [Settings](D-settings.png) |
