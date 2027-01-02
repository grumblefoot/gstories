# Security review: Watcher W2.1 (Round 2, Claude D6 final)

**Verdict up front: Changes requested.** I found no privilege-escalation or secret-exposure path. However, two problems could make the aiserver retry fail again, and the offline tests can't catch either one.

This was a read-only review. I did not run the test suite. My tools were confined to the worktree, so I could not inspect the live filesystem, SELinux policy or journal. Claims that depend on those are marked **[belief]**.

## Blocking

### B1. Both programs crash on import if `/usr/local/sbin` is a symlink to `bin`
**Where:** `gs-watch-pull:33-41`, `gs-watch-liveness:22-29`, `test_w2.py:865-868`

- **Verified:** the script directory comes from `Path(__file__).resolve().parent`, which follows symlinks. It is then compared with the literal `/usr/local/sbin`.
- **[belief]** Since Fedora 42's bin/sbin merge, default installs make `/usr/local/sbin` a symlink to `bin`. Both hosts run Fedora 45. An upgraded host may still have a real directory.
- **Failure path:**
  1. The directory resolves to `/usr/local/bin`, so the comparison fails.
  2. The fallback searches `/usr/local/bin` for `schema.py`, which is not there.
  3. Both services die with `ModuleNotFoundError`, `check` fails, and W2 rolls back a second time.
- **Security impact:** availability only, because the fallback directory is still root-owned.
- **Why tests miss it:** they pass the literal `/usr/local/sbin` to the helper and never go through `resolve()`.
- **Fix:** compare with `INSTALLED_SBIN_DIR.resolve()` in both programs, and add a test using a symlinked sbin directory.
- **Confirm on aiserver and in the guest:** `readlink -f /usr/local/sbin`

## Significant

### S1. The domain check probably reads systemd's label, not the program's
**Where:** `w2_install.sh:352-396`, `826-827`, `844-845`; `W2_NOTES.md:32-33`; `SPEC.md:1244`

- **Verified:** both units log through `StandardError=journal`, and `check` treats `_SELINUX_CONTEXT` on those records as the program's domain. The royal chat asked for something else: the context while the unit runs, or from `ExecMainPID` (`nobility/watcher/ANSWERS.md:28-29`).
- **[belief]** For stdout/stderr streams, journald takes the label from the socket peer when the connection is made. systemd makes that connection before `exec`, while still in `init_t`.
- **Impact:** a correctly transitioned service would still be reported as `init_t`, so `check` would always fail. It fails closed, but it is not valid proof, and it would trigger the runbook's rollback rule.
- **Why tests miss it:** `test_w2.py:912-949` uses hand-written JSON that assumes the label is right.
- **Fix:** have each program log a fixed-format line with the type from its own `/proc/self/attr/current`, and have `check` require `unconfined_service_t`. Self-reporting is acceptable because `check` already verifies that the binaries are root-owned.
- **Confirm first:** run this as root against the W8a service, which already runs from the same directory. If stdout records say `unconfined_service_t`, this finding is void.
  ```
  journalctl _SYSTEMD_UNIT=gs-aiserver-status.service -n 5 -o json --output-fields=_TRANSPORT,_SELINUX_CONTEXT
  ```

## Minor notes

1. **The AVC gate can pass with auditing off** (`w2_install.sh:848-855`). If `auditd` is stopped, `ausearch --input-logs` searches old logs and returns `<no matches>`, which counts as OK. Require `systemctl is-active auditd` first.
2. **AVC failures are hard to diagnose** (`w2_install.sh:856-860`). The gate is host-wide, as the royal chat asked, but prints only a count. An unrelated desktop or VM denial would look like a W2 failure. Print each denial's `comm`, `scontext` and `tcontext`.
3. **An older `initial/` backup can be overridden** (`w2_install.sh:543-556`, `416-443`).
   - `apply` adds new `lib_*` and `legacy_*` tags to the pre-W2.1 backup, and restore prefers them over the original `code_*` tags.
   - If old programs are still in `/usr/local/lib/gs-watch` at the first W2.1 `apply`, a full rollback restores them despite `code_*.absent`.
   - They would be inert, since the units are removed. Skip the new tag when a `code_*` record exists, and test that mixed state.
4. **`matchpathcon` is skipped silently when missing** (`w2_install.sh:343`). Round 1 raised this too. The `bin_t` check still applies, so a `WARN` line is enough.
5. **Installer branches lack tests.** `do_apply` and the `ausearch` result handling in `do_check` are never exercised. The Proving Ground rehearsal should be mandatory before the retry.
6. **Stale statement** (`W2_NOTES.md:4`). It says no aiserver changes have been made, but the first try left the `gs-watch` account, its key and the empty data folder (`ANSWERS.md:11`).
7. **Optional hardening for the pull unit** (`gs-watch-pull.service`). A root-written drop-in with `IPAddressDeny=any` and `IPAddressAllow=<amdserver>` would limit where a compromised `gs-watch` could connect. It also keeps the address out of git.

## Already good enough

- **Symlink and TOCTOU safety:** root-owned parents stop `gs-watch` swapping its directories. Work inside them runs as `gs-watch`, and the public key is read with `O_NOFOLLOW` and a size cap.
- **Path overrides:** `W2_*` variables are ignored when the installer is executed directly (`w2_install.sh:19-35`).
- **Apply and rollback:** backups happen before any change, errors restore `last-apply/`, and rollback reports timers that stay active.
- **Import isolation:** no path writable by `gs-watch` or `osmon` is searched, even in the B1 failure case.
- **Sandboxing:** `NoNewPrivileges`, strict filesystem protection and empty capabilities are in place. Liveness also has no network and cannot see the SSH key. W1's rehearsal shows `NoNewPrivileges` does not block the move to `unconfined_service_t` (`nobility/proving_ground/HANDOFF.md:301-302`).
- **SSH and input handling:** host-key checking is strict, the remote command is fixed, output is capped, and remote stderr never reaches the logs.

## Before the retry

1. Fix B1 in both programs and add the symlink test.
2. Run the S1 command, then replace the domain check if the label is `init_t`.
3. Rehearse `apply`, `check` and `rollback` in the SELinux-enforcing Fedora 45 guest.

## Verdict

**Changes requested**
