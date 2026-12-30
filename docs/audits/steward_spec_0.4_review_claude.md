# D6 round 3: Steward SPEC v0.4 and PLAN v0.3

## 1. Verdict: **LGTM with minor notes**

Both blocking findings are closed in the spec, and I found no new blocking issue. Of the 18 round 2 items, 17 are resolved and one (Note 10) is partly resolved. There are four small text fixes, each needed only before the increment it affects.

`cells/README.md:122` sends any review that isn't a clean LGTM back to the owner, so this one goes back.

| # | Severity | Finding | Fix before |
|---|---|---|---|
| R3-1 | Should fix | S2's failed-mark test can't prove the R2-B1 fix as ordered | S2 |
| R3-2 | Should fix | S3 builds the state-file reader before the contract is frozen | S3 |
| R3-3 | Minor | The signal traps are no longer specified, and E8 H1 still describes the old method | S1 |
| R3-4 | Minor | The lock file can still end up `0644` | S1 |

## 2. Round 2 findings

| Finding | Status | Reason |
|---|---|---|
| R2-B1 | Resolved | A failed mark write never prevents the stop (`SPEC.md:187`), and closure needs `mark=ok` (`:382`). The test needs reordering (R3-1) |
| R2-B2 | Resolved | Unit stops run during `close`, even if `gs-stop-front` failed (`:386-388`, `:431`) |
| R2-F1 | Resolved | An existing `unreviewed` is kept, `rpm-before.txt` is saved, and Interface 3 clears `installing` under the lock |
| R2-F2 | Resolved | Stdout polling, the pre-install recheck and `ClientAlive*` are in. Live proof is due in S1. Side effect: R3-3 |
| R2-F3 | Resolved | Refusals are refunded, and the engine restarts before the proxy (`:412-417`, `:433-435`) |
| R2-F4 | Resolved | The limit is 600 s and the 570 s sum is correct |
| R2-F5 | Resolved | Check 6 cleans up, the final check confirms the door is open, and rollback respects a real closure |
| R2-F6 | Resolved | The table and mismatch rule are in. See the first small note in section 3 |
| Note 1 | Resolved | `pull_id` formula added; at-limit stops use "different" |
| Note 2 | Resolved | S4 rollback reinstalls the `update`-only keys file |
| Note 3 | Resolved | Both drop-in paths are named |
| Note 4 | Resolved | Non-empty `-s` output sets `restart_waiting` |
| Note 5 | Resolved | `stfront` stop is excluded in Interface 1 |
| Note 6 | Resolved | `front_closed` and `installing_age_sec` added |
| Note 7 | Resolved | One real reboot while closed is required |
| Note 8 | Resolved | S2 uses a synthetic `unreviewed` and removes it afterwards |
| Note 9 | Resolved | The tests moved to S3, which exposes R3-2 |
| Note 10 | **Partly** | `umask` only affects a newly created lock file (R3-4) |

## 3. New findings

### R3-1. Should fix: the failed-mark test proves nothing as ordered
- **Weakness:** PLAN S2 check 5 (`PLAN.md:163-169`) closes the door, reboots, then tests the failed write. Cleanup comes only after that.
- **Failure mode:** when the failed-write test starts, `stfront` is already stopped, so "STILL stops" can't be observed. If `closed` is still visible, no write is attempted, so exit `81` isn't expected either. The R2-B1 fix would go live unproven.
- **Fix:**
  - Run the failed-write test **first**, with `closed` absent and `stfront` confirmed `active`.
  - Expect exit `81` and `stfront` inactive.
  - Undo the read-only mount and restart `stfront`, then run the normal closure and reboot test.

### R3-2. Should fix: S3 comes before the frozen contract
- **Weakness:** `cells/README.md:96-97` says the owner freezes the contract before either cell has code that reads the state file. PLAN S3 (`PLAN.md:200-207`) implements and tests ST-R13, but its prerequisites (`:234`) don't include the contract. SPEC section 7 also places the alerts gate in S4.
- **Failure mode:** the validator is written against a guessed schema, then changed after its review. The timer is off in S3, so nothing unsafe runs.
- **Fix (recommended):** in S3, `run-update` always refuses with `skip_state_missing`. Test only promotion, output handling and exit-code mismatches there, using a test-only gate. Move the ST-R13 reader and ST-C10 to S4.
- **Alternative:** make the frozen contract an S3 prerequisite, which delays S3.

### R3-3. Minor: traps, and drift from E8 H1
- **Weakness:** E8 H1 (`09_plan_E8_controls_v0.1.md:143-149`) requires `INT`, `TERM`, `HUP` and `EXIT` traps, `--pipe` and a 3600 s limit. The spec changes the last two for good reasons, but it doesn't say so and no longer mentions traps. The only E8 edit PLAN proposes is the bucket P one.
- **Failure mode:** a rewrite drops today's trap (`gs-update:20-21`), and a killed run leaves the download going.
- **Fix:**
  - Add to ST-R9: "Keep the `EXIT`/`INT`/`TERM`/`HUP` traps that kill `gs-update-dl.service`."
  - Add the polling method and the 3000 s limit to the E8 proposal for the royal chat.
  - Test the SSH drop with a terminal as well; E8 (`:216-217`) requires both, and S1 check 8 covers only the case without one.

### R3-4. Minor: the lock file can still be `0644`
- **Weakness:** `umask 077` doesn't change a file that already exists. The current script may already have created the lock since the last boot. The owner's `sudo flock /run/gs-update.lock rm ...` (`PLAN.md:69`) can also create it with default permissions after a reboot.
- **Failure mode:** a taken-over service account opens the lock and holds it. Updates then return `refused_locked`, and the owner's clearing step blocks too.
- **Fix:** after opening fd 9 and before `flock`, run `chmod 0600 /run/gs-update.lock`. Have the clearing step and Interface 3 create the lock `0600` too. In S1, test with an existing `0644` lock.

### Small notes (no recheck needed)
- **`gs-svc` states:** define `result=ok` as `active` after a restart, and `inactive` or `failed` after a stop. Use the same fixed state words as `gs-stop-front`.
- **Existing mark:** state that `gs-stop-front` reports `mark=ok` when `closed` already exists.
- **At-limit stops:** say whether they still run during `close` or while `update.lock` is held. I recommend yes, because they are stops.

## 4. Verified vs. inferred

**Hashes: not computed.** This session has no shell, so `sha256sum` was unavailable. The starting snapshot showed a clean tree at `1fed1b0`, which I did not verify independently. **This review therefore doesn't meet Plan E rev 0.5 section 8 gap 2**, which needs the reviewer's own hash output. After the edits, an independent reviewer with a shell should check the diff and run:

```
sha256sum cells/steward/SPEC.md cells/steward/PLAN.md && git rev-parse HEAD
```

**Verified by reading repo files:**
- All SPEC and PLAN text cited here, and the round 2 review.
- The current `gs-update`: its trap, `--pipe`, 3600 s limit, and lock opened without a `umask`.
- `spm-proxy` requires `spm-engine`, and has 60 s + 30 s of pre-start waits (`p3_spm.sh:253,266-267`).
- All six listed units are `Type=simple`. `llm-chat`'s 180 s start limit therefore shouldn't conflict with the 150 s SSH timeout.
- The rule order in `egress.nft`, and E8's bucket P and U definitions.

**Inferred, to confirm on the machine:**
- Stdout polling sees a closed SSH session through `sudo`. Bash has no built-in `poll`, so this needs a small helper.
- `flock` creates a missing lock file with default permissions (R3-4).
- The exit codes of dnf5 `needs-restarting`.
- How `AllowUsers` lines combine, and how `PerSourcePenaltyExemptList` behaves; ST-C1 covers both.

**Not checked:** anything live on either machine, web documentation, the playbook, or `cells/CONTRACT_state_file.md`, which doesn't exist yet.
