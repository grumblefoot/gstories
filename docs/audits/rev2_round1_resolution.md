# Round 1 (plan 01 rev 2): result and resolution

Date: 2026-11-21. Result: **not passed** (A: fail; B and C: pass with changes).

Owner decisions taken on the round (now D21 to D28 in plan 01): generic key-failure text;
automatic lockdown; 48-hour owner-away rule; no backups in alpha; enrolment and reset in person or
on a call; plan 02 capture allowed before the gate; non-LLM scan before invites and a human
security engineer's review before any build; blocking findings stay blocking until fixed or
accepted in writing.

| Finding | Where rev 3 answers it |
|---|---|
| A-B1, C-B1: chat text reaches the shipped log through the journal and error strings | 4.5 (container output never in the journal), 4.7 (typed schema, journal not shipped, validated twice), SPM prerequisite 3, log-leak test |
| A-B2: a stolen key revives at each activation; the failure text is an oracle | D21, 4.4 "Stolen keys", lock-now rotates |
| A-B3: nothing watches Cloudflare | 4.1 Cloudflare watch, portal pins the identity provider, alert 3 |
| A-B4, C-N2: enrolment and reset channel | D25, 4.4 |
| B-B1, A-N3: model server confinement; scheduler passes requests through | 4.6 |
| B-B2, A-N2, A-N4: VM network rules | 4.2 flow table, custom zone, offline updates |
| B-B3: libvirt setup exposes the VM to the owner's agents | 4.2 setup |
| B-B4: no channel for logs, alerts, backups; operational log trusted from the VM | 4.7 (pull, second validator), 4.8 (channel), D24 |
| B-B5: sandbox cannot run rootless podman; one user for all testers | 4.3 (one Unix user per tester, separate unit template) |
| C-B2: SPM side effects and SQL | SPM prerequisites 4, 5, 6, 9 |
| C-B3: release path | 4.11 |
| C-B4: alerting not operable by one person | 4.8 (five alerts, lockdown, away rule, dead-man rule) |
| C-B5: wipe not real; lifecycle gaps | 4.5 (per-stack volume key), 4.12, D24 |
| C-B6: tag line, cards, captures | plan 02 section 7, SPM prerequisite 10 |
| Non-blocking findings | Folded into 4.1 to 4.10 and the phase 0 checklist; shared-slot timing answered by erasing the slot on tester switch |

Auditor disagreement settled in rev 3: the VM-to-host link is TCP, not vsock (audit B's reasoning:
vsock bypasses both firewall layers).
