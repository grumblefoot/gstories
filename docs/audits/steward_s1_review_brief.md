# S1 Code Review Brief (Round 1 — Hermes Early Round)

You are performing a focused, read-only security and design review of Steward increment **S1**
(runs as **root** on AMDServer). Apply the security review criteria in
`docs/reviewers/security-architect.md`.

**Read-only review.** Do NOT edit files, do NOT run shell commands, and do NOT read `.env`,
`logs/`, `qa-logs/`, credentials, or SillyTavern `data/`.

## Files to review (exact paths)
1. `amdserver/e8/h1/gs-update` (root-owned Python 3 stdlib update script)
2. `amdserver/e8/s1_gs_update_deploy.sh` (`apply | check | rollback` deploy script)
3. `nobility/steward/tests/test_s1.py` (offline test suite)
4. `nobility/steward/SPEC.md` (ST-R9, ST-R10, ST-C7, ST-C8) and `nobility/CONTRACT_state_file.md`
   (Interface 2 §2.1–2.5)
5. `docs/reviewers/security-architect.md` (review criteria)

## Five items to verify
1. **Lock, mark ordering, and crash safety (ST-R9, M6, M8):** In-place `/run/gs-update.lock`
   (`O_NOFOLLOW`, `0600` tightening, `flock`), stale `running` cleanup under lock, `lstat` check of
   `unreviewed` and `installing` before `egress-rules`, `installing` written before offline `dnf`
   and removed ONLY after `unreviewed` (if needed) + `last-run.json` are synced, and `finally`
   never deleting a pre-existing `installing` or `unreviewed` mark.
2. **Download isolation & SSH-drop handling (E8 rev 0.13):** `gs-update-dl.service` with
   `RuntimeMaxSec=3000`, `StandardOutput=journal`, `StandardError=journal`, `NFTSet=...update_cg`,
   stdout `POLLERR`/`POLLHUP` polling during download and immediately before offline install,
   `update_cg` empty check, and zero raw `dnf` output on stdout.
3. **Interface 2 schemas, exit codes, and `gsmon` refresh (Contract §2.2–2.5, ST-R10):** Exact
   uppercase stdout words paired with exact exit codes (`0`/`64`/`75`–`80`), strict `unreviewed`
   (500-entry + 65536 B caps) and `last-run.json` (4096 B cap) schemas, offline
   `dnf -C --repo=fedora --repo=updates needs-restarting` (`-s`), deleted-`/usr/` cgroup scan
   with `llm-chat@*` §1.3 selection and N3 byte/time caps, and independent bounded `timeout 120`
   `gsmon-hash`/`gsmon-status` restarts after removing `running`.
4. **Deploy script safety (`s1_gs_update_deploy.sh`):** Root checks, syntax check before install,
   preserving pre-S1 backup, `0755` `root:root` + `restorecon`, refusing rollback when
   `/etc/sudoers.d/gsstew` exists, and preserving real `unreviewed`/`installing` on rollback.
5. **Security & edge cases (`security-architect.md`):** Root privilege hazards (symlink attacks,
   temp-file races, `PATH`/env hygiene, signal/cleanup edge cases, error handling), and clear
   verdict (`LGTM`, `LGTM with minor notes`, or `Not ready`).
