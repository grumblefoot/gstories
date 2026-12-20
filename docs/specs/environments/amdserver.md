# Environment: AMDServer

Version 0.3 (draft), 2026-12-20. Facts, capabilities and limits of this machine. Specs don't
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

Fedora Server 45, headless (`python3.14`); SELinux enforcing; firewalld; Podman. The second card needs a kernel
fix (findings: amdgpu VFCT) until a distribution kernel carries it: either a kernel at or past the
fixed version or a pinned patched build (S8 decides).

Platform mechanics that expressions on this host must account for:
- **GPU devices are open to every local identity (S2-R9, S5-R6). Verified 2026-12-20:**
  `/dev/kfd` and `/dev/dri/renderD*` are mode 0666, group `render`, set by systemd's default udev
  rules (`50-udev-default.rules`), on both AMDServer and aiserver. So group membership grants
  nothing extra, and any service can open the GPUs unless its unit forbids it.
  - Every non-GPU unit sets `PrivateDevices=yes` (or `DevicePolicy=closed`).
  - GPU units set `DevicePolicy=closed` with `DeviceAllow=` for exactly `/dev/kfd` and their own
    `/dev/dri/renderD*`.
  - Binaries and libraries go under `/usr/local/`, never a `0700` admin home directory.
- **ROCm `llama-server` flags and spill detection (S2-R2, S2-R18, S2-R19, S2-R20):** `llama.cpp`
  v1.1.1 defaults to `--fit on`, which silently offloads to host RAM. Verified from the E5
  results. It also enables a built-in WebUI. Units pass `--fit off -fa on --no-webui` and
  `--api-key-file`; `--no-webui` and `--api-key-file` are belief, to be confirmed against the
  build's `--help`. Units depend on `gpu-tune.service` (S5-R18), and check `/sys/bus/pci/devices/0000:{0c,0f}:00.0/mem_info_gtt_used` alongside VRAM so
  ROCm GTT spill to system RAM is caught.
- **Lingered rootless Podman and egress fail-closed (S5-R8):** lingering starts `user@<uid>.service`
  independently of system units; a system drop-in on `user@<uid>.service` is needed so rootless
  containers require and start after the host's egress nftables unit.
- **Unmanaged `tailscale0` and firewalld (S5-R9):** `tailscale0` is a TUN device outside
  NetworkManager; restarting `tailscaled` recreates it and can drop its firewalld zone unless
  `tailscaled.service` re-applies the zone on start (or the zone binds the tailnet source prefixes).
  **Belief, to be confirmed by a restart test:** a permanent firewalld binding by interface name
  may survive the device being recreated, and only a runtime-only binding is lost.
- **Off-host Python staging (S8-R6):** pin the target's ABI whatever the staging machine's Python
  is: `--python-version 3.14` (`cp314`, `manylinux_2_28_x86_64`, `--only-binary=:all:`).
  aiserver also runs Python 3.14 today, but the pins keep that from mattering.
- **SPM secret files (S1-R14, S1-C11). Verified in SPM's `proxy/core/secret_files.py`:** SPM
  always refuses a secret file with the wrong owner. But it refuses a group- or other-readable one
  only with `SPM_PROFILE=tester`; otherwise it only warns. Without that profile, S1-C11's
  fail-closed part fails. Either run with the tester profile, or record the deviation and hand
  the fix to SPM.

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
| Test (plan E steps 1–8) | home network (no host internet access from step 7a; staged via the dev machine, E-D8) | owner test content (E1–E6); internal household and invited testers from step 7a, read only in tool-free sessions (E-D3, E-D4) | none |
| Rebuild (9a) | wiped, rebuilt from the recipe | none | none |
| Live (9b onward) | isolated network only (S4) | users' content | on at 9c |

Relaxations allowed in the test phase are listed in plan E (decisions E-D3, E-D4) and end at 9a.
