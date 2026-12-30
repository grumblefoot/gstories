# D6 review: contract v0.9 and watcher SPEC v0.10 (round 3, Claude)

## 1. Verdict: **LGTM with changes**

There are no blockers. Every round 2 item is addressed in both documents, but the R2-1 fix is too narrow. Three should-fix items remain, all small text edits:

- **R3-1 (contract):** the leftover-temp-file fix covers only `state.json`. The same failure on `latches.json` or the front-door mark can defeat a close.
- **R3-2 (SPEC):** nothing says `state.json` is written before ntfy delivery, and ntfy delivery has no timeout.
- **R3-3 (SPEC):** the new liveness timer adds another writer to the alert queue, with no locking rule.

I had no shell, so I **did not verify the SHA-256 hashes or commit `1303f60c`**. Royalty's inspection must do that.

## 2. Disposition of round 2

| Item | Status | Where / gap |
|---|---|---|
| R2-1 | **Resolved for the cases named; same failure remains elsewhere** | Contract l.52–55; SPEC l.257–261, l.270–273, l.550–556, W-C2, W-C3. See R3-1 to R3-3. |
| R2-2 | Resolved | One rule everywhere: contract l.123–126, l.132–135, l.188–191, l.560–563. Steward confirmation is tracked at l.590–593. |
| N1 | Tracked, still open | Contract l.587–589, SPEC l.750–753. Correctly left to the owner. |
| N2 | Resolved | Contract l.182–186, SPEC l.758–759. See note 1. |
| N3 | Resolved | Contract l.348–349 and l.355–356, SPEC l.381–383. See note 2. |
| N4 | Resolved | SPEC l.388–395, W-C3. See note 3. |
| N5 | Resolved, pending steward | Contract l.198–201, l.591–592. |
| N6 | Resolved here | Contract l.336–338, SPEC l.323–324. The steward's S4 steps must also carry it. |
| N7 | Tracked for steward | Contract l.592–593, SPEC l.747. |
| N8 | Resolved | Contract l.3–6 and l.579–586, SPEC l.3–5. |

**Prior requirements:** I found no regression in M1–M8, S1–S7 or F1–F4.

## 3. Blocking findings

None.

## 4. Should-fix findings

### R3-1: the leftover-temp-file fix covers only `state.json`
Contract l.25–27 and l.52–55; SPEC l.550–551.

The shared rule makes **every** writer use `O_CREAT | O_EXCL`. Only `.state.json.tmp` gets the "unlink a leftover first" step. With a fixed temp name, any other file has the same problem R2-1 described.

**Failure path 1, `latches.json`:**
1. The pull job is killed between creating the `latches.json` temp file and renaming it.
2. Every later latch save fails on `O_EXCL`.
3. A new trigger closes the door for one cycle, but the latch is never stored.
4. The next clean pull reports `front_door = "normal"`, so the latch rule is broken.

**Failure path 2, `/var/lib/gs-front/closed`:**
1. `gs-stop-front` is killed in the middle of writing the mark.
2. The R2-2 retry on every `generated_at` then fails each time.
3. `containment_mark_missing` alerts, but a reboot still starts `stfront` until the steward's next action.

**Fix:** put the rule in the shared "Atomic writes" bullet, so it covers every writer in both cells:
- Use a random temp-name suffix, or unlink a leftover first where there is only one writer.
- Raise an alert if saving `latches.json` fails, and keep `update_gate = "blocked"`.
- Extend the planted-leftover check in W-C2 to `latches.json`.

W1.1 already uses random names (`nobility/watcher/w1/gsmon-status:269`), so there is a pattern to copy.

**Cost:** two sentences and one test case.

### R3-2: a hung ntfy can stop `state.json` from being written
SPEC W-R8 l.257–261, W-R9 l.369–373, W-R15 l.549 and l.579.

The SSH call may use 20 of the job's 30 seconds. The SPEC orders `state.json` before the export, but says nothing about alert delivery. It also sets no publish timeout. W3 (ntfy) is built before W7 (state file), so a builder could easily add the state write after the alert step.

**Failure path:**
1. A pull shows a real trigger.
2. The job tries to send the alert, and ntfy accepts the connection but never answers.
3. systemd kills the job at 30 s, before `state.json` is written.
4. The steward never sees `"close"`, and the owner gets no alert because ntfy is the part that hung.

**Fix:**
- State the order: save `latches.json`, write `state.json`, write the export, save the alert queue, then deliver.
- Give delivery a total time limit, such as 5 s per run. Anything unsent stays queued.
- Add a W-C3 case where the ntfy socket accepts and never replies.

**Cost:** two sentences and one test case.

### R3-3: several jobs now write the H2 alert queue
SPEC l.270–273 and l.369–373.

The SPEC claims "zero concurrent writer race" because the H2 and Gatehouse queues are separate. The new liveness timer must also raise and queue `pull_missed`, and the heartbeat has its own message to send. If two jobs load and rewrite the same file, the later write drops the other's alert. Since N3, some alerts are sent only once, so a dropped one is not repeated.

**Fix:** use one `flock` around every read-change-write of the H2 queue and alert state, with a short wait limit. Don't hold it during network calls. Also state that the liveness timer never writes `latches.json` or `state.json`.

**Cost:** two sentences.

## 5. Notes

1. **Two running `llm-chat` instances:** the status rule says "the instance in" the four states, which assumes one. Say which wins, for example `active` first, then by name. The stop rule already covers all of them.
2. **Changed failure reason:** if `update_failed` is open for `failed_download` and next week's result is `failed_install`, "send once" sends nothing new. Treat a changed `result` as a new alert.
3. **Heartbeat fields:**
   - `unreviewed_days` has no defined source. With a malformed `last-run.json`, W1.1 sets `unreviewed = true` but leaves `installed_at` null (`gsmon-status:1306-1318`, `1356-1358`). Let the watcher record when it first saw `unreviewed == true`.
   - Define `last_pull_age_min` as time since the last **accepted** pull.
   - Set the liveness timer's interval, for example 10 minutes.
4. **No code for a failed write:** contract l.60–63 requires "the corresponding fixed alert" on a write failure, but the two codes cover only schema and permissions. Add `state_file_write_failed`, or say which code covers a full disk.
5. **Golden examples:** decide what the steward does with combinations such as `front_door == "close"` plus a `"restart"`. Rejecting the whole file would also drop the close, so honouring the close and ignoring the restart is safer.
6. **Settle N1 before the next round:** if the owner allows only `hauhau`, contract l.174–186 and l.324 and W-C2 all change. That means new hashes and another review.

## 6. Good enough as written

- The single re-apply rule, and the front-door reopen order that depends on it.
- The 20-second SSH limit and the hung-login check.
- The `"not-found"` fallback, which alerts without triggering a restart.
- The strict `all_green` rule.
- The non-blocking alerts and their close rules.
- The blast-radius statement. I found no new path for a lower-privilege process to steer a root action.

## 7. Ready to freeze?

**Not yet.** Fix R3-1 to R3-3, fold in the notes, and ask the owner for the N1 decision now. Then send the diff to a fresh goldfish. This was round 3 of the 5 that `AGENTS.md` allows.

R3-1 is the only should-fix item that changes the contract. R3-2 and R3-3 are SPEC-only.

## 8. Verified vs. believed

**Verified from files:**
- Both target documents, the round 2 report, `AGENTS.md`, the reviewer brief and both `ANSWERS.md` files.
- The recorded owner approval names `llm-chat@hauhau` (`nobility/steward/ANSWERS.md:18-19`).
- W1.1 still falls back to `hauhau` (`gsmon-status:520`) and uses `lexists` (l.1301–1302, l.1572). SPEC §8 lists both as follow-ups.
- `llm-switch.sh` stops and disables loaded instances, then enables one (`p2_model_server.sh:201-205`).
- `spm-proxy` requires `spm-engine` (`p3_spm.sh:253`).

**Not verified:**
- The two hashes, the commit and any test results.
- The steward's SPEC, which isn't in this worktree. It may already define temp-file naming for `gs-stop-front` and `gs-update`.

**Believed from experience, not run:**
- A process killed with `SIGKILL` skips its cleanup, and `O_EXCL` then fails on the leftover name.
- A Unix-socket client with no timeout can wait forever on a server that accepts but never replies.
- Two unlocked read-change-write cycles on one file can lose an update even when each rename is atomic.

I didn't save this report, because the review is read-only. By the repo's convention it belongs at `docs/audits/contract_state_file_0.9_r3_claude.md`.
