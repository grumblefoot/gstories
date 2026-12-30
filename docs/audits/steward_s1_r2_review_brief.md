# S1 Code Review Brief (Round 2 — Final Claude Opus D6 Security Review)

You are performing the final, read-only D6 security and design review of Steward increment **S1**
(runs as **root** on AMDServer). Apply the security review criteria in
`docs/reviewers/security-architect.md`.

**Read-only review.** Do NOT edit files, do NOT run shell commands, and do NOT read `.env`,
`logs/`, `qa-logs/`, credentials, or SillyTavern `data/`.

## Files to review (exact paths)
1. `amdserver/e8/h1/gs-update` (root-owned Python 3 stdlib update script)
2. `amdserver/e8/s1_gs_update_deploy.sh` (`apply | check | rollback` deploy script)
3. `nobility/steward/tests/test_s1.py` (offline test suite)
4. `nobility/steward/SPEC.md` (v0.10: ST-R9, ST-R10, ST-C7, ST-C8), `nobility/steward/PLAN.md`
   (v0.9: S1), and `nobility/CONTRACT_state_file.md` (v1.0 frozen: Interface 2 §2.1–2.5)
5. Prior early round: `docs/audits/steward_s1_r1_hermes.md` (Hermes Round 1 `LGTM with minor notes`)
6. Criteria: `docs/reviewers/security-architect.md`

## What to verify
1. **Root security & crash safety (`security-architect.md`, ST-R9, M6, M8):** In-place lock
   (`O_NOFOLLOW`, `0600`, `flock`), symlink/FIFO/temp-file races, clean environment, `lstat` check
   of `unreviewed`/`installing` before `egress-rules`, `installing` → `unreviewed` + `last-run.json`
   → remove `installing` + `running` → independent `gsmon` refresh ordering, and zero paths
   deleting a pre-existing `installing` or `unreviewed` mark.
2. **Download isolation & SSH-drop polling (E8 rev 0.13):** `gs-update-dl.service` unit properties,
   `POLLERR`/`POLLHUP` polling during download and before offline install, `update_cg` empty check
   (`elements = {`), bounded offline `dnf` install, and zero raw `dnf` output on stdout.
3. **Contract v1.0 Interface 2 & W1 wire compatibility:** Exact stdout words & exit codes
   (`0`/`64`/`75`–`80`), strict `unreviewed` (500-entry + 65536 B caps) and `last-run.json` schemas,
   offline `dnf -C --repo=fedora --repo=updates needs-restarting` (`-s`), deleted-`/usr/` cgroup
   scan (`cgroup.procs`, `llm-chat@*` §1.3 selection, N3 byte/time caps), and independent `timeout
   120` `gsmon` refresh.
4. **Deploy script (`s1_gs_update_deploy.sh`):** Safe atomic install, backup preservation, `check`,
   rollback refusal when `/etc/sudoers.d/gsstew` exists, and preservation of real `unreviewed` /
   `installing` marks on rollback.
5. **Verdict:** Clear verdict (`LGTM`, `LGTM with minor notes`, or `Not ready`), with any findings
   in priority order.
