# Run 23H-R5 | Startup and transfer update

[Setup ZIP](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53203354062/artifacts/18427437522) · [Application eb49672](https://github.com/ManethonSega/Xel-USB-Importer/tree/eb49672dd4757872adb754315049858a842cf4e6) · [Installation](TRUENAS.md) · [32-item register](R5_ACCEPTANCE.md) · [Screenshots](screenshots/run23hr5/README.md)

## Why the D+ test timed out

The [failed job](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53186600360/job/164707643046) required the USB status check and a TCP connection to the portal during the same attempt. It hid connection exceptions and raised a single startup error after 60 attempts. The worker logged startup. The portal never logged a listener. The worker timestamps came from the final log collection, so they cannot establish how long startup took. The [successful retry](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53186600360/job/164709183150) logged a listener on the same package.

The old lab created a virtual adapter with a generated hardware address and immediately saved its identity. If the identity changed, the [portal](../deployment/truenas/portal.go) waited silently for the selected adapter. A missing address or a down interface could produce the same old symptom. No record of the failed adapter survived. The exact historical trigger remains unconfirmed.

The [updated lab](../deployment/truenas/dplus_lab.py) assigns a stable identity to its disposable adapter and waits for device setup before recording it. The [C boot lab](../deployment/truenas/boot-test.sh) uses the same approach. The installed portal reports changes in the reason it is waiting. It still refuses to use another network adapter. No address or adapter is assigned to the user's NAS by these lab steps. The test checks the USB helper, validates the HTTPS certificate and requires the portal to obtain a healthy response from Xel. A TCP socket alone cannot satisfy that test.

In the [first comparison](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53202821668/job/164756713601) the generated identity remained stable in eight attempts. The [final package job](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53203354062/job/164758609062) caught a change in one of eight attempts with the old sequence. A separate controlled trial changed the disposable identity before starting the portal. The worker answered while the portal refused the mismatch. Restoring the expected identity brought the HTTPS relay online without restarting Xel. The packaged restart also passed with standard USB access switched off. Together these establish a reproducible race consistent with the earlier failure. No customer network was involved.

## Why more CPU slowed down file copies and recovery exports

The earlier build placed the file digest on the writer at a one-CPU budget. At a higher budget it moved the digest to the thread reading the source. That delayed each new read until the preceding block had been hashed. The reader spent about 645 ms waiting for a simulated source in both configurations. Another 55 ms of hashing on that thread cost more than the time saved during verification. The setting controls the available CPU budget. Four CPUs never meant four independent readers for the same drive.

The [updated transfer code](../xel_importer/managed_usb.py) starts the next read while the writer hashes when two lanes are available. If writes fall behind, the reader can take over hashing after queued blocks finish. With space for three lanes it uses one ordered digest worker alongside the reader and writer. The same worker can then verify the saved file using a new digest. Each change of ownership drains outstanding work. Source permissions, ordered writes, final flush, independent readback and collision checks remain in force. Short files, lower CPU limits and memory pressure still reduce overlap.

### Measured effect

The [hosted job](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53203354062/job/164755338962) tested the previous release and this update on the same runner. The [64 MiB script](../tests/lab_r5_latency.py) delayed each read by 10 ms and each write by 8 ms. It rotated the order of the four configurations eight times per operation, checking all 96 outputs byte for byte. The CPU budget comes from the test fixture. It does not measure a specific USB controller. These rates include the final flush and verification.

| Median MiB/s | Previous, 1 CPU | Previous, 4 CPUs | Updated, 1 CPU | Updated, 4 CPUs |
| --- | ---: | ---: | ---: | ---: |
| Copy | 66.67 | 63.45 | 66.33 | 66.88 |
| Recovery export | 68.08 | 64.70 | 68.03 | 68.29 |
| Image | 64.09 | 65.71 | 64.16 | 66.74 |

In the same job the [48 MiB comparison](../tests/lab_r5_paired.py) compared both releases and a second copy of the earlier module. It used 24 trials of each variant for each operation. All 216 verified outputs matched. The paired median changes were +1.69% for copy, +1.05% for recovery export and -0.12% for imaging. Small differences can fall within normal run variation. The earlier penalty from hashing on the reader disappeared in these tests. The results do not promise a speedup for every drive or for the search stage of recovery.

The [full timing record](evidence/run23hr5/latency-timings.txt) includes the first repair attempt. It let the writer handle hashing, then sometimes had to wait for queued writes before moving hashing to the reader. It still lost 1.05% on copies and 1.36% on exports in the shorter comparison. Its delayed copy also spent about 32 ms longer flushing data with the higher budget. These results prompted the separate ordered worker in the delivered build. Storage wait time still varies.

### What else was checked

* [Failure and scheduling tests](../tests/test_r5_copy_latency.py) blocked hashing until the next read began, slowed the destination and compared the saved bytes. Injected write failure left a contiguous 5 MiB partial. Both paths resumed into the same file. A bad verification read prevented publication.
* [Changing the CPU budget](../tests/lab_r5_lane_changes.py) during a single job exercised transitions among one, two, three and four available CPUs. Both outputs matched the expected content and digest.
* [Multi-block API tests](../tests/lab_r5_multi_block.py) copied a 10,485,775-byte file from a generated image in Explorer. Advanced recovery found the same content by signature. The exported bytes matched, and the source remained unchanged in C, D+ and Combined. This tests export integrity. A signature match alone does not establish that the file was deleted.
* [Local results](evidence/run23hr5/latency-tests.txt) include 23 focused tests and Chromium journeys on generated media. Both providers were exercised separately in Combined. The hosted regression suite overlaps with these tests.

## Release checks

* [914 tests](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53203354062/job/164755338928) passed, including the four new file transfer cases. The reduced run skips the separate archive reload lab. The [installer and startup evidence](evidence/run23hr5/latency-package.txt) includes the independent ZIP checks.
* [D+ installation](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53203354062/job/164758609062) and [C and Combined installation](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53203354062/job/164758609004) used the same setup package. The lab uses generated drives and disposable storage. The C check includes changing the private network address without a portal or VM restart.
* [Server continuity](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/53203354078/job/164755338278) exercises the powered-off browser VM in all three modes. The application and server remain on.
* The delivered ZIP was reassembled from the build's verification parts. Its SHA-256, CRCs, installer verification, launcher, nine Python installer modules, setup guide and bundled transfer source were checked. The four transfer cases, CPU transitions and multi-block exports in all modes also passed using the application modules extracted from the installer with local test dependencies. ZIP SHA-256 is `c01ba83bf8851a2f12d3a0627b52f044b5021710beff4283a53f08f8a4644876`.
* No production deployment, physical hotplug, hardware speed measurement or login on a customer NAS was performed. No user steps, permissions, source protections, storage settings or CPU limits changed.
