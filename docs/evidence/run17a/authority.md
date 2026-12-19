# C independent holder-state evidence

RED against Run 17: four missing durable-journal behaviours and failed
worker startup cleanup (child wait not called). A separate RED protection
failure case left busy=0 despite uncertain temporary descriptor. GREEN:
18 focused C tests, 17 passed and one executor AF_UNIX restriction skip;
5/5 packaging contract tests passed. No actual guest/USB or Docker locally.
A marker is written with fsync before temporary protection or worker open,
and cleared only after confirmed locally owned release. Missing/bad state
refuses admission; concurrent ownership refuses the lock; restart with a
valid nonempty journal blocks all C activity independent of event epoch
or kernel device number. No user-facing reset, no extra privileges.

Operational prerequisite (guest only): provision reviewed root-owned
0700 /var/lib/xel-importer-authority, then run one-time
`python3 -m xel_importer.c_authority init-state` from the installed guest code
before first start. The service uses systemd StateDirectory. Never run
init-state to recover a missing or uncertain state. Stop the service and
all workers, independently examine journal and actual exclusive holders,
and request administrator-reviewed recovery before any state replacement.
Actual restart/review requires a disposable dedicated-controller guest.
Official UDisks2 Block.OpenDevice documentation:
https://storaged.org/doc/udisks2-api/latest/gdbus-org.freedesktop.UDisks2.Block.html
Read-only FD access does not prove source exclusion, automount prevention or
stable medium identity. Keep candidate unintegrated pending guest lab.
