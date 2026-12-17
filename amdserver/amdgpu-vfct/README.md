# amdgpu VFCT bug: second RX 6800 XT fails to start (AMDServer, 2026-12-16)

## Summary

Two RX 6800 XT cards from different vendors share one PCI ID. On Fedora kernels 7.2.11 and 7.3.9,
the second card is given the first card's VBIOS and fails to start with `-110`. The cause is an
upstream amdgpu change from July 2026. AMD has already fixed it upstream (commit
`678d0b30f930`, in v7.4-rc5), and the fix is queued for stable 7.3.10. On AMDServer we
reproduced the bug and tested that exact stable patch on 7.3.9. It fixes the problem, and both
cards run a split 31B model with a clean kernel log. Until Fedora ships 7.3.10 or later,
AMDServer runs that patched module from `updates/`.

## Hardware

| Slot (root port) | Bus | Card | Subsystem | VBIOS part |
|---|---|---|---|---|
| PCIEX16_1 (`00:03.1`) | `0c` | PowerColor Red Dragon | `148c:2406` | `113-001-X01` |
| PCIEX16_2 (`00:03.2`) | `0f` | AMD reference | `1002:0e3a` | `113-D4120500-101` |

- Both cards are `1002:73bf` rev `c1`.
- Board: ASUS ROG Crosshair VII Hero (X470), BIOS 6102, Ryzen 9 3950X.
- Both slots run at PCIe Gen3 x8 when the NVMe sits in M.2_1. In the upper slot (M.2_2) it takes
  lanes, and slot 2 drops to x4.

The motherboard's ACPI VFCT table (parsed with [`scripts/`](scripts/); the raw firmware blobs
are not kept) has two entries, each with the correct bus. Their subsystem fields are zero, so
they cannot tell the boards apart:

```
entry 1: bus 12 (0x0c) dev 0 fn 0 id 1002:73bf subsys 0000:0000 len 44032 part 113-001-X01
entry 2: bus 15 (0x0f) dev 0 fn 0 id 1002:73bf subsys 0000:0000 len 44032 part 113-D4120500-101
entry 3: empty terminator
```

## Cause

1. **`11c141672045`**, "drm/amdgpu: Fix VFCT bus number matching with soft filter" (v7.3-rc1;
   also in Fedora's 7.2.11). It made `amdgpu_acpi_vfct_match()` accept an entry whose bus
   differs from the card's when vendor, device, slot and function match.
   `amdgpu_acpi_vfct_bios()` takes the first entry that passes. Card 2 (bus 15) therefore takes
   entry 1 (bus 12, the PowerColor VBIOS) before it ever reaches its own exact entry. In 2024
   Alex Deucher had warned that a looser check would do this on multi-GPU systems.
2. **The fix, `678d0b30f930`**, "drm/amdgpu: Match VFCT using initial PCI bus number"
   (M. Limonciello, 2026-11-19, v7.4-rc5, `Cc: stable`). It needs `c5f687cb47`, "PCI: Cache
   bridge firmware secondary bus number", which is already in 7.3.9. The matcher now compares
   against the bus number the firmware assigned, cached before any renumbering, and the identity
   fallback is gone. Radeon has the same fix (`fb864f73e345`). It was first reported upstream by
   Reza Nikzad Chaleshori:
   <https://lore.kernel.org/amd-gfx/20261014080523.186533-1-rezanikzadch@gmail.com/>.
3. **Stable**: as of stable-queue on 2026-12-16, both drm patches are in `queue-7.3`, which
   means 7.3.10.

## Evidence

The before logs are in [`logs/`](logs/), one per boot: `journalctl -k`, filtered to GPU lines.
No MAC addresses, IPs or serial numbers are included.

| Boots | Kernel / module | Cards | Result |
|---|---|---|---|
| -13 to -8, -5, -3 | 7.3.9 stock | 2 | card 2: `matching by device identity`, wrong VBIOS, `ring kiq_0.2.1.0 test failed (-110)`, `probe ... -110` |
| -4 | 7.2.11 stock | 2 | same failure |
| -14, -7, -6 | 7.3.9 stock | 1 (slot 1 or slot 2) | works, so slot 2 is not faulty |
| -2 to 0 | 7.3.9 + antigravity workaround | 2 | works |

## Tests (2026-12-16, both slots at Gen3 x8)

| # | Setup | Result |
|---|---|---|
| T1 | 7.3.9 stock module | **FAIL as expected**: card 2 gets `113-001-X01` and fails `-110` ([log](tests/T1_stock_7.3.9.txt)) |
| T3 | 7.3.9 + upstream stable patch, module built by `scripts/rebuild-amdgpu.sh` | **PASS**: each card gets its own VBIOS from VFCT, and no mismatch notice appears ([log](tests/T3_upstream_fix_7.3.9.txt)) |
| T5 | T3 under load: 31B models split across both cards (ROCm and Vulkan) | **PASS**: no amdgpu errors in the kernel log. Gembrain 31B Q4_K_M: 21.9 tok/s decode on ROCm (one card with RAM offload: 7.2). Novelist 31B Q5_K_M: 19.2 (was 4.0) |
| T7 | switching stock ↔ patched with `scripts/use-module.sh` | **PASS**: used for T1 and T3 |

**Not tested:**
- the PCI renumbering case (`pci=realloc,assign-busses`) that the July change was written for.
  It is not reproducible here without risking the boot, so it is left to upstream;
- a single card after the fix;
- a full upstream kernel. The test used the out-of-tree module, which taints the kernel.

## Files

- `logs/`: before logs for each boot. `tests/`: test logs.
- `patches/upstream-678d0b30f930-stable-7.3.patch`: the stable-queue patch now running on
  AMDServer.
- `patches/workaround-antigravity-reject-mismatch.patch`: the first workaround, which antigravity
  diagnosed and wrote. It rejects every bus mismatch. That works here, but it would undo the
  renumbering fix, so it is not for upstream. Its message "reads its own ROM" is inaccurate:
  card 2 still loads from VFCT, from its own entry.
- `scripts/rebuild-amdgpu.sh KVER PATCH LABEL [--install]`: builds amdgpu for a Fedora kernel
  with one patch. Exits 3 if the kernel already contains the patch.
- `scripts/use-module.sh stock|workaround|FILE`: switches the module in `updates/`, then runs
  `depmod` and dracut.
- `scripts/verify-gpus.sh`: pass/fail after boot. Checks that each card is bound, has the VBIOS
  that matches its subsystem ID, and has a Gen3 x8 root-port link.
- `AGENT.md`: hand-off notes, mirrored from AMDServer `~/AGENT.md`.
- `submission/`: drafts for the owner.

## AMDServer state now

- Module: `/lib/modules/7.3.9-300.fc45.x86_64/updates/amdgpu.ko.xz`, the upstream fix, sha256
  `656e2ad9…cb19a`. The stock module is untouched, and `rpm -V` shows only its mtime changed.
- Backups: `/root/amdgpu-known-good/` (stock, workaround, initramfs, SHA256SUMS).
- Kernel packages are version-locked, and `UPDATEDEFAULT=no`.
- **When Fedora ships 7.3.10 or later**:
  1. `dnf versionlock delete kernel*`, then `dnf upgrade`.
  2. Boot the new kernel once with `grub2-reboot`.
  3. Run `verify-gpus.sh`. If it passes with the stock module, nothing else is needed.
     Otherwise run `rebuild-amdgpu.sh` for the new kernel version.
  4. Set it as the default with `grubby --set-default`.

## Progress

- [x] Step 1: logs gathered, known-good backed up, module layout moved to `updates/`, kernel
  locked, upstream checked (already fixed).
- [x] Step 2: fix verified by reading the code. The upstream fix supersedes our planned two-pass
  design.
- [x] Step 3: T1, T3, T5, T7 done.
- [ ] Step 4: report drafts (`submission/`) for the owner to review.
