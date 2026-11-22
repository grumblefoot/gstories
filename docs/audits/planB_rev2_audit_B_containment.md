# Plan B rev 2, audit B: containment and lateral movement

Date: 2026-11-22. Auditor: `security-architect` agent (Fable), independent of the other auditors;
did not read plan A or earlier audit records. Audited commit `169b820`. Condensed record written
by the coordinating session. Owner decisions on the blocking findings: pending.

**Verdict: FAIL.** Two blocking findings, both on the aiserver-to-testbox path and both fixable
in the plan text. Containment from the tester VM outwards, and from the LAN and router inwards,
holds with at least two independent layers.

## Blocking findings

**B-1. The baseline is an allow-list of named directories, not of everything that gets
installed.**

- After invites the launcher refuses a trusted-core component whose fingerprint is unlisted. The
  plan does not say what happens to tag content outside the named directories. Not covered:
  top-level build files (workspace manifest, root lock file, compiler or linker configuration,
  the script that drives the release-VM build); the pins for `llama-server`, `cloudflared` and
  the embedding runtime; pod definitions and the tester VM's system-disk recipe.
- Attack path: an agent on aiserver leaves every named directory identical and changes a root
  build file or the `cloudflared` pin. Compare passes, the tests pass, the owner approves. A
  trojaned `gst-edge` sees every key and chat in plain text, and its permitted flow also serves
  an attacker-owned tunnel. Only the byte comparison stands in the way, and a slow trickle stays
  inside its overhead.
- Control: default-deny. The baseline holds one fingerprint for the whole tag minus one SPM
  directory; anything else unlisted is refused. The trusted-core build run receives only the
  baselined tree, the SPM run only the SPM directory. Third-party pins and pod definitions live
  in the baselined tree.
- Cost: every non-SPM change needs the engineer, which is already the intent. The owner types
  one hash instead of about 25.

**B-2. Unreviewed code runs on the testbox host before invites, and the host is carried into
production.**

- 4.9 says unreviewed code runs "inside the VMs", but host components (model filter, `gst-link`,
  `gst-cloud`) are installed from an empty or partial baseline, and phase 3 gives them live
  Cloudflare tokens and the tunnel. Nothing reinstalls the host or rotates credentials before
  phase 6.
- Attack path: an aiserver agent ships a backdoored `gst-cloud` in phases 1 to 5. It copies the
  tokens out through its allowed flow and has weeks of releases to try a privilege escalation or
  VM escape. Persistence planted then outlives the later baseline; the self-check runs on the
  host it checks. One layer stops it today: the systemd sandbox and the kernel.
- Control, one of:
  1. Reinstall the testbox from scratch between phases 5 and 6, with a new data disk and rotated
     tunnel credential, Cloudflare tokens and deploy key.
  2. The engineer reviews and baselines the three host components before they first run in
     phase 1, and credentials are still rotated and the data disk recreated at cut-over.
- Cost: option 1 is about a day plus a shortened re-soak. Option 2 moves engineer time earlier.

## Non-blocking findings and build requirements

1. Key 1 is shared by the testbox and Cloudflare/registrar; a compromised testbox host could ask
   it for a Cloudflare login. Use a separate phone-only key pair (two more keys).
2. Covert channel to aiserver: SPM can encode chat text in durations and counts in the
   operational log, which the debug bundle carries. Bucket those fields, cap the bundle's range,
   state the residual.
3. Release VM: unreviewed SPM build code runs beside the live tester VM on Zen 2. Own Unix user
   (not the shared `qemu`), nested virtualisation off, SMT off or dedicated cores, or stop the
   tester VM during builds.
4. Fetch order: compare before fetching dependencies; hand the tree to root and kill all
   `gst-fetch` processes before compare; fingerprint the same immutable image the build reads.
5. SHA-256 over content, not SHA-1 git tree hashes.
6. Rollback: one fingerprint per component; check the signed tag's embedded name.
7. The slot count must be set host-side at the console. 4.4 has a VM script updating it, which
   would let VM root raise the cap.
8. The model repository and file name come from the baseline, not from the tag.
9. `gst-link`: forced command over plain `ssh` reading stdout; no scp, sftp or rsync; no agent
   forwarding on operator SSH.
10. System disk attached read-only at the hypervisor. Serial console output capped or discarded.
11. Phase 0 prototype for per-user egress rules to CDN-backed hosts. A proxy would be new
    trusted core.
12. The deploy tool is a small reviewed API client, not a Node toolchain on the host.
13. Automatic responses live on the host. State this as a residual; the off-host cut is the
    power or cable, and the phone.

## Contradictions and wrong statements

- 4.9 "inside the VMs" (see B-2).
- 4.9 allows only a baselined test tree at the probe; the section 7 fallback runs probe tests
  before invites, when the baseline may be empty.
- 4.7 "new or wiped" stick: say new only.
- 4.9 "any change goes back to the engineer", yet the owner records provisioning hashes in the
  same baseline file. "No override" binds the launcher, not `admin`.
- Section 1's trusted-core list omits `llama-server` and `cloudflared`; 4.9 ships them.
- The VM-side provisioning script updating a host file is a flow missing from the VM flow table.

## Sound, do not rework

VM to host, LAN and aiserver: one outbound flow, a memory-safe filter in front of a network-less
`gst-model`, per-user host firewall, then the firewall device. LAN and router: no inbound at two
layers, all flows authenticated, no SSH, not on the tailnet. The release VM: no network device,
stream parser, separate build runs, approval bound to artifact fingerprints. Fetch-not-push,
console-only admin, the `gst-cloud`/`gst-link` split, a kill switch that needs nothing from the
VM, the stated VM-root residual, the tag signature described as proving little.

## Verified versus believed

Verified on aiserver: the LAN firewall zone allows almost nothing and the tailnet zone allows
SSH and 8000; SELinux enforcing; git uses a plaintext credential store with no signing; the
daily account is in `wheel`; `kdeconnectd` listens on all addresses on 1716 (the playbook says
it is disabled) and an unidentified listener is on all addresses on 27500, both blocked from the
LAN by the firewall and neither in the tester path. Believed: shared `qemu` user under sVirt;
Zen 2 side channels; signed-tag name behaviour; tunnel addresses shared across accounts. Cannot
assess: the testbox, the firewall device, Cloudflare plan features, the SPM claims in section 3.
