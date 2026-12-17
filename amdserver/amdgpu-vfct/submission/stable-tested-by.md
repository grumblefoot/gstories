# Draft: Tested-by reply to the 7.3.10-rc review (plain text email)

Reply to the patch email "[PATCH 7.3 NNN/MMM] drm/amdgpu: Match VFCT using initial PCI bus
number". Keep all recipients. Before sending, replace YOUR NAME and the email address.

---

On <date>, Greg Kroah-Hartman wrote:
> 7.3-stable review patch.  If anyone has any objections, please let me know.
>
> commit 678d0b30f930b4870a2a36eb358fab67f1f1bffc upstream.

This fixes a regression on my machine. It has two RX 6800 XT (1002:73bf) that are different
boards: a PowerColor (subsystem 148c:2406, VBIOS 113-001-X01) and an AMD reference card
(1002:0e3a, 113-D4120500-101). They sit on an X470 board (ASUS Crosshair VII Hero, BIOS 6102),
and the VFCT table has one entry per card with the correct bus numbers (12 and 15).

With 7.3.9 (Fedora 7.3.9-300.fc45, and 7.2.11-300.fc45 too), the second card matches the first
VFCT entry by device identity, gets the other board's VBIOS, and fails to probe:

  amdgpu 0000:0f:00.0: VFCT bus number mismatch: table 12 != runtime 15, matching by device identity (vendor 0x1002 device 0x73bf)
  amdgpu 0000:0f:00.0: [drm] ATOM BIOS: 113-001-X01, ...
  amdgpu 0000:0f:00.0: [drm:amdgpu_ring_test_helper [amdgpu]] *ERROR* ring kiq_0.2.1.0 test failed (-110)
  amdgpu 0000:0f:00.0: Fatal error during GPU init
  amdgpu 0000:0f:00.0: probe with driver amdgpu failed with error -110

This happened on every two-card boot (10 of 10). With either card alone, it boots fine.

I applied this patch to 7.3.9 (Fedora's tree, which already has c5f687cb47 "PCI: Cache bridge
firmware secondary bus number"). I rebuilt only amdgpu, so the kernel was tainted by an
out-of-tree module. With the patch:
- both cards probe, each with its own VBIOS, and no mismatch notice is printed;
- a 31B model split across both GPUs (llama.cpp, ROCm and Vulkan) ran with no amdgpu errors.

I did not test the bus-renumbering case (pci=realloc) that the original change targeted.

The debugging, the log analysis and finding this upstream fix were done with AI coding
assistants (Google Antigravity, Anthropic Claude Code). I ran and checked the tests on my
hardware.

Tested-by: YOUR NAME <you@example.com>
