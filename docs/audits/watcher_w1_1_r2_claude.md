# D6 review: Watcher W1.1, round 2

## 1. Verdict: **Needs rework** (one blocking bug, small fix)

NS1, NS2, NS3 and N6 are fixed, and I found no new lockout or security hole. However, the new freshness test in `check` is invalid Python. `check` can therefore never pass, `cancel` will always refuse, and the dead-man's switch will roll back every deploy.

**What I could not check:** I only had file reading and search, limited to this worktree. I did not run the tests, `sshd -T`, `journalctl` or any hash checks. The "36 passed" result is the brief's claim, although I do count 36 test cases.
- `[V]` means verified by reading the repo.
- `[E]` means tool, kernel or systemd behaviour I know from experience.

Paths are under `nobility/watcher/`. "build" is `w1/w1_build.sh`, "status" is `w1/gsmon-status`.

## 2. Findings

### Blocking

**R2-B1: `check` always fails, so W1.1 can never be kept** (build:377)
- **Weakness:** the Python code sits inside bash single quotes, so its backslashes reach Python unchanged `[V]`. Python then sees `{d[\"units\"].get(\"spm-postgres\")}` inside an f-string. That is a `SyntaxError` in every Python version `[E]`: before 3.12, backslashes aren't allowed there, and from 3.12 it fails as an "unexpected character after line continuation character".
- **What happens:**
  1. The script fails to compile before any assertion runs, so line 381 reports "failed freshness/egress validation" on a healthy host.
  2. `cancel` refuses (build:440), and the host rolls back after 10 minutes.
  3. This fails safe, but the message is misleading. It could tempt someone to stop the timer by hand and skip the safety checks.
- **Why the tests missed it:** `bash -n` doesn't parse the embedded Python, and no test runs this part.
- **Fix:** drop the f-string on that line:
  ```python
  print("age=%ds" % age, "spm-postgres=%s" % d["units"].get("spm-postgres"), "time_sync=%s" % d.get("time_sync"))
  ```
  Move the validator into a helper that can be sourced with `W1_BUILD_LIB_ONLY=1`. Test it with a good status, a stale one, and one with `egress_rules_active: false`.
- **Cost to owner:** one more short review round.

### Should fix
None.

### Notes

1. **The hangup rollback probably won't run** `[E]` (build:211, 432).
   - **Cause:** a dropped session also sends `HUP` to the `tee` logger. The trap's first `echo` then writes to a closed pipe, and `SIGPIPE` can kill the script before `do_rollback` starts.
   - **Impact:** a partial install with no timer armed. sshd has not been reloaded at that point, so this isn't a lockout.
   - **Fix:** use `exec > >(trap '' HUP INT TERM; exec tee -a "${LOG}") 2>&1`, and put `trap '' PIPE` first in both the trap and `do_rollback`.
2. **Some `journalctl` failures still report zero** (status:1155-1158).
   - **Cause:** `journalctl` also uses exit code 1 for ordinary errors `[E]`, and stderr is discarded `[V]`. Such an error looks like "no matches", so nothing is carried forward. My round 1 advice on exit code 1 was too loose here.
   - **Related:** without `-q`, a real no-match may print `-- No entries --` `[E]`. That takes the carry-forward path, which is harmless.
   - **Fix:** add `-q`, and treat exit code 1 as "no matches" only if stderr is also empty.
3. **An AER flood can hide later errors** `[V]` for the logic, `[E]` for the output order. Output is oldest first, so once 4 MiB of matches exist, new `mce` or GPU errors are cut off and the counts freeze until reboot. Querying AER separately from the other three fixes it.
4. **The key-line check accepts any `from=` value** `[V]` (build:336), including `from="*"`. sshd's `AllowUsers gsmon@<ip>` still limits the address. Comparing with the expected address would be stricter.

## 3. Round 1 items

| Item | State | Evidence |
|---|---|---|
| **NS1** | Resolved | An error word is now required (status:171-173). The clean-boot line is a negative test (tests:480). |
| **NS2** | Resolved | JSON records, split on `"\n"` only, and `\A` matching on the whole message (status:1161-1177). Counts carry forward for the same `boot_id` on timeouts and most errors; see note 2. |
| **NS3** | Resolved | Pre-filter, 4 MiB cap and `OOMPolicy=continue` (`gsmon-status.service`:14). See note 3. |
| **N6 / note 8** | Resolved | `SPEC.md`:177-178 and `W1_NOTES.md` §2.5 agree with the code. |
| **Note 1** | Resolved | build:147-148, 174 |
| **Note 2** | Partly resolved | A missing marker now leaves the file alone (142). For `HUP`, see note 1 above. |
| **Note 3** | Resolved | The service and timer are checked before and after the stop (441-453). |
| **Note 4** | **Broken** | R2-B1 |
| **Note 5** | Resolved | Output is captured first, and the pattern fits the rule at `amdserver/e8/h1/egress.nft`:39. |
| **Note 6** | Resolved | build:410 |
| **Note 7** | Resolved | The hash is no longer printed (309), and exactly one `gsmon` entry is required (82-95). |
| **Note 9** | Resolved | build:334-340; see note 4 above. |
| **Note 10** | Resolved | `W1_NOTES.md`:27 |
| **Note 11** | Resolved | One batched call. I now total about 63 s of worst-case timeouts, against the 120 s limit. |
| **Note 12** | Resolved | Recorded for discovery (`W1_NOTES.md`:91-92). |
| **Note 13** | Resolved | `SPEC.md`:115 |

## 4. Already good enough

- **sshd safety:** `sshd -t` runs first, the timer is armed before the reload, and rollback restores sshd first.
- **Forged kernel lines:** process names are limited to 15 characters `[E]`, too short to imitate any of the four anchored patterns.
- **Capped reader:** overflow, timeout and truncation are all handled, and truncation is only enabled for the journal query.
- **`gsmon-dump`, the sandbox and the `spm-postgres` handling:** no further work needed.

**Next step:** fix R2-B1 and add its test, then send that diff for round 3. I'd include notes 1 and 2 in the same change, since both are only a few lines. Notes 3 and 4 can wait. If the fix is clean and nothing else changes, I'd expect round 3 to be an LGTM.
