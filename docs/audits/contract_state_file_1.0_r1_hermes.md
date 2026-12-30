Review complete. Report below.

## Verdict: LGTM — the v1.0 freeze pass is fit for the owner's hash check and freeze.

No blockers, no required changes found in the three files. Two cosmetic notes only (below). Caveat up front: this cell has file-read tools but no shell, so I could **not independently run `sha256sum`** on the commit-`2b52b068` artifacts quoted in the brief; everything verified here is textual cross-checking. The owner's independent hash check remains the gate that binds content to those hashes, exactly as SPEC §8 "Still open" item 1 anticipates.

### Item 1 — Freeze-pass completeness (`nobility/CONTRACT_state_file.md`): verified

- Header is "Version 1.0 (freeze pass)" (`CONTRACT_state_file.md:3`), naming the full review chain (0.8 royal, 0.9 r1–r4, r5 hermes) and steward fit at `3a4cbb27`.
- N1 marked decided in two places: the restart rule itself (`:187-189`, "owner-approved 2026-12-30") and the Freeze record (`:591`) — wording matches the ANSWERS.md approval verbatim in substance (single enabled `llm-chat@*`, refuse if not exactly one).
- Steward fit `3a4cbb27` locked in at `:142-146` (read-validity of close+restart), `:200` (re-stop idempotency), `:210` (spm-proxy suppression), and the Freeze record `:592` covering all interfaces, N1, N5/N6/N7, R2-2, R3 Note 5.
- grep for `pending`, `DRAFT`, `Status before freeze`: zero hits. The only `draft`-substring matches are the `docs/plans/drafts/...` filenames of governing documents (`:10-12`). Round 5's notes are absorbed inline (e.g. `R5 Note 1` in §4.2 removal rule `:540`, `R5 Note 2` in §3.2 marker-rejection `:455`) with no leftover pending section.
- The five referenced review artifacts exist in `docs/audits/` (0.8_claude, 0.9_r1–r4_claude, 0.9_r5_hermes).

### Item 2 — Golden examples (`nobility/CONTRACT_state_file_examples.json`): verified

20 `state_json_cases` (8 valid / 12 invalid) + 7 `file_predicate_cases` (1 valid / 6 invalid). Every case named in the brief is present and matches the contract:

- `valid_close_with_restart_ignored_by_steward` (`:126-143`): `accepted: true`, non-null `source_status_at`, close + `llm-chat:"stop"` + `sillytavern:"restart"`, with `expected_steward_behavior` honour-close-and-stop / ignore-restart — matches the contract's defense-in-depth parenthetical at `:141-146`, and its note correctly states the *watcher* never emits restart while close (distinct from read-validity). Correct.
- `invalid_stfront_stop` and `invalid_spm_postgres_unit`: both `accepted: false`, matching M1 (`CONTRACT:174-180`).
- Reason/door mismatches: both directions (`normal`+non-null reason, `close`+null reason) plus unknown enum `custom_reason`; contract enum at `:101-109` uses only the 9 fixed values, all respected in the valid cases (`bucket_p_mismatch`, `stfront_s_mismatch`, `status_schema_invalid`).
- N4 violations: all four present — null-source/non-null-boot, null-source/gate-clear, null-source/unreviewed-false, and `"restart"` with `source_status_at: null`; plus the `source_status_at > generated_at + 60` skew case (+61 s). Valid null-source cases (`:92-124`) satisfy the N4 conjuncts exactly, including the failed-pull latch-preservation shape from precedence rule 4 (`CONTRACT:150-153`).
- File predicates: `0644`, `st_nlink: 2`, wrong `gid`, 4097 bytes, age 2401 s, skew −61 s all rejected; the single valid case (`0640`, nlink 1, `gs-watch:gs-steward`, 280 B, 10 s) matches the S6 predicate at `CONTRACT:30-34, 68-71`. Boundary discipline is good: all invalid cases sit one unit past the limit (4097/2401/61), leaving the `<=` boundaries legal per contract wording.
- `valid_restart_required_unit` (`stfront`+`sillytavern` restart with `gate: blocked`, non-null source) is legal: precedence rule 1's zero-restart conditions don't apply, and `stfront` carries `restart` only. No contradiction.
- Note: `version: true` rejected via the "integers MUST NOT be booleans" rule (`CONTRACT:17`); `extra: 1` via no-unknown-keys. `contract_version: "1.0"` in the fixture matches the contract header.

### Item 3 — SPEC v0.11 & Round 5 Note 1: verified

- Header: "Version 0.11 (v1.0 freeze pass) … aligned with Contract v1.0" (`SPEC.md:3-5`); changelog `0.11` (`:803-807`) lists exactly the three freeze-pass deltas.
- W-R8 liveness fallback present as required (`SPEC.md:270-278`): 10-minute timer queues `pull_missed` under the H2 flock, delivers the queue itself within the 5 s budget, and "if its `flock` wait times out or queue save fails, it still tries to deliver `pull_missed` from memory", never writing `latches.json`/`state.json`. Reinforced at `:575-578` (generic in-memory alert fallback + baselines held until `latches.json` saves) and proven by W-C3 (`:720`, phone delivery with the pull timer disabled).
- §8: N1 recorded as decided item 8 (`SPEC.md:778-779`); "Still open" is exactly the owner freeze step plus the three already-tracked code-increment gaps (unknown-key parser, `llm-chat@*` discovery alignment, `lstat` fail-closed) — consistent with ANSWERS deferring N3/W1.1 gaps.

### Item 4 — Consistency across the three files

Cross-checked with no contradictions found: the 6 allowed `unit_actions` keys and excluded set (SPEC `:594-598` vs Contract `:171-177`); zero-restart precedence conditions (SPEC `:599-605` vs Contract `:138-160`); `state.json` write path — validate → `fchmod 0640` → `fstat` gid check → rename-before-export (SPEC `:579-614` vs Contract `:53-68`); S6 read predicate and 4096/2400/60 limits (Contract `:30-34, 73-81` vs fixture); hand-close `gs-stop-front` + `required_units` side effect (SPEC `:605-609` vs Contract `:161-167`); ANSWERS top-2 entries (steward fit incl. the (e) validity ruling, N1 approval, freeze-pass checklist) are all reflected in the artifacts.

### Non-blocking notes (no change required for freeze)

1. Cosmetic: SPEC §8 heading reads "Owner decisions (2026-12-29)" while item 8 (N1) and item 7 are dated 2026-12-30. The entries carry their own correct dates; harmless.
2. Structural, accepted-as-designed: `valid_restart_required_unit` and the close+restart case exercise the *validator*, so fields the validator can't see (`front_closed`, `required_units`, heat trip) are outside the payload — the contract keeps those as watcher-emission and steward-local rules. Worth remembering when W7/S4 implement the fixture: passing these 27 vectors proves schema acceptance only, not emission legality.

What I verified vs. believe: all of the above is verified from the file text (paths/lines cited). What I believe from experience, not verified here: that the 27 vectors are mechanically check-friendly as written (they look like a clean table-driven fixture); and the hash binding itself is deferred to the owner's `sha256sum` gate by design.
