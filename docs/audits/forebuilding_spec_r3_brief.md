# Review Brief: Forebuilding Build Spec & Plan (Round 3 — Final Check)

Apply `docs/reviewers/security-architect.md` as a read-only reviewer. Do NOT read `logs/`,
`qa-logs/`, `.env`, credentials, or SillyTavern data.

## Files to read (exact paths)

1. `docs/audits/forebuilding_spec_r2_hermes.md` (Round 2: LGTM with minor notes, Notes 1–3)
2. `castle/forebuilding/SPEC.md` (v0.3)
3. `castle/forebuilding/PLAN.md` (v0.3)

## Review checklist (3 items)

1. **Note 1 (memory budget):** Confirm `max_buffered_body_bytes_total = 134217728` (128 MiB) is
   checked against `Content-Length` before reading the body, keeping memory well inside
   `MemoryMax=512M` (§1.4, §3.1, §5.2).
2. **Note 2 (setgid ownership & drain marker wording):** Confirm §5.1 reflects inherited group
   `forebuilding:gsmon` (`0600`) on `events.jsonl` and `0600` on `/run/forebuilding/drain` with
   "until a successful `reopen` `/health` pass".
3. **Note 3 (changelog hygiene):** Confirm `PLAN.md` v0.3 header accurately lists all Round 1 and
   Round 2 dispositions with no new inconsistencies.

## Output format

Lead with a clear verdict (`LGTM`, `LGTM with minor notes`, or `Not ready — must fix`) and
confirm disposition of Notes 1–3.

