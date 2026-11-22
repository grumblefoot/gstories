# Round 2, audit B of plan 01 rev 3: containment and lateral movement

Date: 2026-11-21. Auditor: `security-architect` agent (Opus), independent of the other auditors
and of round 1. Condensed record written by the coordinating session.
Owner decisions on each finding: pending.

**Verdict: FAIL.** Three blocking findings, all about containment. Each is fixable with a short
plan change; no redesign.

## Blocking findings

**B1. The owner's account can effectively become root, and it is the account coding agents run as.**

- The plan relies on layers that are all typed or approved inside the owner's own session: the
  sudo password, the hardware-key touch for releases, the LUKS passphrase on the serial console,
  and the "virsh refused without sudo" test. Anything running as the owner sees those moments.
- Checked on the host: the owner is in `wheel` and `input`, and input devices are readable by
  group `input`; `ptrace_scope=0`; two owner-writable folders come before `/usr/bin` in PATH
  (`~/.local/bin` and the linuxbrew bin folder; the plan names only the first). Typing
  `/usr/bin/sudo` does not help: a shell function of that name can be defined in `~/.bashrc`.
- Attack path: an injected coding agent logs keystrokes or wraps sudo, gets root at the owner's
  next sudo, reads guest memory (disk key, tunnel token, all chats). The same foothold can swap
  the commit under the signing step, or alter `~/.ssh/config` for the next operator session.
- Control: a separate admin Unix account, the only one in `wheel`, logging in on its own text
  console or seat; only it runs virsh, the VM console, operator SSH and release signing. Remove
  the owner's daily account from `wheel` and `input`. Git allowed-signers file and release script
  owned by root.
- Cost: about an hour, then switching account for VM and release work.
- Alternative: accept in writing that a compromised dev agent means compromised tester data, and
  tell testers.

**B2. `gst-watch` reads VM-controlled data on the host and is never confined.**

- It runs an SSH client against a possibly hostile VM, parses its output, holds the Cloudflare
  token, the notification credentials and both forced-command keys, and needs internet. Host
  loopback is a flat trust zone (SPM admin 5050 without auth as the owner, Lemonade, two keyless
  `llama-server`s).
- Attack path: VM root sends crafted output, a validator or SSH-client bug gives code as
  `gst-watch`, which reaches 5050 on loopback, writes files as the owner, and with B1 becomes
  root. It can also silence alerts.
- Control: two units, both fully sandboxed. `gst-pull` reaches only the VM's SSH port, validates
  in a memory-safe language with size and line caps, writes a typed file; no loopback, no other
  network. `gst-alert` reads that file and talks only to the Cloudflare API and the notification
  service; it cannot reach the VM. `gst-build` gets the same treatment.

**B3. Root in the VM can be neither noticed nor contained from outside the VM.**

- Every detector and response runs inside the VM: audit rule, exporter, heartbeat, lockdown,
  dead-man rule, stopping `cloudflared`. VM root can fake or disable all of them; the lockdown
  order over SSH lands on the compromised side.
- Attack path: container code execution, a kernel bug reachable through user namespaces, VM root,
  then clean-looking logs while reading every tester's traffic indefinitely.
- Control: a host vantage point the VM cannot influence. The host firewall logs and counts every
  packet it drops from the VM's interface (a well-behaved VM produces none; any drop is an
  immediate alert). `gst-model` alerts on malformed or non-allow-listed requests. A host-side kill
  switch that needs no VM cooperation: a root helper with one verb (drop the VM's network or
  suspend it), triggered by `gst-alert` or the owner.

## Non-blocking findings and build requirements

- Egress to "Cloudflare addresses" is not a real destination control: port 443 reaches any site
  fronted by Cloudflare, and port 7844 lets a hijacked `cloudflared` tunnel to an attacker's own
  account. The residual-risk line in 4.2 understates this. Options: the Worker fetches key hashes
  from the origin through the tunnel behind an Access service token, so the portal needs no
  egress; pin addresses and drop DNS; `--no-autoupdate`; write the 7844 rule for UDP, TCP and IPv6.
- libvirt adds its own firewall rules. Use open forward mode or an owner-managed bridge so
  firewalld alone decides; turn off IPv6 router advertisements and DHCPv6 on that network.
- The model server is the only barrier between VM root and a host process. Consider a small
  memory-safe allow-list shim on the host; build with hardening flags; prefer the Vulkan backend
  (ROCm needs `/dev/kfd`). `/dev/kfd` and the render node are world-writable, so every host unit
  sets `PrivateDevices`.
- Release integrity: sign a manifest of image digests at the touch step and have the VM check it
  against a key baked in at provisioning; show the full source diff since the last tag; a new
  release-disk image per refresh rather than rewriting a mounted one.
- VM kernel updates need a reboot and the console passphrase: set a reboot deadline.
- The world engine must run per stack, never shared (SPM reaches it at `localhost:4005`).
- Rate-limit wipes in the stack helper and alert on each; with no backups a compromised portal
  could wipe every stack.
- VM console and SSH output reach the owner's terminal: strip control sequences; use the console
  only for the passphrase.
- Deleted per-stack keys can survive in copy-on-write storage inside the VM's LUKS. Acceptable
  for alpha; prefer a LUKS header or fscrypt over a key file.
- Tailscale SSH in "check" mode.

## Contradictions and wording

- 4.6 turns the slot endpoints off and sets no slot-save path, yet erases the slot on tester
  switch. Those endpoints are disabled without the save path. Specify another mechanism.
- 4.5 says the front door starts a stopped stack; 4.3 gives it no access to the stack helper.
- The embedding model process has no user and no row in 4.3.
- Fallbacks (second model server, pinned mirror) would add flows to the "complete" table. Say
  that any added flow requires a plan revision.
- "Stopping the tunnel is the kill switch" does not say where it runs.
- D11 versus 4.11: the release script effectively runs in the owner's session.
- The "virsh refused without sudo" test passes while B1 stays open.

## Sound, do not rework

System libvirt with sVirt, no vsock, minimal devices, nested virtualisation off; the keyed TCP
model link; network-less pods, one Unix user per tester, SELinux with a relay fallback; request
rebuilding at the front door and the scheduler; the Worker key check ahead of the front door;
separate, typed, twice-checked logs; hypervisor clock; operator SSH settings; D21, the owner-away
and dead-man rules; the 4.9 checklist.

## Verified versus believed

Verified locally: the owner's groups and input-device permissions; `ptrace_scope` and
`kptr_restrict` at 0; PATH order including the linuxbrew folder; world-writable `/dev/kvm`,
`/dev/vhost-vsock`, `/dev/kfd` and render node; listeners (0.0.0.0: 27500, 8000, 22; `*:1716`;
loopback: 5050, 4005, 5432, 8001, 8002, 13305, 9000); SELinux enforcing; firewalld zones; the
ssh-agent holds no identities. From the SPM source: the world engine at `localhost:4005`. From
documentation: llama.cpp slot endpoints need a slot-save path. Believed, not tested: shell
function names containing slashes; Cloudflare API and tunnel addresses being shared ranges;
libvirt and firewalld interaction; user-namespace kernel bugs as a realistic route to VM root;
`ptp_kvm` on this host; ROCm needing `/dev/kfd`.
