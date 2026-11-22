# Round 4, audit B of plan 01 rev 5: containment and lateral movement

Date: 2026-11-21. Auditor: `security-architect` agent (Fable), independent of the other auditors
and of earlier rounds. Condensed record written by the coordinating session.
Owner decisions on each finding: pending.

**Verdict: FAIL.** Four blocking findings. Each is fixed by a short plan change; no redesign.

## Blocking findings

**B1. The release path makes the admin account handle agent-written material on every release.**

- 4.10 accepts "read before run" as a single control only for rare, short scripts. But 4.11 step
  5 has the admin account run the black-box test suite, which is large, agent-written and outside
  the trusted-core review. The plan does not say which user does the fresh clone or the
  dependency fetch.
- Attack path: an injected agent in the dev VM adds code to a test helper, a lock-file entry with
  an install script, or a hostile repository layout. The admin account executes it, a shell hook
  captures the next `sudo` password, and the attacker has host root. D42 no longer matters.
- Control: the admin account only starts fixed, engineer-reviewed launcher units. Clone, fetch,
  build and tests each run under their own unprivileged sandboxed user (`gst-build`, a new
  `gst-test` that reaches only staging). Results come back as typed pass or fail. Commit text
  printed to the admin terminal is stripped of control characters.
- Cost: two or three more units in the host-root core; no usability loss.

**B2. Two routes to host root sit outside D32 and D42.**

- (i) The editor attaching over SSH is a code-execution channel from the dev VM into the daily
  session, so "the daily account runs no agent-written code" does not hold. From there the admin
  password is a single factor: a fake login or permission prompt captures it, then `su` to admin
  and `sudo` to root. `su` is unrestricted today and the 4.9 test covers only `sudo`.
- (ii) Tailscale SSH is on. `tailscaled` runs as root and takes its SSH policy from the Tailscale
  account, so whoever controls that account or its identity provider can grant a root shell. The
  plan names Cloudflare and the registrar as trust anchors, but not this one.
- Control: state that the daily account has the dev VM's trust level. Require a hardware-key
  touch (pam_u2f) for admin login, `sudo` and polkit. Deny `su`, `pkexec` and `run0` to admin
  from other accounts. Turn Tailscale SSH off on aiserver and use ordinary sshd over the tailnet
  with `AllowUsers` set to the daily account. Add to 4.9 and the host-separation test.
- Cost: a touch per `sudo`, one SSH key to manage, loss of Tailscale SSH convenience.

**B3. The stated limit on VM root's outbound channel is not true.**

- 4.2 says replies are "rebuilt and capped by code outside its control". The front door runs
  inside the VM. Nothing on the host or in the Worker inspects or caps responses.
- Attack path: VM root publishes the hash of a key it chose, through the list `gst-link` pulls
  and `gst-cloud` publishes. The attacker then connects from the internet and streams out every
  tester's data at full speed. No signal fires. It also works as a persistent command channel.
- The same paragraph says "data that is unlocked at that moment"; the per-stack keys sit on the
  VM disk, so VM root can read stopped stacks too.
- Control: correct the text and have the owner re-accept the real risk. Add host-side signals:
  `gst-cloud` caps published hashes at one per provisioned stack ID, from an admin-set list; a
  byte counter on the front-door flow with a threshold alert; a response size and duration cap
  in the Worker.
- Cost: small code; the acceptance is the real decision.

**B4. The staging VM's model path is unspecified and will be built shared.**

- Staging gets "its own model filter port and key" and nothing about the model server. With one
  GPU and one model, an implementer will share `gst-model`.
- Attack path: a compromised agent with root in staging sends crafted requests through the
  staging port and uses a model-server memory bug to read the active tester's prompts. The
  restart rule (D43) does not cover it.
- Control: staging model access and production are mutually exclusive (staging only in
  maintenance, with a restart on both edges), or staging gets separate filter and model instances
  under separate users.
- Cost: staging debugging pauses testers, or extra memory.

## Non-blocking findings and build requirements

- Host-to-VM flows need per-user output rules; firewalld zones do not filter traffic that starts
  on the host, so any host user could reach the front door and VM SSH ports, with only key checks
  behind them. Bind the model filter so local host users cannot reach it.
- With open forwarding: confirm whether IP forwarding gets turned on (it is off today) and add an
  explicit forward drop. Test LAN, tailnet and dev VM towards the VM subnet as well as outward.
  Drop the IPv6 ethertype at the VM's interface.
- The dev VM must not land in libvirt's default zone. Lemonade and both `llama-server`s run as
  the daily account; exposing them to the dev VM is a second dev-VM-to-daily route. Move them to
  their own user.
- Wipes only reach the digest, so the one-hour cancel can never be used: push at once, and hold
  automatically on more than one wipe per hour.
- `gst-cloud` keeps the timers and is itself unwatched. Put the 48-hour check in the host-root
  core, and send a daily "alive" push so silence is noticed.
- Build the SPM image in a separate container from the trusted-core components.
- The portal backend verifies the Access token itself rather than trusting the front door.
- Memory-safe language for the front door and scheduler.
- `gst-edge`: per-unit address allow-list, metrics listener off, locally managed config confirmed.
- `gst-link`: a dedicated non-root VM user, forced command, separate keys for pull and push.
- The mechanism by which the filter restarts the model server belongs in the host-root core.
- 4.9 omits `/dev/vhost-net` and `/dev/vhost-vsock`, both world-writable by a udev rule.

## Contradictions and wording

- 4.11 step 8: a daily automatic update disk conflicts with the hardware-key-signed manifest in
  steps 6 and 7. Who signs it, which user builds it and how it is attached are unstated.
- 4.11 lists host units in the release, but step 7 only writes a VM disk. Host installation is
  undefined.
- "Libvirt adds no rules of its own" conflicts with the spoofing filters, which add rules.
- "No loopback" for the filter does not say what address it listens on.
- "Cannot reach any other host port" for the dev VM is tested only for loopback ports.

## Sound, do not rework

The edge and key design; the tester VM flow table as a design; network-less pods, one Unix user
per tester, SELinux on, an embedder per pod; request rebuilding, named schemas, the restart
between testers; the typed, twice-validated log and content separation; the one-verb kill switch
with a soak; `cloudflared` on the host as the right trade; the stated residuals for the GPU
driver, kernel flaws and stolen keys.

## Verified versus believed

Verified on the host: OS, SELinux, Secure Boot, firewalld zones, IP forwarding off, nested
virtualisation on; libvirt, QEMU, `cloudflared` and pam-u2f not installed; listeners as in
section 3; the daily account's groups and sysctl values; world-writable device nodes; Tailscale
SSH on with `tailscaled` as root; Lemonade, `llama-server`, SillyTavern and `kdeconnectd` running
as the daily account. In the SPM source: `subprocess` used in a diagnostics module imported by
the admin routes, which makes prerequisite 2 load-bearing. From web search results: the editor's
remote-SSH security note (a compromised remote can run code locally); libvirt open-mode
behaviour. Believed: firewalld rejecting inter-zone forwarding by default; a Tailscale SSH policy
granting root; a default metrics listener in cloudflared; GPU memory residue across processes.
Not checked: firewall rule contents and sshd settings (both need root).
