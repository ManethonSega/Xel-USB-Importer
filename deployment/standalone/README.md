# Standalone offline package

The operator's final package includes the application, Python runtime and locked
Python dependencies, bundled web assets, GNU ddrescue, The Sleuth Kit (mmls,
fls, icat), TestDisk, PhotoRec and their OS libraries. TrueNAS supplies the
container/VM runtime and the authorized storage mount, not the recovery commands.
No separate tool installation, runtime Internet connection or runtime package
downloads are part of the application workflow.

## Run 3 development recipe

The Dockerfile is a build-time recipe, not an already built installer. OS packages
and Python packages are acquired by the developer during packaging and are inside
the resulting image. No package is downloaded by the app. Do not mount devices
or give this image privileged access. It runs as a non-root identity by default.

From the repository root on a suitable builder:

```sh
sh deployment/standalone/build_bundle.sh
```

This builds the OCI image, executes its bundled recovery tools against a
disposable whole-disk fixture with no network or device passthrough, checks
Python dependency consistency, then exports a single offline image archive,
a SHA-256 sidecar and a build dependency inventory. It refuses to overwrite an
existing artifact. If qualification fails, no new archive is exported.
This is a **developer-only build**, not an instruction for Xel to test now.

On a future offline installation the archive can be loaded by the platform
runtime, subject to the selected C or D+ deployment procedure. In Option C
the final VM package must include the necessary runtime and this image or an
equivalent complete Linux environment. The TrueNAS host must not be modified
with unsupported package installations. Both methods still need hardware
and storage integration evidence, including least privilege, access revocation,
and reliable controller/SMB behavior.

## Release gate

- Run 3 adds the recipe and a tool qualification script. The development
  environment has no Docker/Podman or GNU ddrescue/TSK/TestDisk/PhotoRec
  executables. Neither the OCI archive nor the native tools were built or
  qualified here.
- Run 5 must lock the base image by digest and record exact native package
  versions and transitive dependencies, software bill of materials, checksums,
  distribution licenses/notices and offline installation/upgrade/rollback
  evidence. Include any required guest USB, filesystem and SMB components in the
  Option C guest package. An OCI image alone is not a VM installation artifact.
- Prove offline start, sign-in, image acquisition, inspection, selected
  extraction and both recovery methods using the bundled tools. Test source
  protection and process shutdown separately. Never silently fall back to a
  fixture engine when a real operation is requested.
- No live candidate is delivered before the relevant qualification gates pass.
