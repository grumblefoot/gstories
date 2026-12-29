# Plan E: AMDServer, the service box

Rev 3, 2026-12-18 (rev 2 the same day, rev 1 2026-12-15). Rev 2 set the order from step 7 to
go-live: build and test on the home LAN, rebuild from the recipe, move to the isolated network, then
the tunnel. Rev 3 adds the D6 review of rev 2 (section 7). Status: draft, rev 2 reviewed. Follow-up plan named in plan D (D1). Plan D's
rules apply: small steps, each built on the owner's go and checked by one reviewer (plan D, D6);
two independent reviewers, one not Claude, before any tester goes live or the tunnel opens.

**Specs (2026-12-19):** how each piece of the live service must behave securely is now written as
machine-agnostic specs in `docs/specs/` (start at `docs/specs/README.md`). This plan keeps the
order to go live and the AMDServer-specific steps; where they differ, the specs govern the
service's behaviour.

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
| PSU | Thermaltake 1200 W, P/N PS-TPP-1200FNFAPU-1 (since 2026-12-27; was Corsair 1050 W Gold) |

Power cabling (owner, 2026-12-27): the 1200 W PSU came with two PCIe cables, each with two 8-pin
plugs. Each cable's first plug goes to the bottom card and its second to the top card, so every
cable carries power for both cards. The owner is buying two more cables, so each card gets two
cables of its own. Until then the cards stay capped at 239 W (E5's tuning, `gpu-tune`) and the
caps aren't raised. Cabling is the owner's hardware matter, outside this plan (owner, 2026-12-15).

## 3. Decisions

| ID | Decision (owner, 2026-12-15) |
|---|---|
| E-D1 | Fedora Server, headless: no desktop holding VRAM, fewer packages, no desktop admin pop-ups. Newest Fedora release at install time. |
| E-D2 | No disk encryption during hardware checks and measurement (E1 to E6). Disk encryption, unlocked by the TPM at boot, is added as a recipe setting at the move to the Cloudflare-connected service box. SPM data is not kept; testers are told it is wiped as routine maintenance. Physical access by an intruder is out of scope (owner, 2026-12-15): the focus is attacks over the network. |
| E-D3 | Bring-up and testing on the main home network. Until the move to the isolated network (E2), the box is an ordinary home PC: no SPM data, no tester accounts, no tunnel. Amended 2026-12-18: SPM itself is installed and tested here in step 7, with the owner's own test content only; no household or tester chats or cards. |
| E-D4 | Amended 2026-12-15. During the test phase (E3 to E6; extended 2026-12-18 to steps 7 and 8), the owner's agents on aiserver set AMDServer up over SSH from `osmon`, with a key made for this phase; the owner approves each command and types any password. Cockpit may stay on, reachable from aiserver's address only. Accepted because AMDServer holds no user data or lasting secrets in this phase and is wiped after testing; the owner judges aiserver not compromised. Before the move to the isolated network: wipe, rebuild from the recipe, no aiserver key, no Cockpit; remote admin from then on over the tailnet (E4) only. |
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
2. **Isolated network.** Carried out in step 9b, after the rebuild. Rev 1's leading option was a
   small separate router; owner decision 2026-12-18 replaces it with a guest network on the main
   router, if the checks below pass.
   - **Link:** wifi only, through a USB adapter added 2026-12-17 (TP-Link Archer T2U, MT7610U,
     in-kernel `mt76x0u` driver; detected, scans 2.4 and 5 GHz, supports WPA3/SAE, not connected).
     The onboard LAN port is **disabled in the BIOS** and its NetworkManager profile deleted at the
     move, so the box has one network path as a state, not a procedure. If wifi fails while live:
     stop cloudflared before any cable goes in.
   - **Router (owner, set up 2026-12-18):** ASUS RT-BE92U, firmware 3.0.0.6.102_40497 (latest on
     that date). Guest Network Pro **Customized Network** used by AMDServer only: own VLAN, SSID
     `gstories` (hidden; harmless, adds no security), **Access Intranet off**, AP isolation off,
     WPA3-Personal, 2.4 and 5 GHz. The profile is limited to the main router, not synced to AiMesh
     nodes (the RT-AX89X node in the computer room may give the strongest
     signal). ASUS's Guest Network Pro FAQ does not list this
     model and forum posts report guest-isolation bugs in its firmware family, so isolation is
     proved by testing, not assumed. "Access Intranet" covers guest-to-LAN only, so it is not the
     only wall: AMDServer's own firewall is the second layer (step 8).
   - **Passphrase:** a new random multi-word passphrase is set on the router at step 9b. It is
     never typed or pasted into an agent session, and never goes in git, AGENT.md, the recipe or the
     USB stick; the owner types it at the console. (The first passphrase appeared in an agent
     session transcript on 2026-12-18, so it is retired.)
   - **Checks at 9b**, all over wifi, in two passes: first with AMDServer's LAN block (step 8)
     switched off for the test, which proves the router; then with it on, which proves the host.
     - AMDServer connected to the RT-BE92U: the BSSID from `iw dev <wlan> link` is the main
       router's, not an AiMesh node's. Only AMDServer listed on the profile in the router.
     - From AMDServer: no reply from aiserver or other home devices, wired and wireless, by ping
       and port scan, on IPv4 and IPv6 (global and link-local); aiserver's name does not resolve;
       `ip neigh` and `ip -6 neigh` show only the gateway.
     - The router as a target: on the guest gateway address only DHCP and DNS answer (no 80, 443,
       8443, 22, 23, 1900, 5000 or 9999); `upnpc -l` finds nothing (UPnP is off, plan D step 9). If
       the admin page answers, turn on the router's admin access allowlist.
     - Whether the profile hands out IPv6, recorded.
     - From aiserver: no reply from AMDServer, by ping and port scan.
     - Over the tailnet: AMDServer cannot reach aiserver's tailnet address; `tailscale status`
       on AMDServer lists only the admin device.
     - Internet and DNS still work from AMDServer.
   - **Ongoing:** the daily alive push (step 8) repeats the "from AMDServer" probes and reports the
     network interfaces and default route. Any reply from a home device, or any wired interface,
     raises an alert. The 9b checks are rerun by hand after every router firmware update or AiMesh
     change.
3. **Wipe and install.** Fedora Server DVD ISO, its checksum and signature verified on aiserver.
   Erase the whole SSD (`blkdiscard -f` on the NVMe device, from the installer's shell, after
   `lsblk` confirms the name). Installer: automatic layout, no encryption, hostname `amdserver`,
   wired DHCP, root locked, one administrator user `amdserveradmin` with a strong password. After the first
   boot: full update and reboot; turn off Cockpit (`cockpit.socket`) and take it out of the
   firewall; turn off SSH password logins (or SSH as a whole until E4); `sudo` with a password plus
   a Titan key touch, as in plan D step 3.
   Check: both GPUs listed by `lspci`; `firewall-cmd --list-all` shows no open service except what
   was decided; `ss -tlnp` shows nothing listening beyond loopback and SSH, if SSH is on.
4. **Remote admin over the tailnet.** Built in step 8, before the move: once the LAN cable is out
   it is the only way in. AMDServer tagged; the policy allows SSH to AMDServer from the owner's
   admin device only (the device to be named when step 8 is refined), with SSH keys on the Titan
   keys. The AMDServer tag may start no connections to any tailnet device; no subnet routes, no
   exit node. The auth key is tagged, single-use and short-lived, created from the admin device and
   typed at the console, never on the USB stick. Break-glass access is the physical console.
   Tailnet Lock is worth considering.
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
**Order from step 7 to go-live (owner, 2026-12-18).** Steps 7 and 8 run on the home LAN as the
test phase has: the owner's agents on aiserver work over SSH (E-D4), and every setup action is also
written into the rebuild recipe (E-D5) as it is done, so the recipe is tested by use. Step 9 then
rebuilds the box from that recipe, moves it to the isolated network, and only then turns on the
tunnel. **The tunnel never runs while AMDServer is on the home LAN**: anyone who got in through it
would sit next to aiserver and the household's machines.

7. **SPM on the box (home LAN).** Refined 2026-12-19 as step 7a, stack v0.1: `docs/plans/07_plan_E7a_stack_v0.1.md` (the household and testers move here; on hold for the outside review). Container, its own account. SPM reaches the model server over
   its own podman network or a Unix socket, not over shared 127.0.0.1 (loopback is not a boundary
   between accounts), and has no internet access; any SPM feature that fetches URLs is turned off.
   The model server keeps its own account and no outbound network. Model and settings from E5/E6
   and the E7 roleplay test on aiserver. Tested from aiserver over SSH (a local port forward, no
   port opened on either machine) with the owner's own test flow and content, never household
   chats or cards. Each action recorded as a recipe script. Refined before it is built.
8. **Hardening, monitoring, admin path and tunnel preparation (home LAN).**
   - Automatic security updates; `sudo` with a password plus a Titan key touch (plan D step 3);
     SSH password logins off; Avahi, mDNS and LLMNR off.
   - Host firewall, written now for the state after the move: no inbound service on the wifi
     interface, SSH on `tailscale0` only. Outbound: drop 10.0.0.0/8, 172.16.0.0/12,
     192.168.0.0/16, 169.254.0.0/16, fc00::/7 and fe80::/10, except the router's DHCP, DNS and
     neighbour discovery; drops are logged. The cloudflared account may reach only the front
     door's local port (nftables `skuid`), so a mistake in the Cloudflare dashboard cannot route
     the tunnel to SSH or other local services. On the LAN, until the move, SSH stays open to
     aiserver.
   - Monitoring: the hash list and daily alive push from plan D step 8, which also carries
     step 2's ongoing isolation probes and an alert on any wired interface; the GPU settings unit
     (`gpu-tune`) and a heat limit.
   - Remote admin over the tailnet (step 4), tested from the owner's admin device.
   - Tunnel preparation, **non-secret only**: the Cloudflare Access policy and allowlist design,
     the cloudflared ingress config, and the keyed front door from plan C 4.2 (a key per user that
     can be revoked, rate limits, a token cap, one generic error). No tunnel, tunnel token or
     service token is created in this step.
   - The recipe complete: Kickstart file and setup scripts, short text in this repo, no secrets.
     Kernel: a Fedora kernel that carries the VFCT fix (7.3.10 or later), so no test-box module is
     carried over; if none is out by 9a, the recipe builds the module from Fedora's source package
     with the patch's hash pinned in git. Secure Boot back on once the stock kernel is used. Disk
     encryption with TPM unlock (E-D2) is a recipe setting.
   - Models: a hash list checked against the publisher's SHA-256, not only aiserver's copies.
     Models reach the box by USB at 9a, not over the network.
   Refined before it is built.
9. **Rebuild, move, go live.** Not before the Gatehouse (`gatehouse/`) and the planned LLM-sharing
   service are built and tested (owner, 2026-12-28): until then AMDServer keeps serving the
   household as built in step 7a. Its chats and memories are not backed up and are discarded at 9a.
   The working model until then: dev and admin on aiserver, services deployed onto AMDServer and
   tested there with local users over the tailnet. Wipe and rebuild only once everything has been
   tested and verified that way, so that AMDServer has a mature stack when it switches to
   independent mode and the gstories.org service begins.
   a. **Wipe and rebuild from the recipe** (E-D5), still on the home LAN. `blkdiscard`, install
      from the USB stick with disk encryption, models copied by USB and checked against the hash
      list. The result has no aiserver key, no password-free `sudo`, no Cockpit and none of the
      test-phase leftovers. Steps 7 and 8's checks repeated. From here agents on aiserver no longer
      have access.
   b. **Move to the isolated network** (step 2): the owner sets the new wifi passphrase on the
      router, joins `gstories` at the console, deletes the wired profile, disables the onboard LAN
      in the BIOS, unplugs the cable and runs step 2's two-pass checks. Admin from now on over the
      tailnet only.
   c. **Tunnel and allowlist on.** The owner creates the tunnel (a dashboard-made tunnel token, not
      `cloudflared tunnel login`, whose `cert.pem` can manage every tunnel in the account) and the
      service tokens in the Cloudflare dashboard, on the admin device; the Cloudflare login uses the
      Titan keys. They reach the box over SSH on the tailnet from the admin device: never through
      aiserver, an agent, the USB stick or git. Tokens are rotated at every rebuild. cloudflared
      runs outbound only, so the box has no open inbound port; Cloudflare Access with the
      allowlist and one service token per user (API clients cannot do a browser login); the front
      door behind it. The model has no tools. Dry run with no users, then the two-reviewer check
      (D6) and an offer to the owner's security engineer contact, then the first testers. From
      9c on, AMDServer's SPM logs and chat data are text written by testers: the AGENTS.md rule
      against reading them with a tool-enabled agent applies.
   Each part refined before it is built.

## 5. Attacker positions

- Outside agents and people reaching the endpoint through the tunnel (9c onward). Walls between
  them and the household: the router's guest isolation, AMDServer's host firewall, and a tailnet
  policy that lets AMDServer start no connections. Each is tested on its own at 9b.
- Text written by others inside chats and cards reaching the model (9c onward; step 7 uses the
  owner's own test content). The model has no
  tools and the model server has no outbound network, so injected text can only change replies.
- Out of scope: physical access to AMDServer (E-D2).
- A compromised household device on the home network, while AMDServer is still on it (E3 to
  step 9b). No tunnel runs in that time, so this position needs a foothold in the home network
  first.
- A crafted model file (GGUF parsers have had memory-safety bugs): models are checked against the
  publisher's hashes and arrive by USB.
- Anyone who learns the wifi passphrase: they could join `gstories` and reach AMDServer, not the
  household. The passphrase never enters an agent session or the stick.
- A tricked agent on aiserver. Its only way into AMDServer is the rebuild USB (E-D5): it could
  change the recipe or the files written to the stick. Controls: the recipe is short text in git
  that the owner reads as a diff before each rebuild; the Fedora ISO is checked against Fedora's
  signature; the stick is written and its hash checked as root work, not by an agent. Plan D
  steps 3 to 5 (agent containment on aiserver) strengthen this.

## 6. Open questions

- Which device is the owner's admin device (step 4); named when step 8 is refined.

## 7. Review of rev 2 (D6, 2026-12-18)

One reviewer (security-architect subagent). Verdict: the order and the rule that the tunnel never
runs on the home LAN are right. All must-fix and should-fix findings are taken into rev 3:

| Finding | Where in rev 3 |
|---|---|
| M1 wifi passphrase was in an agent session: retire it, new one at 9b, never in a session or on the stick | step 2, 9b |
| M2 "Access Intranet" is one wall: host firewall, tailnet tag with no outbound, two-pass tests | steps 2, 4, 8 |
| M3 wired port off as a state: BIOS, profile deleted, alert on any wired interface | steps 2, 8, 9b |
| M4 more checks: AiMesh, router ports and UPnP, IPv6, mDNS/LLMNR, daily probes | steps 2, 8 |
| M5 Cloudflare secrets only at 9c, dashboard tunnel token, no `cert.pem`, via the admin device | steps 8, 9c |
| S1 no test-box kernel module; fixed Fedora kernel or a pinned build; Secure Boot back on | step 8 |
| S2 models by USB, publisher hashes | steps 8, 9a |
| S3 admin device named, short-lived tagged auth key, console as break-glass | step 4, section 6 |
| S4 SPM to model server not over loopback, no internet; cloudflared limited to the front door; SPM logs after 9c are attacker-written | steps 7, 8, 9c |
| Nice-to-have: disk encryption at 9a, Tailnet Lock | steps 8, 9a, 4 |

Claims the reviewer marked as belief, not verified: IPv6 and admin-page behaviour on guest
profiles, the scope of `cert.pem`, GGUF parser bug history, AiMesh backhaul isolation bugs. The 9b
checks test the first and last directly.
