# Round 2 (plan 01 rev 3): result and resolution

Date: 2026-11-21. Result: **not passed** (A: pass with changes; B: fail, three blocking; C: pass
with changes).

Owner decisions taken on the round: a separate admin account and sandboxed coding agents (D32,
D33); SPM treated as untrusted code with trust in a small reviewed core (D34). Five further
recommendations are written into rev 4 as proposals P1 to P5 and await the owner's confirmation.

| Finding | Where rev 4 answers it |
|---|---|
| B-B1: the owner's daily account can become root; agents run as it | D32, D33; 4.9 checklist; 4.10; host-separation test |
| B-B2: the host log puller is unconfined | 4.7 (`gst-pull` and `gst-alert`, both sandboxed, validator fuzzed) |
| B-B3: VM root can hide and cannot be contained from outside | 4.2 "Seen from the host" (firewall drop count, model-filter rejects, host kill switch); 4.8 alerts 3 and 4 |
| A-1, A-2: enrolment race; rotation without TOTP | 4.4 action table; admin-issued enrolment code |
| A-3: stolen-key section overstated | 4.4 rewritten; tester notice in 4.12 |
| A-4, A-5: plain HTTP; registrar | 4.1 |
| A-6: Worker-to-gateway event channel | Removed; the WAF blocks other paths before the Worker |
| A-7, C-N3: lockdown triggers and alert noise | 4.8 table (proposal P3); canaries only inside the VM |
| A-8: failure-path oracle | 4.1 "one response for every failure"; maintenance shown on the portal |
| A-9, A-10: budgets, edge flood | 4.6 (model-seconds, field allow-list), 4.1 (method-and-path rule, paid plan P2) |
| B non-blocking: Cloudflare-range egress; libvirt rules; model server as sole barrier; release manifest; kernel reboots; world engine; wipe guard; console | 4.2 residual risk and network notes; 4.6 model filter; 4.11 steps 6 and 7; 4.2 setup; 4.5; 4.3 |
| B contradictions: slot erase; cold start; embedding process; kill switch location | 4.6 tester switch; 4.3 table; 4.2 kill switch |
| C-N1: four content routes to the host | 4.7 "also classed as content"; model-server log row; plan 02 section 7 |
| C-N2: no agent-safe way to debug | Staging VM (P1); typed debug bundle |
| C-N4: wipe and lifecycle | 4.5 (LUKS key slot), 4.12 rows and wording, 4.8 retention at VM start, 4.4 wipe during lockdown |
| C-N5: release proves presence, not review | 4.11 (fresh clone, change summary, trusted-core review, host components) |
| C-N6: gate does not cover later design | Section 8 (delta audits, P5) |
| C: SPM prerequisites incomplete | 4.5 prerequisites 3, 4, 7 reworded; 11 to 14 added |
| C: plan 02 contradictions | plan 02 section 7 (HMAC of chat ID; matching state in the stack) |

Open disagreement carried into prototypes: whether Worker routes offer a fail-closed setting
(audit A reports it documented; audit C found it documented only for Pages Functions).
