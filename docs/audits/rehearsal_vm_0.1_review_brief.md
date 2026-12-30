# Review brief: rehearsal VM scripts 0.1 (Gemini, D6)

Independent reviewer, read-only. Claude wrote these, so the reviewer is not Claude. Don't read `.env`,
`logs/`, `qa-logs/`, or SillyTavern data. Apply `docs/reviewers/security-architect.md`.

Files:
- `aiserver/rehearsal/rehearsal_host_setup.sh`: run as root on aiserver (owner's root route): installs
  `qemu-kvm-core` and `qemu-img` only; `apply`/`check`/`rollback`.
- `aiserver/rehearsal/rehearsal-vm`: run as the normal user `osmon`: fetches and verifies the Fedora 45
  Cloud image, runs a disposable VM with qemu + passt user networking, snapshots and resets it.

Context: aiserver is the owner's dev machine. Rule: services stay on 127.0.0.1; no ports opened without
the owner's OK. The VM rehearses AMDServer deploys (root inside the guest is fine; it's disposable).
aiserver's own local services (model servers on 127.0.0.1) must not be reachable from the guest.

Check:
1. The root script: does it do only what it says? Is rollback safe (removes only what it installed)?
2. Image trust: is the Fedora image verified end to end (signed CHECKSUM with a key from the host, exact
   SHA-256 match) before use? Any way a network attacker gets a different image run?
3. Network exposure: is the only host listener 127.0.0.1:2222? Can the guest reach aiserver's
   127.0.0.1 services, the LAN, or the tailnet in ways that matter (passt `--no-map-gw` is set)?
4. Process and file safety: file modes, temp dirs, pid files, the shutdown path, `destroy`.
5. Anything that would break on Fedora 45 (qemu 11.1, passt 2026-12) as written.

Output: a verdict line (LGTM / LGTM with changes / Not ready), then numbered findings (file:line, what,
failure scenario, fix, blocking or not). Under 700 words.
