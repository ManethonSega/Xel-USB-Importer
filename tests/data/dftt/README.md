# External ground-truth disk images (test-only)

Brian Carrier, Digital Forensics Tool Testing (DFTT), February 2004.
These are the original, unmodified public GPL-licensed archives, each containing the raw image plus the author's README, COPYING-GNU.txt, results form and original description. Do not mount, boot or execute image contents; use only the fixed sealed read-only qualification reader. These are not user data. The archives are included intact to permit offline testing. The original corresponding editable source for these test images is the raw image in each archive; preserve the author's included notices. Verify the archived license texts before redistribution.

| Archive | Source description | Original download | Archive SHA-256 |
| --- | --- | --- | --- |
| 6-undel-fat.zip | [DFTT #6](https://dftt.sourceforge.net/test6/index.html) | [SourceForge](https://sourceforge.net/projects/dftt/files/Test%20Images/6_%20FAT%20File%20Recovery%20%231/6-undel-fat.zip/) | `75886edee473a9e4a6e9bc2386ec9ba3f3fa926b9b29d57ff78204e3d33709e5` |
| 7-undel-ntfs.zip | [DFTT #7](https://dftt.sourceforge.net/test7/index.html) | [SourceForge](https://sourceforge.net/projects/dftt/files/Test%20Images/7_%20NTFS%20File%20Recovery%20%28and%20Leap%20Year%29%20%231/7-undel-ntfs.zip/) | `be2a85eb4e4e210d0c974254483d5ecacd4ea23f1e19f2110249ba306f72b5b7` |

Both archive SHA-256s match the SourceForge download metadata retrieved on 2026-12-19; both raw images also match the author's published image MD5. Raw SHA-256 and published expected file MD5/length are fixed in `deployment/standalone/qualify_dftt.py`. MD5 is used only for comparison with historical ground truth; SHA-256 pins the ZIP and input bytes. A file's recovered bytes must match its original size AND checksum. Incorrect, ambiguous, missing or fragmented results are reported separately. The 11 exact cases observed with TSK 4.12.1 (three contiguous FAT, eight NTFS including alternate stream and fragmented data) are a build/reload gate. The three FAT fragmented cases remain diagnostic coverage and are not claimed accepted. Published NTFS metadata addresses test extraction, not independent path reconstruction.
