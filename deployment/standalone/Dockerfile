# syntax=docker/dockerfile:1
# Build-time acquisition only. build_bundle.sh resolves BASE_IMAGE to a digest.
ARG BASE_IMAGE=python:3.12-slim-bookworm
ARG RUST_IMAGE=rust:1.89.0-bookworm
FROM ${RUST_IMAGE} AS unearth-build
ARG RUST_IMAGE
RUN apt-get update && apt-get install -y --no-install-recommends git python3 && rm -rf /var/lib/apt/lists/*
WORKDIR /build/unearth
RUN git init && git remote add origin https://github.com/ManethonSega/Unearth.git \
    && git fetch --depth 1 origin 52b0d1fbfa1b27b75107fac9802430b043d8cff7 \
    && git checkout --detach FETCH_HEAD \
    && test "$(git rev-parse HEAD)" = 52b0d1fbfa1b27b75107fac9802430b043d8cff7 \
    && cargo fetch --locked
COPY deployment/standalone/unearth_license.py /build/unearth_license.py
RUN --network=none cargo build --locked --offline --release --bin unearth \
    && python3 /build/unearth_license.py /build/unearth /build/rust-evidence "${RUST_IMAGE}"

FROM ${BASE_IMAGE} AS media
RUN apt-get update && apt-get install -y --no-install-recommends git curl ca-certificates build-essential automake libtool autoconf pkg-config zlib1g-dev libjpeg-dev libseccomp2
WORKDIR /build
COPY deployment/standalone/run23-media.sh /build/run23-media.sh
RUN sh /build/run23-media.sh fetch
RUN --network=none sh /build/run23-media.sh build

# Keep the NTFS parser inside the two existing recovery programs. No FUSE
# service, mount program or kernel permission is added to the runtime.
FROM ${BASE_IMAGE} AS recovery
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates build-essential automake libtool autoconf pkg-config zlib1g-dev libjpeg-dev libext2fs-dev uuid-dev libncurses-dev libgcrypt20-dev gettext
WORKDIR /build
COPY deployment/standalone/run23-ntfs.sh /build/run23-ntfs.sh
RUN sh /build/run23-ntfs.sh fetch
RUN --network=none sh /build/run23-ntfs.sh build

FROM ${BASE_IMAGE} AS wheels
WORKDIR /build
COPY requirements.lock ./
# Upgrade the existing build and verification tool from one pinned wheel.
RUN echo 'pip==26.3.1 --hash=sha256:5a08f47025d7d2502ca1434017098ba9ad26ab253cbfde8065aa4accc0d22afb' > /build/pip.lock \
    && python -m pip download --require-hashes --only-binary=:all: -d /wheelhouse -r /build/pip.lock \
    && python -m pip install --no-index --find-links=/wheelhouse --require-hashes -r /build/pip.lock \
    && python -m pip download --only-binary=:all: --dest /wheelhouse -r requirements.lock \
    && (cd /wheelhouse && sha256sum *.whl > SHA256SUMS)

FROM ${BASE_IMAGE} AS native-build
RUN apt-get update && apt-get install -y --no-install-recommends gcc libc6-dev libtsk-dev libseccomp-dev dosfstools mtools e2fsprogs ntfs-3g exfatprogs ca-certificates curl && rm -rf /var/lib/apt/lists/*
COPY xel_importer/native/rescue_stream.c /build/rescue_stream.c
RUN gcc -O2 -Wall -Wextra -Werror -fPIC -shared -o /build/rescue_stream.so /build/rescue_stream.c
COPY xel_importer/native/reader.c /build/reader.c
COPY deployment/standalone/make_native_corpus.py /build/make_native_corpus.py
RUN gcc -O2 -Wall -Wextra -Werror -fstack-protector-strong -D_FORTIFY_SOURCE=2 -Wl,-z,relro,-z,now -o /build/xel-fs-reader /build/reader.c -ltsk -lseccomp && python /build/make_native_corpus.py /build/corpus

# Public independent corpus used only by the offline qualification gate.
RUN curl --fail --silent --show-error --location --max-time 60 --max-filesize 2277386 \
    --output /build/dfr-01-ext.dd.bz2 https://cfreds-archive.nist.gov/dfr-images/dfr-01-ext.dd.bz2 \
    && echo '1f98fc96dfc8fe8ae53f51be391f47fcb08065d9f94aafbaa9d6d479382b0cea  /build/dfr-01-ext.dd.bz2' | sha256sum --check

# Approved Run 22.5 binaries and corresponding source in the offline image.
# Lock and verify the actual patched Debian packages; no runtime installation.
FROM ${BASE_IMAGE} AS run225-tools
COPY deployment/standalone/intake_run225_tools.sh /tmp/intake-run225-tools.sh
COPY deployment/standalone/run225-tool-lock.json deployment/standalone/verify_run225_tools.py deployment/standalone/qualify_run225_tools.py /opt/xel-run225-tools/
RUN mkdir /evidence \
    && RUN225_LOCK_FILE=/opt/xel-run225-tools/run225-tool-lock.json sh /tmp/intake-run225-tools.sh \
    && python /opt/xel-run225-tools/verify_run225_tools.py /opt/xel-run225-tools/run225-tool-lock.json /evidence \
    && mv /evidence/source /evidence/licenses /evidence/packages.tsv /evidence/tool-sha256.txt /opt/xel-run225-tools/ \
    && rm -rf /evidence /var/lib/apt/lists/* /etc/apt/sources.list.d/run225-source.sources /tmp/intake-run225-tools.sh

FROM run225-tools AS runtime
ARG SOURCE_REVISION=unknown
ARG BASE_IMAGE
LABEL org.opencontainers.image.title="Xel USB Importer" \
      org.opencontainers.image.revision="${SOURCE_REVISION}" \
      org.opencontainers.image.base.name="${BASE_IMAGE}" \
      org.xel.qualification="development-only"
RUN apt-get update && apt-get install -y --no-install-recommends \
    login=1:4.13.1+dfsg1-0+deb12u1 passwd=1:4.13.1+dfsg1-0+deb12u1 \
    libc6=2.36-9+deb12u15 libc-bin=2.36-9+deb12u15 \
    libpam0g=1.5.2-6+deb12u3 libpam-runtime=1.5.2-6+deb12u3 \
    libpam-modules=1.5.2-6+deb12u3 libpam-modules-bin=1.5.2-6+deb12u3 \
    libzstd1=1.5.4+dfsg2-5+deb12u1 zlib1g=1:1.2.13.dfsg-1+deb12u1 \
    gddrescue sleuthkit libext2fs2 libncursesw6 libuuid1 libjpeg62-turbo libstdc++6 ca-certificates openssl tzdata libseccomp2 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /opt/xel-importer
COPY requirements.lock ./
# BuildKit mounts wheels into the build step rather than retaining them as an
# extra image layer. No network is available for the installation itself.
RUN --network=none --mount=type=bind,from=wheels,source=/wheelhouse,target=/wheelhouse,ro \
    --mount=type=bind,from=wheels,source=/build/pip.lock,target=/tmp/pip.lock,ro \
    cd /wheelhouse && sha256sum -c SHA256SUMS \
    && python -m pip install --no-cache-dir --no-index --find-links=/wheelhouse --require-hashes -r /tmp/pip.lock \
    && python -m pip install --no-cache-dir --no-index --find-links=/wheelhouse -r /opt/xel-importer/requirements.lock \
    && python -m pip check \
    && cp SHA256SUMS /opt/xel-importer/wheel-sha256.txt
COPY --from=recovery /out/bin/ /usr/bin/
COPY --from=recovery /out/media-source/ /opt/xel-importer/media-source/
RUN --network=none cd media-source && sha256sum -c NTFS-SHA256SUMS \
    && test ! -x /usr/bin/ntfs-3g && test ! -x /sbin/mount.ntfs \
    && for tool in /usr/bin/testdisk /usr/bin/photorec; do ldd "$tool" > /tmp/linked && ! grep -Eq 'not found|libntfs' /tmp/linked && "$tool" /version || exit 1; done
COPY --from=media /out/bin/ /usr/bin/
COPY --from=media /out/media-source/ /opt/xel-importer/media-source/
RUN --network=none cd media-source && sha256sum -c SHA256SUMS \
    && ffmpeg -version && ffprobe -version \
    && for tool in /usr/bin/ffmpeg /usr/bin/ffprobe /usr/bin/raw-identify /usr/bin/dcraw_emu; do ldd "$tool" > /tmp/libs && ! grep -q 'not found' /tmp/libs || exit 1; done
COPY xel_importer ./xel_importer
COPY --from=native-build /build/rescue_stream.so ./xel_importer/native/rescue_stream.so
COPY --from=native-build /build/xel-fs-reader /usr/local/bin/xel-fs-reader
COPY --from=native-build /build/corpus ./native-corpus
COPY deployment/standalone/qualify_native.py ./qualify_native.py
COPY --from=unearth-build /build/unearth/target/release/unearth /usr/bin/unearth
COPY --from=unearth-build /build/rust-evidence ./rust-evidence
COPY --from=native-build /build/dfr-01-ext.dd.bz2 ./native-corpus/dfr-01-ext.dd.bz2
COPY tests/qualify_large_unearth.py ./qualify_large_unearth.py
COPY tests/test_unearth_integration.py ./test_unearth_integration.py
COPY deployment/standalone/license_inventory.py ./license_inventory.py
RUN python /opt/xel-importer/license_inventory.py /opt/xel-importer/licenses
COPY deployment/standalone/qualify.py ./qualify.py
COPY deployment/standalone/qualify_resources.py ./qualify_resources.py
COPY deployment/standalone/qualify_run9.py ./qualify_run9.py
COPY deployment/standalone/qualify_run11.py ./qualify_run11.py
COPY deployment/standalone/qualify_run14.py ./qualify_run14.py
COPY tests/test_run14.py ./test_run14.py
COPY deployment/standalone/qualify_run15.py ./qualify_run15.py
COPY deployment/standalone/make_run21_dng.py deployment/standalone/qualify_run21.py ./
COPY tests/test_run15.py ./test_run15.py
COPY deployment/standalone/qualify_dftt.py ./deployment/standalone/qualify_dftt.py
COPY deployment/standalone/qualify_run20_fat.py deployment/standalone/qualify_run20_discovery.py deployment/standalone/qualify_run20_isolation.py ./deployment/standalone/
COPY tests/test_run20_recovery.py ./
COPY tests/test_run21_catalog.py tests/test_run21_media.py ./
COPY tests/test_run16.py ./tests/test_run16.py
COPY tests/test_imaging.py tests/test_run17_publication.py tests/test_run17c_atomic.py tests/test_run17c_confinement.py ./
COPY tests/test_run17d_archive.py tests/test_run17d_import.py tests/test_importer.py tests/test_mount_id_fresh.py tests/test_run18_operator_scope.py ./
COPY deployment/c/udev_inventory.py ./deployment/c/udev_inventory.py
COPY tests/data/dftt ./tests/data/dftt
COPY tests/test_recovery_scan.py ./test_recovery_scan.py
COPY tests/test_c_authority.py ./test_c_authority.py
COPY tests/test_dplus_authority.py ./test_dplus_authority.py
COPY tests/test_dplus_profile.py tests/test_dplus_hotplug.py tests/test_dplus_capture.py ./
COPY tests/test_run225_multi.py tests/test_run225_worker_scope.py tests/test_run225_queue_mount.py tests/test_run225_verified_publish.py tests/test_run225_publish_recovery.py tests/test_run225_mounted_import.py ./
COPY tests/test_run225_generation_control.py tests/test_run225_manifest_pages.py tests/test_run225_mount_broker.py ./
COPY tests/test_run225_c_profile.py tests/test_run225_dplus_generations.py tests/test_run225_generation_journal.py tests/test_run225_generation_controller.py ./
COPY deployment/standalone/qualify_c.py ./qualify_c.py
COPY deployment/c/host_preflight.py deployment/c/source-policy.example.json ./c-preflight/
COPY deployment/standalone/offline_smoke.py ./offline_smoke.py
COPY deployment/standalone/lifecycle_smoke.py ./lifecycle_smoke.py
COPY deployment/dplus/fd_probe.py deployment/dplus/ddrescue_probe.py ./probes/
RUN for tool in ddrescue ddrescuelog mmls fls icat testdisk photorec ffmpeg ffprobe raw-identify dcraw_emu openssl xel-fs-reader unearth blkid rsync; do command -v "$tool" || exit 1; done \
    && (for tool in ddrescue ddrescuelog mmls fls icat testdisk photorec ffmpeg ffprobe raw-identify dcraw_emu openssl xel-fs-reader unearth blkid rsync; do sha256sum "$(command -v "$tool")"; done) > /opt/xel-importer/tool-sha256.txt \
    && python /opt/xel-run225-tools/verify_run225_tools.py /opt/xel-run225-tools/run225-tool-lock.json /opt/xel-run225-tools \
    && unearth --version \
    && python -c 'import hashlib,json; p="/usr/bin/unearth"; print(json.dumps(dict(repository="https://github.com/ManethonSega/Unearth",revision="52b0d1fbfa1b27b75107fac9802430b043d8cff7",binary_sha256=hashlib.file_digest(open(p,"rb"),"sha256").hexdigest())))' > /opt/xel-importer/unearth-provenance.json \
    && mkdir -p /var/lib/xel-importer && chown 10001:10001 /var/lib/xel-importer && chmod 0700 /var/lib/xel-importer
USER 10001:10001
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/opt/xel-importer XEL_NATIVE_FIXTURE_RECOVERY=1 XEL_NATIVE_IMAGING=1 XEL_REQUIRE_SOCKET_TEST=1 XEL_REQUIRE_TOOL_MANIFEST=1
ENTRYPOINT ["python","-m","xel_importer","--state","/var/lib/xel-importer"]
# No default credentials, device access or live configuration.
CMD ["--help"]
