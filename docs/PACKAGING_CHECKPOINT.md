# Packaging infrastructure checkpoint (between Runs 3 and 4)

**Current status:** [Run 14 audit (0.14.0)](RUN_14_AUDIT.md) and [exact package evidence](evidence/run14/README.md). [Post-Run-5 audit (0.5.1)](OPEN_ENDED_AUDIT.md) is historical. Historical results below remain revision-specific.

Parent: Run 3 commit `cf0d1264d066691ee1e32dea98e7cfc45a3c7033`. The user requested
continuous packaging and testing of the actual bundled software, not just
simulated command construction. All 44 baseline requirements and open hardware
qualification blockers are retained. This is additional infrastructure work,
not a new development run or an operator-ready release.

## Changes

- [GitHub Actions workflow](../.github/workflows/standalone.yml): automatic
  pushes, PRs and manual starts, read-only repository permission, three jobs
  (Python/browser regression, native/runtime image build, independent archive
  load and offline native/runtime retest). Failures remain visible, build logs
  are artifacts, the archive is explicitly unqualified development-only.
- [Standalone packaging](../deployment/standalone/README.md): actual runtime
  image includes the six executable tools, shared OS libraries, TLS support,
  locked Python wheels, app and assets. Base digest resolved at build time;
  wheels hashed then installed without runtime network. The output inventory
  records resolved packages, native binary and wheel hashes. Archive checksum,
  identity, revision and config companion hashes checked before loading.
  Build and load tests use `--pull never --network none`, read-only root,
  non-root user, no USB device/host mounts and no capabilities.
- Native qualifier runs ddrescue same-map acquisition, TSK live and deleted
  extraction, PhotoRec selected free-space carving and TestDisk version check
  (repair deliberately unavailable), then compares disposable original bytes.
- Production-image smoke uses only stdlib plus the application to exercise
  trusted HTTPS, sign-in, session/CSRF boundaries, file import, image, detached
  extraction, both recovery modes, SHA verification and sign-out.
- Packaging contracts exercise fail-closed export, digest verification,
  clean-load orchestration and no-overwrite semantics with a controlled fake
  Docker CLI; the fake CLI is not a native qualification.
- C guest and D+ compose examples share one local preloaded image, correct
  entrypoint and state path, never pull at runtime, and expose no physical
  devices. Only development/test configuration; no deployment took place.

## Local verification

| Check | Evidence |
| --- | --- |
| Python regression suite | **56 passed** in 18.995 seconds, including four packaging contract tests. |
| Source-checkout end-to-end TLS/API smoke | Passed with developer-only `--allow-missing-tools`; no actual container or native binaries involved. |
| Native tool probe | Exit 2; all six executable checks blocked, original fixture unchanged. |
| Shell, YAML, Python and JavaScript syntax | Passed local syntax and static YAML isolation checks; not Docker Compose or GitHub runner execution. |
| Full desktop/mobile browser | Blocked: matching Playwright browser executable is missing locally. The live HTTPS portion passed. |
| Native build/reload | Not executable locally: Docker and Podman absent. |
| TrueNAS, actual USB and SMB | Not qualified; not attempted. |

The full GitHub Actions run must be inspected against the published commit
before reporting native/OCI or browser test success. If no runner execution is
reported, this remains a configured but unexecuted CI gate.

Commands:

```sh
python -m unittest discover -s tests -v
python -m compileall -q xel_importer deployment tests
node --check xel_importer/static/app.js
for script in deployment/standalone/*.sh; do sh -n "$script"; done
PYTHONPATH=. python deployment/standalone/offline_smoke.py --allow-missing-tools
PYTHONPATH=. python deployment/standalone/qualify.py
```

Independent actual package tests (on suitable builder/clean runner):
`build_bundle.sh`, `verify_bundle.sh`, and the GitHub workflow.

## Release boundary

This infrastructure does not make production recovery workers or physical
USB access qualified. The native CLI tests and the packaged app workflow
are distinct: the app's Run 3 worker is still a fixture worker. Actual
native integration, guest/runtime package completion, OS dependency snapshot
and complete SBOM/license evidence, hardware and SMB qualification, full release
testing and the remaining Run 4/5 requirements still stand. Do not use originals.

## First GitHub Actions execution

[Run 50325868332](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50325868332) tested commit `cf07e9cd7ca71fe1e5a3344941d1389dfc90f5d6`. The real standalone build passed: all six native checks (TestDisk version only), the unchanged fixture assertion and the packaged offline application smoke passed, and the development archive was exported. The Python regression step passed. Desktop browser passed but mobile browser timed out on a completed-job selector because the smoke used an unscoped earlier job. The clean-runner reload was correctly skipped. The follow-up explicitly tracks the submitted job ID, scopes the report to that job and repeats CI. This identifies a test synchronization defect, not evidence that the underlying import failed. Physical media and native worker integration are still unqualified.
