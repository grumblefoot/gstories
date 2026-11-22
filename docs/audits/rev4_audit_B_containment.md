# Round 3, audit B of plan 01 rev 4: containment and lateral movement

Date: 2026-11-21. Auditor: `security-architect` agent (Sonnet), independent of the other auditors
and of earlier rounds. Condensed record written by the coordinating session.
Owner decisions on each finding: pending.

**Verdict: FAIL.** Three blocking findings, each with a cheap fix; no redesign.

## Blocking findings

**B1. The host-side view does not cover VM root, and the plan says it does.**

- The flow table lets the VM reach all Cloudflare ranges on 443 and 7844, and a DNS resolver.
  Host firewall rules match the VM's address, not a user; the per-user rule in the VM is the only
  thing that narrows them, and VM root can remove it.
- Attack path: container escape plus a VM kernel bug gives VM root, where every tester's volume
  is unlocked. The attacker runs `cloudflared` as a quick tunnel (no account needed) or posts to
  any site behind Cloudflare. The host permits it, so no packet is dropped and alert 4 never
  fires. DNS is a second silent channel. The section 6 test "each attempt from VM root raises
  alert 4" cannot be true for flows in the table.
- Why blocking: the goal says a tester-side compromise must not reach another tester's data; the
  accepted residual risk in 4.2 covers only two service processes, not VM root.
- Control, in order of value: (a) move `cloudflared` to the host as its own sandboxed user that
  may reach only Cloudflare and the front-door port on the VM, so the VM has no internet path;
  (b) move the portal's Cloudflare API calls into a host relay that allows named API paths, and
  drop DNS from the VM; (c) or keep the design, state plainly that VM root can exfiltrate to
  Cloudflare undetected, and record the acceptance under D28.
- Cost: (a) and (b) about a day of design and one or two more host units, which are new attack
  surface on the host. (c) costs nothing and accepts the risk.

**B2. D33 does not cut the path from a dev agent to the daily account.**

- The plan allows "dev container or dev VM" and lets the sandbox use named ports to dev services,
  which run as the owner on loopback without authentication. A rootless container shares the
  kernel and the owner's uid.
- Paths: SPM's export route writes a file to a client-supplied path as the owner (for example
  into a PATH or autostart folder); files the agent writes are later run by the owner on the host
  (editor tasks, git hooks, virtual environments); dev Postgres runs as the daily account, so a
  database superuser can run programs there.
- The daily account then holds Tailscale SSH, an ssh-agent socket and the owner's browser, which
  probably holds Cloudflare and registrar session cookies that bypass the hardware key
  (believed). D32 makes the admin account text-console only, so where the Cloudflare dashboard is
  used is undefined.
- Control: require a dev VM, not a container; dev services run as a separate uid or inside the
  dev VM, with only the model port reachable from the sandbox; the owner runs agent-written files
  only inside the dev VM; all Cloudflare and registrar work from the admin account in its own
  graphical login; no Cloudflare tokens in the daily account; a phase 0 test that tries every
  loopback port and the export route from the sandbox.
- Cost: a dev VM to set up, and some friction with the editor.

**B3. The release path from the dev tree to host root rests on one control, and it is circular.**

- 4.11 releases the host components, including the kill switch and the release script itself,
  which run as root or the admin account. The owner's touch approves a change summary produced
  from agent-written commits. The only other review is an agent session. The black-box tests run
  on the staging VM, where agents work and could fake a pass.
- Attack path: an injected agent adds a subtle backdoor to the kill-switch helper or release
  script; the owner approves a summary the attacker shaped; result is host root, skipping D32.
- Control: define a small host-root core (kill switch, release script, allowed-signers file, root
  helpers), installed by hand by the admin from a raw diff of those paths, never from a generated
  summary; the release script is not in its own release; release evidence comes from a staging VM
  freshly rebuilt from the release disk by the admin; print the tag's file list with a hash for
  each trusted-core file.
- Cost: infrequent admin friction; the core should rarely change.

## Non-blocking findings and build requirements

- The 48-hour and dead-man rules are enforced by the VM, the party being distrusted. Add a host
  timer that cuts the VM's network when the re-arm or poll is overdue.
- A compromised `gst-portal` can wipe every stack within hours, and there are no backups. Make
  wipe a delayed erase: locked at once, key slot erased after about an hour unless the owner cancels.
- libvirt and firewalld: pin the bridge's zone explicitly; add MAC, IP and ARP spoofing filters;
  make rules permanent; count drops with firewall counters read by a tiny root reader that emits
  integers (do not give `gst-alert` journal access); test that the VM cannot reach host ports 22,
  8000, 27500, 1716 or the host's tailnet address.
- Staging VM: its own bridge and zone, its own model-filter port and key, sVirt separation, a
  restricted agent access path, no production keys or data.
- Model filter: named schemas only; a rate and byte cap per minute with an alert, since allowed
  requests are a covert channel.
- `gst-pull`'s SSH client: minimal config file, forwardings cleared, no local commands, pinned
  host key, no connection sharing. The validator and the unit sandbox are the real controls.
- D32 details: the admin account is not an SSH or Tailscale SSH target; agent-written scripts are
  copied to an admin-owned folder and hashed before being read and run; the admin never runs git
  or make inside a daily-owned tree; test that the daily session cannot read keystrokes typed on
  the admin's console. A kernel bug remains a route from the daily account to root; patching is
  the control.
- Restrict `/dev/kfd`, the render node and `/dev/kvm` to groups; they are world-writable today.
- State which capabilities the stack helper keeps. Per-stack keys live only on the VM's encrypted
  root, with no header backup. Hide other users' processes in the VM.
- SELinux: the one-rule policy lets every container connect to the front-door domain; tenant
  separation then rests on socket permissions, mounts, categories, peer uid and the token, which
  is enough. Test cross-tester connection attempts.
- Build: fetch dependencies in a separate step so the build container has no network.
- Update snapshot: a rollback guard or metadata expiry.

## Contradictions and wording

- 4.2 and the containment test say VM root cannot evade the host view, yet Cloudflare
  destinations are allowed flows.
- The per-user rule in the VM is counted as a layer, but VM root removes it.
- D33 says "container or VM"; only a VM meets the intent.
- The hardware key is used only from a text-console account, but the Cloudflare dashboard needs a
  browser.
- 4.11 says root owns the release script, yet the script is in the release set.
- "Root, sandboxed" for the stack helper conflicts with the empty-capability wording.
- Canaries, VM lockdown, the 48-hour rule and the dead-man rule run in the VM.

## Sound, do not rework

Network-less per-tester pods, request rebuilding, the scheduler's three-part caller check; the
kill switch design; the typed, twice-validated log; the console passphrase; the read-only,
new-each-time release disk with a manifest check; the two-account split in principle; the 4.9
checklist; generic failures; the stolen-key section; the Cloudflare watch; the severity
calibration in section 8.

## Verified versus believed

Verified locally: the daily account's groups; the sysctl values; world-writable `/dev/kvm`,
`/dev/vhost-vsock`, `/dev/kfd`; PATH order; the listeners; the firewalld zones; that the editor,
browser, an ssh-agent socket and the dev Postgres container run in the daily session. The sudo
configuration could not be read. Verified from the plans: the export route. The SPM source was
not read. Believed, untested: libvirt and firewalld interaction; SELinux container behaviour;
quick tunnels needing no account; console keystroke isolation; browser cookies bypassing hardware
keys. No web research was done.
