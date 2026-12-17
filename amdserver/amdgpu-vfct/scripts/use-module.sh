#!/bin/bash
# Switch which amdgpu module the running kernel version loads at next boot.
# Usage: use-module.sh stock             remove updates/amdgpu.ko.xz (stock module loads)
#        use-module.sh workaround        known-good antigravity workaround (from backup)
#        use-module.sh FILE.ko.xz        any built module, e.g. ~/amdgpu-build/.../amdgpu.ko.xz
# Then reboot. Backups live in /root/amdgpu-known-good/ (SHA256SUMS there).
set -euo pipefail
KVER=${KVER:-$(uname -r)}; U=/lib/modules/$KVER/updates/amdgpu.ko.xz
case "${1:?stock|workaround|FILE}" in
  stock)      sudo rm -f "$U" ;;
  workaround) sudo install -D -m 644 "/root/amdgpu-known-good/workaround-$KVER.ko.xz" "$U" ;;
  *)          sudo install -D -m 644 "$1" "$U" ;;
esac
sudo depmod -a "$KVER"
sudo dracut --force "/boot/initramfs-$KVER.img" "$KVER"
echo "next boot loads: $(modinfo -n -k "$KVER" amdgpu)"
[ -f "$U" ] && sha256sum "$U" || true
