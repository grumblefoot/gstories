# Expression record: watcher W2 (W2.1) on aiserver, key on AMDServer

No secrets, chat content, IPs, MACs, serials or household details in this record.

## Build

| Field | Value |
|---|---|
| Specs built (ID and version) | Watcher `nobility/watcher/SPEC.md` 0.16 (W2, W2.1) |
| Spec repo commit read | gstories `main` `05eded43` (W2.1 merged at `1d6a5a65`) |
| Environment and version | aiserver, Fedora Linux 45, SELinux enforcing; AMDServer as in the W1 record |
| Pinned components | `w2_install.sh` `55bd77b1…da5a`, `gs-watch-pull` `e81b37f5…d822`, `gs-watch-liveness` `42ae9985…9475`, `schema.py` `014a6510…2135`, `gs-watch-pull.service` `d80c7614…04cac1`, `gs-watch-pull.timer` `e41f929c…c453a`, `gs-watch-liveness.service` `589b0eac…b98c`, `gs-watch-liveness.timer` `22d0088f…d436718` |
| Builder | Watcher build chat (Antigravity/Gemini); installed on aiserver by the owner (root route) and on AMDServer by the royal chat (Claude) in the owner's Titan window |
| Owner's go | Retry go 2027-01-01 (owner checked the ten root-copy hashes in `/root/run/w2_1/`) |
| Rehearsal | Proving Ground 2027-01-01: run 1 reproduced the first try's failure; run 2 (W2.1, fresh guest) and run 3 (W2.1 over the first try's leftovers) PASS |
| Reviews | W2.1: Hermes R1, Claude R2–R4 (clean LGTM), `docs/audits/watcher_w2_1_r*.md`; runbook 0.1 and 0.3: Gemini (`docs/audits/w2_window_0.1_review_gemini.md`, `w2_window_0.3_review_gemini.md`) |

## Checks

| Check | Method used | Result | Evidence summary |
|---|---|---|---|
| First try (W2) | runbook 0.2, B2 | rolled back | `check` failed (`spawn_error`; SELinux `init_t` denied executing `ssh`); rollback clean; AMDServer untouched |
| Root copies | `sha256sum` in `/root/run/w2_1/` | pass | 10/10 match (owner checked) |
| B2 apply | `w2_install.sh apply` | pass | exit 0; printed the same public key as the first try (kept by its rollback) |
| B2 check | `w2_install.sh check` | pass | every line OK: programs `bin_t` in `/usr/local/sbin`, first-try copies absent, both units `unconfined_service_t`, 0 denials; expected `WARN (N2)` (key not yet on AMDServer) and a leftover `pull_missed` |
| C0 look first | on AMDServer | pass | Enforcing; `gsmon-status.timer` active; `authorized_keys/gsmon` empty, `root:gsmon 640` |
| C1 host key | `ssh-keygen -lf`, both sides | pass | same ED25519 fingerprint |
| C2 key | `mktemp`, `install -o root -g gsmon -m 0640`, `restorecon` | pass | one line, `restrict,from=<aiserver LAN>`, 130 B, `etc_t`; temp file removed |
| C3 W1 still holds | `w1_build.sh check` | pass | ALL PASS, 32 `[PASS]`, 0 FAIL/SKIP, incl. all keys restricted to aiserver |
| C4 refused elsewhere | `ssh gsmon@127.0.0.1` on AMDServer | pass | denied; sshd logged `User gsmon from 127.0.0.1 not allowed` (1) |
| D first pull | start both units, journals since start | pass | `pull_ok` 2746 B, status age 58 s; `RESOLVED: pull_missed`; `liveness_ok`; both units `unconfined_service_t`; both timers scheduled |
| D denials | `ausearch` on both machines | pass | `<no matches>` on aiserver and on AMDServer (since C's start); AMDServer 0 failed units |
| D accepted login | AMDServer sshd journal | pass | `Accepted publickey for gsmon` 1 |

## Not done here

- Phone alerts (W3); the royal chat's read-only export (W7).
- S1's network checks (with S1.1): a later window.
