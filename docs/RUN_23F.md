# Run 23F | Finish the USB importer for everyday use

**Implementation and verification plan · 27 December 2026 · Software lab only**

Xel USB Importer for TrueNAS 25.10 on the Lenovo x3650 M5

[Run 23 software decision](evidence/run23/release.md) covers the original journeys on C and D+, followed by large-source verification and the remaining T07 and T08 requirements. See the [earlier measurements](evidence/run23/run23f.md).

## What success looks like

Connect a hard drive to one USB port and a second drive to another. Start both imports. If the first drive disconnects, the second keeps copying. Reconnect the original drive and Xel continues the same import automatically. Later, look for deleted files directly on a healthy drive or work from a saved copy of the entire disk.

Run 23F is one piece of work within Run 23. It covers both ways of running Xel, C (virtual machine) and D+ (container with a host helper). Each drive has its own USB port. No docking station is required. The same controls and protections apply in both setups.

## What to build

| Area | Expected result for the person using Xel |
| --- | --- |
| Setup | Install offline. The setup guide checks the chosen USB ports, server folder, available space and permissions. It lists missing steps in plain language and helps complete them. D+ comes with its helper installed and initially disabled. One switch enables or disables access. |
| Browse and copy | Browse before copying. Choose everything or selected files and folders across the drive. Preserve folder names, empty folders and hidden files where supported. Verify copied contents against the source. |
| Multiple drives | Show a separate card for each drive with its port, name, size, destination, progress, speed, errors and controls. Start at least two imports together. Pause, resume, cancel or safely remove one without disrupting the other. Explain why any job is waiting. |
| Large collections | Read long folder lists in batches. Save progress to disk so the entire list need not fit in memory. Support large files, deep folders and many small files. State exactly what could not be copied if a limit is reached. |
| Whole-disk image | Save the entire disk, including space that may still hold deleted files. Track unreadable areas. Verify the saved image, release the drive, then browse the image and extract selected files without reconnecting the drive. |
| Deleted files | Offer **Scan connected drive** and **Scan saved image**. Explain that direct scanning needs no full image. Confirm the selected drive once before a direct scan, keep it read-only and save recovered files separately on the server. Recommend imaging first for a failing drive. Identify uncertain or damaged results. |
| Final report | Show one result per drive in the app and in a downloadable report. Include copied, verified, skipped, failed and remaining items, affected paths, reasons and next steps. For images show unreadable areas. For recovery distinguish possible matches from files actually saved. |

## How interruptions and conflicts work

- **Independent drives.** Give each drive its own work history, saved progress and output folder. Different sections of one physical disk share a queue. More drives can run when capacity permits. Two simultaneous imports are the proposed minimum.
- **Unexpected disconnect or restart.** Save progress automatically. Closing the browser leaves work running. After a reconnect or service restart, confirm the same drive, selected contents, destination and permissions in the background. Continue matching imports without another approval. Reuse verified files and retry unfinished work.
- **Wrong drive or changed destination.** A matching port or model alone is insufficient. Leave the affected job waiting, explain what changed and keep unrelated jobs running. Respect a deliberate pause, cancellation, disabled access or revoked permission.
- **Interrupted imaging or recovery.** Continue from the last reliable saved position where supported. If a scanner cannot resume, automatically restart that scan in a separate folder after the same checks. Keep earlier results and label the restart clearly.
- **Protection throughout.** Keep original drives and saved source images read-only. Exclude the server's own operating system, application and storage disks as import sources. Never replace existing output. Keep incomplete files separate. Allow safe removal only after Xel has stopped using the drive.
- **Full server or lost access.** Keep verified work. Show the problem and remaining work. Recheck space and permissions before continuing. Never mark missing, unreadable or unverified data as a complete transfer.

## Implementation order

1. Extend C to accept independent drives and connect D+ to the same job controls. Give each drive separate progress, destination and recovery records.
2. Connect those records to automatic continuation, large folder handling, copying, imaging and direct recovery. Apply the same protection rules to every output.
3. Finish the setup guide, progress display and reports. Package one version for both setups and review it using the three workflows below.

## Lean test plan

Use three complete user journeys, each once in C and once in D+. That gives **six planned walkthroughs** in the software lab. Use simulated drives and known disposable data. Install once per setup and reuse it across the journeys. Compare the final files with a known list and contents automatically.

| Journey | What to do | What counts as a pass |
| --- | --- | --- |
| 1. Install and import two drives | Complete setup. Browse two independent drives. Copy all of A and selected folders from B at the same time. Close the browser. Disconnect A while B is copying. Briefly present a different drive on A's port, then return A. | Both made progress at the same time. B kept going. The substitute drive was untouched. A continued without a second approval. Both destinations contain the expected files and no extras. |
| 2. Recover files both ways | Scan a healthy connected test drive and save known deleted samples. Create and verify a whole-disk image. Disconnect the drive, browse the image, extract a folder and recover the same samples from the image. | The direct scan worked without first making an image. The saved image worked alone. Recovered sample contents match the known originals. The source and saved image stayed unchanged. |
| 3. Finish a difficult transfer | Copy a large, deeply nested collection with a pre-existing destination file. Restart the service, then let the test destination run out of space. Compare the incomplete report with the actual files. Restore space and finish. | Verified work survived, existing files were preserved and the report identified what remained. The final counts and contents match. No silent omissions or accidental overwrites. |

**Scale target for journey 3.** Use one shared collection with a million entries, a branch 100 folders deep and a file larger than 4 GB as proposed targets. Record the actual sizes reached. A smaller trial gives evidence only for that smaller size. Physical multi-terabyte transfers belong to Run 24.

**Testing budget.** Reuse earlier results where the relevant behavior is unchanged. Check protections during the three journeys. Skip separate tests for each button, file extension or minor change. After a failure, repeat the affected journey and any other journey that uses the changed behavior. Keep the existing final package checks and one consolidated review. Do not start a new sub-run for each correction.

## Decision at the end

**T07, software verification.** Record one result per journey per setup, plus the package version, measured scale, unresolved problems and any existing release requirements still open. A wrong-drive operation, altered original, overwrite, silent omission or false success prevents approval.

**T08, software decision.** Reconcile the results with the original requirements. Update the setup instructions, README and known limitations. State whether the exact package is ready for physical trials. Six successful journeys alone cannot waive outstanding requirements.

**Scope boundaries.** The original Run 23F plan left scheduling open. The subsequent instruction to complete T07 and T08 includes scheduling. [Owner deferrals and exclusions](REQUIREMENTS.md#core-workflow) are unchanged.

**Run 24, physical trials.** Use disposable drives on separate actual USB ports, first in C and then in D+. Confirm simultaneous transfers, reconnection, real throughput and large-disk behavior on the Lenovo server before using personal data. Physical work and deployment are separate from this software run.

## Project references

[Run 23 plan](https://github.com/ManethonSega/Xel-USB-Importer/blob/feature/run23-work/docs/RUN_23.md) · [Existing results and remaining gaps](https://github.com/ManethonSega/Xel-USB-Importer/blob/feature/run23-work/docs/evidence/run23/README.md#software-reassessment) · [Original requirements](https://github.com/ManethonSega/Xel-USB-Importer/blob/feature/run23-work/docs/REQUIREMENTS.md) · [Physical test plan](https://github.com/ManethonSega/Xel-USB-Importer/blob/feature/run23-work/docs/RUN_24.md)

## T07 and T08 follow-through

Sega requested removal of the fixed 100,000-entry limit and completion of the original software gate in both methods. Start from the verified application at e7be86a and evidence at 682d1a4. Keep separate physical trials in Run 24. No waiver of the remaining obligations, new device privileges or persistent schema changes.

1. Reproduce the count and oversized listing failures. Stream output into a private, bounded-memory store. Reject an incomplete trailer, duplicate paths and malformed metadata. Recheck authority, selection, capacity and original content.
2. Run the installed workflows with real disposable filesystem inventories past the previous boundary. Compare ordered paths, final bytes, preserved output, exact missing items and interrupted jobs. Exercise setup, scheduling and access failures as part of these workflows.
3. Reconcile the original acceptance register with the measured results. Record the exact package, independent review, clean offline reload, remaining limitations and decision. Reuse earlier unchanged coverage.
