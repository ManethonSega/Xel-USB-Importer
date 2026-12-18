# Xel USB Importer

## Functional specification and acceptance tests | Revision 1.1 | 18 December 2026

**Decision.** Build one offline web application with two USB access methods. **Option C** gives a Linux virtual machine (VM) its own USB controller. **Option D+** runs the application as a TrueNAS custom app and delegates USB access to a restricted local service. Both are in scope. This document defines requirements and tests. Neither implementation has been deployed or tested on Xel’s Lenovo.

**Target system.** Lenovo System x3650 M5 (8871), dual Xeon E5-2640 v4, 64 GB ECC RAM, TrueNAS Community Edition 25.10 on a 256 GB boot SSD, planned 512 GB application SSD, and 11 × 4 TB HDDs in one RAIDZ2 pool. Xel has approximately 12 TB of original files across separate storage devices. Full images may require substantially more space.

**What changes in this revision.** F01 through F30 retain the original functions. F31 through F44 add both deployment methods, device recognition and approval, additional import controls and deployment tests. The administrator chooses one active USB access method per installation. This is a proposed safety rule to prevent two services from controlling the same drive. It does not limit the number of USB drives in use.

| Decision | Option C • Dedicated controller | Option D+ • Restricted helper |
|---|---|---|
| Where Xel plugs in a drive | Labeled ports controlled by the VM | Approved server USB ports, initially the two rear USB 3.0 ports |
| One-time setup | Assign a suitable controller to the VM and connect the VM to an authorized TrueNAS share | Install the custom app and helper, then prove they can safely handle newly attached storage |
| Additional hardware | Possible if no existing controller is independently assignable | None assumed for the initial prototype |
| What must be proven | Controller isolation, restart behavior, power and simultaneous imports | Restricted access, device changes while running, enforcement of read-only access and independence from internal drives |
| If setup fails | Leave the controller unassigned until the problem is resolved | Disable live USB operations and explain the failed check |

**Proposed rollout.** Test D+ on the existing ports first and qualify C separately. No purchase is assumed. The operator can still browse authorized saved images when the USB service is unavailable. Neither method may silently switch to unrestricted Docker access.

## 1. Everyday use

1. Sign in to the local web app. Connect a USB stick, external HDD, SSD or card reader to a designated port. No specific dock or brand is required.
2. Check the detected model, size, port and identity. For unfamiliar media choose **Allow once**, **Always allow this device** when identity is reliable, or **Block**. Approval only permits read-only access. The app must never begin copying on insertion under the default settings.
3. Choose **Import files** (default), **Create disk image** or **Recover deleted files**. Previously saved images are available without reconnecting the USB drive.
4. Browse the actual folders available to the signed-in user. Select an existing folder or create a subfolder. Check the full destination path, available space, planned output and any warnings. Request additional rights if necessary.
5. Press **Start** once. The server continues after the browser closes. Plug in another device and submit a separate job while the first runs.
6. Review each job’s result. Disconnect a drive only when its own card says **Safe to remove**. A completed image can be scanned repeatedly after the original is removed.

Use **Dashboard** for device cards, queue and live progress. **Import**, **Disk imaging**, **Image library** and **Recovery** share the same source and destination controls where applicable. **History** holds reports. **Settings** includes USB access, trusted devices, folders, performance, automation and diagnostics. Routine use requires no terminal commands.

## 2. Functional requirements

| ID | Function | Required behavior |
|---|---|---|
| F01 | Offline interface | Run locally with bundled assets and tools. No cloud account, remote fonts, internet dependency or runtime downloads. Support desktop and mobile browsers on the private network. |
| F02 | Setup wizard | Check USB access, storage permissions, required tools and versions, available memory and CPU, and persistent job storage. Offer a test import from expendable media. |
| F03 | Authorization | Authenticate the operator over HTTPS. Request access to a specific share or folder. Reuse an authorized session within its scope. An administrator grants new rights in TrueNAS. Never request a TrueNAS administrator password inside the importer. |
| F04 | Actual destination tree | Browse permitted folders, navigate up within the allowed root, create a folder, show its full path and validate write access. Hide unreadable locations. Offer an access request by path for a missing location. |
| F05 | Device discovery | Track insertions and removals, including devices present at startup. Show port, model, serial if supplied, label, filesystem, partitions, capacity, readable space when known and read-only state. Treat a card swap as a new medium. |
| F06 | Protect originals | Prevent automatic mounts or writes on the selected source through either access method. Restrict sources to approved USB storage ports. Set block-level read-only protection before filesystem access, verify it, and use filesystem-specific safe read options. Refuse an unsafe mount. Never format, initialize, repair or write to originals. |
| F07 | Prevent wrong-disk access | Exclude boot, application and pool devices. Never accept arbitrary device paths in a browser request or use a physical disk as an output. Recheck identity at start and resume. |
| F08 | Filesystems and partitions | Initially target NTFS, exFAT, FAT32 and ext4 for file import. Test each driver. List every partition, default to all readable data volumes, and place separate volumes in distinct folders when necessary. Explicitly flag locked, unreadable or unsupported volumes. Offer raw imaging if readable at block level. |
| F09 | Preflight | Check source identity, target access, missing shares, quota, available pool space when known, outstanding reservations, destination conflicts and configured free-space floor. Show estimated bytes or mark them unknown. Skip long file inventories on suspect disks. |
| F10 | Complete file import | Include accessible normal and hidden files, nested folders and empty directories. Preserve names, Unicode, case and supported timestamps. Record unsupported streams, links, metadata and permissions separately. Never follow links outside the source. |
| F11 | Deep directory trees | Walk one directory at a time and avoid fixed application depth limits. Check actual destination limits. Detect long components, incompatible names and case collisions such as A.txt and a.txt. Never flatten, truncate, silently rename or omit. Save exact original paths and offer imaging for exact preservation. |
| F12 | Safe output | Give every job its own output. Use temporary files and publish completed files without replacing existing ones. Reject overlapping writes. Prevent traversal outside the authorized destination, including through symbolic links. Keep logs outside the original copied tree. |
| F13 | Integrity | Compute SHA-256 during file copying and compare with a separate read of the written destination. Record file counts, sizes and mismatches. Recheck the directory inventory including empty folders. A matching hash proves byte agreement for that file only. |
| F14 | Disk imaging | Use GNU ddrescue to write every readable sector of the entire unmounted source to a new raw .img file. Save a unique .map progress file, source size, logical sector size, identity and tool version. Include partition tables and unallocated space. |
| F15 | Damaged drives | Start with accessible areas and keep retries limited. Show unreadable ranges and bytes remaining. Offer a controlled retry pass. Offer an immediate stop if Xel hears clicking. Stop on repeated disconnections and warn before further attempts. Never run repair on the original. |
| F16 | Image integrity | Report map coverage separately from image checksum. Generate a SHA-256 digest of the saved image for later integrity checks. An image hash alone cannot prove a perfect source copy. Avoid a second source pass on fragile media. |
| F17 | Image library | Search by name, original device, date, tag, status or location. Show complete, partial or interrupted state, size, partition layout, hash, unreadable areas and linked recovery runs. Permit opening existing raw images in authorized folders. |
| F18 | Browse and extract | Read supported partitions inside an image without modifying it. List folders and search names. Extract selected files, subtrees or all accessible files into a separate authorized folder. Label unsupported partitions. Never run files from a source. |
| F19 | Deleted-file recovery | Prefer a saved image. For a live source, offer **Image first, then recover** as one chained job. Allow direct read-only scans of healthy media with a warning. A normal file import cannot recover deleted sectors. |
| F20 | Metadata recovery | List deleted entries where directory information survives. Let the user select entries and restore available names, folder relationships and timestamps. Flag missing paths and damaged results. |
| F21 | Deep recovery | Scan by file signatures with PhotoRec. Allow file-type selection and free-space-only scans where supported. Explain potential duplicates, damaged files and loss of names or folders. Save results separately from ordinary imports and metadata recovery. |
| F22 | Parallel work | Run independent file copies, imaging, extraction and recovery jobs. Assign each a unique job ID, source lock, destination, log and progress record. Queue jobs requiring the same physical drive, including two partitions of one HDD. |
| F23 | Job controls | Start, queue, reorder, pause at a safe checkpoint, resume and cancel individual jobs. Keep partial output. For tools without dependable resume, show **Restart scan** and create a distinct output directory. |
| F24 | Progress | Show source and destination, stage, bytes read or copied, speed, elapsed time, ETA when reliable, errors and queue reason per job. Display combined throughput, CPU and RAM usage. Refresh after browser reconnect. |
| F25 | Interruption | On removal, mark only the affected job interrupted. Revalidate source, target and permissions before resuming. Never trust a reused device name. If identity is ambiguous, block automatic resume. Retain the old output. |
| F26 | Safe removal | Close file handles and release all source partitions before indicating safe removal. Offer automatic release after the last source-dependent stage. Fail visibly if a device remains busy. |
| F27 | Reports and history | Persist user, times, source identity, target, settings, counts, checksums, errors, affected paths and sector coverage. Provide a plain summary and CSV or JSON export. Restrict reports to authorized users and omit credentials. |
| F28 | Alerts | Notify in the web interface when finished, interrupted, running low on space, or waiting for authorization. Distinguish verified success, partial completion, failure and cancellation. Never label a partial image or skipped import complete. |
| F29 | Resource settings | Let the user set aggregate CPU, RAM, concurrent jobs, priority and optional transfer rate. Show actual enforced limits and pending changes. Save settings across restarts. |
| F30 | Data retention | Keep originals, images, reports and partial output. Never delete or overwrite them automatically. Keep images and recovered data private by default because they can contain sensitive deleted information. |

### Additional requirements for the two access methods

| ID | Function | Required behavior |
|---|---|---|
| F31 | Installation and switching | Provide C and D+ deployment packages for the same application release. Show the active method and approved ports. Only an administrator can change the method. Follow the controlled handover in section 5. |
| F32 | Option C | Assign a whole compatible USB controller to the VM. Handle new and returning storage on its ports without a restart or per-device TrueNAS changes. Leave unrelated host devices available to TrueNAS. |
| F33 | Option D+ | Keep the user interface and recovery tools unprivileged. A separate local service checks hardware eligibility and provides narrowly scoped read access for each authorized job. |
| F34 | Device registry | Store device and media identity, last port, user label, recognition confidence, authorization, import history, linked images and resumable jobs. Work fully offline. |
| F35 | Approval and revocation | Support single-use access, remembered approval, blocking, unblocking and revocation. Reject ambiguous automatic matches. Log permission changes. |
| F36 | Separate permissions | Enforce administrator port policy, source approval and TrueNAS destination permissions independently. A trusted source never grants write access to a destination. |
| F37 | Selective imports | Default to all accessible files. Also support selected volumes, folders or files while retaining their relative paths. State selection scope explicitly in the report. |
| F38 | Duplicate awareness | Warn about previous imports and optionally identify exact duplicate content by size and checksum. Keep every original path by default. Never merge, replace or delete automatically. |
| F39 | Scheduling | Offer **Start now** or a scheduled local time for imports and scans. Recheck identity, approval, capacity and destination rights when a scheduled job starts. If anything changed, wait for the user. |
| F40 | Chained jobs | Support imaging, image hashing, review and recovery in sequence. Pause for approval on incomplete images or insufficient space. Keep provenance between stages. |
| F41 | Resource profiles | Provide Eco, Balanced, Performance, Intensive and Custom. Validate against the active environment and display pending, requested and effective values. |
| F42 | Diagnostics | Show approved ports, active method, helper or VM status, read-only status, tool versions, permission failures and usable storage. Provide a redacted diagnostic export. |
| F43 | Safe degradation | Disable actions whose protections cannot be demonstrated. Offer a specific remedy and allow unaffected work to continue. Never bypass safeguards to start a transfer. |
| F44 | Upgrade and portability | Back up settings, registry, queue and history before migration. Preserve links to existing images and recovery maps. Test restoration, revalidate authorizations and require a fresh port check after a hardware or deployment change. |

## 3. Settings and concurrent jobs

Xel controls the application in **Settings > Performance**. Limits apply to the sum of running jobs, including imaging, hashing and recovery. Each job competes within that total. The administrator sets the maximum available to the installation. These are starting points for testing.

| Profile | CPU equivalents | RAM | Simultaneous jobs |
|---|---:|---:|---:|
| Eco | 1 | 2 GiB | 1 |
| Balanced (default) | 2 | 4 GiB | 2 |
| Performance | 4 | 8 GiB | 3 |
| Intensive | 8 | 16 GiB | 4 or more after testing |
| Custom | User selection | User selection | User selection |

Disable profiles above the available budget and explain why. More CPU may help hashing or recovery. It cannot overcome a slow drive, a saturated USB connection or an overloaded destination.

| User control | Initial value | What it changes |
|---|---|---|
| CPU limit | 2 CPU equivalents | Shared CPU time for the application and all jobs. A value of 2 permits two logical CPUs' worth of processing time in total. It does not dedicate two physical processors. |
| RAM limit | 4 GiB | Total budget for the application and its processes. Stream data through bounded buffers. Never load a whole image into memory. |
| Concurrent jobs | 2 | Queue additional jobs. Let Xel select 1, 2, 3 or more subject to available devices, measured resources and administrator limits. |
| Deep recoveries | 1 | Limit resource-intensive scans separately. A queued scan must still count toward the global limit when it runs. |
| Priority | Normal | Choose background, normal or high priority within the assigned application budget. |
| Transfer rate | Unlimited within hardware limits | Optional aggregate MiB/s target for managed copy jobs. Mark engine-specific limits unavailable until supported and measured. |
| Free-space reserve | Administrator-defined | Keep a minimum amount of storage free. Count all jobs together and stop admitting work when there is insufficient room. |
| Verification | Enabled | Read back imported files and hash saved images. Show verification as its own stage. |

**C.** Start by allocating the VM 4 virtual CPUs and 8 GiB RAM. Leave 2 GiB and one CPU equivalent for the guest system in this example. Enforce the application’s aggregate limit through a systemd cgroup with worker subgroups. The two higher profiles require a larger VM.

**D+.** Set administrator ceilings for the app and helper through TrueNAS or the deployment configuration. Account for all worker processes and helper overhead. Separate container ceilings must fit within the total. Use supported resource controls and bounded workers. Where an adjustment needs administrator action or a restart, show **Pending** until measured limits take effect. Worker count alone is insufficient to enforce a hard CPU or RAM cap. Do not grant the web app access to the Docker socket to resize itself.

**Both.** Save preferences, warn early under memory pressure and defer unsafe reductions until a checkpoint or job completion. Keep the queue responsive. Expose live CPU, RAM, per-device and aggregate transfer speed, free storage and estimated time. Display pool write activity only if available through a permitted read-only metric. Distinguish application throughput from total pool activity.

### Example with three devices

| Source | Requested action | With two job slots |
|---|---|---|
| External drive A, 4 TB | Create A.img | Running with A.map |
| External drive B, 2 TB | Create B.img | Running with B.map |
| USB stick C, 128 GB | Import files | Queued until a slot opens |

A and B require up to 6 TB of raw image space before overhead, reserve, existing snapshots and extracted results. Reserve requested bytes centrally and periodically recheck available space. Where multiple datasets share a pool, enforce a common budget and individual quotas. If capacity cannot be confirmed, request administrator review. Stop safely on quota exhaustion or a lost share. Never write into a local fallback folder. Do not promise twice the speed. USB bandwidth, device health, power and destination writes are shared constraints.

For two identical images of one disk, acquire once, verify the saved image, then copy and compare the second file. For an independent backup, store the second copy on separate storage. Two files in the same pool still share its failure risks.

## 4. Device recognition and authorization

Three independent decisions protect the archive.

1. **Can this port supply a source?** An administrator approves physical ports. Only storage on those ports can be considered. Exclude every boot device, application drive and pool member regardless of any saved approval. If eligibility cannot be established, deny access.
2. **May the app read this medium?** Recognize hardware through the local registry. Before approval, use only the minimum identity information required for detection and safe classification. Never mount, enumerate user files, or run recovery on blocked or unapproved media.
3. **May this user write here?** Check the signed-in user’s access to the selected destination through TrueNAS. Offer a local access request showing the user and requested path. Approval requires an administrator to grant the appropriate rights in TrueNAS. Recheck before writing. Never grant the importer unrestricted access to the pool.

### Device database and user choices

Store a local record for the physical device, a separate record for the storage medium where distinguishable, and a record of each connection. Keep the model, vendor/product identifiers, serial if available, capacity, partition and volume identifiers when authorized, user label, last port, first and last seen dates, approval scope and previous operations. Associate history, reports, image IDs and checkpoints with the corresponding media. Restrict previous destinations to the relevant user. Keep secrets out of the database and reports.

| Condition | Application behavior |
|---|---|
| First connection | Ask before reading files. **Allow once** expires on disconnection or service restart. **Block** denies further access until reviewed. |
| Reliable returning device | **Always allow this device** remembers the individual user’s read-only approval. Display the previous destination as a suggestion. The user still selects an operation and starts it. |
| Same model, missing or duplicate serial, changed card or uncertain match | Ask again. Disable persistent approval when a reliable match cannot be made. A reader’s serial does not identify a removable card. A saved USB port, model or brand cannot authorize every device attached there. |
| Revocation or block during a job | Stop additional source reads, close the source and preserve partial work. Revoke pending authorizations. Require fresh permission before a later retry. |
| Interrupted job | Confirm source identity, target, saved map and output match. Where safe, offer **Resume** after confirmation. Never attach an old map to a different source. |

Default settings enable detection, source protection, recognition, previous-destination suggestions, verification and confirmation before resuming. Unattended copying on insertion is off. Automatic release is optional. Internal disks stay excluded. Trusted-device recognition is a convenience and cannot establish the authenticity of arbitrary USB hardware.

## 5. Installation and USB access

### Option C • Dedicated USB controller in a Linux VM

1. On the final Lenovo, identify which physical sockets share each controller. Check that the selected controller can be assigned independently using hardware isolation (IOMMU). Confirm that no required host keyboard, boot device, internal storage or management dependency shares the controller or its isolation group.
2. Install the offline VM on the application SSD. In TrueNAS 25.10, stop the VM and use **Virtual Machines > Devices > Add > PCI Passthrough Device** for the selected controller. Configure a network bridge and authorized SMB shares for archive access. Start the VM and check every assigned socket.
3. Label the assigned ports. The guest observes device events using Linux udev, handles new storage while running, and enforces the same approval and read-only checks as D+. The remaining server ports stay under host control.
4. Test cold starts, VM restarts, unplugging and reconnecting, safe removal and two concurrent imports. A controller that cannot reset reliably fails qualification. TrueNAS’s individual USB device setup remains a manual troubleshooting option and does not satisfy automatic detection for arbitrary new devices.

### Option D+ • Restricted USB service with a TrueNAS custom app

1. Package the web app and ordinary workers as unprivileged services for **Apps > Discover Apps > Install via YAML**. Supply the images and dependencies offline. Give them only their private state and authorized output locations. A separate local helper handles device discovery and restricted source access.
2. Prototype detection using existing rear USB ports. Reconcile startup inventory and live insertion/removal events. The helper validates physical USB origin, approved port, current device identity and exclusion from TrueNAS storage. If authoritative checks or safe handling before access are unavailable, disable the affected source.
3. Expose only narrowly defined operations such as list eligible storage, open an approved source read-only, check status and release it. Use a private authenticated local connection and short-lived job handles. Never allow arbitrary command execution, a caller-supplied device path, or a request to write to a physical disk.
4. Use a restricted read-only view for file copying and a bounded read-only source for imaging. Prove that the actual imaging and recovery tools can seek, resume and handle sector errors through that interface. Revoke handles on disconnect, replacement or loss of permission.
5. Reject deployments that need an unrestricted privileged container, blanket raw-disk permissions, the Docker control socket or unmaintained changes to the TrueNAS operating system. Mapping a device at installation does not establish access to a newly attached disk. Device detection alone does not establish safe read access.

**D+ feasibility gate.** Dynamic USB access on this TrueNAS release needs a working prototype. The helper’s exact packaging remains open until the team demonstrates safe access with documented permissions and verifies it after reboot and upgrade. If the checks fail, explain the reason in the wizard and offer administrator-led setup of C. Never enable the earlier fully privileged Option D automatically.

### Switching access methods

An administrator stops new jobs, waits for running jobs to finish or checkpoint, releases all sources and backs up state. Stop the previous service before enabling the next one. Migrate the database and verify image paths, maps, reports and permissions. Recheck the new port assignments and run a test before enabling live import. Keep job history and restore the old configuration on failure only after confirming exclusive ownership. A prepared SSD moved from another computer needs the same final-server checks.

### Hardware notes for Xel’s Lenovo

| Candidate | Installation and transfer implications |
|---|---|
| Built-in ports | On the 12-bay 8871, start D+ trials with the two rear USB 3.0 ports. Front USB 2.0 ports are slower. Verify actual port mapping before considering C. |
| i-tec PCE2U31AC candidate with ASMedia ASM1142 | One USB-A and one USB-C. Requires a suitable PCIe slot and mandatory 15-pin SATA power. Check the actual server cable, bracket and controller isolation before use. |
| FARBOKO seven-port card shown by the user | The listing advertises four USB-A and three USB-C ports, 5 Gbps and no separate power cable. The pictured PCIe x1 link is shared. The exact chipset, combined power, throughput and VM compatibility remain unverified. |

Do not infer independent bandwidth from port count. Measure per-drive and total throughput under realistic load, including simultaneous spin-up for USB-powered disks. Prefer independently powered drives if available power is uncertain. Only a tested controller and port combination qualifies for live use. No vendor or dock is required.

## 6. Shared implementation

| Component | Technology | Development work |
|---|---|---|
| Deployment | VM for C or custom app and restricted service for D+ | Bundle all offline dependencies and record versions. Check startup and recovery after reboot. Use one active method. |
| USB access | Common interface with one adapter per method | Discover, authorize, protect, open, monitor and release approved sources. Track a new connection ID on every insertion and reject stale handles. |
| Web interface | Local HTML/JavaScript, Python FastAPI and HTTPS | Implement sign-in, device cards, folder picker, mode selection, jobs, image library, history, reports and settings. The browser sends instructions and displays progress. It does not carry the archived files. |
| Permissions | TrueNAS SMB shares and filesystem access control lists, with a VM bridge for C | Connect under the operator's scoped identity. Check access on the server for every job. Keep credentials out of logs. Restrict elevated USB operations to a small local helper. Give recovery tools only read access to images and write access to new output directories. |
| Copy engine | Directory-relative filesystem operations, streaming reads and SHA-256 | Preserve structure, record exceptions and safely resume verified files. Test the actual SMB destination, especially for deep names, case sensitivity and timestamps. |
| Imaging | GNU ddrescue | Start one process per independent source. Maintain separate durable maps. Bind each map to its source and output. Restore checkpoints after interruption and distinguish missing sectors from successful reads. |
| Image browser | The Sleuth Kit, including mmls, fls and icat or their library equivalents | Identify partitions and sector sizes, list entries and extract selected data. Direct parsing avoids requiring Xel to mount images manually. Check filesystem support before enabling actions. |
| Recovery | The Sleuth Kit, TestDisk and PhotoRec | Provide metadata-based extraction and signature scanning. Verify which TestDisk operations can be automated reliably. Exclude repair and partition-write functions from the interface. |
| Scheduling | Python job manager, SQLite on the application SSD and method-specific resource limits | Persist queue, settings and reports, enforce resource limits, lock physical sources, supervise subprocesses and restore interrupted state after restart. Keep maps and manifests alongside archived results in protected job folders. |

**Storage layout.** The application SSD holds the VM or containers, registry, queue and settings. The RAIDZ2 pool holds imported files, images, maps, manifests and recovered data in authorized directories. Back up application state to a protected location outside the single application SSD. Avoid staging large imports on the SSD or laptop. Protect stored images from edits by browsing and recovery workers. Grant a specific imaging job write access only to its own unfinished output and map.

**Read-only handling.** Verify block-device protection before mounting or handing data to a worker. For example, ext4 can replay its journal even with a read-only mount. Suppress journal replay where supported and flag potentially inconsistent results. Refuse unsafe filesystem access. Offer imaging only if safe read-only block access has been established. Software checks are not a forensic guarantee against writes before the app gains control.

**Recovery limitations.** Deleted data can be overwritten, discarded by SSDs, encrypted or physically unreadable. File recovery cannot guarantee names, folder trees or usable content. An image preserves the readable sectors in their original positions. It cannot reconstruct missing bytes. A file-level copy preserves accessible data subject to source and destination constraints. Neither method warrants deleting the originals.

## 7. Build order and release tests

Run the following seven phases for each deployment method. Record the exact TrueNAS build, hardware, controller assignment, tool versions, observed limits and evidence of each result. A pass in C does not qualify D+ or vice versa.

| Phase | Deliverable | Acceptance test on expendable media |
|---|---|---|
| 1 | USB and permissions prototype | Connect two different storage devices and two identical models while the importer runs. Verify source read-only behavior before mounting and compare test media before and after. Confirm no pool or boot disk appears. Try to write outside the user's allowed directory and confirm denial. |
| 2 | Import and verification | Compare nested files, empty folders, hidden entries, accented and Arabic names, long paths, case collisions and timestamps. Introduce a checksum mismatch. The report must identify each exception without overwriting existing files. |
| 3 | Imaging and concurrency | Start two complete images and queue a third job. Interrupt one USB source, reconnect a different device and verify that resume is blocked. Confirm the other job completes independently. Compare known-good images with known test content. |
| 4 | Resource controls | Measure one, two and three concurrent jobs. Change CPU and memory settings under load. Verify aggregate limits, queue behavior, interface responsiveness and safe deferral of memory reductions. Record total throughput and per-drive rates. |
| 5 | Storage failure and restart | Simulate insufficient quota, a lost share, a VM or container restart and browser closure. Verify durable maps, correct source identification, no writes into fallback folders and no false success messages. |
| 6 | Image browsing and recovery | Use a known test disk with deleted sample files and an image with unreadable ranges. Browse partitions, extract files, run both recovery methods and verify image hashes remain unchanged. Review missing, partial and duplicate files. |
| 7 | Offline release | Disconnect internet access, restart and repeat the complete workflow from the browser. Confirm tool availability, no downloads, access revocation, reports and safe removal. Test on the final Lenovo before using irreplaceable originals. |

### Additional acceptance tests for revision 1.1

| Test | Required result |
|---|---|
| C controller assignment | Attach a previously unseen stick while imaging another source. Neither the VM nor the first job restarts. Confirm the host still controls all unrelated devices and can restart safely. |
| D+ restricted service | Insert a new USB drive after application startup. Confirm safe access, verified read-only behavior, and refusal of internal disks, forged requests, stale handles and unapproved ports. Stop the helper and verify that no broader access is granted. |
| Approval lifecycle | Test allow once, remembered approval, blocking, unblocking, revocation during transfer, two identical drives and a card swap. Observe that unknown media are never silently trusted or copied. |
| Folder authorization | Test allowed, hidden and read-only locations. Revoke a grant before a queued job starts. Verify that a trusted USB source does not extend destination access. |
| Selective copy and automation | Select a deeply nested subtree. Preserve its structure. Detect duplicates without deleting either copy. Trigger a scheduled job after changing media. Check the job waits for approval. |
| Recovery chain | Complete an image-and-recover job without the original attached after imaging. Repeat with unreadable sectors. Require review, report incomplete coverage and retain the original image hash for comparison. |
| Limits and hardware | Test each available profile and a custom setting. Verify aggregate CPU and RAM limits. Record throughput, errors and disconnects for one, two and additional devices up to the supported maximum. |
| Handover and updates | Switch from C to D+ and back on test hardware. Verify one owner, preserved job records, restored maps and fresh port authorization. Repeat after updating the application. Check recovery from a failed migration. |
| Offline acceptance | Confirm no internet access is required, the browser can be closed during transfers and the report export contains no passwords or tokens. Show a clear reason if one deployment is unavailable. |

**Release decision.** Use disposable media and known test images for qualification. Keep separate results for C and D+. A method with unverified source protection, excessive privileges or unreliable device identity must stay disabled for real imports. All tests are pending. One-click operation refers to starting a validated job after selecting the source and destination. First installation requires administrator setup.

## Technical references

- [TrueNAS 25.10 custom app devices, privileges and resource limits](https://www.truenas.com/docs/scale/25.10/scaleuireference/apps/installcustomappscreens/) and [custom installation workflow](https://apps.truenas.com/managing-apps/installing-custom-apps/)
- [Docker device access and dynamic devices](https://docs.docker.com/reference/cli/docker/container/run/) and [CPU and memory controls](https://docs.docker.com/engine/containers/resource_constraints/)
- [Lenovo x3650 M5 type 8871 product guide](https://lenovopress.lenovo.com/lp0068) and [i-tec power requirements](https://i-tec.pro/wp-content/uploads/man_dri/PCE2U31AC_QS.pdf)
- [USB identifiers](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/standard-usb-identifiers) and [duplicate identity issues](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/avoiding-device-container-conflicts)
- [TrueNAS 25.10 VM CPU, memory and networking](https://www.truenas.com/docs/scale/25.10/scaletutorials/virtualmachines/) and [USB and PCI passthrough](https://www.truenas.com/docs/scale/25.10/scaletutorials/virtualmachines/addmanagevmdevicesscale/)
- [TrueNAS SMB users and datasets](https://www.truenas.com/docs/scale/25.10/scaletutorials/shares/smb/)
- [systemd resource controls](https://www.freedesktop.org/software/systemd/man/260/systemd.resource-control.html) and [Linux ext4 read-only mount precautions](https://www.kernel.org/doc/html/latest/admin-guide/ext4.html)
- [GNU ddrescue manual](https://www.gnu.org/software/ddrescue/manual/ddrescue_manual.html)
- [The Sleuth Kit partition listing](https://www.sleuthkit.org/sleuthkit/man/mmls.html), [file listing](https://www.sleuthkit.org/sleuthkit/man/fls.html) and [content extraction](https://www.sleuthkit.org/sleuthkit/man/icat.html)
- [TestDisk undelete](https://www.cgsecurity.org/testdisk_doc/undelete.html), [PhotoRec recovery](https://www.cgsecurity.org/testdisk_doc/photorec.html) and [working with disk images](https://www.cgsecurity.org/wiki/Image_Creation)
