# Review brief: rehearsal VM 0.2 (Gemini, D6 round 2)

Independent reviewer, read-only; Claude wrote these. Don't read `.env`, `logs/`, `qa-logs/`, or
SillyTavern data. Apply `docs/reviewers/security-architect.md`. Round 1: `docs/audits/rehearsal_vm_0.1_review_gemini.md`
(its header has the royal chat's notes). 0.2 answers it:
- the VM now runs as a dedicated `gs-rehearsal` system account in `gs-rehearsal.service`, whose
  `IPAddressAllow=localhost` + `IPAddressDeny=` (tailnet, LAN, private, link-local, ULA, multicast) fence
  the guest, because systemd ignores those rules in user units (tested);
- a polkit rule lets `osmon` start/stop/restart that unit only; `osmon` joins the `gs-rehearsal` group for
  the disk files in `/var/lib/gs-rehearsal` (2770);
- round 1 fixes: signed payload only (`gpgv --output`), image name taken from the signed payload, temp
  dirs cleaned by an EXIT trap, preflight checks, cloud-init exit 2 handled, systemd owns process
  lifetime (no PID files), stop confirmed before reset/destroy.

Files, all in `aiserver/rehearsal/`: `rehearsal_host_setup.sh` (root: apply/check/rollback),
`gs-rehearsal.service`, `gs-rehearsal-run` (installed root-owned as the unit's ExecStart/ExecStop),
`50-gs-rehearsal.rules` (polkit), `rehearsal-vm` (operator tool, run as osmon).

Check (at most 5):
1. Is each round 1 finding resolved?
2. The fence: do the unit's address rules actually stop the guest (whose traffic passt sends from inside
   the unit) reaching the tailnet and LAN, while allowing the 127.0.0.1:2222 listener and public egress?
   Any path around them (DNS via passt, IPv6, the host's own addresses)?
3. Privilege: can `osmon` (group member, polkit start/stop) turn this into more than running the VM
   (e.g. via `vm.env`, the disk or seed files, the run script, the polkit rule)? Is the polkit rule exact?
4. Root script: does apply do only what it says, is rollback safe and complete, and are the source files
   checked before install?
5. Anything that breaks on Fedora 45 (systemd 258+, qemu 11.1, passt 2026-12) or blocks use.

Output: a verdict line (LGTM / LGTM with changes / Not ready), then numbered findings (file:line, what,
failure scenario, fix, blocking or not). Under 700 words.
