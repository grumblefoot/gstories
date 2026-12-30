# D6 Security Review: Watcher W2 (Round 2, Claude)

## Verdict: **Not ready**

There is one blocking finding, and the fix is a few lines in the root installer. The puller, validator, liveness check and unit files have no blocking findings.

I had no shell, so I did **not** check the SHA-256 values or commit `57ad5fab`, and I did not run the tests or `bash -n`. Royalty's inspection needs to cover those.

## Blocking

### B1. Re-running `apply` as root follows symlinks inside folders `gs-watch` controls
**Where:** `w2_install.sh:155` and `w2_install.sh:162-164`

**Weakness:** Root changes ownership and modes on paths whose parent folder belongs to `gs-watch`:
- **Line 155:** `install -d -o gs-watch -m 0700 "$HISTORY_DIR"` acts on `data/history`, inside the `gs-watch`-owned `data/`.
- **Lines 162-164:** `chown` and `chmod` act on `ssh/id_ed25519` and its `.pub`, inside the `gs-watch`-owned `ssh/`.

**Attack path:**
1. A taken-over `gs-watch` (an attacker listed in SPEC section 3) replaces `data/history` with a symlink to `/etc`. The pull unit's sandbox doesn't stop this, because `data/` is its writable path.
2. The owner runs `apply` again, for example to pin the host key, which is optional on the first run.
3. Root gives `/etc` to `gs-watch`, which leads to root on aiserver.

The `ssh/` variant points `id_ed25519.pub` at `/etc/shadow`. It needs `gs-watch` code running outside the unit sandbox, because `ssh/` is read-only inside it. The manual live pull in `W2_NOTES.md:42` does run unsandboxed.

A clean first install is not exposed. The kernel's `protected_symlinks` setting doesn't help, because these are not sticky world-writable folders.

**Fix:**
- Create `history` as the account: `runuser -u gs-watch -- install -d -m 0700 "$HISTORY_DIR"`.
- Delete lines 162-164, since `ssh-keygen` already runs as `gs-watch` and sets the right owner and modes. Otherwise run the `chmod` under `runuser`.
- Refuse to continue if `history`, the key or the `.pub` is a symlink.
- Add a test that plants these symlinks.

**Cost to the owner:** none in use.

## Should-fix

### S1. Some `apply` failures skip the rollback
**Where:** `w2_install.sh:11`, `:138`, `:60-72`

The script uses `set -euo pipefail` without `-E`, so the `ERR` trap is not inherited by functions. If `install` or `cp -a` fails inside `backup_file` (a full `/root`, for example), the script exits without rolling back. That can leave mixed code versions on a re-apply.

**Fix:** use `set -Eeuo pipefail`, and clear the traps as the first line of `do_rollback`.

### S2. A failed re-apply removes a working watcher
**Where:** `w2_install.sh:64-66`, `:84-98`, `:231-241`

Backups are taken only once, so `.absent` markers from the first install stay in place. The host-key line is checked only after files have changed. A typo in the key file on a second `apply` therefore disables both timers and deletes the code, config and pinned key.

**Fix:** validate the host-key contents before the first change. On a failed re-apply, restore the previous version, not the pre-W2 state.

### S3. Re-applying resets security settings
**Where:** `w2_install.sh:180-204`

`config.json` is always rewritten with `w4_enabled: false` and the default `required_units`. After W4, a W2 re-apply would undo the owner's settings. Pulls would then fail validation, because the pre-W4 check accepts only `p_egress_live`.

**Fix:** keep an existing valid config and change only the host, or refuse without an explicit flag.

### S4. `check` never proves the services run under systemd
**Where:** `w2_install.sh:399-414`

The self-test uses `runuser`, which bypasses the unit sandbox and systemd's SELinux domain. A timer still shows "active" when its service fails on every run. If both services failed to start, `check` would pass and no `pull_missed` line would be written.

**Fix:** start `gs-watch-liveness.service` through systemd, then require a fresh `EVENT=liveness_ok` or a known `ALERT:` line in the journal. Check the pull service the same way.

### S5. Local OS errors skip the failed-pull record
**Where:** `gs-watch-pull:245`, `:419`, `:430`

Only `ValidationError` is caught around the pull. If `ssh` cannot start, or `history/` cannot be created, the job ends in a traceback without a fixed code or a state update. This falls short of W-R8's handling of failed pulls. Liveness still catches it after 60 minutes, and no remote text leaks.

**Fix:** map `OSError` to a fixed code such as `ssh_failed reason=spawn_error`.

### S6. Freshness uses the time from before the SSH call
**Where:** `gs-watch-pull:407`, `:429`

`now_dt` is set before a call that can take 20 s. A snapshot up to about 920 s old can pass, and one written during the call looks as if it came from the future. The comparison in `schema.py` is exact, but its input is not.

**Fix:** read the clock again after `run_ssh_pull` returns, keeping the injected `now` for tests.

## Notes

- **N1. Unbounded integers:** `schema.py:230-239` puts no upper limit on most integers, so values thousands of digits long pass. Add limits before W3 puts numbers into alerts (W-R9 says "bounded numbers only").
- **N2. Future timestamps:** `check_pull_missed` stays silent if its reference time is in the future, for example after a clock correction. Treat more than 60 s ahead as an alert.
- **N3. Host-key mismatch is hidden:** it logs the same `ssh_failed reason=nonzero_exit` as an unplugged server. The runbook should say to check the key by hand.
- **N4. Rollback reporting:** it always prints "finished", even if a restore fails or no backup exists. It should also remind the owner to remove the public key from AMDServer.
- **N5. `Persistent=true` has no effect:** it applies only to `OnCalendar=` timers. The timers still work, but `W2_NOTES.md:14,16` implies otherwise.
- **N6. Leftover temp files:** a killed job can leave `.tmp` files in `data/` and `history/` that are never pruned.
- **N7. Cheap extra sandboxing:** add `CapabilityBoundingSet=`, `RestrictAddressFamilies=`, `PrivateDevices=yes` and `UMask=0077` to both units. Add `InaccessiblePaths=/var/lib/gs-watch/ssh` to liveness, which doesn't need the key.
- **N8. Installer tests:** the only installer test is `bash -n`. B1 and S1-S3 are all behaviour that it cannot see.

## Answers to the review questions

| Question | Result |
|---|---|
| 1. Root installer | **Fails on B1**, with S1-S4 to fix. The key is generated as `gs-watch`, the parent is `root:gs-watch 0750`, and config and `known_hosts` use random temp names in root-owned folders. State is seeded as `gs-watch`. The `osmon` read-denial and `gs-watch` write-denial checks are sound. |
| 2. SSH puller | **Good, apart from S5.** All the listed SSH options are present. The remote command is the literal `"status"`, stderr is discarded, and the timeout and streaming cap work as described. Atomic writes and pruning are sound. |
| 3. Validator and freshness | **No bypass found.** It rejects bool-as-int, duplicate keys, NaN/Infinity, invalid dates and wrong key sets, including `gatehouse-*`. The pre-W4 and W4 category sets are exact, and error codes are fixed. S6 and N1 remain. |
| 4. Liveness and units | **Good.** Liveness has its own timer, alerts on missing state, and never writes `latches.json` or `state.json`. The sandbox fits W-R1, W-R3 and W-R8. S4 is about proving it runs. |

**Round 1 follow-up:**
- Hermes B1 is indeed false for this code: `gs-watch-pull:226` sends `"status"`, which `w1/gsmon-dump:135` accepts.
- Hermes S1-S5 are addressed in the files.

## What I verified and what I believe

**Verified by reading the files:**
- All code locations and logic cited above.
- The update-result enum matches the contract and W1.
- `gsmon-dump` sends up to 16,385 bytes, so an oversize file triggers `status_oversize`.

**Believed from experience, not run here:**
- `install -d`, `chown` and `chmod` follow an existing symlink given as the target (B1). Confirm this in a scratch folder.
- Bash does not pass the `ERR` trap into functions without `-E` (S1).
- `Persistent=` affects only calendar timers (N5).
- SELinux could block systemd from running scripts under `/usr/local/lib`. I couldn't read the policy files, so S4's check matters.

## Before Round 3
Fix B1 and S1-S6, add installer tests for the planted symlinks and a failed re-apply, then send new hashes to a fresh reviewer. This report does not authorize a merge or deploy.
