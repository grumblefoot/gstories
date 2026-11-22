# Plan B rev 1, audit B: containment and lateral movement

Date: 2026-11-21. Auditor: `security-architect` agent (Opus), independent of the other auditors;
did not read plan A or earlier audit records. Condensed record written by the coordinating session.
Owner decision on the blocking finding: pending.

**Verdict: FAIL.** One blocking finding: the release path runs code from aiserver on the testbox
host before anyone approves it. The containment design is otherwise strong.

## Blocking finding

**B-1. Release steps 2 and 3 run aiserver-written code on the testbox host, before approval,
behind one control.**

- `gst-build` runs build scripts from the tag and its dependencies in rootless containers on the
  host kernel. `gst-test` runs tests written on aiserver against the production VM, which holds
  tester data, and the plan's containment tests need root in that VM. The owner's touch comes at
  step 5, after this code has run. The only barrier is the Unix user plus the host kernel's
  user-namespace and seccomp surface.
- Attack path: a compromised agent on aiserver pushes a tag (aiserver holds a write credential
  for the git remote in a plaintext credential store). Planted code in a build script, a
  dependency install hook or a test helper runs as `gst-build` or `gst-test` on the host. One
  kernel privilege escalation then gives host root, or the test harness's own reach into the
  production VM gives tester data directly.
- Control: build and test inside a throwaway "release VM" on the testbox with no network, no
  tester data, no credentials and no route to the production VM. Artifacts leave on a read-only
  disk that a root launcher hashes; the approval touch covers those exact hashes. The production
  VM gets only a fixed smoke test that belongs to the host-root core. As well or instead: show
  the source difference and take a first touch before step 2.
- Cost: one more VM definition, extra memory during releases, slightly longer releases.

## Non-blocking findings and build requirements

1. **Shared hardware keys.** A FIDO2 key answers whatever site name its client hands it, so any
   unsandboxed process on aiserver can ask a key plugged in there for a Cloudflare login. The
   testbox and Cloudflare keys are never plugged into aiserver and never go through a shared USB
   or KVM switch. A third key if tags are signed with a hardware key. The testbox gets its own
   keyboard. USB sticks never travel from aiserver to the testbox, which rules out the USB
   fallback in open decision 5.
2. **Router fallback.** If the router cannot isolate a segment, put a small firewall device in
   front of the testbox that blocks private ranges, allowing the router for DHCP and DNS only.
   Same rules for IPv6, or IPv6 off.
3. **The 4.3 residual is understated.** The cap counts provisioned testers, not in-window ones,
   so VM root has spare slots when testers are idle; it sees plaintext keys and can re-publish a
   hash already seen with no alert. Fix: one hash slot per stack enforced on the host; a per-key
   daily byte budget in the Worker; usage counted at the edge and reported in the digest. The
   acceptance remains reasonable for four known testers.
4. **Egress to shared providers.** Address allow-lists for Cloudflare, the git host or mirrors do
   not stop data leaving; a tampered `cloudflared` could open a second tunnel under another
   account. Compare `gst-edge`'s outbound bytes with VM-to-edge bytes; keep the tunnel config on
   the testbox with ingress to the two front-door ports only; treat dropped outbound packets from
   any host service user as signal 4. The updater runs as root, so use a filtering proxy or fixed
   mirrors.
5. **Console administration with pam_u2f** stops remote login and unattended `sudo`, but does not
   tie the touch to the command. Set the `sudo` timestamp timeout to zero. Keep `admin` out of
   the `libvirt` group (its polkit rule is passwordless and root-equivalent). Use a
   hardware-backed SSH key into the VM. A written rule: nothing an agent wrote is ever typed at
   the testbox console.
6. **VM network.** Not the stock `libvirt` firewalld zone. No dnsmasq on the VM bridge; static
   address. Per-user rules cover loopback too.
7. **Clock.** The flow table has no time source; plain NTP can be shifted from the LAN, and a
   forward step triggers deletions, expiries and the 48-hour kill. Use authenticated time (NTS)
   to fixed servers and cap clock steps.
8. **GPU and CPU.** Prefer an AMD card (in-kernel driver, no local module-signing key under
   Secure Boot). The 3950X is Zen 2: check microcode in phase 0 and confirm side-channel
   mitigations in the self-check.
9. **Drop the 4.5 alternative entirely.** It creates a loop from VM root through aiserver and the
   git remote back onto the testbox. A smaller model or partial offload is better.
10. **`gst-fetch`.** No code runs during fetch; the signature is checked on a copy it can no
    longer write; build outputs cannot change between test and install.
11. **Mailbox.** Account-level connectors do appear in agent sessions on aiserver. Check at the
    account level, including registrar and alert mail.

## Contradictions and wording

- "The tag the engineer last reviewed" is a name aiserver can move. Store the reviewed commit
  hash in a root-owned file; define the trusted core by build inputs, not by agent-controlled paths.
- Step 3 runs tests from the same untrusted tag, so only the human reading in steps 4 and 5 counts.
- The flow table lacks a time source, a route for the advisory check, a route for the outside
  nameserver check, and DHCP.
- Nothing says how the scheduler in the VM triggers the host's model-server restart over the one
  VM-to-host flow.
- The test "an extra hash is refused by the cap" holds only when every tester is in-window.
- aiserver "refuses LAN traffic" is true inbound only.
- "Covered by layers" for third-party parts: nothing protects confidentiality from `cloudflared`.
- Plan 02 section 7 still refers to plan A's dev VM, staging VM and country alert.

## Sound, do not rework

Separate machines, no tailnet, no SSH, full-disk encryption, Secure Boot; a kill switch
independent of the VM; narrow Cloudflare tokens; the hourly watch with the audit log; network-less
per-tester pods under separate users with SELinux; traffic rebuilt in both directions; the model
filter; no signal reachable from the internet; the daily OS-update disk; tests written before the
code. Moving from plan A to plan B is right.

## Verified versus believed

Verified on aiserver: the firewall's default zone allows almost nothing inbound and outbound is
unfiltered; IP forwarding is off; git uses a plaintext credential store (not read); no signing
key; `pam-u2f` not installed; the gstories repo has no remote; a claude.ai connector is present
in the session; the playbook's root-script pattern. From documentation: the `libvirt` zone lets
guests reach host services; the `libvirt` group's polkit rule is root-equivalent. Believed: a
FIDO2 key answering any site from an unsandboxed process; code running during source-package
fetches; frequency of kernel escalations through user namespaces; Zen 2 side channels. Cannot
assess: the testbox hardware, the router, the KVM switch setup, the account's connectors.
