#!/bin/sh
set -eu
dest=/out
src=$dest/media-source
mkdir -p "$src" "$dest/bin"
if [ "$1" = fetch ]; then
    cd "$src"
    curl -fsSL --retry 3 https://codeload.github.com/tuxera/ntfs-3g/tar.gz/refs/tags/2026.12.17 -o ntfs.tar.gz
    curl -fsSL --retry 3 https://codeload.github.com/cgsecurity/testdisk/tar.gz/refs/tags/v7.2 -o testdisk.tar.gz
    sha256sum *.tar.gz
    echo 'ef5265214fb71bcd3afebc03f6b2da613431d15c6500c3135a2dcf45591e026a  ntfs.tar.gz' > NTFS-SHA256SUMS
    echo "f3fe7ec02cafcbe792a4c783976de3a6312963b0ce8a613d38adbcd8bdca0517  testdisk.tar.gz" >> NTFS-SHA256SUMS
    sha256sum -c NTFS-SHA256SUMS
    cp "$0" build-ntfs.sh
    exit 0
fi
test "$1" = build
(cd "$src" && sha256sum -c NTFS-SHA256SUMS)
mkdir ntfs recovery
tar xzf "$src/ntfs.tar.gz" -C ntfs --strip-components=1
tar xzf "$src/testdisk.tar.gz" -C recovery --strip-components=1
(
 cd ntfs
 autoreconf -fi
 ./configure --prefix=/usr --disable-crypto --disable-ntfsprogs --disable-ntfs-3g --disable-plugins --disable-shared --enable-static
 make -s -j4
 make -s install
 cp COPYING "$src/ntfs-COPYING"
)
(
 cd recovery
 autoreconf -fi
 ./configure --without-qt --disable-qt
 make -s -j4 -C src testdisk photorec
 cp COPYING "$src/testdisk-COPYING"
 for name in testdisk photorec; do
    nm "src/$name" | grep ' T ntfs_device_mount$'
    install -m755 "src/$name" "$dest/bin/"
    ldd "$dest/bin/$name"
    "$dest/bin/$name" /version
 done
)
