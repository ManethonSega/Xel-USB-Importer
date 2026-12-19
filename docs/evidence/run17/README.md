# Run 17 exact local candidate evidence

- Baseline GitHub main d00c63917fded9023facf1c8c04e8d6f26959927, baseline regression workflow 50519198865 successful.
- [Baseline audit reproduction](baseline-injections.txt): three false-success demonstrations, and two prior map/chain faults. All inputs disposable.
- [Red publication](red-publication.txt): four tests, five expected failing cases (image and map replacement are subtests).
- [Red security](red-security.txt): six tests, eight expected failures (three role subtests).
- [Focused intermediate green](green-focused.txt): eleven focused tests; the final suite below also adds uncertain worker-open reservation test.
- [Final local regression](regression.txt): 204 executed/reported, 202 passed, two skipped (Unix socket binding is prohibited in this executor). All 12 Run 17 regression methods passed. No claim that skipped socket tests passed.
- Final `python -m pip check`, compileall, Node syntax, standalone shell syntax and git diff --check passed.
- [Screenshot log comparison](screenshot-coverage.txt) and logging fix. New screenshots not visually inspected; no new gallery images claimed.
- Packaged regression is wired into Dockerfile and test_image.sh. Docker, installed native reader and ddrescue unavailable in the local executor. Exact remote CI including independent build/reload and actual browser artifacts is required; result pending at commit creation. Use the commit's linked Actions runs, not baseline evidence.
- Strict phase PARTIAL regardless of CI because genuine shared publication containment, authorized scoped CIFS and durable independent authority gate remain incomplete. See [Run 17A](../../RUN_17A.md).

## CI correction

The initial exact [workflow 50522924381](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50522924381)
failed its Docker build context check because the two new test files were
excluded by .dockerignore. Fixed the narrow allowlist, added a red/green
packaging context contract and build/reload invocation assertions.
[Failure and correction](package-context.txt). Five local packaging tests pass.
The corrected commit's own build/reload workflow is the required gate.

The next [workflow 50523068944](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50523068944)
exposed a second test design issue: packaged native acquisition did not call
the synthetic reader fault injection. The correction injects on the selected
engine's actual checkpoint and requires a positive assertion that injection
occurred. Five local publication methods passed. Final local full suite
after the context correction: 205 reported, 203 passed, two socket skips;
the engine-aware test refinement was rerun focused. [Detailed record](package-context.txt).

Initial regression job 155892070190 reached the isolated CIFS lab and
failed on the historical share-label request fixture. The lab now requests
the exact path and additionally asserts rejection of a broader grant and
read-only share preflight. The stricter production boundary is unchanged.
