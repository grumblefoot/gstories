# D6 review: `CONTRACT_state_file.md` v0.8 and watcher `SPEC.md` v0.9, Claude

Reviewer: Claude security-architect subagent, run by the royal chat, 2026-12-30. This is a read-only text review of the two drafts on `main` (`8535b27`). I compared them with v0.7 / v0.8 at `39d0818` (`cells/` paths), the steward's v0.7 review (`steward_spec_and_handoff:docs/audits/contract_state_file_0.7_review_steward.md`), steward `SPEC.md` v0.9 (same branch), `nobility/steward/ANSWERS.md`, `nobility/watcher/ANSWERS.md`, E8 rev 0.13 and the merged W1.1 code.

Royal note: the royal chat checked S1 (the `update_gate` row lists only `drop_service`/`kernel_mcast` as non-blocking) and S5(a) (§1.3 "Values", at-limit `gs-stop` for any unit) against the text. Both confirmed.

## 1. Hash check

- `nobility/CONTRACT_state_file.md` `095b76703bfb13f9aac6c4d234798ea12faddb6436a5d44edc8d73a8e7455786`: **matches** (working copy and `HEAD`).
- `nobility/watcher/SPEC.md` `76da31727a4b36d9ea6f2d8a649f646ab0a089f5d24ec5a18f7929b84d988f9a`: **matches** (working copy and `HEAD`).
- W1.1 code used for question 3:
  - `gsmon-status` `15504bf9…6b09`
  - `gsmon-dump` `1336fc69…0978`

  Both match `nobility/watcher/HANDOFF.md`. All 37 W1 tests pass (run without writing caches).

## 2. Verdict: **LGTM with changes**

There are no blockers. M1–M8 are all addressed, and M2, M5, M6 and M8 are fully correct. Seven should-fix items need a text change before the freeze. Most of them come from the new M3/M7 behaviour: a containment failure the owner cannot see, an alert that switches the update gate on and off, and a hand stop that the automation undoes. All seven are edits to the text, not redesigns. After them: a short re-review of the diff, the steward's confirmation, then the owner's v1.0 freeze.

## 3. M1–M8 disposition

| Item | Status | Where |
|---|---|---|
| M1 | Resolved | Contract §1.3 keys and values (l.131–151), reason `stfront_s_mismatch` (l.89), Bucket-S latch exception (l.108–112). SPEC W-R10 `s_spm`/`s_stfront` rows (l.410–412), W-R15 item 2 (l.514–518). |
| M2 | Resolved | Contract §1.1 (l.46–51), SPEC W-R15 (l.505–506). See S6 for the stronger form. |
| M3 | Resolved, with gaps | Interface 2 `front_closed` row (l.194), precedence rule 3 (l.119), §4.3 note (l.456–460), W1.1 emits `front_closed` and falls back to `true`. Gaps: no ordering for reopening and no Interface 3 step (S3); no alert when the mark write fails (S2). |
| M4 | Resolved, one inconsistency | §2.3 (l.269–270). The command and the dnf5 behaviour agree with the local `dnf5-needs-restarting(8)` page. The hard-coded `llm-chat@hauhau` conflicts with §1.3's "active chat unit" (S5). |
| M5 | Resolved | §2.5 table (l.297–308) equals the steward's ST-R10. §2.2 step 3 now exits `77`. |
| M6 | Resolved | §2.1 lock row (l.188), §2.2 step 1 (l.203–207), §3.2 step 1 (l.329–332). |
| M7 | Resolved, with defects | E8 rev 0.13 cited; 24 h stop-at-limit (l.149–151); steward mark path confirmed (l.374–375); alerts (l.280–283, SPEC l.310–313). The overdue alert as written switches the update gate on and off (S1). The at-limit stop wording doesn't exclude `stfront` (S5). |
| M8 | Resolved | (a) l.233–238; (b) §2.2 step 1 and §3.2; (c) `source_status_at` (l.71). See N4 for checks across fields. |

## 4. Findings

**S1 (should-fix): `steward_update_overdue` blocks the gate it depends on, and its trigger is not defined well enough.** Contract §2.4 (l.280–281), SPEC W-R8 (l.310–312), contract §1.3 `update_gate` row (l.73).

The problem:
- `update_gate` is `"clear"` only with "zero blocking alerts". Only `drop_service` and `kernel_mcast` are listed as non-blocking, so this alert blocks by default.
- That makes it switch on and off: gate clear → alert opens → gate blocked → condition ("while clear") false → alert resolves → gate clear. That is an ALERT/RESOLVED pair every 15 minutes, the fatigue the ntfy rules exist to prevent. The gate is also blocked roughly half the time.

Further gaps:
- After a 10-day block by an unrelated alert, the alert fires as soon as the gate clears on a weekday, although the steward did nothing wrong.
- "Once S4 is active" has no mechanism.
- A null `run_finished_at` (fresh box) is not covered.
- The contract says "`last-run.json` not updated" while the SPEC uses `update.run_finished_at`.

Fix:
- List the alert as non-blocking, next to `drop_service`/`kernel_mcast`.
- Define it once, in both documents: arm it with a root-owned `steward_armed_at` in `/etc/gs-watch/config.json`.
- Fire when `max(run_finished_at, steward_armed_at)` is more than 8 days before `status.generated_at`, and the gate has been `"clear"` without a break for at least 7 days. Keep `gate_clear_since` in `data/`; this guarantees one Sunday window passed with the gate clear. A null `run_finished_at` counts as old.

This alert is also the only way the owner learns of a stuck aiserver-side `/var/lib/gs-steward/unreviewed`, which the watcher cannot see. The alert's runbook line should say so.

Cost: text, plus about 10 lines in W7.

**S2 (should-fix): the steward has no alert channel, and only one of three containment failures is visible.** Contract §2.4 (l.280–283), SPEC W-R8.

- The steward holds no ntfy token (ST-R4), and its strict reader drops all actions on any schema or permission slip (ST-C10). `containment_stfront_still_up` covers one case.
- Silent case 1: a Bucket-S `unit_actions[u] = "stop"` that never takes effect, for example because the steward can't read `state.json` after the setgid bit is lost, or `gs-svc` returns `83`. A compromised service unit keeps running and nobody is told.
- Silent case 2: `gs-stop-front` stops `stfront` but returns `mark=failed`, for example on a full disk. Nobody is told, and the next reboot reopens the front door, because there is no mark for `AssertPathExists=!` to see.

Fix: add two watcher alerts from data already in `status.json`:
- `containment_unit_still_up unit=<key>`: a `"stop"` was emitted and `units[key].active ∈ {active, activating, reloading, deactivating}` on the first fresh pull whose `status.generated_at` is more than 60 s after the emit time.
- `containment_mark_missing`: `front_door == "close"` latched and `front_closed == false` on that same pull.

Also widen `containment_stfront_still_up` from `== "active"` to that same set: a crash-looping or still-starting `stfront` shows `activating`. Define "one pull after" by `status.generated_at`, as above.

Cost: a few lines in W7, no new access.

**S3 (should-fix): reopening the front door has no order and no procedure.** Contract §4.3 (l.456–460), Interface 3 §3.2.

- If the owner removes `/var/lib/gs-front/closed` before gs-watch has processed `unlatch.json` and the steward has seen `front_door == "normal"`, the steward does what ST-R14 requires: it calls `gs-stop-front` for each new `generated_at` while the door is `"close"`. That rewrites the mark and stops `stfront` again. This fails safe, but it will confuse the owner mid-incident.
- Interface 3 also has no step for the mark, although M3 asked for one.

Fix: state the order in §4.3:
1. Write `unlatch.json`.
2. Wait until `/var/lib/gs-cells/export/latest_status.json` shows no `fd:*` latch.
3. Remove the mark as root on AMDServer.
4. Start `stfront`, or wait for two pulls.

Add the step to `gs-run refresh-castle-mark` (or a separate `reopen-front`) for B1 steps 4–5, and to the root route until then. Logging is numbers-only.

Cost: text now, one more owner command later.

**S4 (should-fix): an owner's hand stop is undone by the automation.** Contract §1.3 rule 5 (l.124–129), SPEC W-R15 item 3.

- Scenario: during an incident the owner runs `systemctl stop stfront` (or `sillytavern`).
- Two pulls later (about 30 min) the watcher asks for `"restart"`, and the steward restarts the unit, reopening a front door the owner closed by hand.
- A hold only lasts 4 h. Rule 5 restarts any listed unit, not just the required ones.

Fix:
- Emit `"restart"` only for units in `required_units`; the config concept already exists in W-R5.
- Document the owner's hand-close in the contract: run `/usr/local/sbin/gs-stop-front` as root. It writes the persistent mark, and the watcher then suppresses `stfront` restarts.
- For other units: a hold, or remove the unit from `required_units`.

Cost: one rule and one runbook sentence.

**S5 (should-fix): two places where the contract contradicts the steward or itself.**

- (a) §1.3 "Values" (l.149–151) says the steward calls `gs-stop` at the limit for any unit. But `gs-svc` refuses `stop stfront` (exit `64`, ST-R7), and ST-R15 excludes `stfront`. Add: "except `stfront`: at the limit, no action; the required-unit alert covers it." Otherwise an implementer may send a crash-looping `stfront` through `gs-stop-front` and write a persistent closed mark nobody asked for.
- (b) §2.3 (l.270) hard-codes `llm-chat@hauhau`. §1.3 (l.142–143) says the wrapper maps `llm-chat` to "the active chat unit". W1.1 finds the active `llm-chat@*` and falls back to `hauhau` (`gsmon-status` l.486–520). Steward ST-R6 hard-codes `llm-chat@hauhau.service`.
  - After `llm-switch.sh` to another model, a crash means the steward restarts the wrong model.
  - The `(deleted)` scan also misses the running instance, so `reboot_or_restart_waiting` is wrongly false.
  - Pick one rule for all three places: either fixed `hauhau`, with "`llm-switch.sh` changes all three together", or discovery of the active instance everywhere.

**S6 (should-fix): the contract should state the exact read predicate, not a weaker one.** "Safe reads" (l.25–27), §1.1.

- The contract only forbids group- or world-writable files. The steward (ST-R13) also rejects world-readable files and requires `st_nlink == 1`.
- That gap is exactly how M2 arose.

Fix:
- Reader: `uid == gs-watch`, `gid == gs-steward`, `(mode & 0o7777) == 0o640`, `st_nlink == 1`, `O_CLOEXEC`.
- Writer: `fchmod(fd, 0o640)` before the rename, then `fstat` to verify `st_gid == gs-steward`. Setgid inheritance fails silently if someone `chmod`s the directory. If the check fails, raise `state_file_perm_bad`.

Cost: text, plus one W7 check.

**S7 (should-fix): SPEC §5 has no checks for the v0.9 requirements.** SPEC l.632–645.

Add checks to W-C2 and W-C9:
- `front_closed == true` suppresses `stfront` restart;
- `s_stfront` mismatch gives `close` with `stfront_s_mismatch` and never `"stfront":"stop"`;
- `spm-postgres` never appears in `unit_actions`;
- `steward_update_overdue` neither blocks the gate nor flaps, and fires on null;
- the S2 alerts fire;
- W-C9 reads `state.json` with the **steward's validator**, not a plain `open`, so a `0644` file fails the check.

## 5. Notes

- **N1:** Post-install hash sync (l.233) no longer says for which results. v0.7 and steward ST-R9 say `ok_installed`/`failed_install`. Align them; running it after `ok_none` is harmless.
- **N2:** Interface 3 step 1 and the add-user flow in W-R10 (l.409) correctly keep `restart gsmon-hash && restart gsmon-status`: the refresh must stop if hashing fails. Say so explicitly, so nobody "harmonises" them with §2.2's independent restarts. Measure whether `timeout 120` covers W4 hashing of `/opt` trees, and record it in SPEC §9. A timeout only leaves `status.json` with older hashes, which during `unreviewed` gives `update_drift` alerts only.
- **N3:** `/proc/<pid>/maps` scan (§2.3):
  - Take PIDs from each unit's `cgroup.procs`, never from process names.
  - Cap bytes per maps file and total time.
  - Count only lines whose path starts with `/usr/` and ends with ` (deleted)`.

  The impact is low: a taken-over service account can only push the count up.
- **N4:** `source_status_at` cross-field rules:
  - non-null exactly when `boot_id` is non-null;
  - `<= generated_at + 60`;
  - when null: gate blocked, `unreviewed_on_castle` true, no `"restart"`.

  The steward should reject violations. ST-R15's 180 s check compares AMDServer's clock with aiserver's; the `|offset_ms| > 1000` alert bounds that, which is adequate.
- **N5:** The `front_door` row (l.75) defines `"close"` by "host-level trigger (seed 2d)", and `s_stfront` is a Bucket-S item. Add "or an `s_stfront` mismatch".
- **N6:** This predates v0.8: `refused_egress_inactive` and `failed_*` rewrite `last-run.json` with `needs_reboot=false`, wiping an unhandled "reboot waiting" from the prior run. Either carry the flag forward or accept it; this is about operations, not security.
- **N7:** SPEC housekeeping:
  - The W-R5 sentence "adds this field when W1 review fixes land or in W2/S2" (l.211–212) is out of date: W1.1 already emits `front_closed`.
  - The 0.9 changelog leaves out the 5→10-minute dead-man (W-R2 l.115; matches W1.1 `w1_build.sh` l.283 and the royal ANSWERS) and the always-present `gatehouse-*` `not-found` keys (matches `gsmon-status` l.155–157).
- **N8:** Exit codes `77`/`78`/`79` mean different things for `gs-update` and `gs-svc`. Add one line to §2.5 saying the steward's refund rule applies to `gs-svc` only.
- **N9:** Freeze a small set of golden `state.json` examples with v1.0, valid and invalid: `"stfront":"stop"`, `spm-postgres`, reason/door mismatch, `0644`. Both W7 and the steward test against it, and W7 checks each file against it before the rename. A strict reader drops a `"close"` on any schema slip, so the writer must never produce one. The repo already has a model for this: `gatehouse/contract/examples.json`.
- **N10:** With `spm-postgres` left to the owner, an `s_spm` mismatch leaves Postgres running under the possibly taken-over `spm` account. This is the owner's decision. The `s_spm` alert runbook should include stopping it by hand.

## 6. Question 2: new problems at trust boundaries

I found no path where a lower-privilege process can steer a root action:
- `osmon` cannot write `state.json`, the control files or `/var/lib/gs-front`.
- AMDServer service accounts influence only unit states (self-DoS, limited to 1 restart per 24 h, then a stop) and a count of `(deleted)` mappings.
- `/var/lib/gs-front/closed` is only tested for existence (`lexists`), never parsed.

The lock change (M6) closes the earlier read-only-`flock` DoS. Replay is covered by `generated_at` and `issued_at`. Atomic writes and size caps are unchanged and sound. The real weakness is what "fail closed" means for containment: a rejected file means no close. S2 and N9 are the second and third layers for that.

## 7. Question 3: consistency

SPEC v0.9 matches contract v0.8 apart from S1, S5(b) and N7. W1.1 matches both:
- `front_closed` is present and falls back to `true` on error.
- `update.*` follows Interface 2: a malformed `last-run.json` gives `unreviewed=true` and `last_result=null`; `lexists` is used for the marks.
- The result enum is identical.
- The `gatehouse-*` keys are always emitted.
- The dead-man is 10 minutes.

One small gap: W1.1's `last-run.json` parser does not reject unknown keys, which the contract's strict-JSON rule requires. The file is root-written, so the risk is low; fold it into the next watcher increment.

## 8. Question 4: ready to freeze as v1.0?

Not yet. Freeze after S1–S7, which are text edits (about an hour), a re-review of the diff, and the steward's confirmation. S1, S2 and S4 matter most. M2, M5, M6 and M8, the mark/lock ordering and the blast-radius statement are good enough; don't spend more effort there.

## 9. Verified vs. believed

**Verified:**
- The two hashes.
- The v0.7→v0.8 and v0.8→v0.9 diffs (`git diff 39d0818`).
- The steward's M1–M8 text and steward SPEC v0.9 (ST-R6, R7, R9, R10, R13–R17, ST-C7, ST-C10).
- The W1.1 code lines cited above, and the 37 passing tests.
- The dnf5 behaviour, on aiserver (`dnf5-5.4.10.0`, `dnf5-needs-restarting(8)`): `-r` has no effect; exit `1` when a reboot or service restart is recommended; core-package service warnings go to stderr.

**Believed from experience, not run:**
- That `-C` with `--repo=fedora --repo=updates` makes no network requests (the steward reports testing it on Fedora 45).
- That W4 hashing may need more than 120 s.
- That the gate flapping in S1 happens as described (follows from the contract's definitions; not executed).
