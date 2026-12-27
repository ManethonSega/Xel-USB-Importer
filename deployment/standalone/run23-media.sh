#!/bin/sh
# Build-only. The runtime has the four fixed programs, notices and matching source.
set -eu
dest=/out
src=$dest/media-source
mkdir -p "$src" "$dest/bin"
if [ "$1" = fetch ]; then
    cd "$src"
    curl -fsSL --retry 3 https://codeload.github.com/FFmpeg/FFmpeg/tar.gz/refs/tags/n9.1 -o ffmpeg.tar.gz
    raw=a8f6488f4403ea3bd8d7ec6b16e904b2e82b89b3
    git clone --quiet --no-checkout https://github.com/LibRaw/LibRaw.git /tmp/libraw
    git -C /tmp/libraw merge-base --is-ancestor 42f89c165763272a5482a254c446337f8048e0df "$raw"
    git -C /tmp/libraw archive --prefix=LibRaw/ "$raw" > /tmp/raw.tar
    gzip -n -c /tmp/raw.tar > libraw.tar.gz
    cat > SHA256SUMS <<'HASH'
0ac7c9b9806b58eda00a528dcba316a2f33d291d949438900efa811d04b051bd  ffmpeg.tar.gz
HASH
    echo "b81534ec629dad1c8582015f7e0735b717951c62867ad8660bcaa32f8e71ed04  libraw.tar.gz" >> SHA256SUMS
    sha256sum -c SHA256SUMS
    cp "$0" build.sh
    exit 0
fi
test "$1" = build
(cd "$src" && sha256sum -c SHA256SUMS)
mkdir raw ffmpeg
tar xzf "$src/libraw.tar.gz" -C raw --strip-components=1
tar xzf "$src/ffmpeg.tar.gz" -C ffmpeg --strip-components=1
(
    cd raw
    autoreconf -fi
    ./configure --disable-shared --enable-static --disable-openmp
    make -s -j4 bin/raw-identify bin/dcraw_emu
    install -m755 bin/raw-identify bin/dcraw_emu "$dest/bin/"
    cp LICENSE* "$src/"
)
(
    cd ffmpeg
    # Keep local fixture generation and preview decoding. No network protocols.
    ./configure --disable-autodetect --disable-network --disable-doc --disable-debug \
        --disable-x86asm --disable-everything --disable-ffplay --enable-zlib \
        --enable-protocol=file,pipe --enable-indev=lavfi \
        --enable-filter=color,sine,scale,format,aformat,aresample,null,anull,trim,atrim,buffer,buffersink,abuffer,abuffersink \
        --enable-demuxer=mov,avi,matroska,mpegps,mpegts,asf,mp3,wav,aac,flac,ogg,image_ppm_pipe,image_png_pipe,image_jpeg_pipe,image2pipe \
        --enable-decoder=wrapped_avframe,rawvideo,h264,hevc,vp8,vp9,av1,mpeg1video,mpeg2video,mpeg4,mjpeg,wmv1,wmv2,wmv3,vc1,prores,png,ppm,mp3,mp3float,mp2,pcm_s16le,pcm_s16be,pcm_u8,flac,aac,vorbis,opus,wmav1,wmav2,ac3 \
        --enable-parser=h264,hevc,mpegvideo,mpeg4video,mpegaudio,aac,ac3,flac,vorbis,opus,vp9,av1,mjpeg,png,pnm \
        --enable-muxer=image2pipe,mp4,wav --enable-encoder=png,mpeg4,pcm_s16le,aac
    make -s -j4 ffmpeg ffprobe
    install -m755 ffmpeg ffprobe "$dest/bin/"
    cp COPYING.LGPLv2.1 "$src/"
    cp ffbuild/config.log /tmp/ffmpeg.log
)
for tool in "$dest"/bin/*; do ldd "$tool"; done
