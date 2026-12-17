#!/bin/bash
# Pass/fail check after boot: every Navi 21 card probed, each loaded the VBIOS that belongs to
# its board (by subsystem ID), and each card's root port link is at the expected speed/width.
# Usage: verify-gpus.sh            (reads this boot's kernel log; needs sudo for journalctl)
# Env:   EXPECT_SPEED="8.0 GT/s PCIe"  EXPECT_WIDTH=8
set -uo pipefail
EXPECT_SPEED=${EXPECT_SPEED:-8.0 GT/s PCIe}; EXPECT_WIDTH=${EXPECT_WIDTH:-8}
declare -A PART=( [0x148c:0x2406]=113-001-X01 [0x1002:0x0e3a]=113-D4120500-101 )
LOG=$(sudo journalctl -k -b --no-pager -o cat)
fail=0
echo "kernel $(uname -r); amdgpu module: $(modinfo -n amdgpu)"
grep -q "out-of-tree module taints" <<<"$LOG" && echo "note: out-of-tree amdgpu (patched module)"
for dev in /sys/bus/pci/devices/*; do
  [ "$(cat "$dev/vendor")" = 0x1002 ] && [ "$(cat "$dev/device")" = 0x73bf ] || continue
  bdf=$(basename "$dev"); sub="$(cat "$dev/subsystem_vendor"):$(cat "$dev/subsystem_device")"
  root=$(readlink -f "$dev" | sed -E 's|.*/pci0000:00/([^/]+)/.*|\1|')
  speed=$(cat "/sys/bus/pci/devices/$root/current_link_speed"); width=$(cat "/sys/bus/pci/devices/$root/current_link_width")
  got=$(grep -F "amdgpu $bdf: [drm] ATOM BIOS:" <<<"$LOG" | tail -1 | sed -E 's/.*ATOM BIOS: ([^,]+),.*/\1/')
  src=$(grep -F "amdgpu $bdf: Fetched VBIOS from" <<<"$LOG" | tail -1 | sed 's/.*Fetched VBIOS from //')
  want=${PART[$sub]:-unknown}
  bound=no; [ -e "$dev/driver" ] && [ "$(basename "$(readlink "$dev/driver")")" = amdgpu ] && bound=yes
  ok=PASS
  [ "$bound" = yes ] || ok=FAIL
  [ "$got" = "$want" ] || ok=FAIL
  [ "$speed" = "$EXPECT_SPEED" ] && [ "$width" = "$EXPECT_WIDTH" ] || ok=FAIL
  [ $ok = PASS ] || fail=1
  echo "$ok $bdf subsys $sub driver=$bound vbios=$got (want $want, from $src) root $root: $speed x$width"
done
if grep -E "amdgpu .*(failed with error|Fatal error during GPU init|test failed \(-110\))" <<<"$LOG"; then fail=1; fi
grep -F "VFCT bus number mismatch" <<<"$LOG" | sed 's/^/log: /'
[ $fail = 0 ] && echo "RESULT: PASS" || echo "RESULT: FAIL"
exit $fail
