# Audit B of plan 01 rev 2: containment and lateral movement

Date: 2026-11-21. Auditor: `security-architect` agent (Fable), independent of audits A and C.
This is a condensed record of the auditor's report, written by the coordinating session.
Owner decisions on each finding: pending.

**Verdict: PASS WITH CHANGES.** The layering (edge, VM, pods, host model) is right. Five
specification gaps exist where the obvious implementation would break the promised containment.
All are fixable in rev 3 without redesign.

## Blocking findings

| # | Weakness and attack path | Recommended control |
|---|---|---|
| B1 | The host `llama-server` is the bridge from tester bytes to the host, and its confinement is one word. Nothing says the scheduler filters what stacks send. Path: code in an SPM container, arbitrary JSON through the scheduler, a memory bug in the model server's request, grammar or tokenizer handling, code as `gst-model` on the host, then host loopback (SPM admin 5050 with no auth running as the owner, Lemonade, Postgres), then the owner account. | The scheduler rebuilds every request from a field allow-list; output schemas are chosen by name from a set shipped in the scheduler, never passed through; size caps; fixed endpoints. The `gst-model` unit: network denied except the VM address, no loopback, device access to the render node only, read-only model file, no core dumps, no slot-save path, no idle-sleep option, logs kept out of the owner-readable journal. A pinned build with a patch policy, not Lemonade's bundled binary. SPM's structured-output and embedding calls must be listed. |
| B2 | "Isolated network, exactly one flow" contradicts "outbound internet for `cloudflared` and updates", and libvirt defaults give neither: a NAT network forwards to the LAN and probably the tailnet, and libvirt's firewall zone lets guests reach host SSH, DNS, DHCP and TFTP. Path: root in the VM reaches LAN and tailnet devices and host services. | Write the rule set into the plan, enforced on the host. VM to host: the model port only; remove ssh, dns, dhcp, tftp from the libvirt zone; static guest IP; libvirt DNS and DHCP off. VM forwarding: drop private ranges, 100.64.0.0/10, link-local and IPv6 ULA; allow only tunnel ports and update mirrors; cover IPv6. Use TCP, not vsock: vsock bypasses the firewall layers and is reachable from any VM on the host. |
| B3 | The libvirt setup is unspecified, and the tutorial default (owner in the `libvirt` group, or a session VM) gives every agent running as the owner the VM console, memory dumps and the disk image. That voids section 4.7's enforcement. | System libvirt only; owner not in the `libvirt` group (sudo password each time); disk image owned by root/qemu, mode 0600. Minimal devices: virtio disk and network, serial console; no graphics, USB, sound, guest agent, shared folders, balloon or clipboard. Nested virtualisation disabled for the guest. sVirt kept. |
| B4 | Log shipping, alerts and backups have no channel in a design that allows one flow. The "safe for agents" operational log is written by VM code, so a compromised `gst-*` process controls its fields. | The host pulls logs over a second, unattended, forced-command SSH key into a dedicated non-owner user. A strict typed validator (integers, enums, hex IDs) runs before anything is agent-readable. Backups per tester, encrypted inside the VM with a per-tester key; wipe deletes the key. Tester wording: live data now, backups within 7 days. |
| B5 | Section 4.3's sandbox (no new privileges, empty capability set) cannot run rootless podman, and one `gst-stacks` user holds every tester with one subordinate uid range, so "separate uid range per stack" is not automatic. An implementer would loosen settings ad hoc. | One Unix user per tester stack with its own uid range and a templated unit. The stack manager only starts and stops those units. The real, looser sandbox for these units is written out explicitly. |

## Non-blocking findings

- A compromised front door reaches SPM's 38 admin routes on every stack through the shared socket. Make the separate admin listener, or admin disabled in the release image, a prerequisite.
- SELinux denies a container connecting to a host daemon's socket by default. Forbid `label=disable`; use a one-rule policy module; check peer credentials against the stack's uid range.
- Tailscale SSH is on and all devices, including loaned ones, are signed in as the owner, so a tailnet device can become the owner on the host. The ACL must include SSH rules (one named owner device) and loaned devices need their own identity.
- SillyTavern runs as the owner on `0.0.0.0:8000` with password-less tester accounts. Move it to its own user before invites.
- Operator SSH: touch-to-use does not stop hijack of an open session. No connection multiplexing, no agent or X11 forwarding, `verify-required`. An `ssh-agent` runs on the host, so the interim passphrase key is fragile and should be short-lived.
- `~/.local/bin` is first in PATH and owner-writable, so a fake `sudo` could capture the password. Use `/usr/bin/sudo` and read agent-written root scripts before running them.
- Disk at rest: btrfs without LUKS, with async discard. Use LUKS inside the VM.
- Root in the VM owns the tunnel credential and the Cloudflare hash-store token. The runbook must rotate both, plus all keys and TOTP secrets.
- Erase the model slot on tester switch to remove the cache-timing channel.
- Disable crash dumps for `gst-model` and QEMU.

One VM versus one per tester: keep D16. Per-tester VMs add nothing for the host, multiply patching
and turn Unix sockets into network links. B5 gives most of the tenant benefit.

## Contradictions and ambiguities

- "Exactly one flow" versus outbound internet, log shipping and alerts.
- "No home access, network denied" for all units versus what `gst-stacks`, `gst-edge` and `gst-portal` need.
- "Keys on llama-server" in 4.9 leaves SPM admin 5050 and Postgres open on loopback.
- The audit rule on unexpected programs needs a defined expected set (container processes run under subordinate uids; the Postgres entrypoint is a shell script).
- D4 and open decision 3 leave unclear whether the AMD box ever serves tester traffic.
- The playbook says KDE Connect is off; it is running. Phase 0 needs a verifiable checklist.
- Plan 02's capture endpoint should run under a throwaway user, with captures never read by agents.

## Prototype items that could change the design

- SELinux with mounted sockets: if "solved" by disabling labels, tenant isolation loses a layer.
- The VM-to-host link: vsock undermines the firewall layers.
- World engine and embeddings per stack: may break the 1 GiB figure and add model endpoints.
- Prompt-cache loss: capacity only. `cloudflared` to a Unix socket: low risk.

## Sound, do not rework

Tunnel-only ingress with a fail-closed edge and gateway re-checks; network-less pods with identity
from the socket path; the model on the host as one fixed shared instance; portal-checked TOTP with
the 20-hour window; canaries and a coded digest with heartbeat; the content-log separation rule;
host-initiated operator access; host basics (SELinux enforcing, Secure Boot with lockdown, LAN zone
closed, sudo needs a password).

## Verified versus believed

Verified by local commands: listeners as in plan section 3 (27500 still unidentified,
`kdeconnectd` running); `/dev/kvm`, `/dev/vhost-vsock`, `/dev/vhost-net` and the render node are
world-writable; nested virtualisation on; owner in `wheel`; Tailscale SSH on; no LUKS, btrfs root;
no backup or snapshot tools; both running `llama-server`s run as the owner without a key from
Lemonade's cache; SPM's endpoint and field usage. Verified from documentation: libvirt firewall
zone defaults. From search summaries only: recent llama.cpp server memory-safety advisories.
Believed from experience: `NoNewPrivileges` breaking `newuidmap`; the default SELinux socket
denial; NAT reach to the tailnet; `wheel` reading the system journal; polkit defaults for libvirt.
Not verified: SPM's admin-route count and Containerfile claims.
