# Independent D6 Security & Design Review Brief: Steward Cell SPEC v0.7, PLAN v0.6, & Contract Review

You are performing a focused Plan D (D6) security and design review of the Steward cell's
post-alignment updates (`SPEC.md` v0.7 and `PLAN.md` v0.6, updated from the Round 5 clean-LGTM
`SPEC.md` v0.6 / `PLAN.md` v0.5 to incorporate `nobility/steward/ANSWERS.md` and align with
Watcher's `nobility/CONTRACT_state_file.md` v0.7). Follow `.claude/agents/security-architect.md`.

**Read-only review.** Do NOT edit files, do NOT run `ssh amdserver`, and do NOT read `.env`,
`logs/`, `qa-logs/`, credentials, or SillyTavern `data/`.

## Files to review
1. `nobility/steward/SPEC.md` (v0.7)
2. `nobility/steward/PLAN.md` (v0.6)
3. `nobility/steward/ANSWERS.md` (owner decisions & E8 rev 0.13 sign-off)
4. `docs/audits/contract_state_file_0.7_review_steward.md` (Steward's review of Watcher's Contract v0.7)
5. Prior clean LGTM baseline: `docs/audits/steward_spec_0.6_review_claude.md`

## What to check (focused on v0.6/v0.5 → v0.7/v0.6 delta)
1. **Consistency with `ANSWERS.md` and E8 rev 0.13:** Verify all 5 owner decisions and both E8 rev
   0.13 edits are accurately reflected with no leftover stale references (`llm-chat-hauhau`,
   `last-result.json`, `steward_state.json`, `/var/lib/gstories/cell-state`, `timestamp_epoch`,
   `alerts`, `front_door_action`, `rpm-before.txt`, `2700 s`, etc.).
2. **No regressions from Contract v0.7 alignment:**
   - Using UTC ISO-8601 `generated_at` as the pull ID for `acted.json` deduplication (`ST-R14`,
     `ST-R15`): any edge cases with clock skew, same-second writes, or lexicographical comparison?
   - Switching `gs-update` leftover-`installing` handling from auto-promotion to refusing (`76`) and
     leaving `installing` on disk for Interface 3 (`ST-R9`): any gap if `unreviewed` also exists or
     on interrupted install?
   - Switching `gs-update` stdout to single uppercase words (`OK_INSTALLED`, etc., `ST-R10`) paired
     with unique exit codes (`0`/`64`/`75`–`80`) and adding `/run/gs-update.running` + post-install
     `systemctl restart gsmon-hash.service && systemctl restart gsmon-status.service`: any failure
     mode (e.g. `set -e` if `gsmon-hash` fails or doesn't exist yet in S1, or `running` cleanup)?
   - `unit_actions` schema alignment (`"llm-chat"`, excluding `"spm-postgres"` and `"stfront": "stop"`).
3. **Internal consistency between `SPEC.md` v0.7, `PLAN.md` v0.6, and `contract_state_file_0.7_review_steward.md`:**
   Are any checks (`ST-C1`–`ST-C15`), S1–S4 steps, or rollbacks out of sync with the v0.7 edits?

## Required output format
1. **Verdict** at the top: `LGTM`, `LGTM with minor notes`, or `Not ready`.
2. **Findings** (if any): Severity (`Blocking` / `Should fix` / `Note`), weakness, failure mode, and
   exact fix.
3. **Verified vs. inferred** (noting if shell `sha256sum` is unavailable in `--safe-mode`).
