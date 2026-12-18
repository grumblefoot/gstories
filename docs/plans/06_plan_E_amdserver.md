# Plan E: AMDServer, the service box

Rev 1, 2026-12-15. Status: draft, not reviewed. Follow-up plan named in plan D (D1). Plan D's
rules apply: small steps, each built on the owner's go and checked by one reviewer (plan D, D6);
two independent reviewers, one not Claude, before any tester goes live or the tunnel opens.

## 1. Intent and scope

AMDServer is a dedicated LLM machine for SPM. Later it is the only machine with a Cloudflare
tunnel to `gstories.org`, serving a small allowlist of users.

**First part (E1 to E6):** install Linux, get models running, then measure and tune speed, power and
temperatures. The box sits on the main home network during this part and holds nothing sensitive.

**Second part (E7 to E9):** SPM on the box, hardening, the move to an isolated network, then the
tunnel and allowlist. Each is refined before it is built.

## 2. Hardware

| Part | Detail |
|---|---|
| CPU | Ryzen 9 3950X (16 cores) |
| GPU | 2x RX 6800 XT, 16 GB each (AMD reference, PowerColor Red Dragon); RDNA2, gfx1030 |
| RAM | 64 GB DDR4-3200 (4x16) |
| Board | ASUS ROG Crosshair VII Hero (X470) |
| Storage | 1 TB NVMe, top M.2 slot |
| PSU | Corsair 1050 W Gold |

Power cabling: three PCIe cables for four 8-pin sockets. Each card has one cable of its own, and
one cable with two plugs feeds both cards. Cabling is the owner's hardware matter, outside this
plan (owner, 2026-12-15). Both cards are still power-capped (E5) before any long full-load run.

## 3. Decisions

| ID | Decision (owner, 2026-12-15) |
|---|---|
| E-D1 | Fedora Server, headless: no desktop holding VRAM, fewer packages, no desktop admin pop-ups. Newest Fedora release at install time. |
| E-D2 | No disk encryption during hardware checks and measurement (E1 to E6). Disk encryption, unlocked by the TPM at boot, is added as a recipe setting at the move to the Cloudflare-connected service box. SPM data is not kept; testers are told it is wiped as routine maintenance. Physical access by an intruder is out of scope (owner, 2026-12-15): the focus is attacks over the network. |
| E-D3 | Bring-up and testing on the main home network. Until the move to the isolated network (E2), the box is an ordinary home PC: no SPM data, no tester accounts, no tunnel. |
| E-D4 | Amended 2026-12-15. During the test phase (E3 to E6), the owner's agents on aiserver set AMDServer up over SSH from `osmon`, with a key made for this phase; the owner approves each command and types any password. Cockpit may stay on, reachable from aiserver's address only. Accepted because AMDServer holds no user data or lasting secrets in this phase and is wiped after testing; the owner judges aiserver not compromised. Before the move to the isolated network: wipe, rebuild from the recipe, no aiserver key, no Cockpit; remote admin from then on over the tailnet (E4) only. |
| E-D5 | Rebuilds come from a recipe on an install USB prepared on aiserver and used at AMDServer's console: Fedora's signed install ISO plus a Kickstart file (an answer file that runs the installer with no questions) and setup scripts, all short text kept in this repo with no secrets. Not a copy of a configured disk: a recipe can be read before each rebuild, installs current packages, and issues new keys every time. Data and admin rights flow one way, aiserver to AMDServer, by USB only. The first install (E3) is done by hand; the recipe is written in E8, once the settings from E5 and E6 are settled. Before each rebuild, the SSD is erased with `blkdiscard`. Models are downloaded again or copied from a separate store and checked against a hash list. If restore time becomes a problem, Fedora's image builder can turn the same recipe into a fresh disk image each time. |
| E-D6 | The PCIe cabling is out of scope for this plan; the owner handles it. The power cap in E5 stays. |

## 4. Steps

1. **Hardware check and firmware.** First pass 2026-12-15 (owner): BIOS, memory test, GPU stress
   and temperatures. Reopened the same day: after the install, Linux saw only one of the two GPUs
   (the second was not on the PCIe bus at all; BIOS 4301, 2021). Rerun with checks from Linux:
   both GPUs on the bus at x8/x8 from the CPU, both driven by `amdgpu` with 16 GB each, 64 GB RAM at
   the set speed, temperatures and a stress run per card.
   Closed 2026-12-16. The second card's failure (`ring kiq ... -110`) was not a slot fault. It
   was an amdgpu regression in Fedora kernels 7.2.11 and 7.3.9: with two cards sharing a PCI ID,
   the second card got the first card's VBIOS from the ACPI VFCT table. It is fixed upstream
   (`678d0b30f930`, queued for 7.3.10). Until then AMDServer runs that patch as a module in
   `updates/`, with the kernel version-locked. The x4 link was a separate cause: the NVMe in
   M.2_2 takes lanes, so keep it in M.2_1. A power cable was also loose. Both slots now run Gen3
   x8/x8. Write-up, logs, tests and rebuild scripts: `amdserver/amdgpu-vfct/`. The rebuild
   recipe (E8) must carry this module, or wait for a fixed kernel.
2. **Isolated network.** Deferred until E6 is done. The leading option is a small separate router
   between the main router and AMDServer that blocks all traffic from AMDServer to the home network,
   while the home network cannot start connections to AMDServer (plan D, open question 1). Check:
   ping and a port scan in both directions.
   Link (owner, 2026-12-18): AMDServer joins an **isolated guest network on the main router (ASUS
   RT-BE92U)** over **wifi**, with a USB adapter added 2026-12-17 (TP-Link Archer T2U, MT7610U,
   in-kernel `mt76x0u` driver; detected, scans 2.4 and 5 GHz, not connected). The LAN cable is
   unplugged at the handoff, so the box has a single network path. This replaces the separate
   router above, if the checks below pass.
   - Router (owner, set up 2026-12-18): Guest Network Pro **Customized Network** dedicated to
     AMDServer, no other devices on it. SSID `gstories`, hidden. **Access Intranet off**. AP
     isolation off (no other clients to isolate from). WPA3-Personal; the adapter supports WPA3
     (SAE), checked with `iw phy`. Bands 2.4 and 5 GHz (the adapter has no 6 GHz and is not Wi-Fi
     7). Router firmware 3.0.0.6.102_40497, the latest on 2026-12-18 (Guest Network Pro needs
     102_34312 or newer). The passphrase is kept by the owner, never in git or AGENT.md (recommended:
     a random multi-word passphrase, set at the move). Connecting AMDServer waits for the move itself, and
     the owner types the passphrase (E-D4); the NetworkManager profile is marked hidden.
     ASUS's Guest Network Pro FAQ does not list the RT-BE92U, and forum posts report guest and
     AP-isolation bugs on this model's firmware family, so the isolation is proved by testing,
     not assumed.
   - Checks, all over wifi with `enp6s0` down and unplugged: from AMDServer, no reply from
     aiserver, other home devices (wired and wireless) or the router's admin page; from aiserver,
     no reply from AMDServer (ping and a port scan both ways); internet and DNS still work from
     AMDServer; no other client listed on the profile in the router. Repeat after every router
     firmware update.
   - Still to settle: whether the rebuild recipe (E-D5) carries the wifi profile, which would put
     the passphrase on the USB stick; remote admin after the move is over the tailnet only (E4),
     which works outbound through the guest network.
3. **Wipe and install.** Fedora Server DVD ISO, its checksum and signature verified on aiserver.
   Erase the whole SSD (`blkdiscard -f` on the NVMe device, from the installer's shell, after
   `lsblk` confirms the name). Installer: automatic layout, no encryption, hostname `amdserver`,
   wired DHCP, root locked, one administrator user `amdserveradmin` with a strong password. After the first
   boot: full update and reboot; turn off Cockpit (`cockpit.socket`) and take it out of the
   firewall; turn off SSH password logins (or SSH as a whole until E4); `sudo` with a password plus
   a Titan key touch, as in plan D step 3.
   Check: both GPUs listed by `lspci`; `firewall-cmd --list-all` shows no open service except what
   was decided; `ss -tlnp` shows nothing listening beyond loopback and SSH, if SSH is on.
4. **Remote admin over the tailnet.** Deferred. AMDServer tagged; the policy allows SSH from the
   owner's admin device only, with SSH keys on the Titan keys.
5. **Models running, benchmarked and monitored.**
   - GPU stack: the kernel's `amdgpu` driver; ROCm and Vulkan from the Fedora repositories.
   - Model server: llama.cpp (Vulkan and ROCm/HIP builds) and Lemonade, compared. Listens on
     127.0.0.1 only; its own account; no outbound network once models are downloaded.
   - Power caps first: both cards capped at about 230 to 250 W before long runs (section 2).
   - Benchmarks with `llama-bench`: prompt reading (512 tokens and long prompts of 8k and 16k,
     because SPM adds memory context to every request) and writing (128 tokens). Each run
     records backend, model, quantization, split across the cards, power cap and context size.
   - Monitoring during runs: GPU power, temperature (edge and memory junction), clock and VRAM
     from the kernel's sensor files (`amd-smi` or `rocm-smi`, `nvtop` to watch live); CPU
     temperature (`sensors`); a small logger that writes these to a CSV every second so runs can
     be charted. Whole-system power needs a wall meter or a metering plug; the sensors report
     only the GPUs and the CPU.
   - Candidate models picked when this step starts (the assistant's model knowledge is from
     mid-2026): 24 to 32B dense models at 4 to 6 bits split across both cards; mixture-of-experts
     models around 30B with about 3B active; one per card versus one split across both.
   Check: a results table and charts of speed against power, kept in this repo (numbers only, no
   chat content).
   Status 2026-12-16: single-GPU pass done (the second card waits on slot 2). Results:
   `amdserver/results/E5_single_gpu_2026-12-16.md`; scripts in `amdserver/`. Fedora 45, llama.cpp
   v1.1.1 (Vulkan and ROCm builds), models copied from aiserver and hash-checked. Overdrive boot
   parameter added for clock tests. Two-GPU pass to follow. First two-GPU numbers (2026-12-16,
   from the driver load test): a 31B dense model split across both cards decodes at 19 to 22
   tok/s on ROCm, against 4 to 7 on one card with RAM offload.
6. **Tuning.** Power cap per card, flash attention, KV-cache quantization, context size,
   parallel slots, split mode. Chosen settings saved as systemd units so they survive a reboot.
   Model choice includes writing quality on SPM's own prompts, not only speed.
   Check: settings survive a reboot; the benchmark repeats within a few percent.
7. **SPM on the box.** Container, its own account, reaching the model server only. Tested from
   the owner's device over the tailnet. Refined before it is built.
8. **Hardening, monitoring and the rebuild recipe.** Automatic security updates; the hash list
   and daily alive push from plan D step 8; the rebuild recipe (E-D5). Then the move
   to the isolated network (E2). Refined before it is built.
9. **Front door, tunnel and allowlist.** cloudflared, outbound only, so the box still has no
   open inbound port. Cloudflare Access with an allowlist and one service token per user (API
   clients cannot do a browser login); behind it the keyed front door from plan C 4.2: a key per
   user that can be revoked, rate limits, a token cap, one generic error. The model has no tools.
   Dry run with no users, then the two-reviewer check (D6) and an offer to the owner's security
   engineer contact. Refined before it is built.

## 5. Attacker positions

- Outside agents and people reaching the endpoint through the tunnel (E9 onward).
- Text written by others inside chats and cards reaching the model (E7 onward). The model has no
  tools and the model server has no outbound network, so injected text can only change replies.
- Out of scope: physical access to AMDServer (E-D2).
- A compromised household device on the home network, while AMDServer is still on it (E3 to E8).
- A tricked agent on aiserver. Its only way into AMDServer is the rebuild USB (E-D5): it could
  change the recipe or the files written to the stick. Controls: the recipe is short text in git
  that the owner reads as a diff before each rebuild; the Fedora ISO is checked against Fedora's
  signature; the stick is written and its hash checked as root work, not by an agent. Plan D
  steps 3 to 5 (agent containment on aiserver) strengthen this.

## 6. Open questions

None at rev 1.
