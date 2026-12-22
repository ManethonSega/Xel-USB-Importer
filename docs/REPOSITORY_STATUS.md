## 22 December 2026: latest qualified Unearth main re-pin

Run 20 integration candidate now pins [eaf4ab7](https://github.com/ManethonSega/Unearth/commit/eaf4ab743142a1eaf8ec89fc6771d4b51aae9210), which differs from the independently qualified PR #16 merge only in documentation. Locked Rust 1.89 local build and 12 focused Xel adapter tests passed, including stale provenance refusal. [Exact hosted independent/combined and browser qualification](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51070257082) PASS on `0fa54cd`: 576 Rust tests, 11 kernel-journal and 10 correlation cases, four combined cases, and exact reference-backed full NIST output. [Broader standalone regression](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51070257210/job/157688726800): all 382 Python tests passed, then the existing reviewed-imaging renewal check failed closed in the loopback CIFS lab (`Fresh exact independent retained image review required`). The previous package candidate ultimately passed its regression/build/reload on retry ([50993626484](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50993626484)); the renewal code and harness are unchanged by this repin. New candidate package build still running; independent reload cannot proceed unless both prerequisites pass. [Virtual lab](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51070257036): 3/3 jobs passed (actual guest virtual USB, ZFS/SMB, CIFS). [Evidence and scope](REPAIRED_UNEARTH_INTEGRATION.md#latest-qualified-unearth-main-repin-22-december-2026). The previous results below are historical. The metadata-only positive gate, physical/multi-TiB gates and production restrictions remain unchanged. No promotion or Run 21.

## Current Run 20 extension, 22 December 2026

The isolated repaired Unearth + TSK adoption is in [feature/run20-unearth-integration-work](https://github.com/ManethonSega/Xel-USB-Importer/tree/feature/run20-unearth-integration-work), with a separate [exact package candidate](https://github.com/ManethonSega/Xel-USB-Importer/tree/feature/run20-unearth-adoption-candidate). [Evidence and procedure](REPAIRED_UNEARTH_INTEGRATION.md#verified-adoption-candidate-evidence-22-december-2026): exact independent/combined and desktop/mobile search PASS, actual standalone package/no-network recovery PASS, virtual lab 3/3 PASS. Broader regression retry and independent reload pending; strict original metadata-only positive benchmark remains negative. Main and qualified active runtime unchanged. No original media, release, hardware qualification or successor run. Historical consolidation record follows.

# Consolidated repository baseline

21 December 2026. Sega authorized merging the development history after Run 19 so later runs build on all earlier accepted features, corrections and integrations. The canonical development branch is main; the software remains NO-GO for original media and production. No Run 20 started, no release, permission expansion or activation.

## Integration decision

The merge retains main's former head `35d2c61c657cf22f34f66cec831414f52622a550`, the verified Run 19 closure `54b2ca0f4867dbdd8f7da03e1f4e173c2321a38e`, and the early Run 18 candidate `147934df1ebaf3dae12f81f5971da11a4acd1b2c` as parents. The latter diverged by one commit and had a failing standalone qualification (GPT import timeout, reload skipped). Its commit history is kept, but **the tree deliberately retains the newer qualified implementation**, not the earlier failed code. Main's distinct commit only changed AGENTS.md and RUN_EXECUTION_PROTOCOL.md; both run-splitting rules already exist in the Run 19 version, which additionally contains Sega's later verification cadence. No policy loss.

The early stream candidate's seven changed paths were compared with the current tree. The persistent TSK stream, bounded rotation/fresh EOF, actual multi-frame CIFS checks, test cases and reviewed-import release handling are all present in the newer tree, with subsequent challenge/framing, terminal drain, bounded reaping/quarantine and single-chunk dispatch corrections. The earlier preparation report and failed CI are retained in [Run 18](RUN_18.md). Restoring the old implementations would regress those corrections. The merge does not overwrite the newer versions.

The only tree changes relative to the Run 19 closure are Markdown presentation and current-status documentation. No runtime, test, workflow, build, deployment or dependency file is changed. The qualified implementation remains [`fc6d03e28fdf2bd3f903d221a7646baf35eef45e`](https://github.com/ManethonSega/Xel-USB-Importer/commit/fc6d03e28fdf2bd3f903d221a7646baf35eef45e), [standalone CI](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50765981057) and [virtual CI](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50765981008), six successful jobs. Main-triggered checks are separate; do not claim new exact merge-commit CI passed until actual results arrive. No automatic release.

## Branch provenance and cleanup

The following heads existed immediately before consolidation. Once the merge is verified to contain them, their feature refs are redundant; branch names may be removed without deleting commit history. The exact commit links preserve the evidence even if a ref is gone. Check a fresh branch head and open PRs before deleting; do not delete any branch with new unique work.

| Branch | Pre-consolidation head |
| --- | --- |
| `feature/run18-option-c` | [`2e1fc9f666dc01483673f9236f7ccaf81cd73c31`](https://github.com/ManethonSega/Xel-USB-Importer/commit/2e1fc9f666dc01483673f9236f7ccaf81cd73c31) |
| `feature/run18-stream-candidate` | [`147934df1ebaf3dae12f81f5971da11a4acd1b2c`](https://github.com/ManethonSega/Xel-USB-Importer/commit/147934df1ebaf3dae12f81f5971da11a4acd1b2c) |
| `feature/run19-copy-policy-candidate` | [`9d202f963f4992dee37b02d83e26bb75de0480fb`](https://github.com/ManethonSega/Xel-USB-Importer/commit/9d202f963f4992dee37b02d83e26bb75de0480fb) |
| `feature/run19-full-domain-candidate` | [`25899f339a48652683b1a04d5464b05e3a8db511`](https://github.com/ManethonSega/Xel-USB-Importer/commit/25899f339a48652683b1a04d5464b05e3a8db511) |
| `feature/run19-imaging` | [`54b2ca0f4867dbdd8f7da03e1f4e173c2321a38e`](https://github.com/ManethonSega/Xel-USB-Importer/commit/54b2ca0f4867dbdd8f7da03e1f4e173c2321a38e) |
| `feature/run19-inflight-death-candidate` | [`a31a9305f5caee6c7e07e8641139b5127f712a99`](https://github.com/ManethonSega/Xel-USB-Importer/commit/a31a9305f5caee6c7e07e8641139b5127f712a99) |
| `feature/run19-map-checkpoint-candidate` | [`bb460a026f2caaab3db24b09ab7df0dbcb6f7078`](https://github.com/ManethonSega/Xel-USB-Importer/commit/bb460a026f2caaab3db24b09ab7df0dbcb6f7078) |
| `feature/run19-preview-admission-candidate` | [`07198f8c596a1bb581e12ef67ea97771c4b054ad`](https://github.com/ManethonSega/Xel-USB-Importer/commit/07198f8c596a1bb581e12ef67ea97771c4b054ad) |
| `feature/run19-registry-imaging-candidate` | [`f57f784db59fb187efa16f127bc7dc06f33480b6`](https://github.com/ManethonSega/Xel-USB-Importer/commit/f57f784db59fb187efa16f127bc7dc06f33480b6) |
| `feature/run19-reports-browser-candidate` | [`fc6d03e28fdf2bd3f903d221a7646baf35eef45e`](https://github.com/ManethonSega/Xel-USB-Importer/commit/fc6d03e28fdf2bd3f903d221a7646baf35eef45e) |
| `feature/run19-selected-domain-candidate` | [`af64fafbc38e2a8a1c45033de01352086e8a2bce`](https://github.com/ManethonSega/Xel-USB-Importer/commit/af64fafbc38e2a8a1c45033de01352086e8a2bce) |
| `main` | [`35d2c61c657cf22f34f66cec831414f52622a550`](https://github.com/ManethonSega/Xel-USB-Importer/commit/35d2c61c657cf22f34f66cec831414f52622a550) |

## Historical documentation

- [Previous detailed README (immutable Run 19 closure)](https://github.com/ManethonSega/Xel-USB-Importer/blob/54b2ca0f4867dbdd8f7da03e1f4e173c2321a38e/README.md), including historical screenshots, architecture, past CI links and all prior run summaries.
- [Original five runs](FIVE_RUNS.md), [master plan](../tasks/plan.md), [current remaining runs](REMAINING_RUNS.md), [earlier audit](OPEN_ENDED_AUDIT.md), [component consolidation](RUN_16.md).
- [All 44 requirements](REQUIREMENTS.md), [hardware acceptance](ACCEPTANCE.md), [scope and original specification](Xel_USB_Importer_Functional_Specification.md), [Run 19](RUN_19.md), [Run 18](RUN_18.md), [Run 17D](RUN_17D.md).
- All run reports, evidence, historical screenshots, tests and original Git commits remain in the repository. No data or product functionality was removed.
