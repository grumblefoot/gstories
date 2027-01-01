# S1.1 Round 2 review (final Claude Opus D6): **LGTM with minor notes**

There are no blockers, and nothing in the code has to change before the Proving Ground rehearsal. Settle Note 1 before the deploy window. It concerns which version a rollback restores.

This was a static review. I did not run the tests, compute any SHA-256, or diff against the live `72187d3e`. The owner's hash check and a recorded 27/27 test run are still needed.

## Verified from the files

**1. `.wants/` fallback matches W1.2: pass**
- **Fail-fast:** an exception or a non-zero exit from `list-units` returns `None` before the fallback (`amdserver/e8/h1/gs-update:493-496`). W1.2 does the same (`nobility/watcher/w1/gsmon-status:526-529`).
- **Fallback:** it uses `os.scandir`, `is_symlink()` and the name regex, and returns a unit only when exactly one matches. `OSError` returns `None` (`gs-update:512-523`). The logic is the same as `gsmon-status:552-563`.
- **Shared definitions:** the directory, the four running states and the ranking are the same. The regexes differ only in `\A` versus `^`, which are equivalent here, and both reject the bare template `llm-chat@.service`.
- **No guessing:** `list-unit-files` and `hauhau` appear only in comments and docstrings.
- **Query command:** W1.2 uses `systemctl show` and S1.1 uses `list-units`. The brief specifies this, and the failure behaviour is the same.

**2. `forebuilding.service`: pass**
- It is in `STATIC_STACK_UNITS` (`gs-update:68`), and the full list matches Contract v1.1 §2.3.
- It goes through the existing scan path, so the N3 limits apply:
  - PIDs come only from `cgroup.procs`.
  - Each maps file is capped at 4 MiB.
  - The 10 s deadline is checked per unit and per PID.

**3. `PLAN.md` v0.10: pass**
- The rollback path (`PLAN.md:130`) matches where the window plan leaves the script.
- The scan text (`PLAN.md:60-68`) matches the code.
- The clearing warning (`PLAN.md:80-88`) covers `installing` with or without `unreviewed`. Its command opens the lock in place and refuses if it is held.

**4. Tests and root security: pass**
- There are 27 test methods.
- The `forebuilding` mapping is counted in `test_s1.py:599-618`.
- The fallback tests (`test_s1.py:620-673`) cover:
  - zero, one and two symlinks
  - a regular file and the bare template
  - a missing directory
  - `list-units` returning non-zero or raising an exception
- Both failure cases run with exactly one valid symlink present, so they do prove there is no fall-through.
- Both Hermes Round 1 action items (version stamp and exception test) are resolved.

**No new root attack path found**
- The scanned directory sits under `/etc/systemd/system`, and production has no argument or environment override for it.
- The code uses only the symlink's name and never follows its target.
- The name is regex-checked and passed as a list argument with no shell. It always starts with `llm-chat@`, so it cannot be read as an option.
- The result affects only `services_waiting_count` and the flag derived from it. It does not affect marks, locks, the install decision or the exit code.

## Minor notes

**Note 1: rollback skips S1 and restores the unguarded pre-S1 script (settle before deploy)**
- **Weakness:** `apply` keeps an existing backup (`s1_gs_update_deploy.sh:54-60`), and `rollback` always restores `gs-update.pre-s1`. Rolling back a faulty S1.1 therefore removes all of S1's guards, and the script itself warns that pre-S1 ignores the marks (line 163).
- **Failure path:** S1.1 misbehaves, the owner runs the documented rollback, and the next manual `gs-update` installs over an existing `unreviewed` or `installing` mark. The sudoers check limits this to owner runs before S2.
- **Control:** stage S1.1 in its own root-owned directory, such as `/root/run/s1_1/` with `h1/gs-update` inside. Leave `/root/run/w1s1/h1/gs-update` at `72187d3e`. To go from S1.1 back to S1, run `sudo bash /root/run/w1s1/s1_gs_update_deploy.sh apply`. Keep `rollback` for a full return to pre-S1.
- **Cost:** one extra directory and two lines in `PLAN.md`. No code change.

**Note 2: `SPEC.md` still has the old method for S2 (fix before S2 is built)**
- `SPEC.md:203-206` tells `gs-svc restart llm-chat` to use `list-unit-files`, which misses instances enabled through `.wants/`. On AMDServer, restarts would probably be refused with exit `83`. That fails closed, but automatic recovery would not work.
- `HANDOFF.md:38-43` already assigns this fix to S2.
- `SPEC.md:344-348` also leaves `forebuilding` out of the scan list.

**Note 3: a failed `llm-chat` lookup is silent (optional)**
- If `list-units` fails, `llm-chat` is left out of the scan and nothing is logged, so the count could be one too low. Returning `None` is correct for parity.
- A fixed-word journal line in `scan_stack_deleted_usr` would make it visible. This can wait for the next edit, because any code change now needs a new hash and review.

**Note 4: outdated text (cosmetic)**
- The `gs-update:4-5` docstring cites PLAN v0.9 and Contract v1.0.
- `PLAN.md:4` says "Nothing here is built", although S1 is live.
- `PLAN.md:92-95` and `400-406` still describe the v1.0 freeze as pending.
- `HANDOFF.md` has no S1.1 build entry in its status section. It needs one with the new hashes and test result.

**Note 5: small test gap (optional)**
- No test has a running instance and a different enabled symlink together, which would prove the running one wins. Nor does any test list a loaded but `inactive` instance and then use the fallback. The code handles both correctly (`gs-update:498-509`).

## Believed, not verified
- `systemctl list-units` exits `0` when nothing matches, and its piped output does not shorten unit names. The rehearsal should confirm both on the castle's systemd version.
- The fallback will rarely change the count. It runs only when no instance is in a running state, and a stopped unit normally has no processes to scan.

## Already good enough
The lock handling, mark ordering, atomic writes, offline install flags and scan limits need no further work for this increment.

**Verdict: LGTM with minor notes.**
