# amdserver — Hardware & Kernel Notes

## System Overview
- **Motherboard:** ASUS ROG CROSSHAIR VII HERO (X470, BIOS 6102)
- **CPU:** AMD Ryzen 9 3950X (16C/32T)
- **GPUs:** Dual AMD Radeon RX 6800 XT (both PCI ID `1002:73bf`, rev `c1`)
  - **Top slot (`00:03.1` → `0c:00.0`):** PowerColor (`148c:2406`), VBIOS `113-001-X01` (PCIe Gen3 x8)
  - **Lower slot (`00:03.2` → `0f:00.0`):** AMD Reference (`1002:0e3a`), VBIOS `113-D4120500-101` (PCIe Gen3 x8)
- **OS:** Fedora 45 Server Edition

---

## Active Kernel Fix: Dual RX 6800 XT `amdgpu` VFCT Bus-Mismatch Bug

### Problem
In Linux 7.2/7.3 (`drivers/gpu/drm/amd/amdgpu/amdgpu_bios.c`), `amdgpu_acpi_vfct_match()` falls back to matching an ACPI VFCT entry by Vendor/Device ID alone (`1002:73bf`) when `vhdr->PCIBus != adev->pdev->bus->number`.

Because this motherboard's ACPI VFCT table contains both GPUs (Entry 1 = bus `11` Reference, Entry 2 = bus `14` PowerColor) and both share PCI ID `1002:73bf`, the loop matches Entry 1 for the second GPU before ever reaching Entry 2. Loading the Reference VBIOS onto the PowerColor card (or vice versa) causes DMUB init failure (`Wait for DMUB auto-load failed: 3`), `ring kiq_0.2.1.0 test failed (-110)`, and `amdgpu` probe failure (`-110`).

### Fix Applied (Kernel `7.3.9-300.fc45.x86_64`)
- **Patch file:** `/home/amdserveradmin/amdgpu-fix/vfct-bus-match.patch`
- **Change:** In `amdgpu_acpi_vfct_match()` (`drivers/gpu/drm/amd/amdgpu/amdgpu_bios.c`), return `-ENODEV` instead of `0` when `vhdr->PCIBus != adev->pdev->bus->number`, so the VFCT loop skips mismatched entries and matches the card's own bus entry (or falls back to the card's onboard PCI ROM).
- **Backup of stock module:** `/root/amdgpu.ko.xz.orig`
- **Patched module:** `/lib/modules/7.3.9-300.fc45.x86_64/kernel/drivers/gpu/drm/amd/amdgpu/amdgpu.ko.xz` (compressed with `xz --check=crc32` — required by Linux's in-kernel XZ module decompressor).
- **Initramfs:** Rebuilt with `sudo dracut --force /boot/initramfs-7.3.9-300.fc45.x86_64.img 7.3.9-300.fc45.x86_64`.

### Carrying This Fix Forward to Newer Kernels
1. After installing a new kernel `KVER` (e.g. via `dnf upgrade`), boot it and check:
   ```bash
   ls -la /dev/dri/by-path
   journalctl -k -b | grep -iE 'VFCT|ATOM BIOS|probe with driver amdgpu'
   ```
   - If **both** GPUs initialize with their own VBIOS (`113-D4120500-101` and `113-001-X01`), the upstream kernel fix has landed and no patch is needed.
2. If the lower GPU still hits `VFCT bus number mismatch` and fails with `-110`, re-apply the patch for `KVER`:
   ```bash
   KVER=$(uname -r)
   sudo dnf install -y "kernel-devel-$KVER" rpm-build elfutils-libelf-devel openssl-devel xz
   mkdir -p ~/amdgpu-fix/build-$KVER && cd ~/amdgpu-fix/build-$KVER
   dnf download --source "kernel-${KVER%.x86_64}"
   rpm2cpio kernel-*.src.rpm | cpio -idmv "linux-*.tar.xz"
   tar -xf linux-*.tar.xz --wildcards "*/drivers/gpu/drm/amd/*"
   # Rename linux-* to src-* so GCC's predefined 'linux' macro does not corrupt TRACE_INCLUDE_PATH
   mv linux-* src-$KVER
   ROOT="$PWD/src-$KVER"
   SRC="$ROOT/drivers/gpu/drm/amd/amdgpu"
   patch -p0 -d "$SRC" < ~/amdgpu-fix/vfct-bus-match.patch || true
   # (Or manually change the bus-mismatch `return 0;` in amdgpu_acpi_vfct_match() to `return -ENODEV;`)
   sed -i "s|\.\./\.\./drivers/gpu/drm/amd/|$ROOT/drivers/gpu/drm/amd/|g" "$SRC/amdgpu_trace.h"
   make -C "/lib/modules/$KVER/build" M="$SRC" -j32 modules
   sudo cp -n "/lib/modules/$KVER/kernel/drivers/gpu/drm/amd/amdgpu/amdgpu.ko.xz" "/root/amdgpu-$KVER.ko.xz.orig"
   cp "$SRC/amdgpu.ko" /tmp/amdgpu.ko
   strip --strip-debug /tmp/amdgpu.ko
   xz --check=crc32 -T0 -f /tmp/amdgpu.ko
   sudo install -m 644 /tmp/amdgpu.ko.xz "/lib/modules/$KVER/kernel/drivers/gpu/drm/amd/amdgpu/amdgpu.ko.xz"
   sudo depmod -a "$KVER"
   sudo dracut --force "/boot/initramfs-$KVER.img" "$KVER"
   sudo systemctl reboot
   ```

### PCIe Bifurcation Note (X470 Crosshair VII Hero)
- `M.2_2` (upper M.2 slot) steals lanes from the CPU's 16 graphics lanes, dropping the lower GPU slot (`00:03.2`) from x8 to x4.
- Keep the NVMe SSD in `M.2_1` (lower slot) so the two GPU slots (`00:03.1` and `00:03.2`) run at **PCIe Gen3 x8 / x8**.
