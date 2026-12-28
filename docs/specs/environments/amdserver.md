# Environment: AMDServer

Version 0.5 (draft), 2026-12-27. Facts, capabilities and limits of this machine. Specs don't
change for it; builders use it to choose how to meet them.

## Hardware

| Part | Detail |
|---|---|
| CPU | Ryzen 9 3950X, 16 cores |
| GPU | 2x RX 6800 XT, 16 GB each (RDNA2, gfx1030): two different boards with the same device ID |
| RAM | 64 GB DDR4-3200 |
| Storage | 1 TB NVMe |
| Power | Thermaltake 1200 W PSU, P/N PS-TPP-1200FNFAPU-1 (2026-12-27). Until two more PCIe cables arrive, two cables each feed one plug on both cards; GPU power caps stay at 239 W |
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
- **ROCm `llama-server` flags and spill detection (S2-R2, S2-R18, S2-R19, S2-R20). Verified 2026-12-20:**
  `llama.cpp` v1.1.1-dev (`1579b025...`) defaults to `--fit on` (silently offloading to host RAM)
  and enables a built-in WebUI. Confirmed in `--help` that `--fit off`, `-fa on`, `--parallel 1`,
  `--no-webui`, and `--api-key-file` all exist. Verified HauhauCS 26B Q4_K_M loads at full
  `262,144` context (`-ctk q8_0 -ctv q8_0`) with zero GTT spill (`12–18 MiB` GTT vs. `~13 MiB`
  idle). Units depend on `gpu-tune.service` (S5-R18) and check
  `/sys/bus/pci/devices/0000:{0c,0f}:00.0/mem_info_gtt_used` alongside VRAM.
- **NetworkManager + firewalld `drop` default zone (S5-R9, S5-R21). Verified 2026-12-20:**
  `enp6s0` is managed by NetworkManager; setting firewalld's default zone to `drop` requires
  pinning `connection.zone FedoraServer` in NetworkManager (`nmcli con mod ... connection.zone FedoraServer`)
  *in addition to* `firewall-cmd --permanent --zone=FedoraServer --change-interface=enp6s0`, or NM
  moves `enp6s0` into `drop` on reboot and locks out SSH.
- **Lingered rootless Podman, egress fail-closed, and Podman 5 `oci-archive` (S5-R8, S8-R6). Verified 2026-12-20:**
  Lingering starts `user@<uid>.service` independently of system units; a system drop-in on
  `user@<uid>.service` (`Requires=`/`After=egress-rules.service`) ensures rootless containers fail
  closed. For offline OCI transfer, `podman save --format oci-archive` on a digest-pinned
  multi-arch ref fails `podman load` in Podman 5; tag the digest-pulled image locally (e.g.
  `localhost/pgvector-pg16:e7a`) before saving, and verify the exact image ID on both hosts.
- **Unmanaged `tailscale0`, firewalld, and Tailscale `grants` (S5-R9, S6). Verified 2026-12-20:**
  `tailscale0` is a TUN device outside NetworkManager. A `tailscaled.service` `ExecStartPost=`
  helper that waits for `tailscale0` and runs `firewall-cmd --zone=tailnet --change-interface=tailscale0`
  preserves the `tailnet` zone and `table inet egress` across both `systemctl restart tailscaled`
  and cold reboot. Tailscale deprecated legacy `"acls"` in favor of `"grants"` (`"dst": ["tag:amdserver"], "ip": ["tcp:8000"]`).
- **Off-host Python 3.14 staging (S8-R6). Verified 2026-12-20:** pin the target's ABI whatever the
  staging machine's Python is (`--python-version 3.14`, `--implementation cp`, `--only-binary=:all:`).
  `pip download` requires `--platform manylinux_2_17_x86_64 --platform manylinux2014_x86_64`
  alongside `--platform manylinux_2_28_x86_64` (for `pydantic-core` and `watchfiles`).
- **SillyTavern `1.20.1` `_webpack` cache (S5-R20). Verified 2026-12-20:** `data/_webpack` is a
  startup-only internal bundle cache (`public/lib.js`) with no user-writable HTTP routes; exclude
  it from Layer-2 read-only folder locks so `pruneWebpackCache()` does not hit `EACCES`.
- **SPM secret files & systemd `LoadCredential=` (S1-R14, S1-C11). Verified 2026-12-20:** SPM
  always refuses a secret file with the wrong owner, and refuses group/other-readable files only
  with `SPM_PROFILE=tester` (otherwise warns). Systemd `LoadCredential=` mounts credential files as
  `root:<service_group> 0440`, which warns in non-tester profile and would fail closed in `tester`
  profile (tracked as an F2 item for SPM).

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
