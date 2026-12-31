# TrueNAS screen guide

## Installed apps

The [C guest](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52936079507/job/163896262373) and [D+ container](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52936079507/job/163896262392) ran the same setup archive. The browser used the live services with emulated USB drives and disposable storage. Select a picture to enlarge it.

| Step | C | D+ |
| --- | --- | --- |
| Browse a folder | [Desktop](C-browser-1280.png) · [Phone](C-browser-390.png) | [Desktop](D-browser-1280.png) · [Phone](D-browser-390.png) |
| Check imaging speed, storage and settings | [Desktop](C-transfer-1280.png) | [Desktop](D-transfer-1280.png) |
| Open an image after releasing the drive | [Desktop](C-library-1280.png) · [Phone](C-library-390.png) | [Desktop](D-library-1280.png) · [Phone](D-library-390.png) |

| C, saved image | D+, saved image |
| --- | --- |
| [![C image tools](C-library-1280.png)](C-library-1280.png) | [![D+ image tools](D-library-1280.png)](D-library-1280.png) |

## Interface examples

These pictures show the actual web interface with simulated drives, transfer data and resource readings. The [software test record](../../RUN_23H_RESULTS.md) covers separate checks of the packaged services. No personal files or sign-in details appear here.

| C, dedicated card | D+, standard ports |
| --- | --- |
| [![C desktop](managed-C-1280.png)](managed-C-1280.png) | [![D+ desktop](managed-D-1280.png)](managed-D-1280.png) |
| [Open C phone view](managed-C-390.png) | [Open D+ phone view](managed-D-390.png) |

Select **Browse** beside a drive. Use **Storage destinations** to choose a folder and **Transfers** to check progress. Open **Performance** to compare your request with the active values. In D+, **Settings** also controls the standard USB service.

[Installation guide](../../TRUENAS.md)

## Setup prompts

These are the installer’s prompts from [a simulated TrueNAS session](../../../deployment/truenas/capture_setup.py). Addresses and storage names are examples. Use the values printed by your setup. The D+ example ends at the installation prompt.

[Existing installation, Update](setup-Update.png) · [New C installation](setup-C.png) · [New D+ installation](setup-D.png)

[Opening Xel](starting-1140.png) · [Portal ready](ready-1140.png) · [Phone](ready-390.png)
