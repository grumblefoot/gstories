# Audit C of plan 01 rev 2: LLM risk, data handling, single-operator viability

Date: 2026-11-21. Auditor: `security-architect` agent (Sonnet), independent of audits A and B.
This is a condensed record of the auditor's report, written by the coordinating session.
Owner decisions on each finding: pending.

**Verdict: PASS WITH CHANGES.** No redesign needed. B1 to B6 must be written into rev 3 before a build.

## Blocking findings

| # | Weakness | Recommended control |
|---|---|---|
| B1 | The operational log is assumed free of attacker text, but error strings, exception messages and the VM journal (which captures container output, including SPM's own chat-echoing logs) carry client input. Section 4.8 ships the journal off the VM, which contradicts 4.7. | Operational log built from an allow-list schema of typed fields only (enums, integers, durations, fixed-pattern IDs); errors logged as codes, never messages; shipped journal limited to the `gst-*` units, container output goes to the content log; exporter drops and counts lines that fail the schema; a test that puts hostile strings in every client field and searches the export. |
| B2 | "Model output passes a deterministic gate" is unverified, and SPM has side effects the plan does not list: a file-writing export route, cold-archive file writes, an import worker, and f-string SQL with table names derived from character names. `tier_manager.py:83` appears to use the raw character ID. Bounded to the tester's own database, but poisoned data is re-fed to the model by background jobs. | Make the SQL call-site review a phase 0 exit item, each site fixed or proven safe; SPM's Postgres role is not a superuser and has no file or program functions; export and archive directories off or tmpfs; plan 02 states that `X-SPM-Export-Path` and `X-SPM-Shadow` are stripped and response headers are allow-listed. |
| B3 | The release path is unspecified. Images are built from a dev tree where coding agents work as the owner; pinning a digest does not help if the pinned image is already poisoned. | Release = a git tag signed with a key agents cannot use (the hardware key); the owner confirms the digest and a dependency lock-file diff by hand; hash-pinned dependencies; build in the VM or a throwaway builder, not the dev account; a local read-only registry directory, no registry credentials in the VM; a release script that refuses without the touch. |
| B4 | Alerting is not operable by one person. Auth-failure volume will fire daily from internet noise; no channel is named; the owner-away case is undefined; a stolen live key has up to 20 hours. | Automatic response for high-confidence alerts (canary use, unexpected program start): lock all keys and pause the tunnel without a human. Auth-failure volume moves to the digest. Name the channel. Dead-man rule: no digest, service stops. An "owner away" mode: tunnel off unless re-armed within 48 hours. |
| B5 | Wipe is promised but not demonstrated. Deleted data survives in the VM disk image's free blocks, the journal, the content log and Postgres WAL. D7 (self-service wipe) conflicts with D15 (7-day backups). Content-log retention and the full list of collected data are unspecified. | Per-tester encrypted volume whose key is destroyed on wipe; content-log lines tagged per stack with a 14-day cap; per-stack backup or none during alpha; a retention table and a "who can read" row in the tester notice; D7 worded as "wipe is immediate, backups age out in 7 days"; a check that the VM disk is in no host backup or snapshot job. |
| B6 | Plan 02's tester-editable tag line is parsed by the gateway and can be malformed to stay unstripped, to smuggle text toward identifiers (B2), or to probe error paths. Third-party Chub cards are attacker-written text feeding SPM's card extraction and stored memory. Captures are not stated to be off limits to agents. | Strict tag grammar (one line, fixed prefix, small character set, length cap, generic error); tag values treated as display strings, never identifiers; caps on what card extraction may store, and stored text labelled as data in prompts; captures made with throwaway accounts and kept out of agent reach. |

## Non-blocking findings

- N1. Cap background jobs per turn and per hour in the scheduler, not only tokens.
- N2. Reset flows are social-engineering targets. Resets only in person or over an already-known channel; lockout counted per account, not per IP.
- N3. Encrypt the TOTP secret column with a key held outside the database; rate-limit code checks per account and globally.
- N4. State that the Access email code is a weak first factor and TOTP is the only independent one.
- N5. Shared model slot and prompt cache are timing side channels. Low concern at four testers.
- N6. The viewer must strip ANSI and terminal control characters.
- N7. Fix the internal SillyTavern path in phase 0; it is a worse risk today than the planned external path.
- N8. Portal wipe needs a confirm step so a stolen live session cannot erase evidence.

## Contradictions and gaps in the plan text

- 4.8 ships the VM journal; 4.7 says only the operational log leaves the VM.
- State exactly which routes reach SPM, and that nothing else does.
- D12 needs one sentence: the owner does not paste content into any agent session.
- D14: say what happens to an in-flight or queued request when the 20-hour window expires; add that case to phase 5.
- The key window, not the Access session, is the authority when the two clocks differ.
- The tester notice and owner response for a fail-closed outage are not written.
- Say whether the plan 02 capture may happen before the audit gate.
- Section 8: define "blocks" and who decides; add at least one human or non-LLM check before invites, since LLM auditors share blind spots.
- Exit conditions for phases 0, 1 and 4 are vague; the agentic red team needs a tool list, a time box and a stopping rule.
- Run containment and tenancy tests at the exits of phases 2 and 3, before the tunnel is on, not only in phase 5.

## Sound, do not rework

The VM boundary and single model port; one VM with a pod per tester (per-tester VMs not worth the cost for four testers); network-less pods with Unix sockets; random stack IDs; the front door's header overwriting and route allow-list; the key design and portal-owned TOTP; the edge as a filter; "no agent reads content" enforced by the VM and touch key rather than a sanitizer; canaries, heartbeat and a code-built digest; maintenance and kill switches; host hardening before exposure.

## Prototype items that could change the design

- `cloudflared` to a Unix socket, and dashboard override of the local tunnel config: failure weakens the confinement in D10. Test first.
- SELinux with mounted sockets: failure changes the per-stack isolation story.
- SPM over Unix sockets as non-root: a schedule risk more than a design risk.
- Memory per stack if the world engine must run per stack.
- The VM-to-host link: vsock preferred if it works, since it avoids a virtual network.

## Verified versus believed

Verified by the auditor in the SPM source: the export route and its response header, `detail=str(e)` in an admin error, archive file writes, and the f-string SQL sites listed in B2. The auditor did not read the gating pipeline end to end, so the "deterministic gate" claim is neither confirmed nor refuted. Believed from experience: error strings and journals as the usual leak route; constant auth-failure noise on public hostnames; deleted data persisting in disk-image free space and WAL; shared blind spots among LLM auditors.
