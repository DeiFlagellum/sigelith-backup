#!/bin/sh
# Builds par2 (par2cmdline-turbo 1.5.0) as a static Linux program with musl libc, exactly
# like par2/linux-x64/par2 and par2/linux-arm64/par2 on this disc. musl is MIT-licensed,
# so unlike the glibc-based release builds the program carries no LGPL library.
#
# Run in Docker, in the folder that holds this script and par2cmdline-turbo-1.5.0.tar.xz:
#
#   docker run --rm --platform linux/amd64 -v "$PWD:/work" alpine:3.24.3 sh /work/build-par2-linux.sh
#   docker run --rm --platform linux/arm64 -v "$PWD:/work" alpine:3.24.3 sh /work/build-par2-linux.sh
#
# (alpine:3.24.3 = sha256:be2656061b536c1883c4034790e21d0a09c5aaaf51968b89368a3c0371ea2c9a)
# The program appears next to the script as par2-linux-x86_64 or par2-linux-aarch64.
set -eu

apk add --no-cache build-base > /dev/null
cd /tmp
tar -xJf /work/par2cmdline-turbo-1.5.0.tar.xz
cd par2cmdline-turbo-1.5.0
./configure --disable-dependency-tracking LDFLAGS="-static" > /dev/null
make -j"$(nproc)" > /dev/null
strip par2
if [ "${PAR2_CHECK:-0}" = 1 ]; then
  make -j"$(nproc)" check > /dev/null
fi
./par2 --version | head -n 1
apk list -I 2>/dev/null | grep -E '^(musl|musl-dev|gcc|g\+\+|libstdc\+\+|libstdc\+\+-dev|libgcc|binutils|make)-[0-9]' | cut -d' ' -f1
cp par2 "/work/par2-linux-$(uname -m)"
