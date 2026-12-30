# D6 review: contract v0.9 and watcher SPEC v0.10 (round 2, Claude)

## 1. Verdict: **LGTM with changes**

There are no blockers. F1–F4 are resolved, and so are the N-items except part of N-c. Two should-fix items remain, both text edits:

- **R2-1:** a pull job that is killed can write no state file, raise no alert, and leave behind a temp file that blocks every later write.
- **R2-2:** the F3 "re-apply the stop" rule depends on unit state that the contract never gives the steward. For the front door, the contract also states two different rules.

One owner decision is also written into the contract as still open (`llm-chat` profiles, N1 below). It must be settled before the freeze.

I had no shell, so I **did not verify the SHA-256 hashes or the commit**. Royalty's inspection must do that.

## 2. Disposition of round 1

| Item | Status | Where / gap |
|---|---|---|
| F1 | Resolved in text | Contract l.167–178, l.315; SPEC l.671, l.738. Owner confirmation is pending and one fallback is undefined (N1, N2). |
| F2 | Resolved | Contract l.326–340, SPEC l.317–327. The 2-hour reset, close rule, `null` rule and future-date check match. |
| F3 | Alerts resolved; re-apply rule needs a fix | Alerts: contract l.346–360, SPEC l.331–343. Re-apply rule: contract l.125–128 and l.181–183 (R2-2). |
| F4 | Resolved | Contract l.341–345, SPEC l.328–330. Non-blocking in both documents, so it can't deadlock the gate. See N3 on repeats. |
| N-a | Resolved | Contract l.552–553. |
| N-b | Resolved | Contract l.58–60 and l.554–556, SPEC l.563–566. |
| N-c | **Partly resolved** | Validation and unlink-on-failure are in both documents. A killed process is not covered (R2-1). |
| N-d | Resolved | Contract l.315. |
| N-e | Resolved as a recorded follow-up | SPEC l.212–214, l.739. W1.1 still uses `lexists`, as expected. |
| N-f | Resolved | Contract l.190–192. See N5 for a small extension. |
| N-g | Resolved | Contract l.150–153, SPEC l.558–562. |

**S1–S7 and M1–M8:** none are broken. M3's wording conflicts with §4.3, which is part of R2-2.

## 3. Blocking findings

None.

## 4. Should-fix findings

### R2-1: a killed pull job fails silently and can block all later writes
SPEC W-R8 l.257–259, contract §1.1 l.55–58 and §1.3 l.136–139.

The pull job has `ConnectTimeout=10` and `TimeoutStartSec=30s`, but no limit of its own on the whole SSH call. The contract unlinks the temp file "on any failure" so that a leftover "never breaks `O_EXCL`". That doesn't hold if the process is killed.

**Failure path:**
1. AMDServer accepts the SSH login and then hangs, for example on a failing disk or a stalled network path.
2. systemd kills the job at 30 s. It never reaches the step that must write `state.json` after a failed pull.
3. After 40 minutes the steward treats the file as stale and falls back to `front_door = "normal"` with no unit actions. A latched close or stop is no longer enforced.
4. If the same job raises `pull_missed`, that alert is lost too. The heartbeat could then say `all_green` with a growing `last_pull_age_min`.
5. If the kill lands between creating the temp file and renaming it, and the name is fixed, every later write fails until someone removes the file.

**Fix:**
- Give the SSH call a hard in-process timeout, such as 20 s, well below `TimeoutStartSec`. Treat expiry as a failed pull.
- Before creating the temp file, unlink any leftover with that name. This is safe because only `gs-watch` can write in that directory.
- Raise `pull_missed` from something that survives a killed pull, such as the heartbeat or a small separate timer. The heartbeat must never say `all_green` when the last accepted pull is over 60 minutes old.
- Add checks for a pull that hangs after login (W-C3) and for a planted leftover temp file (W-C2).

**Cost:** a few lines of text, and a few lines of code in W2 and W7.

### R2-2: the re-apply rule needs data the steward isn't given, and contradicts §4.3
Contract §1.3 l.118–119, l.125–128 and l.181–183; §4.3 l.549–550.

- **Missing data:** the steward must re-apply `gs-stop` "whenever the unit is in" four running states. `state.json` carries no unit states, and the contract names no other source.
- **Contradiction:** §1.3 says the steward calls `gs-stop-front` whenever `stfront` "is active". §4.3 says it does so "on every new `generated_at`" while the door is `"close"`.

**Failure path (front door):**
1. `gs-stop-front` stops `stfront`, but the mark write fails on a full disk.
2. Under the §1.3 wording, `stfront` is no longer active, so the steward never calls it again and the mark is never retried.
3. `containment_mark_missing` stays open, and a reboot starts `stfront` again until the steward's next action.
4. A crash-looping `stfront` in `activating` also falls outside "is active".

**Fix:** use one rule in all four places. While the latch is present, the steward calls the wrapper on **every** new `generated_at`, without checking state first. The wrapper on AMDServer does nothing if the unit is already stopped, and `gs-stop-front` also rewrites a missing mark. The v0.8 review says steward ST-R14 already works this way for the front door. The steward should confirm it for `gs-stop`.

**Cost:** text only, and it makes the steward simpler.

## 5. Notes

- **N1, open owner decision:** contract l.174–175 still says "Owner confirmation requested". The recorded approval names only `llm-chat@hauhau` (`nobility/steward/ANSWERS.md:18-19`), and SPEC §8 "Still open" doesn't list the question. Get the answer, then replace the sentence with the decision. Tell Royalty too: its stated preference was "discover the active instance everywhere", which F1 deliberately narrowed.
- **N2, undefined `llm-chat` status:** if no instance is running and there isn't exactly one enabled, the contract doesn't say what `gsmon-status` reports. Specify `"not-found"`: it raises the required-unit alert and never triggers a restart.
- **N3, alert fatigue from `update_failed`:** open alerts repeat every 4 hours (W-R9), and this one closes only on a later `ok_*` result. One failed Sunday download could send about 42 messages before the next weekly run. Send it once, then list it in the daily heartbeat. Consider the same for `steward_update_overdue`.
- **N4, forgotten review:** if the owner never reviews an `ok_installed` run, updates stay paused. `steward_update_overdue` can't fire because the gate is blocked, and I found no standing alert for it. Add `unreviewed_days=N` to the heartbeat. State that `all_green` means no open alerts at all, including non-blocking ones.
- **N5, `spm-proxy` restarts:** the N-f note covers only `spm-engine` at its 24-hour limit. Extend it to "or while `spm-engine` has a latched `"stop"`". Otherwise, unlatching only the proxy could start the engine again.
- **N6, arming the overdue alert:** nothing says who sets `steward_armed_at`. If it is forgotten, the alert stays off silently. Add it to the S4 deploy steps and check.
- **N7, the 60-second limit:** the containment alerts assume the steward acts within 60 s of a new `state.json`. Ask the steward to confirm its timing, or the first pull may raise false alerts.
- **N8, housekeeping:** rounds 1 and 2 reviewed different text under the same "0.9" label, and the contract's header and closing section don't mention round 1. Name the round there so the hashes are easier to follow.

## 6. Good enough as written

- The `steward_update_overdue` definition, including its close rule.
- `update_failed` as non-blocking. The next run can always start once the unreviewed mark is cleared.
- The three containment alerts, which now check every fresh pull.
- The reopen order, including the hand-close shortcut and `state.json` before the export.
- The exact read predicate and the pre-rename checks.
- The `llm-chat` stop and restart rules.
- The blast-radius statement. I found no new path for a lower-privilege process to steer a root action.

## 7. Ready to freeze?

**Not yet.** Fix R2-1 and R2-2, settle N1, and fold in N2–N6. Then send the diff to a fresh goldfish. After a clean LGTM, it goes to Royalty's inspection, the steward's confirmation (especially R2-2 and N7), and the owner's freeze with the golden examples.

## 8. Verified vs. believed

**Verified from files:**
- Both target documents in full, both earlier reviews, both `ANSWERS.md` files and the steward's `HANDOFF.md`.
- W1.1 still falls back to `hauhau` (`gsmon-status:520`) and uses `lexists` (l.1301–1302, l.1572). SPEC §8 records both as follow-ups.
- `llm-switch.sh` stops and disables the loaded instances, then enables one (`p2_model_server.sh:201-205`).
- `spm-proxy` requires `spm-engine` (`p3_spm.sh:253`). `stfront` does not require `sillytavern` (`p4_sillytavern_stfront.sh:255`), so restarting `stfront` can't undo a `sillytavern` stop.

**Not verified:**
- The two hashes, the commit and any test results.
- The steward's SPEC, which isn't in this worktree. It may already define how the steward learns unit states.

**Believed from experience, not run:**
- `ConnectTimeout` doesn't limit a session that hangs after login.
- A killed process skips its cleanup code.
- `Requires=` starts `spm-engine` when `spm-proxy` is started.

I didn't save this report, because the review is read-only. By the repo's convention it belongs at `docs/audits/contract_state_file_0.9_r2_claude.md`.
