# Run 19 imaging, damage handling and parallel acquisition

Status: IN PROGRESS, 20 December 2026. Sega authorized Run 19. Work is isolated on `feature/run19-imaging`. Only generated disposable sources and independently scoped laboratory destinations are eligible.

## Intake

Run 18 closure recorded at `2e1fc9f666dc01483673f9236f7ccaf81cd73c31`. Its implementation `54d1e8ba74de45390572bd8180e3f1814b6b0c34` passed all six jobs across the [standalone and offline workflow](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50635699253) and the [virtual USB and storage laboratory](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50635699279). Main was `35d2c61c657cf22f34f66cec831414f52622a550`. Its branch-only protocol updates were already present in the Run 18 closure tree. Local runtime and test files were checked against that exact closure tree's Git blob identities. See [Run 18](RUN_18.md#run-18-disposable-lab-closure) and the [Run 19 plan](REMAINING_RUNS.md#run-19-imaging-damage-handling-and-parallel-acquisition).

## Acceptance and evidence

| Slice | Current evidence and remaining work |
| --- | --- |
| 19.1 | Both native readers validate rescue phase, claimed source size, sector boundaries, contiguous extents and bounds before using a map. The tests reproduce malformed headers being accepted on the baseline. The packaged qualification now compares coverage with GNU ddrescuelog from the existing gddrescue package. Prove real bounded full and partial acquisitions, independent checks at more than 4 GiB, replacement/quota refusals, logical versus allocated bytes and unchanged source. |
| 19.2 | A native GNU retry-stage pass reserves one unit in the existing append-only job events before launch, under the same transaction used to check budget and running state. An interrupted or failed launch retains its reservation. An older job with a nonzero previously authorized retry budget and unknown usage cannot request further native retry stages. A healthy pass reserves nothing. App restart and legacy denial are covered locally. Persisting native phase/failed extents, avoiding uncharged rereads of damaged ranges across resume, gentle first-pass policy, and crash-safe image/map publication remain open. |
| 19.3 | Existing job dispatcher and independently reviewed loops are the baseline. Measure actual simultaneous native work with independent backing images, same-medium exclusion across job types, independent revoke/unplug, aggregate cgroup CPU/RAM and applicable I/O enforcement. |
| 19.4 | Verify source and domain selection, exact approved destination, progress, pause/cancel and resumability in the normal browser flow. Derive displays from validated coverage, retain SMART unknown and prove saved image readback and independent source release. |

No F promotion. F14, F15, F16, F22, F24, F25 and F29 remain partial. Strict all-project count is 4 S / 40 P / 0 M. E04 remains partial. H01–H12 remain unperformed for each target method. The native map validator uses the [GNU map format](https://lira.epac.to/DOCS/gddrescue/html/Mapfile-structure.html) and documented [gddrescue](https://manpages.debian.org/bookworm/gddrescue/ddrescue.1.en.html) and [ddrescuelog](https://manpages.debian.org/bookworm/gddrescue/ddrescuelog.1.en.html) options. ddrescuelog is package-provided and invoked only for read-only qualification on generated output. The live SMART disposition remains unknown. Guymager, Rescuezilla and ddrescueview interaction work is pending.

## Review and verification

Exact-tree intake and previous CI were checked before implementation. Baseline map and durable retry tests failed before the respective changes. Focused Python suites, including map contracts, archive jobs and reviewed acquisition, passed locally after the fixes. A separate fresh-context review checked exact input blobs, native option compatibility, pause/resume, queue keys and file limits. Pass bounds and line framing were tightened following review. The persisted map still coalesces failed intermediate states and a first GNU pass still trims. The new reservation records count GNU retry-stage invocations only. The existing private route continues to use generated data for error injection.

Applied workflows included context and source verification, acceptance mapping and incremental work, negative-first tests, adversarial and security review, performance inspection of full-map rechecks, and exact-commit branch and CI evidence tracking. Hosted qualification and independent offline archive reload are pending. Keep the full four-slice scope in Run 19. Run 20 depends on the verified saved-image, map and release contract.
