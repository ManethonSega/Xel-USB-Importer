# Run 23H-R4 | Continue interrupted images

Baseline [R3](RUN_23H_R3.md), commit 77091ae83dbfaa2ea2c09cdfaf701f04b110c8b7. Keep all existing methods and controls.

1. Unplugging a sibling, including delayed partition events, must leave the unchanged protected source running. A replacement must revoke the old reader.
2. Recover closed readers without taking a live reservation. Distinguish a refused open from unconfirmed release.
3. Reopen an existing image in place. Retain the job, selected location, original fingerprint, partial bytes and recovery map. Check the original before appending. Permit manual resume of stopped images. Never restart a stopped or revoked job automatically.
4. Keep overall progress visible alongside the verification phase and preserve it on a failed retry.
5. Check interruption, restart, mismatch, retry, verified bytes and the packaged release on C, D+ and Combined. No new credentials, permissions or production test requirements.
