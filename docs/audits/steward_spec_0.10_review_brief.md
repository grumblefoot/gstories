# Focused Review Brief: Steward SPEC v0.10 & PLAN v0.9 (Round 1)

You are performing a focused, read-only review of the four Contract v0.9 alignment changes folded
into `nobility/steward/SPEC.md` (v0.10) and `nobility/steward/PLAN.md` (v0.9). Apply the security
review criteria in `docs/reviewers/security-architect.md`.

**Read-only review.** Do NOT edit files, do NOT run shell commands, and do NOT read `.env`,
`logs/`, `qa-logs/`, credentials, or SillyTavern `data/`.

## Files to review (exact paths)
1. `nobility/steward/SPEC.md` (v0.10)
2. `nobility/steward/PLAN.md` (v0.9)
3. `nobility/steward/ANSWERS.md` (top two entries: Owner N1 and the four alignment items)
4. `docs/reviewers/security-architect.md` (review criteria)

## Five items to verify
1. **Owner N1 (`llm-chat@*` resolution):** Verify `SPEC.md` (ST-R6, ST-R7, ST-R10, ST-C4, §8) and
   `PLAN.md` (S1, S2) consistently specify: `stop llm-chat` stops all loaded `llm-chat@*.service`,
   `restart llm-chat` restarts ONLY the single enabled `llm-chat@*.service` (refusing if != 1
   enabled, never guessing `hauhau`), and `gs-update`'s `(deleted)` scan uses the active/enabled
   `llm-chat@*` rule with N3 caps (`cgroup.procs`, `/usr/` + ` (deleted)`, byte/time caps).
2. **S6 read predicate & N4 cross-field checks (plus R3 Note 5):** Verify `SPEC.md` (ST-R13, ST-C10)
   and `PLAN.md` (S4) enforce exact `gid == gs-steward`, `(st_mode & 0o7777) == 0o640`,
   `st_nlink == 1`, all three N4 `source_status_at` cross-field invariants, strict rejection of
   `"stfront": "stop"`, and containment-safe handling of combined `front_door == "close"` +
   `"restart"` when `source_status_at` is non-null.
3. **N-f / N5 `spm-proxy` restart suppression:** Verify `SPEC.md` (ST-R15, ST-C12) and `PLAN.md`
   (S4) proactively suppress `spm-proxy` restarts (0 SSH calls, budget untouched) when `spm-engine`
   has a latched `"stop"` or is at its 24 h restart limit.
4. **N6 `steward_armed_at` in S4:** Verify `SPEC.md` (§7) and `PLAN.md` (S4) set `steward_armed_at`
   in `/etc/gs-watch/config.json` on S4 `apply`/`check` and reset it to `null` on
   `disarm`/`rollback`.
5. **Consistency & regressions:** Verify zero leftover stale `llm-chat@hauhau` / `0o027` /
   `.claude/agents/security-architect.md` / pending-E8-edit contradictions across `SPEC.md` and
   `PLAN.md`, and give a clear verdict (`LGTM`, `LGTM with minor notes`, or `Not ready`).
