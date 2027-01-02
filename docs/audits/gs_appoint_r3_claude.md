**Verdict: LGTM**, with no blocking or should-fix findings and six optional notes. This is conditional on Royalty's own test run being green. I had no shell, ran nothing, and found no recorded test result in the files I read (note 1).

## Round 2 fixes

All are resolved in the files:

| R2 finding | Status |
|---|---|
| 1. NOTES claimed a `restorecon` test that didn't exist | The test now runs a real failing stub through `subprocess.run` (`tests/test_gs_appoint.py:660-689`). `NOTES.md:120-127` matches. |
| 2. Ctrl-C after the rename deleted the snapshot | A caller-owned `committed` flag is set after `os.replace` (`gs-appoint:582-585`) and tested before cleanup (`:761-776`). The `KeyboardInterrupt` case is tested (`tests:713-731`). A tiny window remains (note 2). |
| 3. Rollback's missing-lock branch was untested | Tested at `tests:1099-1107`, and the lock's `0600` mode is asserted at `:1056`. |
| Lock file missing from the NOTES table | Added at `NOTES.md:13`. |

## Findings

**1. note: two subprocess tests may depend on Python version behaviour, and the exact test command isn't written down.**
- **Weakness:** The snippets at `tests:536-548` and `:901-912` load `gs-appoint` without registering it in `sys.modules`; the main loader does register it (`:45`). `gs-appoint` combines `from __future__ import annotations` with `@dataclass`. On Python versions I know, that raises `AttributeError` when the module is unregistered. I couldn't check 3.15.3, because its library is outside my permitted folder.
- **Failure path:** If 3.15.3 still does this, both tests fail visibly. The installed program is unaffected, since it runs as `__main__`.
- **Related:** `NOTES.md:108` gives only `/usr/bin/python3 -IB -m unittest`. I believe `-I` stops unittest importing a test by repo path.
- **Fix:** Add `import sys; sys.modules['m'] = m` (and `'g'`) before `exec_module`. Put the full command in NOTES, for example `/usr/bin/python3 -IB royalty/succession/tests/test_gs_appoint.py`.
- **Owner cost:** none. If the suite is already green, only the command needs adding.

**2. note: a Ctrl-C landing during the rename can still delete the snapshot** (`gs-appoint:582-584`).
- **Failure path:** If SIGINT arrives while `os.replace` is running, Python can raise `KeyboardInterrupt` before `committed[0] = True`. The new file is then live, but `run_writer` removes the copy of the old one. Only the owner can trigger this, and the live file stays valid.
- **Fix:** Set `committed[0] = True` just before `os.replace`, and reset it to `False` only if `os.replace` raises `OSError`. When in doubt, the snapshot is kept.
- **Owner cost:** none; about 4 lines.

**3. note: the installer's check can pass a crashing `--check`** (`gs_appoint_install.sh:253-255`).
- **Failure path:** With no appointments file, any exit `1` counts as "reports absent cleanly". An uncaught Python traceback also exits `1`. The `--help` check catches load failures, but not a fault inside `run_check`.
- **Fix:** Capture stderr and also require `*"does not exist"*`, using a bash `[[ ]]` match.
- **Owner cost:** none. Until it is fixed, the Proving Ground should look at the actual `--check` output as well as the count.

**4. note: text typed before the prompt counts as the answer** (`gs-appoint:469-480`).
- **Failure path:** The terminal's input queue isn't cleared before the prompt. If a pasted block has a `yes` line after the command, it approves a diff the owner hasn't read. NOTES's own blocks contain no such line, and `osmon` can't type into the admin session.
- **Fix:** Call `termios.tcflush(tty_fd, termios.TCIFLUSH)` just before the prompt. The pty tests queue their answer early, so they would need to send it after the prompt appears.
- **Owner cost:** none in use, but some test rework. Leaving it is reasonable.

**5. note: the installer checks who owns its source, but not the mode or location** (`gs_appoint_install.sh:53-64`).
- **Failure path:** A root-owned but group- or world-writable source would pass. So would a root-owned folder inside a parent that `osmon` can write to, where the folder could be swapped after the check. The NOTES route avoids both by using a `0700` folder under `/root/run/`.
- **Fix:** Require `SRC_DIR` to equal `/root/run/succession` (as a variable the test harness can reassign), and refuse group- or other-writable sources.
- **Owner cost:** none if NOTES is followed.

**6. note: Ctrl-C at the `yes` prompt prints a traceback** (`gs-appoint:908-916`).
- **Failure path:** `main()` doesn't catch `KeyboardInterrupt`. Nothing is written and the exit is non-zero, so it is safe but may alarm the owner.
- **Fix:** Catch it in `main()` and return 130. The message should say "interrupted; run `--check`", not "no change", because the rename may already have happened. The test at `tests:728` would then expect exit 130.
- **Owner cost:** none.

## Verified from the files

- **Validation:** The header, regexes, real dates, `active`/`ended` rules, one active line per role and highest-plus-one all match draft 0.2. So do the Generation 1 exception and the `--end-gen` refusals (`gs-appoint:44-67, 106-253, 620-683`). Where the `review` path rule is stricter than the design, it only refuses more.
- **Writing:**
  - The preview comes before confirmation, and only an exact `yes\n` from a real terminal is accepted.
  - The lock is held for the whole run.
  - Snapshots use `O_EXCL`, end at `0444`, and are skipped on first creation.
  - Owner, mode and label are set before the rename, with file and folder `fsync`.
- **Checking:** `--check` returns 0, 3 or 1 as designed, with usage errors returning 2. It checks the owner and mode of the file and both folders, and refuses symlinks (`:326-389, 686-718`).
- **Paths:** They are constants. My search found no `environ` or `getenv` in the program.
- **Installer:**
  - My search found no `sudo` or `grep`.
  - It checks `bin_t` on both the symlinked and resolved paths, replaces the program by rename, and never writes the appointments file.
  - Rollback refuses on an appointments file, a snapshot, an unexpected entry or a held lock. It checks again under the lock and uses only `rmdir` on folders.
- **Races from `osmon`:** I found none on the documented route. Every path used after staging is in a folder only root can write, and NOTES hashes the root-owned copies.
- **Tests and NOTES:** Every case in HANDOFF item 3 has a test. Constants are changed only in-process or in temporary copies, so no production check is weakened. The commands and the `10/10` and `4/4` counts match the code. I saw no secrets, addresses or household names.

## Believed, not verified

- **From experience:** bash and `flock` file-descriptor behaviour, `matchpathcon -V` exit codes, pty behaviour, rename durability, and the Python behaviour in notes 1 and 2.
- **From the brief:** the host's symlinks, labels and versions.
- **Still to be proven by the rehearsal:** real SELinux labelling.

## Already good enough

Spend no more effort on field validation, fixed paths, locking, snapshot creation or the rollback guards.

This LGTM authorizes no merge, rehearsal or install; only the owner does. If any note is applied, the file hashes change, so the return to Royalty must list the new ones.
