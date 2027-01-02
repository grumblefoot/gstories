# Watcher cell hand-off, 2026-12-29

For the chat that builds the watcher (`gs-watch`). Read [../README.md](../README.md) first: the shared
rules, which document governs, and the state file. **Nothing is built. The owner's go is needed for the
spec review and for each build increment.**

## The job

Watch AMDServer, and later aiserver's own admin side, with no model and no power to act:
- pull a numbers-only status from AMDServer as `gsmon`;
- check it against a schema, thresholds and hash baselines;
- alert the owner's phone (ntfy) and send one daily heartbeat;
- write the fixed-word state file the steward acts on;
- export a copy of the numbers that Royalty and other agent chats can read.

## Where things stand

- **Increment W2 (W2.1) — LIVE on aiserver & AMDServer (2027-01-01 window, runbook 18 0.3, after Proving Ground runs 2 and 3):**
  - aiserver pulls AMDServer's `status.json` every 15 minutes (`gs-watch-pull.timer` + `gs-watch-liveness.timer`); first pull `EVENT=pull_ok`, `2746` B, `status_age_s=58`; `check` all OK with both units post-exec in `unconfined_service_t` and `0` SELinux AVCs on both machines. AMDServer's `/etc/ssh/authorized_keys/gsmon` holds the one `from=`-restricted key; W1 `check` `32` `[PASS]`; `gsmon` refused from `127.0.0.1`. Records: `nobility/watcher/w2/expression_record_aiserver.md`, `amdserver/AGENT.md`, and `SPEC.md` §9.
  - **Queued tiny follow-up for next increment:** update `/root/run/w2/` → `/root/run/w2_1/` in `nobility/watcher/W2_NOTES.md`.
  - **Standing by for owner's go:** next is the three WA owner decisions (`SPEC.md` §8), then W3 (phone alerts).

- **Increment W2.1 (SELinux executable layout fix: `/usr/local/sbin` `bin_t` + fixed `/usr/local/lib/gs-watch` import + migration/rollback + `bin_t`/`unconfined_service_t`/0-AVC `check` proofs + tests + docs) — Merged & LIVE (2027-01-01):**
  - **All 5 items from `ANSWERS.md` ("2027-01-01: W2's first try rolled back (SELinux); go for W2.1") implemented:**
    1. **Move executables to `/usr/local/sbin/` (`bin_t`):** Moved `gs-watch-pull` and `gs-watch-liveness` to `/usr/local/sbin/` (`root:root 0755`, SELinux `bin_t`, no `semanage` rule); kept `schema.py` in `/usr/local/lib/gs-watch/` (`root:root 0644`). Both scripts resolve `INSTALLED_SBIN_DIR.resolve()` so Fedora 45's `/usr/local/sbin -> bin` symlink (confirmed live on aiserver) maps cleanly to `/usr/local/lib/gs-watch` under `python3 -IB`. Updated `gs-watch-pull.service` and `gs-watch-liveness.service` `ExecStart=` and `ReadOnlyPaths=`.
    2. **`apply` / `rollback` migration (`nobility/watcher/w2/w2_install.sh`):** Extracted `snapshot_w2_files()` covering both `/usr/local/sbin/` and `/usr/local/lib/gs-watch/` (including legacy `gs-watch-{pull,liveness}`) while preserving pre-W2.1 `initial/` `code_*` records; `apply` removes legacy `/usr/local/lib/gs-watch/gs-watch-{pull,liveness}` and runs `restorecon` on the new `/usr/local/sbin/` files; `rollback` removes `/usr/local/sbin/` binaries and restores prior state (including pre-W2.1 `initial/` fallback).
    3. **`check` SELinux proofs (`nobility/watcher/w2/w2_install.sh`):** Verifies legacy lib programs are absent, checks both executables are `bin_t` (`stat -c '%C'` + `matchpathcon -V`), drains any in-flight timer run before `check_ts`, proves both units ran post-exec in `unconfined_service_t` (failing on `init_t`, `unknown`, missing, or other domains) via each root-owned executable's `/proc/self/attr/current` line (`SELINUX_DOMAIN=<type>`) under `_SYSTEMD_UNIT=<unit>`, requires `auditd` active + 0 SELinux denials via `LC_ALL=C ausearch --input-logs -m avc,user_avc -ts <start>` (printing up to 5 compact `comm`/`scontext`/`tcontext` lines on failure), and keeps `reason=spawn_error` forbidden.
    4. **Offline tests (`nobility/watcher/tests/test_w2.py`):** Added tests for `_resolve_schema_dir` (including a symlinked `sbin -> bin` directory), `read_selinux_domain` + both `main()` functions emitting `SELINUX_DOMAIN=`, unit `ExecStart=`/`ReadOnlyPaths=`, `snapshot_w2_files` + `apply`/`rollback` migration (including mixed pre-W2.1 `initial/` fallback), `check_bin_label`, `check_selinux_domain` (`init_t` failing), `count_avc_lines`, and `format_avc_summary`.
    5. **Docs (`nobility/watcher/W2_NOTES.md`, `nobility/watcher/SPEC.md` v0.16):** Updated `W2_NOTES.md` (layout, SELinux lesson, `/usr/local/sbin -> bin`, first-try rollback state) and `SPEC.md` (`W-R1`, §9 live-box discovery entry with numbers only, Changelog `0.16`).
  - **Reviewed commit:** `4beb52fc` (branch tip adds only `docs/audits/watcher_w2_1_r4_claude.md` and this `HANDOFF.md` update).
  - **Test commands & results (verified at `4beb52fc`):**
    - `bash -n nobility/watcher/w2/w2_install.sh` → exit `0`.
    - `/home/osmon/Desktop/Experiments/gstories/.venv/bin/python -m pytest -q nobility/watcher/tests/test_w1.py nobility/watcher/tests/test_w2.py nobility/watcher/tests/test_w8a.py` → **82 passed** in 3.39 s.
  - **Review reports (applying `docs/reviewers/security-architect.md`):**
    - `docs/audits/watcher_w2_1_r1_hermes.md` (Round 1 at `43a60c2b` — **LGTM with minor notes**, 0 blocking, 0 significant)
    - `docs/audits/watcher_w2_1_r2_claude.md` (Round 2 at `8f3b89b7` — **Changes requested**: caught Fedora 45 `/usr/local/sbin -> bin` symlink B1 and journald pre-exec `_SELINUX_CONTEXT` S1, plus minor notes 1–4, 6; all fixed at `3573d617`)
    - `docs/audits/watcher_w2_1_r3_claude.md` (Round 3 at `3573d617` — **LGTM with minor notes**, 0 blocking, 0 significant; fixed Notes 1, 3, and 4 at `4beb52fc`)
    - `docs/audits/watcher_w2_1_r4_claude.md` (Round 4 final at `4beb52fc` — **LGTM**, 0 blocking, 0 significant; confirms Proving Ground Fedora 45 SELinux-enforcing rehearsal of `apply`, immediate `check` verifying `unconfined_service_t`, `ssh` starting without `spawn_error`, 0 AVCs, and `rollback` before aiserver retry).
  - **SHA-256 of every W2 file to install on aiserver & reviewed files (at `4beb52fc`):**
    - `nobility/watcher/w2/w2_install.sh` (**changed**): `55bd77b172a92a2c2793cb1a75152ee6d35668a10b011a9bd77544d8c50cda5a`
    - `nobility/watcher/w2/gs-watch-pull` (**changed**): `e81b37f5941d95b6f185cbf6695aaa9f7b11cb8b37a44eb82b1fe733834ad822`
    - `nobility/watcher/w2/gs-watch-liveness` (**changed**): `42ae9985862f9b14eedc50da9c9cc38b9d6a136c5506b00b72bf8877c7679475`
    - `nobility/watcher/w2/schema.py` (unchanged): `014a65107ade799489789f4324ee5fece2227d9962e6901e725b258a15262135`
    - `nobility/watcher/w2/gs-watch-pull.service` (**changed**): `d80c7614532413e758f9e30038fe7ac8d90a97e0e105e01e40ab769bbb04cac1`
    - `nobility/watcher/w2/gs-watch-pull.timer` (unchanged): `e41f929c285f41e23f83ea11e19d8d17826f88c583cd9d7311aae4469f7c453a`
    - `nobility/watcher/w2/gs-watch-liveness.service` (**changed**): `589b0eac561eed6df345057b4bee77383ca34b230ee77d35f4b05e32eff5b98c`
    - `nobility/watcher/w2/gs-watch-liveness.timer` (unchanged): `22d0088f409bb718a81199c6c9894d0c059b8053e74ce06c8982a0d181643a7e`
    - `nobility/watcher/tests/test_w2.py` (**changed**): `6c0b3b8b90c6b33d3d4513580d9d76893dc86579e556a80f328e2d807579ccb6`
    - `nobility/watcher/W2_NOTES.md` (**changed**): `7bd304143ab90bee711bf07a1c027baa293718f1aa6a59291e4e98a2d4cf48b3`
    - `nobility/watcher/SPEC.md` (**changed**): `c9ca7e8fccce8bd54d5c006e42500dc15e17ab139304141fae9ab617e391c49a`

- **Increment WA Spec (`SPEC.md` v0.15 — `W-R20` / `W-C16`, `WA.1`–`WA.3`, spec only / no build) + `w1_build.sh check` 32 `[PASS]` count reconciliation — Hermes R1 + Claude D6 R2–R4 LGTM at reviewed commit `f9f6aaa3` (2027-01-01 — ready for Royalty inspection & owner decisions before WA.1 build):**
  - **WA Spec (`nobility/watcher/SPEC.md` v0.15):**
    - Two-tier design: agent-safe numbers tier (`status.json` `access` added to `W-R5`, optional during rollout) + owner-only E-D4 detail tier (`/var/lib/gsmon/wa-detail/` → aiserver `/var/lib/gs-watch/data/wa-detail/` via dedicated `W-R6` `wa-tail <after_seq>` leaving `W-R11` untouched).
    - Tamper-evident per-record SHA-256 hash chain with out-of-band sibling `pii` envelope (`{"source_ip", "nonce"}` 32-byte random nonce) + `pii_commit` (defeating `/24` IPv4 preimage recovery on day 31–90 anonymized records while preserving uninterrupted day 1–90 full hash-link verification).
    - Single chain writer (AMDServer only appends `retention_cut` under `/run/gsmon-wa.lock` `flock`), both-host 30-day `pii`-strip & 90-day purge (CIS Controls v8 Control 8) shipping in `WA.1` before record 1 turns 30 days old, first-receipt cut evaluation + pre-purge `(seq, record_hash, ts)` anchors in aiserver `checkpoints.json`, monthly-rotating root-only HMAC key (`key_id = YYYY-MM`), and re-HMAC of Gatehouse's installation-static `source` field (`GH-R21`).
    - OWASP Logging Cheat Sheet & NIST SP 800-53 AU-3 record format (strict S11/GH-R21 exclusions), offline DB-IP Country Lite MMDB sidecar (`country.jsonl`) on aiserver (zero AMDServer network calls), W3 alerts (`wa_refused_burst`, `wa_new_country`, `wa_zero_session_activity`, optional `wa_odd_hour_tester`, `wa_chain_tampered`, `wa_detail_stalled`, `wa_logger_silent`, `wa_retention_stale`), and tester privacy notice.
    - Staged `WA.1` (SSH + chain + `wa-tail` + 30d/90d retention + key rotation), `WA.2` (Gatehouse + zero-session alerts + tester notice), and `WA.3` (firewall/forebuilding + MMDB country + pre-internet flood controls).
  - **`w1_build.sh check` `[PASS]` count reconciliation (`W1_NOTES.md`, `SPEC.md` §9):**
    - **32** is the exact `[PASS]` count on AMDServer: `12` (`verify_sshd_t_outputs`) + `5` (`gsmon` account/egress) + `8` (modes/SELinux/files) + `3` (`gsmon-dump` + conditional `check_spm_linger_gate`) + `4` (journald/logrotate/timer + conditional `ausearch`) = **32**. Two lines are conditional (`check_spm_linger_gate` and `ausearch`), explaining `31` when either is absent and `30` when both are absent.
  - **Reviewed commit:** `f9f6aaa3` (branch tip adds only `docs/audits/watcher_wa_spec_r4_claude.md` and this `HANDOFF.md` update).
  - **SHA-256 of reviewed files (at `f9f6aaa3`):**
    - `nobility/watcher/SPEC.md`: `55c9ced53924310e42317ba0b1631dcb41211a2365fb79352d4a57d4ee2d5ac8`
    - `nobility/watcher/W1_NOTES.md`: `79ef1c00f7e9ca2ff5240c872c66fc276b889efeeda261cd5fa46ef1f1980328`
  - **Test suite (regression sanity check):** `/home/osmon/Desktop/Experiments/gstories/.venv/bin/python -m pytest -q nobility/watcher/tests/test_w1.py nobility/watcher/tests/test_w2.py nobility/watcher/tests/test_w8a.py` → **78 passed** in 3.77 s.
  - **Review reports (applying `docs/reviewers/security-architect.md`):**
    - `docs/audits/watcher_wa_spec_r1_hermes.md` (Round 1 at `4978bcc2` — B1, B2, N1–N4 fixed)
    - `docs/audits/watcher_wa_spec_r2_claude.md` (Round 2 at `409d70d8` — B1–B5, NB1–NB8 fixed)
    - `docs/audits/watcher_wa_spec_r3_claude.md` (Round 3 at `8b2b5b8a` — R3-B1, NB1–NB10 fixed)
    - `docs/audits/watcher_wa_spec_r4_claude.md` (Round 4 final at `f9f6aaa3` — **LGTM with minor notes**, 0 blocking; notes 1–4 recommended to fold when WA.1 code is built: cut clock tolerance, release anchors only on accepted cuts + skip empty cuts, atomic temp+rename on `pii`-strip, published-vs-published `seq` rewind definition; note 5 for WA.3 flood controls in §7/W-C16).
  - **Open owner decisions before WA.1 build (`SPEC.md` §8):** proposed W3 alert thresholds (`wa_refused_burst >= 10/15m`, `wa_new_country` default allowlist `["LOCAL", "US"]`, `wa_zero_session_activity > 15m`, `wa_logger_silent > 60m`, optional `wa_odd_hour_tester`), offline DB-IP Country Lite MMDB choice, and tester privacy notice wording (plus optional early HMAC key destruction at ~31 days post-month per R4 note 7).

- **Increment W1 (W1.1–W1.4.1) — LIVE on AMDServer (2027-01-01 window, runbook 17 0.2):**
  - Deployed with `w1_build.sh` (`30fd9b30…`), `gsmon-status` (`e383b5d6…`), and the other five W1 files unchanged. `check` ALL PASS (**32** `[PASS]` lines, 0 `[SKIP]`/`[FAIL]`), 0 SELinux AVCs after `gsmon-status` and `logrotate`, `pg_isready` accepting twice, `status.json` `2746` B with all stack units & `spm-postgres` active and GPUs/CPU `sensors_ok: true`, dead-man switch cancelled after 68 s (`nobility/watcher/w1/expression_record_amdserver.md`, `SPEC.md` §9). W2 deploys next from Royalty.

- **Increment W1.4.1 (Claude R2 notes cleanup: spec/notes cgroup2 catch-up, limits, explicit `[SKIP]` linger gate, tests, leftovers) — Merged & LIVE as part of W1 (2027-01-01):**
  - **All 5 items from `ANSWERS.md` implemented:**
    1. **Spec & notes catch-up:** Replaced legacy user-bus wording in `SPEC.md` (attacker table line 67, W-R4, W-C4, Changelog `0.14`) and `W1_NOTES.md` (discovery bullet + post-deploy `pg_isready` check) with the cgroup2 `cgroup.events` rule and mapping.
    2. **Meaning & trust limits:** Documented in `SPEC.md` W-R4 that `populated 1` means process presence (not DB readiness), crash loops can read `active`, `restarts` is always `0` (no watcher alert may be built on `spm-postgres.restarts`), and `spm`'s delegated `user@<uid>.service` subtree makes the field availability-only (never proof `spm` is intact). Added `pg_isready` by hand to `W1_NOTES.md` post-deploy checks.
    3. **Tests (`nobility/watcher/tests/test_w1.py`):** Added symlinked `unit_dir` test (exercising `gsmon-status:572` + fixed comment), missing `cgroup.events` test, `SPM_STDOUT_CAP_BYTES` removal assertion, and all 4 branches of `check_spm_linger_gate`.
    4. **No silent skip (`nobility/watcher/w1/w1_build.sh`):** Extracted `check_spm_linger_gate` printing explicit `[SKIP]` when `spm` is absent or `/var/lib/systemd/linger/spm` is missing, `[PASS]`/`[FAIL]` when `spm` lingers (overrides gated on `W1_BUILD_LIB_ONLY == "1"` and non-empty `$2`). **Recommendation on lost linger:** keep `[SKIP]` (rc 0) in the script because rolling back W1 would not restore linger, and treat any `[SKIP]` on AMDServer as stop-and-investigate before `cancel`.
    5. **Leftovers (`nobility/watcher/w1/gsmon-status`):** Removed unused `_runner` parameter from `query_spm_postgres` and removed unused `SPM_STDOUT_CAP_BYTES`.
  - **Reviewed commit:** `a37f09ac` (builds on `e8b654d0` adding the `SPEC.md:67` attacker-table update; branch tip adds only `docs/audits/watcher_w1_4_1_r2_claude.md` and this `HANDOFF.md` update).
  - **Test commands & results (verified at `a37f09ac`):**
    - `/home/osmon/Desktop/Experiments/gstories/.venv/bin/python -m pytest -q nobility/watcher/tests/test_w1.py nobility/watcher/tests/test_w2.py nobility/watcher/tests/test_w8a.py` → **78 passed** (42 W1 + 23 W2 + 13 W8a).
    - `bash -n nobility/watcher/w1/w1_build.sh` → exit `0`.
  - **Review reports (applying `docs/reviewers/security-architect.md`):**
    - `docs/audits/watcher_w1_4_1_r1_hermes.md` (Round 1 at `e8b654d0` — **LGTM with minor notes**, 0 blocking; caught `SPEC.md:67` stale phrase, fixed at `a37f09ac`)
    - `docs/audits/watcher_w1_4_1_r2_claude.md` (Round 2 final at `a37f09ac` — **LGTM with minor notes**, 0 blocking, "nothing needs to change before merge"; window notes: use `cd /var/lib/spm` + `HOME=/var/lib/spm XDG_RUNTIME_DIR=/run/user/$(id -u spm)` for `pg_isready` and run twice ~30 s apart; treat any `[SKIP]` on AMDServer as stop-and-investigate before `cancel`).
  - **SHA-256 of every W1 file to install on AMDServer & reviewed files (at `a37f09ac`):**
    - `nobility/watcher/w1/gsmon-status` (**changed**): `e383b5d630e34732cf0eb9375647214b0559b03664cfa26186ce4ee73c456338`
    - `nobility/watcher/w1/w1_build.sh` (**changed**): `30fd9b30e9b0a85ccddcef38ac2a63aa13941b5b8b53517f3f9ccc81e1b0f7b9`
    - `nobility/watcher/w1/gsmon-dump` (unchanged): `1336fc699bb4ef4a715f71255fc5a7c04b33e020487b622d7a0419510a1b0978`
    - `nobility/watcher/w1/gsmon-status.service` (unchanged): `32d31455bea6e5fe3e0b0b7b3d727795125cc22a6af04e968e13173d72c32339`
    - `nobility/watcher/w1/gsmon-status.timer` (unchanged): `bdde469d4d7be8a4ce97a8d4abe65235defe08db3630b7861f709636f2889e79`
    - `nobility/watcher/w1/50-gs-caps.conf` (unchanged): `99390e7f5666862e897845f789e2b95b85d87ec6a32b4b26430297a494790e82`
    - `nobility/watcher/w1/gs-app-logs.logrotate` (unchanged): `11676f5d0790f1c9acb49c0e722db85e15fa6e84f28bbecf254c58bfca1779a2`
    - `nobility/watcher/SPEC.md` (**changed**): `4c8bd3c2aef15aabdeb0b40aa4d845f3f113381ebf3bbc18fcbea61163970ebe`
    - `nobility/watcher/W1_NOTES.md` (**changed**): `5bfe4d267fe7134d82d47edfd1e6571b6f048a8969a6765bb8cea78167f5f599`
    - `nobility/watcher/tests/test_w1.py` (**changed**): `79aaad2702c9736279a4dec43cdf1cb6f64a1e56872e3a84ffa62b9c67015a10`

- **Increment W1.4 (`gsmon-status` cgroup2 reader for `spm-postgres` + `w1_build.sh check` linger gate + `SPEC.md` §9) — Merged (`f4da5d9a`, 2026-12-31):**
  - **cgroup2 `spm-postgres` reader (`nobility/watcher/w1/gsmon-status`):** Removed `systemctl --user` subprocess / `spm` privilege-drop completely (which hit user-manager SELinux `status` denial `init_t` vs `user_tmp_t` on Quadlet's `/run/user/986/systemd/generator/spm-postgres.service`). Now reads `populated` from `/sys/fs/cgroup/user.slice/user-<uid>.slice/user@<uid>.service/app.slice/spm-postgres.service/cgroup.events` via `read_regular_bytes` (`O_NOFOLLOW`, `S_ISREG`, 512 B cap, symlink rejection, strict ASCII `^populated ([01])\Z`): `populated 1` → `active`/`running`; `populated 0` or unit dir absent while `user@<uid>.service/cgroup.events` has `populated 1` → `inactive`/`dead`; `spm` user absent → `not-found`/`dead`; anything unreadable/odd/manager-down → `failed`/`unknown`. Reports `restarts: 0` (cgroup2 does not expose `NRestarts`; Contract v1.0/v1.1 and `w2/schema.py` require non-negative int). `gsmon-status.service` (`NoNewPrivileges=yes`, no `ProtectControlGroups`) is byte-identical.
  - **`w1_build.sh check` linger gate (`nobility/watcher/w1/w1_build.sh`):** Added `--require-spm-active` to `validate_status_json`; `do_check` (and therefore `cancel`) now fails if `units["spm-postgres"]["active"] != "active"` whenever `spm` exists and `/var/lib/systemd/linger/spm` is present.
  - **`SPEC.md` §9:** Recorded 2026-12-31 live window numbers-only findings (`status.json` 2,746 B, `openssh-server` 10.6p1, `time_sync` 2 ms, `check` 30/30, 0 AVCs, W1.4 cgroup2 fix, GPU/CPU sensor labels pending next window).
  - **Reviewed commit:** `74f50016` (branch tip adds only `docs/audits/watcher_w1_4_r1_hermes.md`, `docs/audits/watcher_w1_4_r2_claude.md`, and this `HANDOFF.md` update).
  - **Test commands & results (verified at `74f50016`):**
    - `/home/osmon/Desktop/Experiments/gstories/.venv/bin/python -m pytest -q nobility/watcher/tests/test_w1.py nobility/watcher/tests/test_w2.py nobility/watcher/tests/test_w8a.py` → **77 passed** (41 W1 + 23 W2 + 13 W8a).
    - `bash -n nobility/watcher/w1/w1_build.sh` → exit `0`.
  - **Review reports (applying `docs/reviewers/security-architect.md`):**
    - `docs/audits/watcher_w1_4_r1_hermes.md` (Round 1 at `74f50016` — **LGTM with minor notes**, 0 blocking)
    - `docs/audits/watcher_w1_4_r2_claude.md` (Round 2 final at `74f50016` — **LGTM with minor notes**, 0 blocking; notes for follow-up/window: update legacy `SPEC.md:149-153` / `W-C4` / `W1_NOTES.md` user-bus text, run `pg_isready` once by hand in the window, and refresh `gsmon-status.service` before reading `status.json` during Proving Ground stop/start rehearsal).
  - **SHA-256 of every W1 file to install on AMDServer & reviewed files (at `74f50016`):**
    - `nobility/watcher/w1/gsmon-status` (**changed**): `4597d7438b475f5848ed7297479a3e6044b44ed7f2a573f808d4cc6619d32cfb`
    - `nobility/watcher/w1/w1_build.sh` (**changed**): `04e266657f011fa17469f347e7a80ec89a7861c88a42817be1a328e65f2a4cf1`
    - `nobility/watcher/w1/gsmon-dump` (unchanged): `1336fc699bb4ef4a715f71255fc5a7c04b33e020487b622d7a0419510a1b0978`
    - `nobility/watcher/w1/gsmon-status.service` (unchanged): `32d31455bea6e5fe3e0b0b7b3d727795125cc22a6af04e968e13173d72c32339`
    - `nobility/watcher/w1/gsmon-status.timer` (unchanged): `bdde469d4d7be8a4ce97a8d4abe65235defe08db3630b7861f709636f2889e79`
    - `nobility/watcher/w1/50-gs-caps.conf` (unchanged): `99390e7f5666862e897845f789e2b95b85d87ec6a32b4b26430297a494790e82`
    - `nobility/watcher/w1/gs-app-logs.logrotate` (unchanged): `11676f5d0790f1c9acb49c0e722db85e15fa6e84f28bbecf254c58bfca1779a2`
    - `nobility/watcher/SPEC.md` (**changed**): `89d7f193537008cd0bd9edffc63eb02ecfedfde263401d9da51b43b83f228f79`
    - `nobility/watcher/tests/test_w1.py` (**changed**): `531a80a4bc103897240d6fa0a07db4870cba50b30e33cc4447f744b62dad2893`

- **Increment W1.3 (`gsmon-status` `adjtimex(2)` + `w1_build.sh` single start — Proving Ground SELinux rehearsal fixes) — Merged (`1abf8f36`), rehearsed & passed Proving Ground (2026-12-31):**
  - **W1-PG-1 (`nobility/watcher/w1/gsmon-status`):** Kept `NoNewPrivileges=yes` in `gsmon-status.service` (unchanged); completely removed `BIN_CHRONYC` (`/usr/bin/chronyc` triggered SELinux `nnp_transition` to `chronyc_t`). Replaced `collect_time_sync` with a direct read-only kernel `adjtimex(2)` syscall (`modes=0`) via `ctypes` (`_Timex` verified 208 bytes against 64-bit Linux `/usr/include/bits/timex.h`, guarded by `ctypes.sizeof` check). **Why `adjtimex(2)` over `timedatectl`:** zero subprocesses, zero D-Bus IPC, zero SELinux domain transitions, no dependency on `systemd-timedated`, and provides both `synced` (`ret != TIME_ERROR and not (status & STA_UNSYNC)`) and a non-negative `offset_ms` error estimate (`max(|offset_us|, esterror_us)` in ms, clamped to `[-MAX_OFFSET_MS, MAX_OFFSET_MS]`, `null` when unsynced), preserving Contract v1.0's `time_sync` shape. All other commands in `gsmon-status` (`systemctl`, `journalctl`, `nft`, `tailscale`) were audited (`systemctl`/`journalctl`/`nft` produced 0 AVCs in the Fedora 45 SELinux enforcing rehearsal; `tailscale` is `bin_t` with no domain transition, noted for pre-window check).
  - **W1-PG-2 (`nobility/watcher/w1/w1_build.sh`):** Changed `systemctl restart gsmon-status.service` to `systemctl start gsmon-status.service` after `systemctl enable --now gsmon-status.timer` so `start` joins an already-triggered oneshot job instead of killing it with `SIGTERM` (`Failed with result 'signal'`).
  - **Reviewed commit:** `4cb5232d` (branch tip adds only `docs/audits/watcher_w1_3_r1_claude.md` and this `HANDOFF.md` update).
  - **Test commands & results (verified at `4cb5232d`):**
    - `/home/osmon/Desktop/Experiments/gstories/.venv/bin/python -m pytest -q nobility/watcher/tests/test_w1.py nobility/watcher/tests/test_w2.py nobility/watcher/tests/test_w8a.py` → **76 passed** (40 W1 + 23 W2 + 13 W8a).
    - `bash -n nobility/watcher/w1/w1_build.sh` → exit `0`.
  - **Review report (`claude-goldfish` applying `docs/reviewers/security-architect.md`):**
    - `docs/audits/watcher_w1_3_r1_claude.md` (Round 1 at `4cb5232d` — **LGTM with minor notes**, 0 blocking, "The code can merge as is"). Notes for Royalty / Proving Ground re-run & Titan window: (1) verify `tailscale` (`bin_t`, no transition) on AMDServer or in the guest; (2) verify `rtcsync` in AMDServer's `chrony.conf` and compare `chronyc tracking` vs `time_sync` in `status.json`; (3) never add `ProtectClock=yes` to `gsmon-status.service` (would block `adjtimex`).
  - **SHA-256 of every W1 file to install on AMDServer (at `4cb5232d`):**
    - `nobility/watcher/w1/gsmon-status` (**changed**): `9ed20f53ac50ca9a79b9c3bed888787b403f35d2f5a272acbd2ecdcc234a866e`
    - `nobility/watcher/w1/w1_build.sh` (**changed**): `25eabe13fd290b258c2fb1f91f4b9609d338ce8f7c46368c741c7f8d42a8adaf`
    - `nobility/watcher/w1/gsmon-dump` (unchanged): `1336fc699bb4ef4a715f71255fc5a7c04b33e020487b622d7a0419510a1b0978`
    - `nobility/watcher/w1/gsmon-status.service` (unchanged): `32d31455bea6e5fe3e0b0b7b3d727795125cc22a6af04e968e13173d72c32339`
    - `nobility/watcher/w1/gsmon-status.timer` (unchanged): `bdde469d4d7be8a4ce97a8d4abe65235defe08db3630b7861f709636f2889e79`
    - `nobility/watcher/w1/50-gs-caps.conf` (unchanged): `99390e7f5666862e897845f789e2b95b85d87ec6a32b4b26430297a494790e82`
    - `nobility/watcher/w1/gs-app-logs.logrotate` (unchanged): `11676f5d0790f1c9acb49c0e722db85e15fa6e84f28bbecf254c58bfca1779a2`
    - `nobility/watcher/tests/test_w1.py` (**changed**): `9feb0b3fbd682ac51ccc97a6c786d7e37d26dc7c7b6e1a63eac95e53c4a8574e`

- **Increment W8a.1 (`gs-aiserver-status` journal filtering, `gufo-flash` drop, ID-less warning persistence) — Merged & installed on aiserver; acceptance cycle passed (2026-12-31):**
  - **All 5 items from `ANSWERS.md` implemented:**
    1. **ID-less timeout warning persistence across runs:** `collect_journal` tracks `pg_timeout_no_inv_pending` (set on an ID-less timeout warning, cleared by any subsequent `init.scope` + `_UID=0` `proving-ground.service` succeeded/failed event); `compute_proving_ground` appends `pg_invocation` to `merged_timeout_invs` when `pg_timeout_no_inv_pending` is still True while PG is running (`units_ok`).
    2. **Two missing `compute_proving_ground` tests:** added in `test_w8a.py` (ID-less warning + `"succeeded"` -> `"forced"` + cross-window persistence; handled `"unknown"` invocation stays `"unknown"` when `Result` later reads `"success"`).
    3. **`SPEC.md` fallback sentence:** documents the `systemctl show` fallback (clean-journal condition, no re-judging handled invocations) and the ID-less timeout warning rule.
    4. **Journald `+` disjunction filtering (`lines_capped == false`):** filters at `journalctl` to 5 groups — (1) `_SYSTEMD_UNIT=proving-ground.service` (all priorities), (2) remaining `LISTED_UNITS` at `PRIORITY=0..4`, (3) `_SYSTEMD_UNIT=init.scope` + `_UID=0` + `UNIT=proving-ground.service` (all priorities), (4) `_SYSTEMD_UNIT=init.scope` + `_UID=0` at `PRIORITY=0..5`, (5) `_TRANSPORT=kernel` + `SYSLOG_IDENTIFIER=systemd` at `PRIORITY=0..5`. Keeps `--after-cursor`/`-b`, `--quiet`, and 10,000-line / 4 MiB / 15 s caps. Documented in `SPEC.md` and verified on busy-host fixtures (25,000 and 15,000 unrelated lines → `lines_capped == false`).
    5. **Dropped `gufo-flash.service` from `LISTED_UNITS`:** `gufo-flash.service` is `osmon`'s on-demand user unit (`systemctl --user`; `systemd-machined.service` is `inactive`), so `osmon` can inspect it directly; querying `osmon`'s user D-Bus from a hardened root service would cross a reverse trust boundary and risk coupling to `osmon`'s session under `ProtectHome=yes`/`RestrictNamespaces=yes`.
  - **Reviewed commit:** `2e486cad` (branch tip adds only `docs/audits/watcher_w8a_1_r2_claude.md` and this `HANDOFF.md` update).
  - **Test commands & results (verified at `2e486cad`):**
    - `/home/osmon/Desktop/Experiments/gstories/.venv/bin/python -m pytest -q nobility/watcher/tests/test_w1.py nobility/watcher/tests/test_w2.py nobility/watcher/tests/test_w8a.py` → **74 passed** (38 W1 + 23 W2 + 13 W8a).
    - `bash -n nobility/watcher/w8a/w8a_install.sh` → exit `0`.
  - **Review reports (`claude-goldfish` applying `docs/reviewers/security-architect.md`):**
    - `docs/audits/watcher_w8a_1_r1_claude.md` (Round 1 at `7f0f83e4` — **LGTM with minor notes**, 0 blocking; N1 + N2 fixed)
    - `docs/audits/watcher_w8a_1_r2_claude.md` (Round 2 at `2e486cad` — **LGTM with minor notes**, 0 blocking; N1 & N2 verified fixed; optional M1/M2 notes left for record without changing collector hash)
  - **SHA-256 of changed files (at `2e486cad`):**
    - `nobility/watcher/w8a/gs-aiserver-status` (installed `/usr/local/sbin/gs-aiserver-status`): `20048e4d88604e371179314972dd6f3469601c6eef7faa9a0ad04ba1236b0f67`
    - `nobility/watcher/SPEC.md`: `b1762ff2c6c62db6e07d42ec7625cbb7514253168793e7dff1c399604e220fed`
    - `nobility/watcher/tests/test_w8a.py`: `8a277308741be4d8bcf44dd17488777ad777b46f8cb638a41513263bf69e65b2`
  - **SHA-256 of unchanged install files (byte-identical to W8a `28ab3236`):**
    - `nobility/watcher/w8a/gs-aiserver-status.service`: `5b5155f9f46029681c007fdc1a9ec543496ede41d1e62dbec0aac79d769626bc`
    - `nobility/watcher/w8a/gs-aiserver-status.timer`: `bf5f92e405012adf1c6e103401e38a3cf9ba835bdea80572c8b02bcc091f8726`
    - `nobility/watcher/w8a/50-gs-aiserver-status.rules`: `402e3a922800a9f310fa083a1b70c2b352da74af6834a5e64fcd8b5ac035198f`
    - `nobility/watcher/w8a/w8a_install.sh`: `b1137691ad6cd09013c0060471a5e2068c296929d516f60adf1f40530fea25fd`

- **Increment W8a (`gs-aiserver-status` — aiserver log & unit status) + Contract v1.1 wording fix & SPEC v0.13 — Merged (`a6fe8440`) & installed on aiserver (2026-12-30):**
  - **W8a implementation (`nobility/watcher/w8a/`, `W8A_NOTES.md`, `tests/test_w8a.py`):**
    - Pure-stdlib root oneshot `gs-aiserver-status` (`#!/usr/bin/python3 -IB`, fixed binary paths, streaming byte/line/timeout caps, 512 B capped stderr never emitted, `O_NOFOLLOW` + `S_ISREG` file reads, atomic random-suffix `0600 → fchmod → fsync → rename → dir fsync` writes, 16384 B fail-closed overflow keeping previous `status.json`, root-only `state/cursors.json` `0600`).
    - Hardened `gs-aiserver-status.service` (`StartLimitBurst=12/60s`, `PrivateNetwork=yes`, `ProtectSystem=strict`, `ReadWritePaths=/var/lib/gs-aiserver-status`, `ReadOnlyPaths=/var/log/audit -/var/lib/proving-ground`), 5-min `gs-aiserver-status.timer`, narrow polkit rule `50-gs-aiserver-status.rules` (`osmon` `verb == "start"` on `gs-aiserver-status.service` only), and root-route `w8a_install.sh` (`apply`/`check`/`rollback`, hardcoded paths on direct run, `W8A_*` overrides sourced-only, preserves `/etc/polkit-1/rules.d` permissions, `initial/` + `last-apply/` backups, `timer_was_disabled` marker, `is-active`/`is-enabled` rollback checks, `osmon` read/no-read/write matrix, `validate_status_file`).
    - All findings from SPEC Round 1–2 Hermes (`watcher_w8a_spec_r1_hermes.md`, `watcher_w8a_spec_r2_hermes.md` Clean LGTM), Code Round 1 Hermes (`B1` audit quote stripping, `B2` reboot `forced` stop preservation), Code Round 2 Claude (`B1` `--timestamp=unix` + expected-prop check, `B2` invocation-ID-tied PG stops, `B3` audit log readability + `<no matches>` stderr check, `B4` host-verified `bpf-firewall.c` phrases, `NB1`–`NB9`), Code Round 3 Claude (`B1` `.timer` omits `NRestarts`, `B2` `7ad2d189`/`d9b373ed` + `UNIT_RESULT`, `B3` `ausearch` `%m/%d/%y`, `B4` `ip_filter_unsupported_since_boot`, `--quiet`), and Code Round 4 Claude (`LGTM with minor notes` — early-boot `/dev/kmsg` IP-filter check, `journal_clean` fallback gate, enriched audit `\x1d` suffix, gate & test coverage) fixed and verified in Round 5 Claude (`docs/audits/watcher_w8a_r5_claude.md` — **LGTM with minor notes**, 0 blocking findings; 3 non-blocking observations documented for Royalty: ID-less warning across split windows, 2 unit-test assertions, 1 SPEC sentence on the `systemctl show` fallback).
  - **Contract v1.1 wording fix & golden examples (`a268f9fd`, verified PASS in `watcher_w8a_spec_r1_hermes.md`):**
    - Added `fb_cred_mismatch` and `fb_counters_invalid` to Contract §1.3 non-blocking `update_gate` list and added 2 golden cases (`valid_fb_cred_mismatch_nonblocking`, `valid_fb_counters_invalid_nonblocking`) in `nobility/CONTRACT_state_file_examples.json` (`25 + 7 = 32` vectors).
  - **Reviewed commit:** `28ab3236` (branch tip adds only `docs/audits/watcher_w8a_r5_claude.md` and this `HANDOFF.md` update; Contract v1.1 files unchanged since `a268f9fd`).
  - **Test commands & results (verified at `28ab3236`):**
    - `/home/osmon/Desktop/Experiments/gstories/.venv/bin/python -m pytest -q nobility/watcher/tests/test_w1.py nobility/watcher/tests/test_w2.py nobility/watcher/tests/test_w8a.py` → **72 passed** (38 W1 + 23 W2 + 11 W8a).
    - `bash -n nobility/watcher/w8a/w8a_install.sh` → exit `0`.
    - `python3 -c 'import json; d=json.load(open("nobility/CONTRACT_state_file_examples.json")); assert len(d["state_json_cases"])==25 and len(d["file_predicate_cases"])==7'` → exit `0`.
  - **Review reports:**
    - `docs/audits/watcher_w8a_spec_r1_hermes.md` (SPEC v0.13 + Contract v1.1 fix at `a268f9fd` — Contract v1.1 PASS, W8a S1–S3)
    - `docs/audits/watcher_w8a_spec_r2_hermes.md` (SPEC v0.13 at `9a515c03` — **Clean LGTM**)
    - `docs/audits/watcher_w8a_r1_hermes.md` (W8a code Round 1 at `f1e4fa0e` — B1, B2)
    - `docs/audits/watcher_w8a_r2_claude.md` (W8a code Round 2 at `ca03304a` — B1–B4, NB1–NB9)
    - `docs/audits/watcher_w8a_r3_claude.md` (W8a code Round 3 at `ae72b6e1` — B1–B4, NB1–NB4)
    - `docs/audits/watcher_w8a_r4_claude.md` (W8a code Round 4 at `fb57fb32` — **LGTM with minor notes**, 0 blocking)
    - `docs/audits/watcher_w8a_r5_claude.md` (W8a code Round 5 at `28ab3236` — **LGTM with minor notes**, 0 blocking)
  - **SHA-256 of every reviewed file and every file to install on aiserver (at `28ab3236`):**

    | File | Role | SHA-256 |
    |---|---|---|
    | `nobility/watcher/w8a/gs-aiserver-status` | Installed (`/usr/local/sbin/gs-aiserver-status`) | `4158d76fb7320872b0de61db01ce611fa6467eb397c48b1c0ddbe560ab9e0b57` |
    | `nobility/watcher/w8a/gs-aiserver-status.service` | Installed (`/etc/systemd/system/gs-aiserver-status.service`) | `5b5155f9f46029681c007fdc1a9ec543496ede41d1e62dbec0aac79d769626bc` |
    | `nobility/watcher/w8a/gs-aiserver-status.timer` | Installed (`/etc/systemd/system/gs-aiserver-status.timer`) | `bf5f92e405012adf1c6e103401e38a3cf9ba835bdea80572c8b02bcc091f8726` |
    | `nobility/watcher/w8a/50-gs-aiserver-status.rules` | Installed (`/etc/polkit-1/rules.d/50-gs-aiserver-status.rules`) | `402e3a922800a9f310fa083a1b70c2b352da74af6834a5e64fcd8b5ac035198f` |
    | `nobility/watcher/w8a/w8a_install.sh` | Root-route installer (`/root/run/w8a/w8a_install.sh`) | `b1137691ad6cd09013c0060471a5e2068c296929d516f60adf1f40530fea25fd` |
    | `nobility/watcher/W8A_NOTES.md` | Install manifest, root-route checks, PG gate, rollback | `51ae53babe932740d097580832612c814c59d3aa28fc656635884a042a1725aa` |
    | `nobility/watcher/tests/test_w8a.py` | Offline pytest suite (11 W8a tests) | `16058b6a63b3c934bbafdf94a1903f471e69a3b158f1b8ec403f56b8ad7c7d46` |
    | `nobility/watcher/SPEC.md` | SPEC v0.13 (W8a aligned) | `c8a286a4aca98e2d94267dd0b00ff01f20360af7276b251cf1b3162caa7a81d4` |
    | `nobility/CONTRACT_state_file.md` | Contract v1.1 (non-blocking `fb_*` fix) | `11ee9d21bd80399f3a7db530bded69023dc09a87d716647fab3fcb540dc41374` |
    | `nobility/CONTRACT_state_file_examples.json` | Contract v1.1 golden fixture (32 vectors) | `3fb46b523add32bfacb08a02e1eb9d1917efa46a92705b91113b56b15a00ae00` |

- **Increment W1.2 (`gsmon-status` `llm-chat@*` discovery) — Clean Claude D6 LGTM (Round 2) at reviewed commit `6524a760` (2026-12-30 — ready for Royalty inspection & owner merge/deploy go before W1 deploy):**
  - Removed the `llm-chat@hauhau.service` fallback per Contract v1.0 §1.3: inspects loaded `llm-chat@*.service` instances in `{"active", "activating", "reloading", "deactivating"}` (ranking `active` first, then lexicographically; fails closed to `None` if `systemctl show` errors), else scans `/etc/systemd/system/multi-user.target.wants/` for concrete `LLM_CHAT_INSTANCE_RE` symlinks requiring exactly one (B1: `systemctl list-unit-files` omits template instances enabled via `.wants/` links), else returns `None` → `{"active": "not-found", "sub": "dead", "restarts": 0}`.
  - **Follow-up flagged for Royalty / Steward (F1 in Round 2 report):** `nobility/steward/SPEC.md:203-209` (and `amdserver/e8/h1/gs-update:499-515`) also used `systemctl list-unit-files` for enabled `llm-chat@*`; Steward should switch `gs-svc` to the same `.wants/` scan before restart logic is built/deployed.
  - **Reviewed commit:** `6524a760` (audit recorded at `b2543aed`).
  - **SHA-256 of reviewed W1.2 files (at `6524a760`):**
    - `nobility/watcher/w1/gsmon-status`: `abadbf11f639fdecd85f56f4c38f9b589ea75350776990f31d64f95d6dcb08ba`
    - `nobility/watcher/tests/test_w1.py`: `e7d3be20a2623e785c60f21c074c7c684310c5cb8644cd9afabc4c6320e34bb4`
  - **Test command & result:** `/home/osmon/Desktop/Experiments/gstories/.venv/bin/python -m pytest -q nobility/watcher/tests/test_w1.py nobility/watcher/tests/test_w2.py` → **61 passed** (38 W1 + 23 W2).
  - **Review reports:** `docs/audits/watcher_w1_2_r1_claude.md` (Round 1 at `5d8d8b47` — B1, S1, S2), `docs/audits/watcher_w1_2_r2_claude.md` (Round 2 at `6524a760` — **Clean LGTM**).
- **Contract v1.1 Draft, Golden Examples v1.1, & SPEC v0.12 (`forebuilding` S12-R20) — Clean Hermes LGTM (Round 2) at reviewed commit `44710873` (2026-12-30 — ready for Royalty inspection, Steward fit confirmation, and owner v1.1 freeze):**
  - Incorporates `castle/forebuilding/SPEC.md` §1.6: `"forebuilding"` in Interface 1 (§1.3 `unit_actions`, both `"stop"` and `"restart"`, steward `gs-svc`/`sudoers.d/gsstew`, 1-restart-per-24h cooldown) and Interface 2 (§2.3 `services_waiting_count` cgroup scan); Contract §4.2 schema-evolution rule covering both `watcher ← status.json` and `steward ← state.json` edges (`F-1`); golden examples `valid_forebuilding_stop`, `valid_forebuilding_restart`, and `invalid_forebuilding_bad_action` (30 vectors; `N-1`); SPEC v0.12 `units["forebuilding"]`, `drops.per_account["forebuilding"]` → `drop_service`, `forebuilding.cred_mismatch_total` with 4096 B `O_NOFOLLOW`/`S_ISREG` read predicate + `fb_counters_invalid` + `fb_cred_mismatch` same-boot decrease & self-reported caveat (`F-2`, `F-3`), Bucket P (`egress.forebuilding.nft`, `forebuilding.service` + drop-in/wants/tmpfiles), and Bucket S (`s_forebuilding`).
  - **Reviewed commit:** `44710873` (branch tip adds only `docs/audits/contract_state_file_1.1_r2_hermes.md` and this `HANDOFF.md` update).
  - **SHA-256 of reviewed Contract v1.1 files (at `44710873`):**
    - `nobility/CONTRACT_state_file.md`: `63d97be5c2833319373eaa874b3a6431a1d37901a07033eff73f375dcfcbbd33`
    - `nobility/CONTRACT_state_file_examples.json`: `07232b10961b5b62e9ee5ab79a256afec8445f3a9f4521bffd06e776cf793fea`
    - `nobility/watcher/SPEC.md`: `3ad769fa0802000597c01207fc0e57903cdc600cf8a3c5810de4bb370d6a8436`
  - **Check:** `python3 -c 'import json; d=json.load(open("nobility/CONTRACT_state_file_examples.json")); assert len(d["state_json_cases"])==23 and len(d["file_predicate_cases"])==7'` → exit `0` (`23+7 = 30` vectors).
  - **Review reports:** `docs/audits/contract_state_file_1.1_r1_hermes.md` (Round 1 at `7d6c55b2` — F-1..F-3, N-1), `docs/audits/contract_state_file_1.1_r2_hermes.md` (Round 2 at `44710873` — **Clean LGTM**, 1 non-blocking note on `fb_*` blocking vs non-blocking `update_gate` wording at freeze time).
- **Increment W2 — Merged into `main` (`937ccd57` / `b67e7487`; Clean Claude D6 LGTM Round 5 at `6b961d05`; root-route deploy after W1):**
  - Built per `nobility/watcher/ANSWERS.md` (2026-12-30) and `SPEC.md` v0.11 (W-R1, W-R3, W-R5, W-R8): `gs-watch` account, `root:gs-watch 0750` parent, touchless `ed25519` key generated inside `gs-watch`, 15-min pull job (`20 s` in-process SSH timeout, streaming 16 KB cap, `DEVNULL` stderr, strict v1 schema & `[-60s, +900s]` freshness check, 30-day atomic history), 10-min independent `gs-watch-liveness` (`pull_missed` logged until W3), and root-route `apply`/`check`/`rollback` installer (`w2_install.sh`).
  - Resolved all findings from Round 1 Hermes (`docs/audits/watcher_w2_r1_hermes.md`: `S1`–`S5`, `N1`–`N3`, `N5`–`N6`; `B1` verified false), Round 2 Claude (`docs/audits/watcher_w2_r2_claude.md`: `B1`, `S1`–`S6`, `N1`–`N8`), Round 3 Claude (`docs/audits/watcher_w2_r3_claude.md`: `S1`–`S5`, `N1`–`N6`), and Round 4 Claude (`docs/audits/watcher_w2_r4_claude.md`: `S1`, `N1`–`N3`, `N5`), reaching a clean **LGTM** in Round 5 (`docs/audits/watcher_w2_r5_claude.md`; 0 blocking, 0 required changes, 4 optional notes).
  - **Reviewed commit:** `6b961d05` (branch tip adds only `docs/audits/watcher_w2_r5_claude.md` and this `HANDOFF.md` update).
  - **Test commands & results (verified at `6b961d05`):**
    - `/home/osmon/Desktop/Experiments/gstories/.venv/bin/python -m pytest -q nobility/watcher/tests/test_w1.py nobility/watcher/tests/test_w2.py` → **60 passed** (37 W1 + 23 W2).
    - `bash -n nobility/watcher/w2/w2_install.sh` → exit `0`.
  - **Review reports:**
    - `docs/audits/watcher_w2_r1_hermes.md` (Round 1 at `58703aa8` — Hermes; `B1` false, `S1`–`S5` folded)
    - `docs/audits/watcher_w2_r2_claude.md` (Round 2 at `57ad5fab` — Claude; `B1`, `S1`–`S6`)
    - `docs/audits/watcher_w2_r3_claude.md` (Round 3 at `387c3d47` — Claude; 0 blockers, `S1`–`S5`)
    - `docs/audits/watcher_w2_r4_claude.md` (Round 4 at `3cc47140` — Claude; 0 blockers, `S1`)
    - `docs/audits/watcher_w2_r5_claude.md` (Round 5 at `6b961d05` — **Clean LGTM**)
  - **SHA-256 of every reviewed file and every file to be installed on aiserver (at `6b961d05`):**

    | File | Role | SHA-256 |
    |---|---|---|
    | `nobility/watcher/w2/schema.py` | Installed (`/usr/local/lib/gs-watch/schema.py`) | `014a65107ade799489789f4324ee5fece2227d9962e6901e725b258a15262135` |
    | `nobility/watcher/w2/gs-watch-pull` | Installed (`/usr/local/lib/gs-watch/gs-watch-pull`) | `971a3d421c4408677cfbffa0e08ab7ec66a79f9c0b837904df7ee7f316ee50be` |
    | `nobility/watcher/w2/gs-watch-liveness` | Installed (`/usr/local/lib/gs-watch/gs-watch-liveness`) | `3559a1c7953a714eb0f84f8919122843c2b7c23a3ca8aac44d0cfe790d436718` |
    | `nobility/watcher/w2/gs-watch-pull.service` | Installed (`/etc/systemd/system/gs-watch-pull.service`) | `02e04195cbb98556f8f5f1af689ae87484abceb77f1cd8f280d69e1215de92ba` |
    | `nobility/watcher/w2/gs-watch-pull.timer` | Installed (`/etc/systemd/system/gs-watch-pull.timer`) | `e41f929c285f41e23f83ea11e19d8d17826f88c583cd9d7311aae4469f7c453a` |
    | `nobility/watcher/w2/gs-watch-liveness.service` | Installed (`/etc/systemd/system/gs-watch-liveness.service`) | `05eb300127b2589d047bd74ca4cb72ed2fc668b5e958d9e51c9626a6779d35f1` |
    | `nobility/watcher/w2/gs-watch-liveness.timer` | Installed (`/etc/systemd/system/gs-watch-liveness.timer`) | `22d0088f409bb718a81199c6c9894d0c059b8053e74ce06c8982a0d181643a7e` |
    | `nobility/watcher/w2/w2_install.sh` | Root-route installer (`/root/run/w2/w2_install.sh`) | `8bb8eeb3059ac6f3775e53407ba49b38f177fd7a13315637119eccf37ed25195` |
    | `nobility/watcher/W2_NOTES.md` | Install manifest, root-route checks, rollback, W3 handoff | `6d4a4815ad9b7e8dee25994c4852bf3f8e720db279253db7dd230f22f5a72106` |
    | `nobility/watcher/tests/test_w2.py` | Offline pytest suite (23 W2 tests) | `989171e1f07a5cabc24dd45810248fc81a56ece3cf8a9036eee51b576de2a7bb` |

  - **Next:** Royalty inspects hashes, re-runs tests, checks scope, and presents to the owner for merge and separate root-route deploy go.
- **Contract v1.0 Freeze Pass, Golden Examples (`N9`), & SPEC v0.11 — FROZEN & merged into `main` (`75cdba0d` / `40f4e2e1`):**
  - Incorporates Steward fit confirmation (`3a4cbb27`, all four interfaces + item 3 (a)–(e)), owner N1 decision (`gs-restart llm-chat` restarts single enabled `llm-chat@*` profile, refuses if not exactly one), golden `state.json` examples fixture (`nobility/CONTRACT_state_file_examples.json`: 20 `state_json_cases` + 7 `file_predicate_cases`), Round 5 Notes 1–2, and replaces the pending section with the v1.0 Freeze record.
  - **Reviewed commit:** `2b52b068` (branch tip adds only `docs/audits/contract_state_file_1.0_r1_hermes.md` and this `HANDOFF.md` update).
  - **SHA-256 of every reviewed file (at `2b52b068`):**

    | File | Version | SHA-256 |
    |---|---|---|
    | `nobility/CONTRACT_state_file.md` | v1.0 (freeze pass) | `22fc372d8c2c7898756bb8500dc06860cc049a770ee47dd08162c3d9167f0950` |
    | `nobility/CONTRACT_state_file_examples.json` | v1.0 golden fixture (27 cases) | `440d9c2d9b08acc0dd6e8ae63fb10573d12ec2ed724bc2c307d9ff9b36bb33ab` |
    | `nobility/watcher/SPEC.md` | v0.11 (aligned with v1.0) | `f490f2df0d73415ca24c834d726c44bfe88099dbf9e9d99147620270252322db` |

  - **Test command & result:**
    - `python3 -c 'import json; d=json.load(open("nobility/CONTRACT_state_file_examples.json")); assert len(d["state_json_cases"])==20 and len(d["file_predicate_cases"])==7'` → exit 0.
    - `/home/osmon/Desktop/Experiments/gstories/.venv/bin/python -m pytest -q nobility/watcher/tests/test_w1.py` → **37 passed**.
  - **Review report:** `docs/audits/contract_state_file_1.0_r1_hermes.md` (**Clean LGTM**, 0 blocking, 0 required changes; 2 cosmetic/accepted notes).
  - **Next:** Royalty inspects hashes/scope and presents to the owner for hash check and v1.0 freeze.
- **Contract v0.9 & SPEC v0.10 — Royal inspection passed (`6176cc10`), owner N1 approved, Steward fit confirmed (`3a4cbb27`):**
  - Addressed all royal D6 review items (`docs/audits/contract_state_file_0.8_review_claude.md`: `S1`–`S7`, `N1`–`N10`), Round 1 (`F1`–`F4`, `N-a`–`N-g`), Round 2 (`R2-1`–`R2-2`, `N1`–`N8`), Round 3 (`R3-1`–`R3-3`, Notes 1–5), and Round 4 (`R4-1`–`R4-2`, Notes 1, 3–5), reaching a clean **LGTM** in Round 5 (`docs/audits/contract_state_file_0.9_r5_hermes.md`; 0 blocking, 0 should-fix).
  - **Reviewed commit:** `6176cc10` (merges `main` `41ea55ff` onto SPEC v0.10 Round 5 `a8ace20c`; Contract v0.9 unchanged since Round 4 `1873670d`; branch tip adds only `docs/audits/contract_state_file_0.9_r5_hermes.md` and this `HANDOFF.md` update).
  - **SHA-256 of every reviewed file (at `6176cc10`):**

    | File | Version | SHA-256 |
    |---|---|---|
    | `nobility/CONTRACT_state_file.md` | v0.9 (Round 4, 0 findings) | `c46b61fc6fe39100fb0b5944b75ee43fcb92f0c1a8f05c4fa140b9c0c7ace66e` |
    | `nobility/watcher/SPEC.md` | v0.10 (Round 5, clean LGTM) | `99acecc834e3ed6b1710e9295bcd971c5e0ddf6b31053cd7be83ff4f8c61dd07` |

  - **Test command & result:** text-only increment (no code changes); regression check `/home/osmon/Desktop/Experiments/gstories/.venv/bin/python -m pytest -q nobility/watcher/tests/test_w1.py` → **37 passed**.
  - **Review reports:**
    - `docs/audits/contract_state_file_0.8_review_claude.md` (royal review of v0.8/v0.9 — LGTM with changes, S1–S7)
    - `docs/audits/contract_state_file_0.9_r1_claude.md` (Round 1 at `d112834e` — LGTM with changes, F1–F4)
    - `docs/audits/contract_state_file_0.9_r2_claude.md` (Round 2 at `c47a1fe4` — LGTM with changes, R2-1–R2-2)
    - `docs/audits/contract_state_file_0.9_r3_claude.md` (Round 3 at `1303f60c` — LGTM with changes, R3-1–R3-3)
    - `docs/audits/contract_state_file_0.9_r4_claude.md` (Round 4 at `1873670d` — Contract 0 findings; SPEC R4-1–R4-2)
    - `docs/audits/contract_state_file_0.9_r5_hermes.md` (Round 5 at `6176cc10` — **Clean LGTM**)
  - **Pending before v1.0 freeze (with golden `state.json` examples per N9):**
    1. Royalty inspection (hash verification & scope check).
    2. **Owner decision (N1):** confirm allowing any single enabled `llm-chat@*` profile for `gs-restart llm-chat` (F1 narrowed Royalty's "active instance" preference; recorded allowlist in `nobility/steward/ANSWERS.md` currently names `llm-chat@hauhau`).
    3. **Steward confirmation:** `gs-stop` re-applied on every new `generated_at` without checking unit state first (R2-2); suppressing `spm-proxy` restarts while `spm-engine` is stopped at 24 h limit or latched `"stop"` (N-f, N5); acting within 60 s of a new `state.json` (N7); setting `steward_armed_at` at S4 deploy/check (N6); honouring `front_door == "close"` while ignoring `"restart"` on combined inputs in v1.0 golden examples (R3 Note 5).
- **Increment W1.1 — Merged into `main` (`a08257c`; Claude D6 Clean LGTM Round 3 at `60c0207`; AMDServer deploy awaits owner's separate go & Titan window):**
  - Built per `nobility/watcher/ANSWERS.md` (2026-12-30), `SPEC.md` v0.9 (W-R1, W-R2, W-R4–W-R7), and `AGENTS.md` Build-chat flow.
  - Resolved all findings from initial W1 review (`docs/audits/watcher_w1_code_review_claude.md`: `B1`–`B2`, `S1`–`S6`, `N1`–`N10`), Round 1 (`docs/audits/watcher_w1_1_r1_claude.md`: `NS1`–`NS3`, `N6`, notes 1–13), and Round 2 (`docs/audits/watcher_w1_1_r2_claude.md`: `R2-B1`, notes 1, 2, 4), reaching a clean **LGTM** in Round 3 (`docs/audits/watcher_w1_1_r3_claude.md`, 0 blocking, 0 should-fix, 3 optional notes).
  - **Reviewed commit:** `60c0207` (tip adds only `docs/audits/watcher_w1_1_r3_claude.md` and this `HANDOFF.md` update).
  - **Test command & result:**
    - `/home/osmon/Desktop/Experiments/gstories/.venv/bin/python -m pytest -q nobility/watcher/tests/test_w1.py` → **37 passed in 0.47s** (Python 3.15.3, pytest 8.3.5).
    - `bash -n nobility/watcher/w1/w1_build.sh` → exit 0.
  - **Review reports:**
    - `docs/audits/watcher_w1_code_review_claude.md` (initial W1 review at `1c48fae`)
    - `docs/audits/watcher_w1_1_r1_claude.md` (W1.1 Round 1 at `66f15c7` — Ready with changes)
    - `docs/audits/watcher_w1_1_r2_claude.md` (W1.1 Round 2 at `0730b03` — Needs rework, R2-B1)
    - `docs/audits/watcher_w1_1_r3_claude.md` (W1.1 Round 3 at `60c0207` — **Clean LGTM**)
  - **SHA-256 of every reviewed file and every file to be installed on AMDServer (at `60c0207`):**

    | File | Role | SHA-256 |
    |---|---|---|
    | `nobility/watcher/w1/gsmon-dump` | Installed (`/usr/local/bin/gsmon-dump`) | `1336fc699bb4ef4a715f71255fc5a7c04b33e020487b622d7a0419510a1b0978` |
    | `nobility/watcher/w1/gsmon-status` | Installed (`/usr/local/sbin/gsmon-status`) | `15504bf9f32ddde5e1048c07dab4f425afc74b106348d91fddcca3dcddb66b09` |
    | `nobility/watcher/w1/gsmon-status.service` | Installed (`/etc/systemd/system/gsmon-status.service`) | `32d31455bea6e5fe3e0b0b7b3d727795125cc22a6af04e968e13173d72c32339` |
    | `nobility/watcher/w1/gsmon-status.timer` | Installed (`/etc/systemd/system/gsmon-status.timer`) | `bdde469d4d7be8a4ce97a8d4abe65235defe08db3630b7861f709636f2889e79` |
    | `nobility/watcher/w1/50-gs-caps.conf` | Installed (`/etc/systemd/journald.conf.d/50-gs-caps.conf`) | `99390e7f5666862e897845f789e2b95b85d87ec6a32b4b26430297a494790e82` |
    | `nobility/watcher/w1/gs-app-logs.logrotate` | Installed (`/etc/logrotate.d/gs-app-logs`) | `11676f5d0790f1c9acb49c0e722db85e15fa6e84f28bbecf254c58bfca1779a2` |
    | `nobility/watcher/w1/w1_build.sh` | Installer (`/root/w1_build.sh`) | `f6a87e37817c5fe103615b22eeb51ae5994d6a7adfd089dcc66594ad49fd0759` |
    | `nobility/watcher/tests/test_w1.py` | Offline pytest suite (37 tests) | `afba77e6219461111d5ebda3a44799a140080fe3070bc83a4b81ff31381359ab` |
    | `nobility/watcher/W1_NOTES.md` | Install manifest, checks, rollback, W2 note | `6303482eeb9f80e2e0faf1512a7b94939e83cf2f00aab5b66446ba16892367fc` |
    | `nobility/watcher/SPEC.md` | Spec v0.9 (W-R2 10m timer, W-R5 `gatehouse-*`) | `76da31727a4b36d9ea6f2d8a649f646ab0a089f5d24ec5a18f7929b84d988f9a` |

  - **Next:** Royalty inspects hashes, re-runs tests, checks scope, and presents to the owner for merge and separate deploy go (deployed by Royalty in a Titan window).
- **Contract v0.8 & SPEC v0.9 updated for Steward review M1–M8 (2026-12-30 — ready for Claude review & Steward confirmation before v1.0 freeze):**
  - Answered all 8 mismatches (`M1`–`M8`) from `docs/audits/contract_state_file_0.7_review_steward.md` and aligned with E8 rev 0.13.
  - `nobility/CONTRACT_state_file.md` (**v0.8**): SHA-256 `095b76703bfb13f9aac6c4d234798ea12faddb6436a5d44edc8d73a8e7455786`
  - `nobility/watcher/SPEC.md` (**v0.9**, updated in W1.1 for W-R2 10-min timer & W-R5 `gatehouse-*` note): SHA-256 `76da31727a4b36d9ea6f2d8a649f646ab0a089f5d24ec5a18f7929b84d988f9a`
  - **Next:** Royal chat runs Claude's review of the v0.8/v0.9 changes; steward chat confirms the fit; owner freezes v1.0.
- **Spec & Contract (2026-12-30 — D6 LGTM, Gate 1 hash check passed):**
  - `nobility/watcher/SPEC.md` (**v0.8**) and `nobility/CONTRACT_state_file.md` (**v0.7**) (moved from `cells/` in stage-1 reorg) passed an initial Carbon (High) pre-review plus **6 rounds of Claude Opus D6 security review** (`docs/audits/watcher_spec_review_claude_r1.md`–`r6.md`), reaching a clean **LGTM** (0 blocking, 0 should-fix) at commit `39d0818925096db9dba345c8c005b560ebe153e0` on branch `watcher_spec_and_contract` (updated for `nobility/` paths after merging `main` `fb62bef`).
  - All 6 owner decisions from 2026-12-29 are locked in `SPEC.md` §8 (GPU `mem` > 100 °C / 60 s stop & CPU > 90 °C / 60 s alert, tunable after load logs; ntfy `2586/tcp` tailnet-only + phone grant; W9 diagnostics deferred; `08:00` heartbeat; WG simpler `gh-watcher` read-only group for `output.jsonl` with revisit note; `04:00` aiserver self-watch + extra paths).
  - **Remaining gates before implementation:** (1) owner final inspection and direct `sha256sum` verification (since `claude-goldfish` runs without a shell); (2) steward chat review of `nobility/CONTRACT_state_file.md` v0.7 and owner freeze as **v1.0** before W7/S4 code is written (`W1`–`W3` and `W5` do not block on the contract freeze); (3) owner's go to start building **W1**.
- **AMDServer:** the `gsmon` account exists (E8 H1) and has no outbound access. Nothing else of H2
  exists yet: no status writer, no `gsmon-dump`, no `Match User gsmon` block, no heat guard, no drop
  counter split, no journald caps.
- **aiserver:** no `gs-watch` account, no ntfy, no pull job.
- Agents on aiserver can't reach AMDServer at all except inside a window the owner opens with a Titan
  touch (B1a). The watcher's own key and account change that for the watcher alone, at its build.
- The royal chat does the checks by hand today, in a window, when the owner asks.
- **The watcher starts on today's AMDServer, before the wipe** (README, "When"). Its first weeks are
  discovery:
  - real idle counters;
  - which sensors and labels the two Navi 21 cards expose;
  - how big the status file really is;
  - which hash categories churn on their own.

  Record each finding in the spec as DNA, so 9a can regrow the watcher from the repo.

## Read

1. `docs/plans/drafts/09_plan_E8_controls_v0.1.md`, **H2** (all of it: the status file, heat guard,
   hash categories and buckets P/U/S, the pull, alerts, named drop counters, heartbeat, checks) and H1
   (the egress table the drop counters extend; `amdserver/e8/h1/egress.nft`).
2. `docs/plans/drafts/11_plan_E_rev_admin_seat.md`, sections 3 (court model, diagnostics option), 5.2
   (walls), 5.3, 5.8 and 5.9.
3. `docs/plans/drafts/nobility_seed.md`, sections 2a, 2d (the triggers the watcher raises), 2e, 2f step 6
   (aiserver's own watch) and 4 (update drift during an update week).
4. `amdserver/AGENT.md`: the live box's units, accounts and history.
5. Gatehouse, for the collector (below):
   - `gatehouse/SPEC.md`: GH-R20, GH-R21 and GH-R24;
   - `gatehouse/CONTRACT.md`, section 7: which events alert singly, which are summed, which are only
     recorded;
   - `gatehouse/src/gatehouse/watcher.py` and `watcher_collector.py`;
   - `gatehouse/deploy/gatehouse-install.sh`: the watcher's output path.
6. `nobility/steward/HANDOFF.md`: the other cell, the shared update marks (S1) and the state file it reads.

## Decided: don't reopen

- Junction above **100 °C for 60 s** trips the heat guard (owner, 2026-12-28). The heat guard runs on
  AMDServer by itself, not from aiserver.
- Pull every 15 minutes, `status` only. Refuse anything over 16 KB or not matching the schema (numbers,
  true/false, fixed words, 64-hex digests). A refusal is an alert, and so is no pull for an hour.
  `detail <category>` is pulled only when the owner asks, never handed to an agent. Keep 30 days.
- `gsmon-dump` is the login shell and the `ForceCommand`. It reads only `SSH_ORIGINAL_COMMAND` against a
  fixed list. `gsmon` gets no `sudo` and no `systemd-journal` group: root timers write what it serves
  into `/var/lib/gsmon/`.
- Hash categories, each in exactly one of buckets P, U or S, as E8 rev 0.12 lists them. A path not
  sorted counts as P.
- ntfy self-hosted on aiserver, `auth-default-access: deny-all`. One publish token (the watcher) and one
  read token (the phone), both out of git.
- A daily heartbeat at a fixed time: "all green" or the open alerts.
- After 9b the pull goes over the tailnet, with `from=` set to aiserver's tailnet addresses. It is not
  "test phase only" (revision 0.5, section 9).
- Royalty reads the watcher's numbers from a `gs-watch`-owned folder that `osmon` can only read, never
  from the watcher's account.
- **Disk:** journald capped (`SystemMaxUse=2G`, `SystemKeepFree=10G`, a `journald.conf.d/` drop-in in
  bucket P); SPM's and SillyTavern's logs rotated by size and age; drop logging rate-limited (E8 H2,
  "Disk").
- **Revision 0.5's `gsstew` (newer than E8) is part of the watcher's DNA:**
  - its `/etc/ssh/authorized_keys/gsstew`, its `sudoers.d` file and its wrappers are in bucket P;
  - its drops go to `drop_other` (an account that is not a service account; seed 2d).
- **aiserver self-watch paths** (seed 2f step 6, revision 5.9):
  - the manifest's files;
  - `osmon`'s shell start files and `~/bin`;
  - the repos' `.git/hooks` and `.claude/`;
  - the SSH and sudo settings, and ntfy's config;
  - polkit rules and group membership (`empower` included);
  - both udev rule folders and `/dev/uinput`'s ACL.

  The watcher sees digests only, never the files.
- **Gatehouse's collector runs inside the watcher** (owner, 2026-12-29).
  - **Already built and tested** (Gatehouse slice 7): an on-host Gatehouse watcher on AMDServer, account
    `gh-watcher`, no network. It writes alert and heartbeat records chained by hash to
    `/var/lib/gatehouse/watcher/output.jsonl`. On aiserver, a collector library
    (`watcher_collector.WatcherCollector`) keeps an append-only copy, checks the chain, raises
    `copy_tampered` and `watcher_stopped`, and hands each alert to a sink with its channel (`single` or
    `summed`).
  - **The watcher cell supplies the rest:**
    - the account it runs in (`gs-watch`);
    - the schedule;
    - the transport (its `pull(from_seq)`), through `gsmon`;
    - the sink (ntfy, fixed event names only, as GH-R21 makes them);
    - where the append-only copy lives (`gs-watch` only; `osmon` can't write it).
  - **Ownership:** the watcher chat doesn't edit `gatehouse/src/`. A change it needs there goes to the
    royal chat as a proposal.
  - Records from AMDServer are hostile. The collector already treats them so (`parse_record`), and the
    transport adds its own size cap.
- What H2 can't see: a root on AMDServer can forge the status. H2 catches faults, heat and a taken-over
  service account, not a taken-over root.

## Settle in the spec (bring to the owner where marked)

1. The exact status schema: keys, types, fixed words, and the ~20 category digests.
2. **The contract** (`nobility/CONTRACT_state_file.md`, README). It also has a section for interface 2:
   S1's update marks and results, which W1 and W4 read. The state file part:
   - which fixed words mean "close the front door", "stop unit X" and "restart unit X", and "alerts
     open / clear" for the update gate;
   - how freshness is shown;
   - where the file lives (owned by `gs-watch`, readable by `gs-steward`, not writable by `osmon`).
3. More heat limits, proposed in E8 (section 6, question 2): **owner**.
   - GPU memory (label `mem`) above 100 °C for 60 s stops the model, as the junction limit does.
   - CPU above 90 °C for 60 s is an alert only.
4. ntfy's port on aiserver's tailnet zone and the phone's grant: **owner's OK** (E8 H2).
5. The diagnostics option, read-only reports by name (revision section 3): build it or not: **owner**.
   If yes, its request file is `osmon`'s only input to the watcher, kept apart from the state file.
6. **The owner's baseline refresh** (README, interface 3). It is the owner-only path that clears update
   drift and **both** unreviewed marks: AMDServer's and the steward's record on aiserver. It goes
   through the root route until `gs-run` exists. It depends on steward S1's mark.
7. Alert wording (fixed words), de-duplication and repeat rules. The heartbeat time.
8. The week of idle counters before the counter triggers are armed (seed 2d, "Arming").
9. Any aiserver self-watch paths beyond the decided list, and how often.
10. The interim install path for the watcher's code until the export exists, and how `gs-watch`'s key
    is made before `gs-run` exists (the root route, run by the owner).

11. **The Gatehouse transport through `gsmon`.**
    - One option: a new fixed command in `gsmon-dump` taking only a sequence number (digits, bounded),
      with caps on lines and bytes per pull.
    - How `gsmon` reads the records. The decided pattern is that `gsmon` gets no extra groups and root
      timers write what it serves into `/var/lib/gsmon/`. So a root timer copies the output file there.
      Another option: a read-only group for that one file (**owner**, if it bends the decided pattern).
    - Ordering and de-duplication with H2's own alerts in ntfy.
    - From the Gatehouse security review (`docs/audits/gatehouse_system_review_security.md`, findings
      5 and 8):
      - the root timer's copy is atomic (temp file, then rename) and runs at least every 60 s, because
        the collector alerts after 180 s of silence;
      - a byte cap per pull: 50,000 lines of up to 4 KiB each would be about 200 MB in memory;
      - the sequence number is digits only;
      - the ntfy sink folds more than N single alerts a minute into one "alert flood" message, so a
        flood can't bury a real alert.

## Proposed increments (the spec may reorder; each gets one review and the owner's go)

| # | Increment | Where | Deployed by |
|---|---|---|---|
| W1 | Status writer (root timer, atomic `status.json`), `gsmon-dump`, `Match User gsmon`, `gsmon`'s root-owned `authorized_keys`; journald caps and log rotation | AMDServer | royal chat, in a window |
| W2 | `gs-watch` account, key made inside it, pull job, size cap and schema check, local log, missed-pull alert (logged until W3) | aiserver | owner, root route |
| W3 | ntfy, alerts, heartbeat | aiserver | owner (port and grant OK first) |
| W4 | Category digests, buckets P/U/S (with `gsstew`'s files), baselines, update-drift rule, the owner's baseline refresh, owner-only `detail` pull; needs steward S1's mark | both | both |
| W5 | Heat guard, `AssertPathExists=!` trip file, `llm-switch.sh` check | AMDServer | royal chat |
| W6 | Named drop counters (`drop_service` / `drop_other`, destination classes; `gsmon` and `gsstew` to `drop_other`), counts in the status; the idle-counter week | AMDServer (egress table, bucket P) | royal chat |
| W7 | State file for the steward (frozen contract); export folder for Royalty | aiserver | owner |
| W8 | aiserver self-watch: root timer writes digests only to a `root:gs-watch 0640` file; watcher compares | aiserver | owner |
| W9 | Diagnostics, if the owner says yes | both | both |
| WG | Gatehouse collector: `gsmon` transport, collector under `gs-watch`, ntfy sink, `watcher_stopped` and `copy_tampered` alerts. After W3, and when Gatehouse reaches AMDServer (plan E7b G1) | both | royal chat (AMDServer), owner (aiserver) |

Checks: E8 H2's **Check** paragraph, item by item. Also: `osmon` can't read `gs-watch`'s key, logs or
state, or write the state file; the export folder is read-only to `osmon`.

## Not the watcher's job

- Acting on anything. That is the steward.
- The outside check of port 8000 after the front door closes. It waits for B1 step 2 (only `gs-watch`
  may reach AMDServer:8000) and the owner's grant.
- Reading any chat, card or log content, or any journal line. Counts of fixed patterns only.
