#!/bin/bash
# Build the amdgpu module for a Fedora kernel with one patch applied, and optionally install it
# into /lib/modules/KVER/updates/ (which takes precedence over the stock module; the stock file
# is never touched).
#
# Usage: rebuild-amdgpu.sh KVER PATCH LABEL [--install]
#   KVER   e.g. 7.3.9-300.fc45.x86_64 (kernel-devel for it must be installed)
#   PATCH  a -p1 patch against the kernel tree (e.g. the stable-queue file)
#   LABEL  short name for the build folder, e.g. upstream-fix
# Exit codes: 0 ok, 2 usage, 3 patch already applied in this kernel (no build needed),
#             4 patch does not apply, 5 build failed.
set -euo pipefail
KVER=${1:?KVER}; PATCH=$(realpath "${2:?PATCH}"); LABEL=${3:?LABEL}; INSTALL=${4:-}
BASE=${KVER%.x86_64}                       # 7.3.9-300.fc45
UP=${BASE%%-*}                              # 7.3.9
W=$HOME/amdgpu-build/$KVER-$LABEL
SRPM_DIR=$HOME/amdgpu-build/srpm-$BASE
mkdir -p "$W" "$SRPM_DIR"

test -d "/lib/modules/$KVER/build" || { echo "kernel-devel-$BASE missing"; exit 2; }

# 1. Upstream tarball from Fedora's source rpm (Fedora's own patch does not touch drm/amd;
#    check with: grep '^diff.*drivers/gpu/drm/amd/' patch-*-redhat.patch).
TAR=$SRPM_DIR/linux-$UP.tar.xz
if [ ! -f "$TAR" ]; then
  (cd "$SRPM_DIR" && dnf download --source "kernel-$BASE" && rpm2cpio kernel-*.src.rpm | cpio -idm "linux-*.tar.xz" "patch-*-redhat.patch")
fi
if grep -q '^diff.*drivers/gpu/drm/amd/' "$SRPM_DIR"/patch-*-redhat.patch 2>/dev/null; then
  echo "WARNING: Fedora's patch touches drivers/gpu/drm/amd; this build ignores it"; fi

# 2. Fresh copy of drivers/gpu/drm/amd. The folder is named src-*, not linux-*, because GCC
#    predefines the macro 'linux', which corrupts TRACE_INCLUDE_PATH.
rm -rf "$W/src"; mkdir -p "$W/src"
tar -xf "$TAR" -C "$W/src" --strip-components=1 --wildcards "linux-$UP/drivers/gpu/drm/amd/*"
ROOT=$W/src; SRC=$ROOT/drivers/gpu/drm/amd/amdgpu

# 3. Patch, refusing to build if it is already in this kernel or does not apply.
if patch -p1 -d "$ROOT" -R --dry-run -s < "$PATCH" >/dev/null 2>&1; then
  echo "Patch is already in $KVER: no build needed."; exit 3; fi
patch -p1 -d "$ROOT" --dry-run -s < "$PATCH" || { echo "Patch does not apply to $KVER"; exit 4; }
patch -p1 -d "$ROOT" -s < "$PATCH"
sed -i "s|\.\./\.\./drivers/gpu/drm/amd/|$ROOT/drivers/gpu/drm/amd/|g" "$SRC/amdgpu_trace.h"

# 4. Build, strip, compress (crc32: the in-kernel xz decompressor does not support crc64).
make -C "/lib/modules/$KVER/build" M="$SRC" -j"$(nproc)" modules > "$W/build.log" 2>&1 \
  || { tail -30 "$W/build.log"; exit 5; }
cp "$SRC/amdgpu.ko" "$W/amdgpu.ko"; strip --strip-debug "$W/amdgpu.ko"
xz --check=crc32 -T0 -f "$W/amdgpu.ko"
cp "$PATCH" "$W/"; (cd "$W" && sha256sum amdgpu.ko.xz "$(basename "$PATCH")" | tee SHA256SUMS)
echo "vermagic: $(modinfo -F vermagic "$W/amdgpu.ko.xz")"

# 5. Optional install into updates/ (sudo).
if [ "$INSTALL" = --install ]; then
  sudo install -D -m 644 "$W/amdgpu.ko.xz" "/lib/modules/$KVER/updates/amdgpu.ko.xz"
  sudo depmod -a "$KVER"
  sudo dracut --force "/boot/initramfs-$KVER.img" "$KVER"
  echo "Installed. modinfo -n: $(modinfo -n -k "$KVER" amdgpu)"
fi
