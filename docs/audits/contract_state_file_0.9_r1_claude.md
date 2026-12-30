# D6 review: `CONTRACT_state_file.md` v0.9 and watcher `SPEC.md` v0.10 (round 1, Claude)

## 1. Verdict: **LGTM with changes**

There are no blockers, but this is not a clean LGTM, so don't freeze yet. Four should-fix items remain, all text edits:

- **F1:** the S5(b) fix fails in the case it was written for. A restart always falls back to `hauhau`.
- **F2:** `steward_update_overdue` can stay silent indefinitely, and can send a false `RESOLVED`.
- **F3:** the containment alerts are worded as one-time checks, so a stopped unit that comes back after a reboot may go unreported.
- **F4:** a weekly update that keeps failing raises no alert at all.

I had no shell, so I **did not verify the SHA-256 hashes or the commit**. Royalty's inspection must do that.

## 2. Disposition

| Item | Status | Where / gap |
|---|---|---|
| S1 | Resolved as instructed, new defect | Non-blocking in both documents (contract l.81, l.304; SPEC l.294–297, l.315). The gate no longer flaps. See F2. |
| S2 | Resolved, with a gap | Contract l.313–320, SPEC l.323–330. The state set and the 60 s rule match. See F3. |
| S3 | Resolved | Contract §4.3 l.508–519, §3.2 step 7. See N-a and N-b. |
| S4 | Resolved | Contract l.132–143, SPEC l.537–545. |
| S5(a) | Resolved | Contract l.167–170. |
| S5(b) | **Not resolved** | Contract l.157–160 and l.293. See F1. |
| S6 | Resolved | Contract l.26–30 and l.49–59, SPEC l.521–525. See N-c. |
| S7 | Resolved | All listed checks are in W-C2 and W-C9. |
| N1 | Resolved | Contract l.252–258. |
| N2 | Resolved | Contract l.378–381, SPEC l.426 and §9. |
| N3 | Deferred as instructed, wrong owner | See N-d. |
| N4 | Resolved | Contract l.79–80. Consistent with precedence rule 4. |
| N5 | Resolved | Contract l.83. |
| N6 | Accepted and recorded | Contract l.274–276. |
| N7 | Resolved | SPEC l.212–213 and the 0.10 changelog. See N-e for an accuracy problem. |
| N8 | Resolved | Contract l.347–348. |
| N9 | Partly resolved | The golden examples are planned. The writer's check before each rename is not stated (N-c). |
| N10 | Accepted and recorded | Contract l.150–152, SPEC l.427. |

Apart from the items below, I found no contradictions between the two documents.

## 3. Blocking findings

None.

## 4. Should-fix findings

### F1: the `llm-chat` rule always restarts `hauhau`, and can stop the wrong instance
Contract §1.3 l.157–160, §2.3 l.293.

The contract maps `"llm-chat"` to the **active** `llm-chat@*`, "falling back to `llm-chat@hauhau.service` if none is active".

**Failure path, restart:**
1. The owner runs `llm-switch.sh other`, which disables `hauhau` and enables `other`.
2. `other` ends up `failed` or `inactive`.
3. Rule 5 emits `"restart"` only for a unit in one of those two states, so by definition no instance is active.
4. The wrapper falls back and starts `hauhau`, the wrong model. This is the exact scenario S5(b) raised.

**Failure path, containment:**
1. `other` is crash-looping. With `Restart=on-failure` and `RestartSec=5`, it sits in `activating` between tries.
2. An `s_llm` mismatch latches `"stop"`.
3. Nothing is `active` at that moment, so the wrapper stops `hauhau`, and the suspect instance keeps running.

W1.1 doesn't implement the written rule either. `gsmon-status` l.485–520 picks among all **loaded** instances, ranks `active` first, then sorts by name. The watcher and steward could therefore mean different units.

**Fix:** use one rule per purpose, in the contract and in ST-R6:
- **Stop:** stop every loaded `llm-chat@*.service`, as the heat guard already does (SPEC l.465).
- **Restart:** use the single **enabled** instance, which `llm-switch.sh` maintains. If there isn't exactly one, refuse; never guess `hauhau`.
- **Status and the `(deleted)` scan:** use the instance that is `active`, `activating`, `reloading` or `deactivating`; otherwise the enabled one.
- Add a W-C2 check with a second profile that has failed.
- Put the W1.1 ranking change in the next watcher increment.

The owner's recorded allowlist names `llm-chat@hauhau` only (`nobility/steward/ANSWERS.md` l.18–19). Have the owner confirm that any enabled profile is allowed.

**Cost:** a few lines of text, plus a small code change later.

### F2: `steward_update_overdue` can be reset forever, and "resolves" when nothing is fixed
Contract l.304–312, SPEC l.315–322.

The alert needs `update_gate == "clear"` "without a break" for 7 days, about 672 pulls in a row. One SSH timeout or one short memory alert sets the gate to `"blocked"`.

**Failure path:**
- **Never fires:** the steward is stuck on its own `/var/lib/gs-steward/unreviewed`. One brief blip a week keeps restarting the 7-day clock. The contract itself calls this alert "the only way the owner learns" of that state.
- **False `RESOLVED`:** the alert is open, then one pull fails. The condition turns false, the phone shows `RESOLVED`, and the alert stays quiet for at least 7 more days.

The "without a break" wording follows the royal instruction, so this is a flaw in the rule and not in how it was copied.

**Fix:**
- Reset `gate_clear_since` only after the gate has been blocked for more than 2 hours in a row.
- Once open, close the alert only when `run_finished_at` is 8 days old or less, or `steward_armed_at` becomes `null`. Gate changes must not close it.
- State that a `null` `run_finished_at` means `steward_armed_at` is used alone. "Counts as old" can be read as "fires at once".
- Treat a `steward_armed_at` more than 60 s in the future as a config error that alerts. A mistyped year would otherwise switch the alert off silently.

**Cost:** text, plus a few lines in W7.

### F3: containment alerts are defined as one-time checks
Contract l.313–320, SPEC l.323–330.

All three alerts fire "on the first fresh pull" more than 60 s after "the emit time". Three things are undefined:
- whether later pulls are checked;
- whether the emit time is the first latch or the latest rewrite of `state.json`;
- what closes the alert.

**Failure path:**
1. `s_st` mismatches, and the steward stops `sillytavern`. The first pull shows it stopped, so there is no alert.
2. AMDServer reboots. `sillytavern` is an enabled unit with no persistent mark, so it starts again.
3. The contract promises repeated action only for `stfront` (l.113–114).
4. The suspect service is running, and an implementer who follows "first" literally never checks again.

**Fix:**
- Evaluate on **every** fresh pull whose `status.generated_at` is more than 60 s after the **first** emission of that latch, for as long as it is latched.
- Close when the condition is false on a fresh pull, or when the latch is cleared.
- State in §1.3 that `"stop"` is re-applied on each new `generated_at` while the unit is in the four running states. The steward must confirm this.
- Add a reboot-while-latched case to W-C2.

**Cost:** text only for the watcher. The steward may need a small change.

### F4: a failing weekly update raises no alert
Contract l.301–302, SPEC W-R8.

The only alert tied to `last_result` is for `"ok_installed"`. The steward has no ntfy token, according to the earlier review.

**Failure path:**
- **`failed_download` or `failed_cg_not_empty` every Sunday:** `run_finished_at` stays fresh, so `steward_update_overdue` never fires. The gate stays clear and the heartbeat can say `all_green`, while security updates have stopped.
- **`failed_install`:** this sets `unreviewed`, which blocks the gate, so the overdue alert can't fire. No other alert is defined for it.

This gap predates v0.9, but it defeats the purpose of the silent-steward alert.

**Fix:** add `update_failed result=<enum>` for `failed_*` and `refused_egress_inactive`, open until a later `ok_*` result. It **must be on the non-blocking list** in both documents. If it blocked the gate, the next run could never start and clear it.

**Cost:** one alert rule and one check.

## 5. Notes

- **N-a, reopening after a hand-close:** §4.3 step 1 says to write `unlatch.json`, but a hand-close has no `fd:*` latch and `clear_ids` must be non-empty. Add: "If no `fd:*` latch exists, skip to step 3."
- **N-b, write order:** §4.3 step 2 treats `latest_status.json` as proof that `state.json` says `"normal"`. Require `state.json` to be renamed first, and the export to show a latch as cleared only if that rename succeeded. Otherwise `state_file_perm_bad` could mislead the owner.
- **N-c, writer checks (S6, N9):**
  - Say that W7 validates its own bytes with the strict validator before every rename, and raises a fixed alert on failure.
  - Say that it unlinks the temporary file on any failure. A leftover file with a fixed name would make `O_EXCL` fail on every later cycle.
- **N-d, `/proc/<pid>/maps` limits (N3):** the scan belongs to `gs-update`, which the steward builds, but the limits are recorded only in the watcher's SPEC §8. Add one sentence to contract §2.3: PIDs from `cgroup.procs`, only `/usr/` paths ending in ` (deleted)`, with byte and time caps.
- **N-e, `front_closed` fallback:** SPEC l.212–213 says W1.1 falls back to `true` on error. The code uses `os.path.lexists`, which returns `False` on an `OSError`, so the `except` branch (l.1571–1574) won't run for a disk error. The `unreviewed` and `installing` checks (l.1301–1302) have the same weakness. The risk is low for root on a local disk. Use `os.lstat` and treat only `FileNotFoundError` as absent, in the next increment.
- **N-f, unit dependencies:** `spm-proxy` has `Requires=spm-engine`. If the steward stops `spm-engine` at its limit, a later `"restart"` of `spm-proxy` starts it again. Ask the steward to cover this. An `s_spm` latch stops both, so containment is unaffected.
- **N-g, hand-close side effect:** if `stfront` is in `required_units`, closing it by hand raises the required-unit alert and blocks updates. That is reasonable, but add it to the runbook sentence.

## 6. Good enough as written

- The exact read predicate and the `fchmod` + `fstat` step.
- The `source_status_at` cross-field rules.
- The reopen order for a latched door.
- `"restart"` limited to `required_units`, and hand-close through `gs-stop-front`.
- No at-limit stop for `stfront`.
- The chained refresh against the independent post-install restarts.
- The blast-radius statement. I found no new path for a lower-privilege process to steer a root action.

## 7. Ready to freeze as v1.0?

**Not yet.** Fix F1–F4 and fold in N-a to N-d, then send the diff to a fresh goldfish. After a clean LGTM, the steward confirms the fit, with particular attention to F1 and F3. The owner then freezes it together with the golden examples. N-e and the F1 ranking change are code and can wait for the next watcher increment.

## 8. Verified vs. believed

**Verified from files:**
- Both target documents, the v0.8 review, and both `ANSWERS.md` files.
- The W1.1 discovery code and its `lexists` calls. The W1 tests only use an active `hauhau`.
- `llm-switch.sh` disabling the other instances and enabling one, and the `llm-chat@` restart settings (`amdserver/e7/p2_model_server.sh` l.115–116 and l.193–206).
- `sillytavern` being enabled at boot (`p4_sillytavern_stfront.sh` l.293), and `spm-proxy` requiring `spm-engine` (`p3_spm.sh` l.253).

**Not verified:**
- The two hashes, the commit and the test results.
- Steward SPEC v0.9 (the ST-R items), which isn't in this worktree. My statements about it come from the earlier review and the `ANSWERS.md` files.

**Believed from experience, not run:**
- `os.path.lexists` returning `False` on any `OSError`.
- systemd's behaviour: `activating` between restart tries, enabled units starting after a reboot, and `Requires=` pulling in `spm-engine`.
- One brief pull failure or alert a week being likely enough to matter for F2.
