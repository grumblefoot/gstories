# Round 3 (plan 01 rev 4): result and resolution

Date: 2026-11-21. Result: **not passed** (A: pass with changes; B: fail, three blocking; C: fail,
one blocking).

Owner decisions taken on the round (D35 to D44 in plan 01 rev 5): proposals P1 to P5 confirmed;
`cloudflared` moves to the host and the tester VM loses all internet access; agents and dev
services move into a dev VM; Cloudflare and registrar work only from the admin account; a
host-root core reviewed by the security engineer and frozen; an embedding model per pod and a
model-server restart between testers; delayed wipe; the daily account leaves the `input` group.
The owner chose a fourth full round.

| Finding | Where rev 5 answers it |
|---|---|
| B-B1: VM root can send data out through the allowed Cloudflare flows | D40; 4.2 flow table (no internet, no DNS); `gst-edge` on the host; `gst-link` and `gst-cloud` carry the VM's Cloudflare needs; residual risk restated |
| B-B2: a container does not separate agents from the daily account | D33 (dev VM, dev services inside it), D41; 4.9 and 4.10; host-separation test |
| B-B3: release path to host root rests on one circular control | D42; 4.11 host-root core; evidence from an admin-rebuilt staging VM; code-generated summary |
| C-B1: shared embedder and model server outside the tenancy model | D43; 4.5 (embedder per pod); 4.6 (restart between testers; patch policy covers all third-party parts) |
| A-N1, N3: polling; inactive keys reaching the origin | Only in-window hashes are published (4.1) |
| A-N2, N4, N9 and wording: memory poisoning; one TOTP counter; request forgery; stream cutting; combined step | 4.4 |
| A-N5, C-N1: reply filter | 4.5 "rebuilds traffic in both directions"; reply-filter test |
| A-N6: burn undone by a publish | 4.1 (per-key entries, tombstones) |
| A-N7, C-N5: kill switch tripped by disagreement or harmless drops | 4.6 (shared allow-list, looser caps, differential fuzz); 4.2 and phase 3 (7-day soak) |
| A-N8: watch gaps | 4.1 watch list; connector check against `gst-edge`'s ID; token-failure behaviour |
| B and C non-blocking: timers in the VM; wipe guard; libvirt zone and spoofing; staging separation; filter caps; SSH client settings; admin not a network login; device permissions; helper capabilities; build without network; rollback guard | 4.8 signal 5; D44; 4.2; 4.6; 4.7; 4.9; 4.3; 4.11 |
| C-N2 to N10: remote re-arm; review method; SPM in its pod; content routes; lifecycle rows; advisory automation; trusted-core list | 4.8 (no remote re-arm, stated); 4.11 review; 4.5; 4.7; 4.12; 4.6 patch policy; section 1 |

Not adopted: a remote re-arm path (audit C, N4). The owner's decision D23/D30 stands: away for
more than 48 hours means the service is off. The plan states that no key file or automatic unlock
is ever added, and the daily check verifies it.
