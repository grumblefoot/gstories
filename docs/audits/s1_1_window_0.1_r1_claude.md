**Verdict: not ready.** There are three blocking findings, all with small fixes. The staging, install and rollback design is sound. The problems are in how the checks are executed.

I read only the files the brief names. I didn't open `egress.nft`, the stack, `tailscaled` or `user@` units, `w1_build.sh`, or `test_s1.py`. Claims that depend on those, or on tool behaviour I know only from experience, are marked **(belief)**.

## Blocking

**1. C4.1 and C4.2: the Python loader probably crashes before any check runs (belief, high confidence)**
- **Weakness:** The snippet calls `exec_module(gsu)` without registering `gsu` in `sys.modules`. `gs-update` combines `from __future__ import annotations` (line 17) with `@dataclasses.dataclass` (line 93) and imports from `typing`. In that combination, `dataclasses` looks up `sys.modules.get(cls.__module__).__dict__`, gets `None`, and raises `AttributeError`.
- **Failure path:** Checks 9 and 11 never run. Section D then reads "Check 9's scan errors out" as an S1.1 regression and reverts a good build.
- **Fix:** Add `import sys` and `sys.modules["gsu"] = gsu` before `ldr.exec_module(gsu)`, in both C4 uses. The rehearsal must run the exact text.

**2. Section 3 wrapper: `set -euo pipefail` aborts on results the runbook expects**
- **Lost status word:** In C3 and C5, `OUT=$(sudo … gs-update); RC=$?` exits at the assignment if `gs-update` returns nonzero. The status word and exit code are lost exactly when they matter.
- **Skipped cleanup:** B3 expects exits 76 and 75, and 8a expects 78. An abort there can leave a synthetic mark or the `ExecStartPre=/usr/bin/false` drop-in in place.
- **Other normal nonzero exits:** These include `systemctl is-active` on an inactive unit, `rpm -q` on an absent package, `grep -c` with zero matches, and `ausearch` with no matches **(belief for `ausearch`)**.
- **Lost variables:** `T_START` and `EPOCH_START` (A1) don't survive into later `bash -c` or `ssh` calls, but C3 and C5 use them.
- **Broken quoting:** The C1 and C4 blocks contain single quotes, so they can't be pasted inside `bash -c '…'`.
- **Fix:**
  - Put each step in a small reviewed script, staged and hashed like the other files.
  - Capture expected failures with `RC=0; OUT=$(…) || RC=$?`.
  - Use an `EXIT` trap to remove only that step's synthetic artifacts.
  - Save the start times to a root-only file, or paste them as literals.

**3. C2 8b/8c: the disconnect test can turn into a real install**
- **Wrong PID:** Section 3 pipes every command through `sed`, so `$!` is the PID of `sed`, not `ssh`. Killing `sed` doesn't disconnect `ssh`, because `gs-update` prints nothing until it finishes.
- **Consequence:** Both tests use full `run` mode. If the client isn't really gone, `gs-update` goes on to the offline install (lines 915–938), before C5 and before the disconnect guard is proven.
- **Stopped client:** `ssh -tt` in the background of an interactive shell can be stopped by terminal job control, and `SIGTERM` then stays pending **(belief)**.
- **Fix:**
  - Start it as `ssh … </dev/null >"$private_file" 2>&1 & SSH_PID=$!`, with no pipeline. Redact the file afterwards.
  - Kill `$SSH_PID` and confirm that it exited.
  - Set a deadline. If the client isn't confirmed dead in time, run `sudo systemctl kill -s SIGKILL gs-update-dl.service`.
  - If `OK_INSTALLED`, `unreviewed` or `installing` appears, stop. Treat it as a real update and delete nothing.

## Should-fix

**4. C1: a failed rules reload is neither prevented nor reported**
- **Weakness:** The dead-man's switch covers a lost session. It doesn't cover `egress.nft` failing to load, because it would retry the same failing command.
- **Failure path:** The block ignores the result of `systemctl start egress-rules`. It then starts `tailscaled`, whose `PartOf=` link doesn't require the rules to be up, and it still exits 0. Units with `Requires=` should stay down, which is the safe direction.
- **Fix:**
  - Run `nft -c -f /etc/nftables/egress.nft` before arming the switch.
  - After the start, require both `is-active egress-rules` and `nft list table inet egress` before starting anything else. Retry once, then stop and report.
  - Apply the same gate in the dead-man's switch.

**5. C1: recovery order and `user@986`**
- **Order:** The stack starts before `user@986` and Postgres. If `user@986` was stopped, `spm-engine` starts without its database. Start `egress-rules`, `tailscaled`, `user@986` and `spm-postgres` first, then the stack.
- **Main block:** Unlike the switch, it never starts `spm-postgres` explicitly.
- **Lost set entries:** `systemctl start` does nothing for a unit that stayed running. If `user@986` uses `NFTSet=`, its entry disappears with the old table and isn't restored **(belief; unit not read)**. Record every populated set before C1 and compare afterwards, not only `tailscaled_cg`.
- **Downtime:** The "~2 seconds" claim is optimistic, because the stop may wait for the stack units to shut down.

**6. C4.1: a race and weak evidence**
- **Race:** `systemd-run` with the default service type can return before the program has executed **(belief)**. The immediate `rm` can then make the start fail. Add `--service-type=exec`.
- **Lifetime:** `sleep 120` can expire, since the two `needs-restarting` calls allow 60 s each. Use 600 and stop the unit explicitly.
- **Weak assertion:** `services_waiting_count >= 1` may already be true beforehand, because errors also count as 1. Require the total to rise by 1 from its own baseline.
- **Fallback not exercised:** With `llm-chat@hauhau` running, `select_llm_chat_unit` returns at line 509 and never reaches S1.1's new `.wants/` code. Call it once with a `Config` whose `run_cmd` returns rc 0 and empty output.

**7. C4.2 and C5: Check 11 isn't fully covered if C5 returns `OK_NONE`**
- **Weakness:** `gs-update` refreshes `gsmon` only after `ok_installed` or `failed_install` (line 1012). With `OK_NONE`, case 11b never runs. Neither does the check that `running` is removed before the refresh.
- **Case 11a:** It can't run now that W1 is live, and the runbook doesn't say so.
- **Fix:** Call `refresh_gsmon_units` once before placing the failing `gsmon-hash` unit, which covers 11b. State which remaining parts rely on rehearsal evidence, and have the owner accept that before S2.

**8. C5.3: the W1 check omits `AISERVER_IP`**
- **Weakness:** The earlier runbook always runs `sudo AISERVER_IP=<…> bash /root/w1_build.sh check`. This one drops the variable, so the check may fail or test the wrong thing.
- **Count:** The earlier runbook expected 30 passes and this one expects 32. Confirm the number.
- **Fix:** Supply the address from the `0600` scratch file, never typed. Redact before `tee`, and use `mktemp` instead of `/tmp/w1_chk.out`.

**9. C5 and section D: failure outcomes are missing**
- **Weakness:** C5 lists only the two successes. `FAILED_INSTALL` (80) can mean a partial transaction, and `installing` may remain. `FAILED_DOWNLOAD`, `FAILED_CG_NOT_EMPTY` and exit 1 with no word also have no instruction.
- **Fix for `FAILED_INSTALL`:** Keep both marks. Don't clear, rerun or reboot. Inspect `dnf history info last` and the journal, then decide with the owner.
- **Add to D:**
  - Any failure in C1–C3 means C5 doesn't run.
  - Every abort first removes that step's synthetic artifacts.
- **Ambiguity:** "If S1 also fails" implies re-running the checks on S1. Say whether that is intended.

**10. C5 and E3: prove a fresh login before closing the window**
- **Failure path:** A real update may replace `openssh`, `sudo`, `systemd` or the SELinux policy. Closing the only open connection could then lock the admin out.
- **Fix:** Before `ssh -O exit`, run `ssh -S none amdserver true`, plus a `sudo` check. This costs the owner one Titan touch.
- **Also:** Run C5 without `-tt`. A terminal hang-up could signal `dnf` mid-transaction, since it isn't started in its own session.

## Notes

11. **Versionlock count:** `dnf5 versionlock list` may print several lines per entry, so `wc -l` = 40 may not mean 40 locks **(belief)**. Compare the full output or the lock file's hash before and after. Record ROCm versions too, because C5's `rpm -q` covers only the kernel and `tailscale`.
12. **8c journal text:** The signal handler kills the download unit itself, so the log may read `download failed rc=…` instead of `stdout disconnect or signal…`. Accept either.
13. **Check 11 timestamp:** The regular `gsmon-status.timer` could also advance `status.json`. Compare the service's `InvocationID` or its journal as well.
14. **Drop counters:** C5 compares the whole run, so unrelated traffic can add drops. Investigate a nonzero result before blaming `needs-restarting`.
15. **Staging:** Create `staging-s1_1/` before `scp`. Also hash `/root/run/w1s1/s1_gs_update_deploy.sh`, since the revert depends on it.
16. **Dead-man's switch:** Add `--collect`, so a failed run doesn't block reusing the unit name.

## Answers to the five questions

| # | Answer |
|---|---|
| 1 | **Yes.** Paths, commands, expected output and exit codes match the deploy script. Both the S1 revert copy and the pre-S1 backup are preserved (only note 15). |
| 2 | **Mostly.** The dead-man's switch quoting is correct, and a lost session recovers within about 5 minutes. A rules file that won't load is the remaining way to end up with no table (4, 5). |
| 3 | **Not as written.** 8a should work, and C3's mode is right once the wrapper is fixed (2). 8b/8c need finding 3, and C4 needs findings 1, 6 and 7. Cleanup works on success but not on abort. |
| 4 | **Partly.** Both success paths are safe, and a real `unreviewed` mark is kept. Gaps are in 8, 9, 10 and 11. |
| 5 | **Yes, there are pitfalls.** The main one is `set -e` (2). The `grep -q` rule is right, and I found no caller-expanded globs under `sudo`. The rollback gaps are in 9. |

## Already good enough

- Files are copied to root-owned paths and then hashed by the owner, which closes the staging race.
- B3 is safe offline: the lock and mark refusals fire before any network step (`gs-update` lines 777–808).
- C1's test block correctly avoids `set -e`, so the restore commands run even though `gs-update` exits 77.
- Running the live update last and keeping guarded S1 as the revert target are both right.

Apply 1–10, send 0.2 to a fresh reviewer, then rehearse the exact scripts in the Proving Ground. This review doesn't authorize a deploy; only the owner does.
