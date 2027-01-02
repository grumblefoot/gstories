**Verdict: not ready.** There is one blocking finding, in the new C2.2 driver, and the fix is to delete two lines. Everything from Round 2 outside the driver is resolved.

I read only the five files the brief leads to and ran nothing. Points marked **(belief)** rest on how OpenSSH, sudo or systemd behave in my experience.

## Blocking

**1. C2.2: an unbounded read can stop the SIGKILL backstop from ever running (lines 464–465)**
- **Weakness:** After cutting the client, `no_tty` mode calls `proc.stdout.read(4096)`, which blocks until 4096 bytes or EOF. The window uses a multiplexed connection, and an SSH mux client passes its stdout and stderr to the master process. The master can keep the stderr copy open until the remote command exits **(belief)**. Killing the client therefore doesn't guarantee EOF.
- **Failure path:** If `gs-update`'s disconnect guard works, this costs about 5 s. If it fails, the driver hangs before both the 15 s settle loop and `guard_and_kill_backstop()`. The download then finishes and a real install can run unattended. That is exactly the case the backstop exists for.
- **Fix:** Delete lines 464–465. `captured` is never printed or checked, so nothing is lost.
- **Rehearsal:** Use a multiplexed connection, and include a stub `gs-update` that ignores the disconnect. Without multiplexing, the rehearsal wouldn't show this bug.

## Should-fix

**2. C2.2: the backstop can report `NO_INSTALL_DETECTED` too early, or be skipped**
- **Too early (lines 404–418):** It kills the download unit and checks the marks at once, without waiting for `gs-update` to exit. If the download has just finished, `gs-update` may be in its `rpm -qa` snapshot (line 916), before it writes `installing`.
- **Skipped (lines 447–453, 515–516):** A probe or `ssh_root` timeout goes straight to `finally`, which only closes the client.
- **Fix:** After the kill, wait for the lock before checking the marks. Also call the guard on every exit that isn't a pass.
  ```bash
  flock -w 30 /run/gs-update.lock true || { echo "STOP_STILL_RUNNING"; exit 0; }
  ```

**3. C2.2: a failed `no_tty` run goes straight on to `pty`, and evidence is deleted (lines 327, 363, 518)**
- **Weakness:** The `for` loop ignores the driver's exit code. The next pre-check then runs `rm -f last-run.json` whatever the file says. Section 9 row 3 says it is deleted only for `failed_download`, which isn't true here.
- **Failure path:** The disconnect guard fails and the run ends as `ok_none`, with no marks. The `pty` pass then erases that record and starts another full `gs-update`.
- **Fix:** Put `|| break` after the `PY` heredoc command (on the `<<'PY'` line). In the pre-check, delete `last-run.json` only if it says `failed_download`, and stop on anything else.

**4. C2.2: an ordinary download failure can count as a pass (line 510)**
- **Weakness:** The journal check accepts `download failed rc=` in both modes. A mirror or network error after `active` was seen satisfies every assertion, even if the disconnect guard did nothing.
- **Why it's there:** `pty` mode legitimately needs that string. The SIGHUP handler kills the unit, and the wait loop then exits through the ordinary failure branch (lines 740–744, 880–891).
- **Fix:** In `no_tty`, accept only `stdout disconnect or signal during download; aborting`. In both modes, also require proof of the kill **(belief on the exact wording; confirm it in rehearsal)**:
  ```bash
  UOUT=$(journalctl -u gs-update-dl.service --since "@{t_drop}" --no-pager -o cat)
  grep -E 'code=killed, status=9' <<<"$UOUT" >/dev/null
  ```

**5. C2.2: the rehearsal can't run this exact text through `proving-ground ssh`**
- **Weakness:** Line 324 says the same driver runs with that transport, but `"ssh"` is hardcoded at lines 346, 424, 433 and 448. Only the target can be changed.
- **Fix:** Read the command from a variable, for example `shlex.split(os.environ.get("SSH_CMD", "ssh"))`. Alternatively, rehearse through a plain SSH alias, which also allows multiplexing.

**6. C5: the live `ssh` breaks the runbook's own stdin and redaction rules (line 690)**
- **Weakness:** It has neither `-n` nor `</dev/null`, so it can swallow the following `printf` line if the block is fed through stdin. Its stderr is also unredacted, and a dropped connection can print the host's address **(belief)**.
- **Fix:** Use `ssh -n -T`, and send stderr to a `0600` scratch file that is redacted before display. Remote stdout stays `sshd`'s direct pipe.

## Notes

7. **Fast downloads:** `gs-update` checks for a disconnect every 5 s. If the download ends first, it aborts safely with `stdout disconnect before offline install; aborting` (line 918). The driver reports that as a failure. Treat it as inconclusive and repeat the mode.
8. **Empty IP files:** `redact()` silently does nothing if a scratch file is empty. Assert that both are non-empty.
9. **Clock skew:** `t_drop` is aiserver's time but filters AMDServer's journal. Take it from AMDServer in the pre-check, so `pty` can't match a line from `no_tty`.
10. **Metadata side effect:** `dnf clean metadata` clears every repo's metadata, while `gs-update` refreshes only `fedora` and `updates`. This is harmless to the stack, but worth recording.
11. **P0 scope:** It names only the C2–C4 blocks. Add A1, B3, C1 and the C5 verification block. A1's `== 40` assertion and its `rpm -q` also need every locked name to be installed. If not, A1 stops early, before anything has changed.

## Answers to the questions

| # | Answer |
|---|---|
| 1 | **Finding 1: yes**, in C2.8a, C2.2 and C3. An `nft` error now stops the script too. **Finding 2: not completely.** The driver exists and defines the "never active" case, but that path can hang (1) or report too early (2). |
| 2 | **Mostly.** Findings 4, 5 and 6 are resolved. Finding 3 is resolved in B3, C1.2 and C2.8a, but not in the C2.2 pre-check (3). Notes 7–11 are handled, though the note 7 fix introduced finding 6. |
| 3 | **Yes:** findings 1–5 and notes 7–10. I found no stdin or PTY leak in the driver, and no unredacted output while both IP files are non-empty. |
| 4 | **Not yet.** Fix 1–6 first, then rehearse the exact text. |

## Verified and good enough

- **Driver basics:** The f-string braces are right, and each child process has its own stdin. `SETTLED` can't come before `last-run.json` is written, because `gs-update` removes `running` afterwards.
- **B3:** `download` mode passes the same lock and mark checks and can never install. Cleanup removes only the synthetic marks.
- **C1:** The stop is confirmed before `gs-update` runs, the restore order is right, and the `FATAL` instructions are clear.
- **C4:** Both `LoadState` checks come before the traps.
- **C5 and E2:** The lock comparisons run as root, `FAILED_INSTALL` keeps the marks, and a failed fresh login keeps the master session open.
- **Deploy and revert:** The commands and expected output match the deploy script.

The next review only needs to cover the changed driver and the C5 command. This review doesn't authorize a deploy; only the owner does.
