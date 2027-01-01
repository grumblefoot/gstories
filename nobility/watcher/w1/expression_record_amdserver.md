# Expression record: watcher W1 (W1.1–W1.4.1) on AMDServer

No secrets, chat content, IPs, MACs, serials or household details in this record.

## Build

| Field | Value |
|---|---|
| Specs built (ID and version) | Watcher `nobility/watcher/SPEC.md` 0.14 (W1 increments W1.1, W1.2, W1.3, W1.4, W1.4.1) |
| Spec repo commit read | gstories `main` `25498d5c` (files identical since the W1.4.1 merge) |
| Environment and version | AMDServer, Fedora Linux 45 Server, kernel `7.3.9-300.fc45.x86_64`, `openssh-server` 10.6p1, SELinux enforcing |
| Pinned components | `w1_build.sh` `30fd9b30…f7b9`, `gsmon-status` `e383b5d6…6338`, `gsmon-dump` `1336fc69…0978`, `gsmon-status.service` `32d31455…2339`, `gsmon-status.timer` `bdde469d…9e79`, `50-gs-caps.conf` `99390e7f…0e82`, `gs-app-logs.logrotate` `11676f5d…79a2` |
| Builder | Watcher build chat (Antigravity/Gemini); installed by the royal chat (Claude) in the owner's Titan window |
| Owner's go | Window go and step B go 2027-01-01 (owner checked the seven root-copy hashes on AMDServer) |
| Rehearsal | Proving Ground, 2026-12-31: W1.4.1 on the stack-v0.1 castle, PASS (`nobility/proving_ground/HANDOFF.md`) |
| Reviews | Watcher W1.4 / W1.4.1 Hermes rounds (watcher `HANDOFF.md`); window runbook 0.1 Gemini (`docs/audits/w1_window_0.1_review_gemini.md`) |

## Checks

| Check | Method used | Result | Evidence summary |
|---|---|---|---|
| A: look first | runbook 17 step A | pass | Enforcing; `AllowUsers amdserveradmin` only; 0 failed units; stack 8/8 active; `spm-postgres` `populated 1`, accepting; S1 unchanged; W1 absent; `spm` lingers |
| Root copies | `sudo sh -c 'cd /root/run/w1 && sha256sum …'` | pass | 7/7 match runbook section 2 (owner checked) |
| B1 apply | `w1_build.sh apply` | pass | exit 0; `sshd -t` passed; switch armed 11:24:27 |
| B2 check | `w1_build.sh check` | pass | ALL PASS, exit 0, no `[SKIP]`/`[FAIL]`; 32 `[PASS]` lines (31 expected by the runbook: count to reconcile) |
| B3 fresh login | `ssh -S none -o ControlMaster=no` with the Titan | pass | new session as the admin |
| B4 denials | `ausearch -m avc,user_avc` from step A's time, before and after `logrotate` | pass | `<no matches>` both times; `logrotate` success |
| B4 status contents | read `status.json` | pass | tailscale online; all stack units and `spm-postgres` active, 0 restarts; GPUs and CPU `sensors_ok: true`; `time_sync` synced 2 ms |
| B4 Postgres | `pg_isready` as `spm`, twice, 30 s apart | pass | accepting both times |
| B5 cancel | `w1_build.sh cancel` | pass | ALL PASS; `w1-deadman.timer` inactive, its service never ran; `gsmon-status.timer` active |

## Not done here

- W2's key (`authorized_keys/gsmon` is empty) and the live "refused from any other address" check: with W2.
- S1's network checks: a later window.
