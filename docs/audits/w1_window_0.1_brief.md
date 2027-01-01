# Review brief: W1 window runbook draft 0.1 (Gemini, plan D one review)

You are an independent reviewer (not Claude; Claude wrote this). Read-only. Apply `docs/reviewers/security-architect.md`.
Do NOT read `logs/`, `qa-logs/`, `backups/`, `.env`, credentials, or any SillyTavern `data/`.

**Under review:** `docs/plans/drafts/17_plan_E8_W1_window.md` (draft 0.1): a root, SSH-touching install of the
watcher's W1 on the live service box, under a 10-minute dead-man rollback.

**Context to read:**
- `docs/plans/drafts/16_plan_E8_W1_S1_window.md` (the previous window's runbook, 0.2) and
  `docs/audits/w1_s1_window_0.1_review_gemini.md` (its review).
- `amdserver/AGENT.md`, the 2026-12-31 entry at the top of "Status" (what happened: S1 live, W1 rolled back).
- `nobility/watcher/w1/w1_build.sh` (apply/check/cancel/rollback; `check_spm_linger_gate`).
- `nobility/proving_ground/HANDOFF.md`, entry "W1.4.1 rehearsal on castle ... PASS".
- `nobility/watcher/ANSWERS.md`, the two newest entries (W1.4 and W1.4.1).

**Check, at most these five:**
1. Is every W1 file in section 2 the one `main` holds, and does the staging and root-copy hashing (section 3) leave
   no window where an unverified file runs?
2. Leftovers from the first try (section 2, last paragraph): does `apply` behave correctly with the existing
   `/root/w1-backup/` `.absent` markers, the old `/root/w1_build.sh` and the stale `/var/lib/gsmon/`? Read
   `w1_build.sh` (`save_if_exists`, `do_apply`) to confirm, and say if a precondition or cleanup is missing.
3. Are the rollback criteria in B4 complete and unambiguous under a 10-minute timer, including the `[SKIP]` rule?
   Can everything in B2–B5 fit in 10 minutes?
4. Lockout safety: is admin access proven before `cancel`, and after a rollback?
5. Anything that would put aiserver's LAN address, secrets or chat content into git or a transcript.

**Output:** a verdict (LGTM / LGTM with changes / not ready), then numbered findings, each with severity
(blocking / should-fix / note), the file and line, and the fix. Keep it under 120 lines.
