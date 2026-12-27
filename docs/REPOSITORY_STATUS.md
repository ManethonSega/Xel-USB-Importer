## Run 23 consolidation, 27 December 2026

The application, tests, installation files and [software acceptance evidence](evidence/run23/release.md) are together on `main`. The [tested revision](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c) and [package receipt](evidence/run23/receipt-cd90b59.json) identify the exact offline build. The documentation and screenshot changes leave the application and deployment files unchanged.

| Branch before consolidation | Last commit | Commits outside the combined history |
| --- | --- | ---: |
| `main` | [37d922b](https://github.com/ManethonSega/Xel-USB-Importer/commit/37d922bd4ceedfcd991ceab18d23a12b58917661) | 0 |
| `feature/run23` | [cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/commit/cd90b59b56345b90d4ee087db2741bc2c75d329c) | 0 |
| `feature/run23-work` | [772884b](https://github.com/ManethonSega/Xel-USB-Importer/commit/772884b2b94eeb53d8859cfca89b0bfb5313eca9) | 0 |

The combined branch included [69 commits beyond the previous main](https://github.com/ManethonSega/Xel-USB-Importer/compare/37d922bd4ceedfcd991ceab18d23a12b58917661...772884b2b94eeb53d8859cfca89b0bfb5313eca9) and [three beyond the tested revision](https://github.com/ManethonSega/Xel-USB-Importer/compare/cd90b59b56345b90d4ee087db2741bc2c75d329c...772884b2b94eeb53d8859cfca89b0bfb5313eca9). All comparisons use commit IDs so the links survive branch cleanup. Run 24 remains a separate physical trial.

## Branch cleanup before Run 23, 27 December 2026

`main` was the only remaining branch. Before deletion, each of the four feature branches had zero commits outside [`main` at 2a694ba](https://github.com/ManethonSega/Xel-USB-Importer/commit/2a694bac68f788107dcb0b0ec5cefcd753155e6c). All four tips remain reachable in its history. No open pull request used these branches.

| Deleted branch | Last commit | Commits ahead of main |
| --- | --- | ---: |
| `feature/run22-5-truenas-import-active` | [`f7f6034`](https://github.com/ManethonSega/Xel-USB-Importer/commit/f7f6034109c93a7ede3f17ac97b2b59a72db71e5) | 0 |
| `feature/run22-5-truenas-import-candidate` | [`f7f6034`](https://github.com/ManethonSega/Xel-USB-Importer/commit/f7f6034109c93a7ede3f17ac97b2b59a72db71e5) | 0 |
| `feature/run22-5-truenas-import-work` | [`7b46192`](https://github.com/ManethonSega/Xel-USB-Importer/commit/7b461924170fc047ec7cd1bbaf43aaea4cdf2216) | 0 |
| `feature/run22-dplus-feasibility` | [`e6b653d`](https://github.com/ManethonSega/Xel-USB-Importer/commit/e6b653db989b8f8642d0694bc98f9c6601c05683) | 0 |

## Run 22.5 consolidation, 27 December 2026

The [implementation](https://github.com/ManethonSega/Xel-USB-Importer/tree/f7f6034109c93a7ede3f17ac97b2b59a72db71e5) includes the history of the Run 22 D+ feasibility branch, the Run 22.5 active, candidate and work branches and the previous main tip `e6b653d`. Main received the implementation and [evidence](evidence/run22-5/automatic-continuation.md) by fast-forward. The feature branches were retained at that point and removed in the cleanup above. The earlier branch counts below are historical.

## Previous branch state · 23 December 2026

`main` is the repository's sole branch. Before deletion, all six feature refs were compared directly with `main`; each had zero unique commits and zero unique files. The refs were therefore redundant, not unmerged work. Their commits remain reachable through `main` and the immutable commit links below.

| Former branch | Ahead of `main` | Behind `main` before deletion |
| --- | ---: | ---: |
| `feature/run20-recovery-active` | 0 | 30 |
| `feature/run20-recovery-candidate` | 0 | 32 |
| `feature/run20-unearth-active` | 0 | 28 |
| `feature/run20-unearth-adoption-candidate` | 0 | 12 |
| `feature/run20-unearth-integration-work` | 0 | 12 |
| `feature/run21-recovery-work` | 0 | 2 |

Workflow triggers now match the branch state: Run 21 integration runs for pull requests and pushes to `main`; the two historical Unearth evaluation workflows remain available by manual dispatch only. Historical run reports keep former branch names as provenance.

## Run 20 integration · 22 December 2026

Use `main` as the development baseline. The integration work and adoption candidate share one history. The former Run 19 baseline and earlier Run 20 qualification results are recorded below.

[Decision, exact tests and limitations](RUN_20_ACCEPTANCE.md) · [Operator procedure](RECOVERY.md#experimental-repaired-unearth-extension-run-20)

## Run 20 branch consolidation

The merge joins the Git history of `main` at `188693f` with the original Unearth evaluation at `1cda9e7`. All five feature branch tips are included. Their feature refs were removed after the zero-unique-commit audit; the exact commit links below preserve the historical evidence. Use `main` for current code.

| Former branch at consolidation | Tip | Contribution |
| --- | --- | --- |
| `feature/run20-recovery-active` | [`51e57b0`](https://github.com/ManethonSega/Xel-USB-Importer/commit/51e57b061392100d84ff3454a7f50440cc564a5c) | Recovery closure and documentation, already included |
| `feature/run20-recovery-candidate` | [`d02cef3`](https://github.com/ManethonSega/Xel-USB-Importer/commit/d02cef363b14b6aa04c634908b1ba74904db4bc6) | Core recovery implementation, already included |
| `feature/run20-unearth-active` | [`1cda9e7`](https://github.com/ManethonSega/Xel-USB-Importer/commit/1cda9e73447e843ba073be5b0b026a5a31571319) | Three original evaluation commits incorporated by this merge |
| `feature/run20-unearth-adoption-candidate` | [`188693f`](https://github.com/ManethonSega/Xel-USB-Importer/commit/188693f0a94997365b21237221fe921c0440aec5) | Tested fork integration and acceptance record, identical to the previous main tip |
| `feature/run20-unearth-integration-work` | [`188693f`](https://github.com/ManethonSega/Xel-USB-Importer/commit/188693f0a94997365b21237221fe921c0440aec5) | Same implementation and documentation as the adoption candidate |

The divergent branch added six files without conflicting with current code. Its [evaluation](UNEARTH_EVALUATION.md), [unmodified results](evidence/unearth/unmodified-02a99a1.json), [patched results](evidence/unearth/patched-cbdc529.json), [comparison script](../tests/qualify_unearth_candidate.py), [test patch](../tests/unearth_ext4_alignment.patch) and [isolated workflow](../.github/workflows/unearth-evaluation.yml) reproduce the early upstream experiment. The [accepted fork](RUN_20_ACCEPTANCE.md) remains pinned to `eaf4ab7`. The comparison workflow uses the older upstream revision in isolation.

### Historical checkpoints

Earlier branch and pending statuses below describe their original revisions. The initial standalone failure on `0fa54cd` passed on the [unchanged retry](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51070257210/attempts/2). [`c9fc252`](https://github.com/ManethonSega/Xel-USB-Importer/commit/c9fc2520f6d950cad3997efdfcb6e7009aa80e0b) addresses the reproducible pause race.


## Earlier Run 20 extension, 22 December 2026

The isolated repaired Unearth + TSK adoption and its exact package candidate are preserved at [`188693f`](https://github.com/ManethonSega/Xel-USB-Importer/commit/188693f0a94997365b21237221fe921c0440aec5); their former feature refs were later removed after consolidation. [Evidence and procedure](REPAIRED_UNEARTH_INTEGRATION.md#verified-adoption-candidate-evidence-22-december-2026): exact independent/combined and desktop/mobile search PASS, actual standalone package/no-network recovery PASS, virtual lab 3/3 PASS. Broader regression retry and independent reload pending; strict original metadata-only positive benchmark remains negative. Main and qualified active runtime unchanged. No original media, release, hardware qualification or successor run. Historical consolidation record follows.

# Historical Run 19 consolidation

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
