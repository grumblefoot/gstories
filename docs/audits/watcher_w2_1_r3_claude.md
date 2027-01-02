# Security review: Watcher W2.1 (Round 3, Claude D6 final)

**LGTM with minor notes.** Both Round 2 findings (B1 and S1) are fixed. I found no privilege-escalation or secret-exposure path. Before the aiserver retry, fix note 1 and complete the Proving Ground rehearsal.

This was a read-only review: I did not run the test suite or inspect either live host. The `/usr/local/sbin -> bin` result comes from your brief. Claims marked **[belief]** come from experience, not from files I read.

## Blocking

None.

## Significant

None.

## Round 2 fixes checked

| Item | Status | Evidence |
|---|---|---|
| **B1:** import crash with symlinked `sbin` | Fixed | Both sides of the comparison are now resolved (`gs-watch-pull:36-39`, `gs-watch-liveness:25-28`). The symlink test is at `test_w2.py:885-895`. |
| **S1:** domain check read the wrong label | Fixed | Each program reports its own domain (`gs-watch-pull:549-577`, `gs-watch-liveness:87-88`). `check` rejects `init_t`, `unknown`, any other domain or a missing line (`w2_install.sh:356-389`). |
| **Note 1:** `auditd` must be active | Fixed | `w2_install.sh:866-868` |
| **Note 2:** denial details | Fixed | `w2_install.sh:399-419`, `881` |
| **Note 3:** old `initial/` backup overridden | Fixed | `w2_install.sh:561-563`, `572-574`; rollback falls back to `code_*` (`433-437`, `451-454`) |
| **Note 4:** `matchpathcon` missing | Fixed | `w2_install.sh:349-351` |
| **Note 6:** stale notes | Fixed | `W2_NOTES.md:3-5`, `33-36`; `SPEC.md:1242-1245` |

Self-reporting the domain is acceptable. `check` verifies that the programs are root-owned, and the query uses journald's trusted `_SYSTEMD_UNIT` field.

## Minor notes

1. **`check` can fail falsely if a pull is already running** (`w2_install.sh:848-863`). Fix this before the retry.
   - **Cause:** `SELINUX_DOMAIN` is logged when a run starts. If the timer's pull is still running, `systemctl start` joins it instead of starting a new one **[belief]**. The domain line then predates `check_ts`, so `check` reports it missing.
   - **When it could happen:** on a host that has been up for more than 2 minutes, `enable --now` should trigger a pull immediately **[belief]**. `W2_NOTES.md:51-53` runs `check` straight after `apply`, and a slow pull can take up to 20 seconds.
   - **Impact:** it fails closed, but could cause another needless rollback.
   - **Fix:** run `systemctl start` on each service once before recording `check_ts`, then start it again for the measured run.

2. **`ssh` could hit the same SELinux problem as W1's `chronyc`** (`gs-watch-pull.service:14`).
   - **Verified:** in W1, `NoNewPrivileges=yes` caused an `nnp_transition` denial when an `unconfined_service_t` program started `chronyc` (`nobility/proving_ground/HANDOFF.md:301-302`).
   - **Unknown:** W2's first try was blocked in `init_t`, so the files I read don't show `ssh` starting from the correct domain.
   - **[belief]** Fedora probably has no automatic transition for `ssh` here, so it should work. If it doesn't, the denial check will catch it.
   - **Action:** confirm in the SELinux-enforcing guest that the pull gets past `spawn_error` with 0 denials. The offline tests use a fake `ssh` and can't show this.

3. **Some tests don't exercise the real code path.**
   - The Note 3 test copies the guard's shell code instead of calling `do_apply` (`test_w2.py:855-863`), so a regression in the installer would go unnoticed.
   - No test confirms that either program's `main()` emits `SELINUX_DOMAIN`.
   - `do_apply` and the `auditd`/`ausearch` branches in `do_check` are still untested.
   - **Fix:** move the backup guard into a function that both the installer and the test call, and add a test of each `main()`.

4. **The symlink finding isn't recorded in the spec or notes** (`SPEC.md:1237-1245`, `W2_NOTES.md:22-36`). Section 9 is meant to hold live-host discoveries. Add that `/usr/local/sbin` points to `bin` on aiserver, so the programs physically live in `/usr/local/bin`.

5. **Optional hardening, carried over from Round 2.** A root-written drop-in with `IPAddressDeny=any` and `IPAddressAllow=<amdserver>` would limit where a compromised `gs-watch` could connect. It can wait until after W2.1.

## Already good enough

- **Import isolation:** neither `gs-watch` nor `osmon` can write to the import path.
- **Domain output:** the value is limited to a short, fixed character set, so it can't inject text into logs.
- **Sandboxing and SSH:** the units remain tightly restricted, host-key checking is strict, and remote error text never reaches the logs.
- **Apply and rollback:** backups happen before any change, and a failed apply restores the previous state.

## Before the retry

1. Fix note 1.
2. Run `apply`, `check` and `rollback` in the SELinux-enforcing Fedora 45 guest. Confirm both units report `unconfined_service_t`, `ssh` starts, and there are 0 denials.

## Verdict

**LGTM with minor notes**
