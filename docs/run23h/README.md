# Reproduce the migration and file interruption checks

Use a disposable local directory with the test dependencies and packaged xel-fs-reader on PATH. The migration test starts the [previous application](https://github.com/ManethonSega/Xel-USB-Importer/tree/bf35bdf4463b5df0bd63b19054125f17f59d0754) against a new temporary directory for each method. It saves a job, a destination, a preference and a FAT image, then marks its index as running to simulate an interruption. The current app opens the same state and must recover the index from the file alone. The older D+ state covers the shared database, not an earlier managed D+ installer.

From the repository root, run these checks with a complete checkout that includes the previous commit.

```bash
set -eu
d=$(mktemp -d)
mkdir "$d/before"
git archive bf35bdf4463b5df0bd63b19054125f17f59d0754 xel_importer | tar -x -C "$d/before"
for choice in C D+; do
  PYTHONPATH="$d/before:$PWD/deployment/truenas" python docs/run23h/previous_state.py "$d/$choice" before "$choice"
  PYTHONPATH="$PWD" python docs/run23h/previous_state.py "$d/$choice" "$choice"
done
PYTHONPATH="$PWD:$PWD/deployment/truenas" python docs/run23h/reconnect_file.py
```

The interruption test replaces the input channel with a FAT disk in memory. It interrupts the read after the first megabyte reaches the temporary file. Only the connection ID changes on return. The native reader, UI API, transfer scheduler, destination files and checksum export run locally. Neither check requires a physical USB drive or changes TrueNAS.

For the simulated D+ app update, run `PYTHONPATH=deployment/truenas python docs/run23h/resize_app.py`. The test substitutes a temporary folder for the root-owned installation path. It checks idle deferral, the requested Compose configuration and recovery after losing the host response. It cannot establish the kernel limits on a real NAS.
