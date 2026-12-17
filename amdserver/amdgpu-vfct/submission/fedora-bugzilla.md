# Draft: Fedora Bugzilla report

Product: Fedora. Version: 45. Component: kernel.

**Summary:** amdgpu: second AMD GPU with the same device ID fails to probe (-110), wrong VBIOS
from ACPI VFCT. Fixed upstream by 678d0b30f930.

**Description:**

On a system with two AMD discrete GPUs that share a PCI device ID but are different boards, the
second GPU fails to start on kernel-7.3.9-300.fc45 (and kernel-7.2.11-300.fc45). amdgpu loads
the *other* card's VBIOS from the ACPI VFCT table and then fails with -110.

Hardware:
- ASUS ROG Crosshair VII Hero (X470), BIOS 6102, Ryzen 9 3950X.
- Slot 1 (bus 0c): RX 6800 XT, PowerColor, subsystem 148c:2406, VBIOS 113-001-X01.
- Slot 2 (bus 0f): RX 6800 XT, AMD reference, subsystem 1002:0e3a, VBIOS 113-D4120500-101.
- The VFCT table has one entry per card with the correct bus numbers (12 and 15).

Steps to reproduce:
1. Install both cards and boot kernel-7.3.9-300.fc45.
2. Check the kernel log.

Actual results:

    amdgpu 0000:0f:00.0: VFCT bus number mismatch: table 12 != runtime 15, matching by device identity (vendor 0x1002 device 0x73bf)
    amdgpu 0000:0f:00.0: Fetched VBIOS from VFCT
    amdgpu 0000:0f:00.0: [drm] ATOM BIOS: 113-001-X01, ...        <- the slot 1 card's VBIOS
    amdgpu 0000:0f:00.0: [drm:amdgpu_ring_test_helper [amdgpu]] *ERROR* ring kiq_0.2.1.0 test failed (-110)
    amdgpu 0000:0f:00.0: Fatal error during GPU init
    amdgpu 0000:0f:00.0: probe with driver amdgpu failed with error -110

This happens on every two-card boot (10 of 10). With one card installed, either slot boots fine.

Expected results: both GPUs start, each with its own VBIOS.

Cause and fix:
- Regression from upstream 11c141672045, "drm/amdgpu: Fix VFCT bus number matching with soft
  filter". Its device-identity fallback takes the first VFCT entry with the same vendor and
  device, before the card's own exact-bus entry is reached.
- Fixed upstream by 678d0b30f930, "drm/amdgpu: Match VFCT using initial PCI bus number"
  (v7.4-rc5, Cc: stable). It depends on c5f687cb47, "PCI: Cache bridge firmware secondary bus
  number", which kernel-7.3.9-300.fc45 already has. As of 2026-12-16 it is in the stable queue
  for 7.3.10, together with the radeon twin fb864f73e345.
- The original upstream report:
  https://lore.kernel.org/amd-gfx/20261014080523.186533-1-rezanikzadch@gmail.com/

Tested:
- I applied the stable-queue version of 678d0b30f930 to the 7.3.9-300.fc45 source and rebuilt
  amdgpu only (an out-of-tree module). Both GPUs then probe with their correct VBIOS and no
  mismatch notice.
- A 31B LLM split across both GPUs (llama.cpp, ROCm and Vulkan) ran with no amdgpu errors.
- Not tested: the PCI bus-renumbering case (pci=realloc) the original change targeted.

Request: please include 678d0b30f930 (and fb864f73e345), either through 7.3.10 or as a
backport if 7.3.10 is delayed.

The analysis and the search for the upstream fix were done with AI coding assistants (Google
Antigravity, Anthropic Claude Code). I ran and checked the tests on my hardware.

Attach: the full `journalctl -k -b` from a failing boot and from a fixed boot (from
`amdserver/amdgpu-vfct/tests/`, already free of MACs, IPs and serials).
