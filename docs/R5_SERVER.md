# Run 23H-R5 | 32 requirements

The [original 29](RUN_23H_R5.md) and their data protections remain in scope. This update adds live categories, folder review, in-place settings, consolidated navigation and server job tracking. No new privileges, credentials, limits or dependencies. The existing SQLite status and USB journal store job receipts.

* R5-30. An accepted scan, recovery or USB image runs on TrueNAS even when the browser disappears. No scan alone authorizes export.
* R5-31. Four slots must allow four distinct drives to image concurrently, or a mix of recovery work and imaging. Changing a client or losing a source must leave unrelated jobs alone.
* R5-32. A fresh client reads current state and results, including errors and queued work. Retrying the same submission must never create a second job.

Use disposable data, known bytes, client disconnects and fresh browser sessions in C, D+ and Combined. Distinguish software evidence from physical shutdown and performance.
