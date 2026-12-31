# Managed Option C on TrueNAS 25.10

[Setup and update](TRUENAS.md) · [Package](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52913733873/artifacts/18310112864) · [Build and independent tests](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52913733873) · [Source](https://github.com/ManethonSega/Xel-USB-Importer/commit/bf35bdf4463b5df0bd63b19054125f17f59d0754)

Installer SHA-256 `739fab64d2ed09d0bb6a89ba4586e4baab9a503fa8fbd74e88e9f57c44b78135`

## What changed

The earlier installation launched the VM and displayed the web page, but the port policy was missing. The activation checkbox only recorded intent. No destination was registered on the reported installation. A CPU and RAM request changed a database row while the container retained its previous limits.

* The installer writes guest policy for the dedicated controller, starts the controller service and shares its local socket with the web app. Only the guest owns the device handles. A current connection, exclusive acquisition, identity and kernel read-only checks are required. No manual port tickets are needed on the managed path.
* New storage uses an independent dataset and a restricted SMB account. The old 16 GiB test quota is absent from newly created destinations. Existing datasets are left intact. File and image transfers use bounded reads, exclusive publication and SHA-256 readback. The app preserves incomplete output and labels interrupted work. The managed direct path does not automatically resume a partially written image or substitute zeros for an unreadable sector.
* Existing installations keep their state and TLS certificate. The update replaces the initial code and invalidates earlier sessions. A single-use browser link lasts 30 minutes. Browser access expires after 90 days. The TrueNAS Web UI shortcut opens the paired browser, with no transfer of the TrueNAS administrator password.
* The guest supervisor applies CPU and memory requests within its budget. The browser reads the effective limits from the kernel. A browser cannot send Docker commands. CPU and memory settings do not resize the VM. The shared transfer queue applies slot, rate and new-job priority settings.

## Evidence

All nine jobs passed for the installer revision. See [the complete regression and package run](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52913733873), [the independent offline reload](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52913733873/job/163828143228), [the virtual lab](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52913733835) and [integration tests](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52913733881).

All 845 hosted regression tests passed. The managed guest passed four boot scenarios, including two virtual USB drives with retained state and with a fresh installation.

* The installer simulation covers initial installation, interrupted setup, maintaining one VM, automatic addressing, update with a new destination, existing storage retention and recovery from a failed upgrade. The API simulator does not exercise TrueNAS middleware itself.
* Local Python discovery ran 845 tests with 34 skipped for unavailable dependencies or capabilities. All 17 separate setup scenarios passed. A disconnected simulated source left a saved FAT image from which the API extracted the expected sample and recovered the deleted bytes. The local sparse 12 TiB image check crossed 8 TiB, verified the last 4 KiB and detected file modification. This is an offset and integrity test, not a 12 TiB transfer benchmark.
* The hosted native reader test uses a disposable FAT disk and the managed HTTP endpoints for browser pairing, destination creation, live browse, file copy, deleted entry recovery, image registration and disconnection. Browser layout checks use simulated service responses at 390 and 1140 pixels. Test inputs contain no user data.

## Failure reproduction and correction

[The first extra USB boot](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52906274667/job/163802894163) moved the test system disk and reached the firmware shell. The lab now pins the PCI addresses, starts a private SMB listener with its own directories and confirms the numeric port. [The next device test](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52911953620/job/163811274488) traced browsing failure to the guest launcher. A separate probe isolated the failed operation to changing the reader user ID. The guest service now retains its existing UID and GID switching capabilities across startup so that it can launch the reader as a restricted account.

[The corrected installer test](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/52913733873/job/163830161396) independently downloaded the ZIP, verified the package hash and booted the unmodified guest twice. It changed the server IP without restarting the VM or losing the browser session. On a disposable copy it substituted only the simulated USB controller IDs in the guest discovery code and device rule. The installed service settings were compared byte for byte with the source. It tested both existing app state with rotated credentials and a separate blank factory disk, including initial browser pairing, rejection of a reused link, CPU and RAM readback, concurrent file copies, deleted-file recovery and raw imaging to encrypted SMB. Both source SHA-256 values were unchanged. TrueNAS API calls and the actual machine are outside that simulation.

## Acceptance boundary

The feature review covered setup, source and destination trust, isolation of the web service, limits and failure handling. Exact device detection, boot and pool exclusions, read-only state before and after reconnect, full imports, damaged-media behavior, restoration, and measured throughput on real hardware remain separate H01 through H12 checks. The emulated controller cannot certify the physical Renesas card. D+, Windows and desktop Linux have independent deployment requirements.

The physical checks and independent human review are outstanding.
