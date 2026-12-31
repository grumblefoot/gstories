# Security & Correctness Review: Proving Ground 0.3 (Round 4, Claude goldfish)

## Verdict: **LGTM** (no blocking findings)

B1 is closed. R3-2, R3-3 and R3-4 are fixed as specified, and R3-1 is mostly fixed. `pg_host_setup.sh apply`, then `fetch` and `create`, can go ahead.

I read the files but ran nothing, and first-boot behaviour is still untested.

**One gap in the brief:** I could not prove the other four files are unchanged. I had no hashing or diff tool, and the earlier reports record no SHA-256s. Their contents match the fixes and line references in rounds 2 and 3, they are consistent with the new `proving-ground`, and I found nothing new in them. Confirm with `jj diff` against the Round 3 commit when you record the hand-off SHA-256s.

## Blocking

None.

## Round 3 items

| Item | Result | Evidence in `proving-ground` |
|---|---|---|
| B1, path 1: interrupted `start` | Fixed | The exit trap stops the VM until the mark is written (`:194`, `:211-212`). After a SIGKILL there is no mark, so the next `start` stops the VM (`:176-183`) |
| B1, path 2: killed `create` | Fixed | `$READY_MARK` is written only after the snapshot (`:254-255`). `start`, `ssh` and `reset` all require it |
| B1, path 3: raw `systemctl start` or `restart`, then `ssh` | Fixed | The new `InvocationID` does not match the saved one, so `ssh` refuses (`:67-74`, `:262`) |
| R3-1 | Mostly fixed | See R4-1 |
| R3-2 | Fixed | The helper's 80 one-second waits put a timed-out stop at 80 s or more, so `create` refuses the snapshot (`:250-253`). See R4-3 for a separate edge case |
| R3-3 | Fixed for `start` | It no longer opens the disk with `qemu-img`. See R4-4 for `status` |
| R3-4 | Fixed | The early-return branch writes `.sha256` after verifying the image (`:99-101`) |
| N13 | Accepted residual | The untrusted-file warning still has to go into the job 2 runbooks. It does not address the disk-filling risk |

**The marks are protected from the service:** `gs-proving` owns `$BASE`, but the unit's `ProtectSystem=strict` and `ReadWritePaths=.../vm` stop the service writing there.

**No regressions found:** failed checks stop the VM, a successful `start` leaves it running, and a non-zero exit from `proving-ground ssh` does not stop it.

## Non-blocking

- **R4-1. The fence summary can still overstate the tailnet result (`:151`, `:166-167`).**
  - **Weakness:** One reachable target sets `host_reached=1`. If only the LAN router answers the host, the summary still says "tailnet/LAN/link-local blocked", although the tailnet probe was inconclusive. The per-target lines remain accurate.
  - **Fix:** Name only the targets the host could reach. About 3 lines.
- **R4-2. The `InvocationID` is read after the check (`:207-211`).**
  - **Weakness:** If another session restarts the unit during or just after `fence_check`, the new run can be recorded as verified. This needs a concurrent action by `osmon`, and the unit's address rules still apply.
  - **Fix:** Read the ID before `fence_check`, then require the same value afterwards. About 2 lines.
- **R4-3. `create` can snapshot after a crash (`:249-254`).**
  - **Weakness:** If qemu dies after cloud-init finishes but before `cmd_stop`, the stop returns at once and passes the 80 s test. The `|| true` on line 249 hides the lost connection.
  - **Fix:** Add `active || die ...` just before the timed stop. One line.
- **R4-4. Some paths still trust `vm/` after a qemu escape.**
  - **`status` (`:277`):** It opens the service-writable qcow2 as `osmon`, with no symlink check. This is the R3-3 risk in another command. Print whether `$READY_MARK` exists instead.
  - **`reset` (`:267-269`):** It checks for symlinks before stopping the VM, so the disk could be swapped in between. Check again after `cmd_stop`.
  - **`create` (`:226`, `:237`):** `-e` is false for a dangling symlink, so `qemu-img create` could write through one as `osmon`. Refuse if `$VM_DIR` already exists.
  - **Cost:** About 3 lines in total. Until then, use only `destroy` and then `create` after a suspected escape.

None of these needs another review round. If you take them, a check of the diff is enough.

## Residual risks

- **Escape from qemu or passt:** The process could still reach aiserver's `127.0.0.1` services and any host Unix sockets that are not hidden.
- **`console.log`:** Guest root can fill the host's `/var`. Treat the file's contents as untrusted.
- **Direct SSH:** Running `ssh` with the key bypasses the fence gate. Runbooks should use only `proving-ground ssh`.
- **Internet dependency:** `start` fails if `fedoraproject.org` is unreachable. That is the safe direction.

## First-boot checks

1. `pg_host_setup.sh check` ends with `check: OK`.
2. `create` logs all four targets as blocked. Look for `host reachable` on `100.100.100.100/53`, because otherwise the tailnet probe proves nothing.
3. The journal and audit log show no SELinux denials, no qemu sandbox or passt failures, and no systemd warning that IP address filtering is unsupported.
4. After `systemctl restart proving-ground.service`, `proving-ground ssh` refuses to connect. This tests the B1 fix directly.

## Verified and inferred

- **Verified by reading:** The table results, R4-1 to R4-3, and the missing checks in R4-4.
- **From earlier briefs, not rechecked:** `/dev/kvm` mode, CHECKSUM format, systemd's allow/deny order, `passt(1)` syntax, and the `bash -n` and `systemd-analyze verify` results.
- **Inferred from experience:** How `qemu-img` handles crafted headers and dangling symlinks, bash running the exit trap on SIGINT and SIGTERM, and systemd's warning when IP filtering is unavailable.
