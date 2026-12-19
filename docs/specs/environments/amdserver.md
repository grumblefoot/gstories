# Environment: AMDServer

Version 0.1 (draft), 2026-12-18. Facts, capabilities and limits of this machine. Specs don't
change for it; builders use it to choose how to meet them.

## Hardware

| Part | Detail |
|---|---|
| CPU | Ryzen 9 3950X, 16 cores |
| GPU | 2x RX 6800 XT, 16 GB each (RDNA2, gfx1030): two different boards with the same device ID |
| RAM | 64 GB DDR4-3200 |
| Storage | 1 TB NVMe |
| Network | onboard wired; USB wifi (MT7610U, 2.4 and 5 GHz, WPA3) for the isolated network |
| Security hardware | TPM (for disk encryption); Secure Boot capable |

## Software (test phase)

Fedora Server 45, headless; SELinux enforcing; firewalld; Podman. The second card needs a kernel
fix (findings: amdgpu VFCT) until a distribution kernel carries it: either a kernel at or past the
fixed version or a pinned patched build (S8 decides).

## Capabilities (findings)

- **Chat models:** best for small and mid-size models across both cards. Qwen4-35B-A3B runs with
  both cards at 131k context (262k fits). See `amdserver/results/`.
- **Images and video:** works but slower than aiserver; not a planned service.
- **Thermals:** cards are capped (clock and power) for sustained load; long runs need the cap.

## Network (for S4, S6, S7)

- **Isolated segment:** a Customized Network (Guest Network Pro) on the main router, an ASUS
  RT-BE92U: own VLAN, hidden SSID, "Access Intranet" off, AP isolation off, WPA3-Personal, 2.4 and
  5 GHz, limited to the main router (not synced to mesh nodes). Its firmware family has had
  guest-isolation bugs reported, so S4's checks are what prove it. "Access Intranet" covers
  guest-to-LAN only; the host firewall (S5) is the second wall.
- **Link:** the USB wifi adapter; the onboard wired port is disabled in the firmware at the move.
- **Admin network:** a tailnet (Tailscale); admin device to be named.
- **Edge:** Cloudflare (tunnel, access, key check), domain gstories.org.

## Capacity target

Fewer than 10 users, heavy use, all possibly active at once (design worst case). Up to 10 SPM
instances with their own databases, sharing one chat model and one embedding model. Whether 10
databases fit alongside the model in 64 GB, and the wait per turn with all active, are measured
when SPM runs here.

## Limits

- 32 GB of GPU memory across two cards; larger models split across them or spill to the CPU.
- Physical access is out of scope (context, section 4).
- One agent works on the machine at a time; the machine's `AGENT.md` holds the current state.

## Phases

| Phase | Network | Content | Edge |
|---|---|---|---|
| Test (plan E steps 1–8) | home network | owner's own test content only | none |
| Rebuild (9a) | wiped, rebuilt from the recipe | none | none |
| Live (9b onward) | isolated network only (S4) | users' content | on at 9c |

Relaxations allowed in the test phase are listed in plan E (decisions E-D3, E-D4) and end at 9a.
