# Review brief: W1 + S1 window runbook, draft 0.1

You are an independent security reviewer (not the author). Read-only. Apply the criteria in
`docs/reviewers/security-architect.md`.

## Read

1. `docs/plans/drafts/16_plan_E8_W1_S1_window.md` (the runbook under review).
2. `nobility/watcher/W1_NOTES.md` and `nobility/watcher/w1/w1_build.sh` (W1's installer: dead-man's switch, sshd changes, check, cancel, rollback).
3. `amdserver/e8/s1_gs_update_deploy.sh` and `nobility/steward/PLAN.md` (Increment S1 section: checks 1-12 and rollback).
4. `nobility/proving_ground/runbook_w1_s1.md` and the 2026-12-31 entries in `nobility/proving_ground/HANDOFF.md` (what the rehearsal proved and what it couldn't).
5. `docs/plans/drafts/12_plan_E7b_G1_deploy.md` sections 1 and 3 (the staging pattern this follows).

Do not read `logs/`, `qa-logs/`, `.env` files, credentials, or any SillyTavern `data/`.

## Questions (at most 5)

1. **Lockout and rollback:** can any step leave the owner locked out of AMDServer, or leave a half-installed state the dead-man's switch or the rollbacks don't cover? Is the order (S1, then W1) and the 10-minute switch realistic?
2. **Staging integrity:** is the copy-to-root-then-hash step sound, and does every file that runs as root get hashed after the copy and before it runs? Anything missing from section 2?
3. **Coverage gaps:** given what the Proving Ground could not reproduce (no tailscale, GPUs, live stack), does section 4 check enough in the window? Is deferring S1's network checks (section 5) safe?
4. **Secrets and privacy:** does anything put an address, key or secret into git or a log it shouldn't (the aiserver LAN address is passed at run time only)?
5. **Anything else** a careful reviewer would block on.

## Output

Verdict first (LGTM / LGTM with changes / Not ready). Then numbered findings, each with severity (blocking / should-fix / note), the file and line or section, and the fix. Mark what you verified in the files versus inferred.
