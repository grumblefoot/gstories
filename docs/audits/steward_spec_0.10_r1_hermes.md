All four review files read; stale-term scans run against SPEC.md and PLAN.md. Review report follows (delivered in chat — read-only mandate, no files written).

# Verdict: LGTM with minor notes

All four Contract v0.9 alignment items are correctly and consistently folded into SPEC v0.10 and PLAN v0.9. No blocking findings. Two cosmetic/minor notes below.

## Item 1 — Owner N1 `llm-chat@*` resolution: PASS

Verified in-file:
- **ST-R6** (SPEC.md:165-166): table targets "all loaded `llm-chat@*.service`" for stop, "single enabled `llm-chat@*.service`" for restart; slugs `[a-z0-9-]`, `llm-chat` model-agnostic slug.
- **ST-R7** (SPEC.md:198-209): stop enumerates loaded units via `list-units --all` (zero loaded → `result=ok state=inactive`, exit 0); restart enumerates enabled via `list-unit-files --state=enabled`, strict name validation `^llm-chat@[A-Za-z0-9._-]+\.service$`, count != 1 → exit `83` `result=failed state=unknown`, journal reason, "never guessing `hauhau`".
- **ST-R10** (SPEC.md:343-353): stack scan uses active-ranked-then-lexicographic `llm-chat@*` instance, else single enabled per Contract §1.3/§2.3, with all three N3 caps: PIDs strictly from `cgroup.procs`, `/usr/`-prefixed + ` (deleted)`-suffixed lines only, per-file byte + total wall-clock caps.
- **ST-C4** (SPEC.md:544) and **§8 Decision 1** (SPEC.md:621) both state stop-all-loaded / restart-single-enabled / refuse-if-≠1 / never `hauhau`.
- **PLAN S1** (PLAN.md:61-67) and **S2** (PLAN.md:150-157, check 4 at 196-199) mirror this exactly, including the N3 caps and exit `83`.

Exit-code grammar is consistent: the ≠1 refusal rides the existing `result=failed state=<word>` / `83` row of the ST-R7 table (SPEC.md:235), so no orphan code.

## Item 2 — S6 predicate, N4 cross-field, R3 Note 5: PASS

- **ST-R13** (SPEC.md:400-401): `fstat` checks `S_ISREG`, `st_nlink == 1`, `uid == gs-watch`, `gid == gs-steward`, `(st_mode & 0o7777) == 0o640` — exact match to the brief.
- N4 invariants all three present (SPEC.md:410-414): non-null iff `boot_id` non-null; `source_status_at <= generated_at + 60` when non-null; `null` ⇒ `blocked` + `unreviewed_on_castle == true` + zero `"restart"` entries. `"stfront": "stop"` rejected in the schema parse (SPEC.md:404).
- R3 Note 5 containment (SPEC.md:416-420): combined `close` + `"restart"` accepted; `front_door` and `"stop"` honoured, `"restart"` ignored — and this composes correctly with ST-R14/ST-R16, which already skip restarts during `close`.
- **ST-C10** (SPEC.md:550) enumerates wrong-`gid`, each non-0640 mode (0660/0644/0600), `st_nlink > 1`, all three N4 violations, and `"stfront": "stop"`.
- **PLAN S4** (PLAN.md:309-312, tests at 324-326) carries the identical predicate, N4 checks, and R3 Note 5 handling.

## Item 3 — N-f/N5 `spm-proxy` suppression: PASS

- **ST-R15** (SPEC.md:457-460): skip without SSH invocation and without consuming `spm-proxy` budget while `unit_actions["spm-engine"] == "stop"` OR `spm-engine` is at its 24 h limit in `restarts.json`.
- **ST-C12** (SPEC.md:552): asserts "0 SSH calls and budget untouched" for both suppression triggers, plus the independent wrapper-level `79` `refused_dependency` refund as defense in depth.
- **PLAN S4** (PLAN.md:316-317, 329-330) mirrors both triggers in implementation and tests.

The layered design is sound: gs-steward suppression (budget-preserving) + castle wrapper refusal-with-refund catches a missed suppression.

## Item 4 — N6 `steward_armed_at`: PASS

- **SPEC §7** S4 row (SPEC.md:607): apply sets `steward_armed_at` in `/etc/gs-watch/config.json`; disarm/rollback reset to `null`.
- **PLAN S4** (PLAN.md:334-337): `gs_steward_s4.sh apply` sets current UTC per Contract §2.4 N6, `check` verifies valid non-future timestamp, `disarm`/`rollback` reset to `null`; live check 5 (PLAN.md:380-381) and both rollback paths (PLAN.md:386, 390) confirm.
- Written by the owner's root-route script, not the `gs-steward` daemon — consistent with ST-R4 (no extra credentials) and ST-C9.

## Item 5 — Consistency & regressions: PASS with 2 notes

Grep results: **zero** stale `llm-chat@hauhau` rules (every `hauhau` hit is the negative clause "never guessing `hauhau`"), **zero** `0o027`, **zero** `.claude/agents/...` references (both docs cite `docs/reviewers/security-architect.md`), **zero** live pending-E8 claims (SPEC.md:288, 575 and PLAN.md:177, 345 all state E8 rev 0.13/0.14 done; the only "pending E8" text is inside the historical 0.9 changelog entry, which is proper). ANSWERS top-two entries match what SPEC/PLAN claim (four items folded, N1 approved, freeze pending). Internal arithmetic checks: 13 job tokens = 1 + 12, ST-R17 timeout budget 60+5×60+150+60 = 570 < 600, 1 + 5×2 stop/restart slugs + `update`/`stop-front`/`restart-stfront` = 13 keys.

Minor notes (non-blocking, either is fine to defer):

1. **SPEC.md:63 (§2 item 5) is one version stale in spirit:** it says the contract is "pending v0.8 reconciliation and owner freeze as v1.0." The v0.8 reconciliation already happened (royal review → v0.9, steward `FITS` per ANSWERS and PLAN.md:400-404). Should read "pending owner freeze as v1.0." Cosmetic; the pending-freeze status is stated correctly everywhere else.
2. **Belief (from experience, not a spec defect):** the ≠1-enabled `restart llm-chat` refusal exits `83` (`result=failed`), so per Decision 2's refund rule (only `77`/`78`/`79` refund) it *consumes* the unit's 24 h budget even though no restart was attempted — e.g. a misconfigured box with two enabled profiles would burn budget on every retried request. This is faithful to the owner-approved refund list, so I raise it as an operational observation for the owner, not a change request.

Everything else I verified from file text; I did not (cannot) verify Contract §1.3/§2.4 wording itself, which is outside this brief's file list and lives on the watcher branch until freeze.

Blocked/pending outside this review's scope: owner freeze of Contract v1.0 with golden `state.json` fixtures (referenced as the test oracle in ST-C10 / PLAN check lists), then owner hash check and S1 go.
