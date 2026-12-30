# S1 Code Review Brief (Round 4 — Final Claude Opus Recheck for Clean LGTM)

You are performing a focused, read-only D6 recheck of Steward increment **S1** after applying
Claude Round 3 notes A, B, C, and E (`docs/audits/steward_s1_r3_claude.md`). Apply
`docs/reviewers/security-architect.md`.

**Read-only review.** Do NOT edit files, do NOT run shell commands, and do NOT read `.env`,
`logs/`, `qa-logs/`, credentials, or SillyTavern `data/`.

## Files to review (exact paths)
1. `amdserver/e8/h1/gs-update`
2. `amdserver/e8/s1_gs_update_deploy.sh`
3. `nobility/steward/tests/test_s1.py`
4. Prior review: `docs/audits/steward_s1_r3_claude.md` (Notes A, B, C, E applied; Note D deferred
   to `HANDOFF.md` to avoid altering already-hashed `PLAN.md` v0.9)
5. Criteria: `docs/reviewers/security-architect.md`

## What to verify
1. Confirm Notes A (`install_rc < 0` keeps `installing`), B (`300 s` SIGTERM grace), C (regression
   tests for signal kill, failed second `rpm -qa`, mark recheck, `umask` restore, deploy missing-src
   `check`, `rollback` warning), and E (`_on_signal` kills `dl_unit` only when `dl_started`) are
   cleanly resolved with no regressions.
2. Give a clear verdict (`LGTM`, `LGTM with minor notes`, or `Not ready`).
