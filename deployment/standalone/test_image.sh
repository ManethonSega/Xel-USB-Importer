#!/bin/sh
# One common strict gate for a built or reloaded image. No mounts, host devices,
# extra capabilities, runtime pulls, or network except internal loopback.
set -eu
image="${1:?Supply an existing local image tag or ID}"
run() {
    docker run --rm --pull never --network none --read-only --cpus 2 --memory 4g \
        --tmpfs /tmp:rw,noexec,nosuid,nodev,size=256m \
        --tmpfs /run/xel-recovery:rw,noexec,nosuid,nodev,size=256m,nr_inodes=2048,mode=0700,uid=10001,gid=10001 \
        --cap-drop ALL --security-opt no-new-privileges \
        --entrypoint python "$image" "$@"
}
run -m pip check
run /opt/xel-run225-tools/qualify_run225_tools.py /opt/xel-importer/tests/data/dftt/7-undel-ntfs.zip
run /opt/xel-importer/qualify.py
run /opt/xel-importer/deployment/standalone/qualify_dftt.py /opt/xel-importer/tests/data/dftt
run /opt/xel-importer/deployment/standalone/qualify_run20_fat.py /opt/xel-importer/tests/data/dftt
run -m unittest --verbose test_run20_recovery test_unearth_integration
run -m unittest --verbose test_run21_catalog test_run21_media
run /opt/xel-importer/qualify_run21.py
# Actual repaired fork + TSK, offline, using the exact installed binary and pin.
docker run --rm --pull never --network none --read-only --cpus 2 --memory 4g \
    --tmpfs /tmp:rw,noexec,nosuid,nodev,size=1536m \
    --tmpfs /run/xel-recovery:rw,noexec,nosuid,nodev,size=256m,nr_inodes=2048,mode=0700,uid=10001,gid=10001 \
    --cap-drop ALL --security-opt no-new-privileges -e XEL_EXPERIMENTAL_UNEARTH=1 \
    --entrypoint python "$image" /opt/xel-importer/qualify_large_unearth.py /opt/xel-importer/native-corpus/dfr-01-ext.dd.bz2
# Candidate diagnostics only; never generic engine or recovered-partition qualification.
run /opt/xel-importer/deployment/standalone/qualify_run20_isolation.py
run /opt/xel-importer/deployment/standalone/qualify_run20_discovery.py
run -m unittest discover -s /opt/xel-importer/tests -p test_run16.py --verbose
run -m unittest --verbose test_run17_publication
run -m unittest --verbose test_run17c_atomic test_run17c_confinement
run -m unittest --verbose test_run17d_archive test_run17d_import test_mount_id_fresh test_run18_operator_scope
run /opt/xel-importer/qualify_resources.py
run /opt/xel-importer/qualify_c.py
run /opt/xel-importer/qualify_native.py /opt/xel-importer/native-corpus
run /opt/xel-importer/qualify_run9.py
run /opt/xel-importer/qualify_run11.py
run /opt/xel-importer/qualify_run14.py /opt/xel-importer/native-corpus
run -m unittest --verbose test_run14
run /opt/xel-importer/qualify_run15.py --require-envelope --skip-large-selected
# The separate sparse >4 GiB selected acquisition reserves full logical
# capacity. No host paths or capability changes; retain the same 2 CPU / 4g cap.
docker run --rm --pull never --network none --read-only --cpus 2 --memory 4g \
    --tmpfs /tmp:rw,noexec,nosuid,nodev,size=6g --cap-drop ALL --security-opt no-new-privileges \
    --entrypoint python "$image" /opt/xel-importer/qualify_run15.py --require-envelope --large-selected-only
# Full byte-for-byte output is dense (no GNU sparse option). A dedicated
# 6 GiB test-only memory cap accommodates the >4 GiB disposable tmpfs output;
# the earlier concurrency and selected gates retain their 4 GiB hard caps.
docker run --rm --pull never --network none --read-only --cpus 2 --memory 6g \
    --tmpfs /tmp:rw,noexec,nosuid,nodev,size=6g --cap-drop ALL --security-opt no-new-privileges \
    --entrypoint python "$image" /opt/xel-importer/qualify_run15.py --require-envelope --large-whole-only
run -m unittest --verbose test_run15
run -m unittest --verbose test_recovery_scan
run -m unittest --verbose test_c_authority
run -m unittest --verbose test_dplus_authority
# Keep developer HTTP test-client dependencies out of the offline runtime.
# The normal HTTP tests run in the locked regression and the actual packaged
# HTTPS/CIFS browser runs independently on build and reload runners.
run -m unittest --verbose \
  test_dplus_profile.ProfileTests.test_exact_profile_and_claim_revocation \
  test_dplus_capture.NativeDplusCaptureTests.test_descriptor_protocol_only_receives_regular_output_map_and_cancel \
  test_dplus_capture.NativeDplusCaptureTests.test_dynamic_registry_new_authority_epoch_invalidates_operator_grant \
  test_dplus_capture.NativeDplusCaptureTests.test_native_pass_copies_only_newly_rescued_bytes \
  test_dplus_capture.NativeDplusCaptureTests.test_new_rescued_ranges_exclude_retained_bytes_and_refuse_regression
# Alternate hard envelope, independently observed within the runtime.
docker run --rm --pull never --network none --read-only --cpus 1 --memory 2g \
    --tmpfs /tmp:rw,noexec,nosuid,nodev,size=128m --cap-drop ALL --security-opt no-new-privileges \
    --entrypoint python "$image" /opt/xel-importer/qualify_run9.py --envelope
run /opt/xel-importer/offline_smoke.py
run /opt/xel-importer/lifecycle_smoke.py
run /opt/xel-importer/probes/ddrescue_probe.py
