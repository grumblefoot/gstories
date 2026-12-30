# Read-Only Hermes Audit Brief: Steward Cell Spec (v0.2) & Build Plan (v0.1)

Read-only review. Do NOT edit files, do NOT run `ssh`, and do NOT read `.env`, `logs/`,
`qa-logs/`, credentials, or SillyTavern `data/`.

## Files to read
1. `cells/steward/SPEC.md`
2. `cells/steward/PLAN.md`
3. `cells/steward/HANDOFF.md`
4. `amdserver/e8/h1/gs-update`
5. `amdserver/e8/h1/egress.nft`

## 5 focused checks to report
1. **Requirements vs. HANDOFF & Plan consistency:** Are any decided rules or "Settle in the spec"
   items from `cells/steward/HANDOFF.md` missing, contradicted, or underspecified in `SPEC.md` or
   `PLAN.md`?
2. **`gs-update` diff & edge cases (S1):** Compare `SPEC.md` ST-R9/ST-R10 against the current
   `amdserver/e8/h1/gs-update`. Flag any shell scripting, exit-code, locking, atomic-write, or
   `dnf5 needs-restarting` edge cases.
3. **`gsstew` SSH / sudoers / egress boundary (S2):** Check ST-R5–ST-R8 (`25-gsstew.conf`,
   `gsstew-dispatch`, `gs-stop-front`, `gs-svc`, `sudoers.d/gsstew`, `egress.nft` rule 2) for any
   privilege escalation, argument injection, or rollback gaps.
4. **State-file & cooldown logic (S3–S4):** Check ST-R11–ST-R18 (`steward_state.json` `setgid`
   dir, `O_NOFOLLOW`/`fstat` checks, `pull_id`/`acted.json` deduplication, `restarts.json`
   cooldown, split `act.lock`/`update.lock`, and fail-closed `unreviewed` marking).
5. **Checks & contract alignment:** Are `ST-C1`–`ST-C13` and the 8 Watcher contract checklist items
   complete and testable without gaps?

## Output format
- Lead with a verdict (`LGTM`, `LGTM with minor notes`, or `Not ready`).
- List findings by severity (`Blocking`, `Should fix`, `Note`) with exact section/requirement IDs
  and concrete fixes.
- Note what is already solid.

