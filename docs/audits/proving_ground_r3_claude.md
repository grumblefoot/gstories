# Security & Correctness Review: Proving Ground 0.3 (Round 3, Claude goldfish)

## Verdict: **Changes required** (1 blocking, small, in `proving-ground` only)

I found nothing blocking in the four root-installed files, so `pg_host_setup.sh apply` can go ahead. The blocker is a remaining gap in B1. Fix it before `create` or any rehearsal.

I read the files but ran nothing. First-boot behaviour is untested.

## Blocking

### B1 (remaining part). `start` and `ssh` accept a running VM whose fence was never checked
**Where:** `proving-ground:157`, `:166-178`, `:33`, `:247`

- **Weakness:** `cmd_start` returns success with "already running" before it reaches the clean-snapshot test or `fence_check`. The exit trap stops the VM only when `CREATING=1`, so an interrupted plain `start` leaves it running. `ssh` checks nothing.
- **Path 1:** `start` can wait over four minutes for SSH. Ctrl-C, a dropped session or an agent's tool timeout ends it after line 166 but before the fence check finishes. The next `start` reports success, and the rehearsal runs unchecked.
- **Path 2:** `create` is killed with SIGKILL, so its trap never runs. `start` then accepts the VM even though it has no `clean` snapshot.
- **Path 3:** `systemctl start proving-ground.service`, which polkit allows, followed by `proving-ground ssh` skips the check entirely.
- **Impact:** The systemd address rules still apply in all three cases. What is lost is the proof that they work, which the hand-off requires before any rehearsal.
- **Fix:**
  1. When `fence_check` passes, save the unit's current `InvocationID` to a file in `$BASE`, outside `vm/`. The service cannot write there.
  2. If the unit is already running, `start` returns early only when the saved ID matches. Otherwise it stops the VM and tells the user to start again.
  3. The `ssh` subcommand refuses to connect unless the ID matches. Internal `ssh_base` calls stay as they are.
  4. Extend the exit trap to cover plain `start` until the fence check passes.
- **Cost:** About 10 lines, with no root-route change.

## Round 2 items

| Item | Result |
|---|---|
| B1 | **Partly fixed.** A fresh `start` runs the check, a disk with no `clean` snapshot is refused, and a failed or Ctrl-C'd `create` stops the VM. The gap above remains |
| N1 | Fixed. `images/` and `vm.env` are read-only to the service, and `create` re-verifies the image |
| N2 | Fixed as specified; see residual risks |
| N3 | Fixed. The gateway probe has a known listener, and SSH exit 255 is an error. See R3-1 |
| N4 | Flags are present; I relied on your man-page check for the syntax |
| N5 | Fixed in the helper; see R3-2 |
| N6, N7, N8 | Fixed |
| N9 | Present; needs a test boot |
| N10 | Fixed |
| N11, N12 | Fixed. `dnf remove` now needs an interactive terminal, otherwise rollback will probably report "incomplete" |
| N13 | **Still open and missing from the brief.** Guest root can fill the host's `/var` through `console.log` |

## Non-blocking

- **R3-1. The fence summary can overstate its result (`proving-ground:134-151`).** If the host cannot reach any target either, each probe is logged as inconclusive, but the last line still says "tailnet/LAN blocked". Require `100.100.100.100/53` to be reachable from the host, or print "inconclusive" in the summary.
- **R3-2. `create` cannot see an unclean shutdown (`proving-ground:214-215`, `proving-ground-run:47`).** The 80 s warning goes only to the journal, and the helper exits 0. `create` can therefore still snapshot an uncleanly stopped disk as `clean`. Time the stop in `create`, and refuse the snapshot if it took 80 s or more.
- **R3-3. `start` now opens a service-writable qcow2 as `osmon` (`proving-ground:160`).** Round 2 noted this risk for `reset` only. After a qemu escape, a crafted header or symlink could point `qemu-img` at `osmon`'s files. A "create completed" marker in `$BASE` would replace this check without opening the disk.
- **R3-4. `fetch` and `create` can deadlock (`proving-ground:86-88`, `:194`).** If the image is present but its `.sha256` is missing, `create` says to run `fetch`. `fetch` then returns early without writing the file. Write `.sha256` in the early-return branch too.

## Residual risks

- **Escape from qemu or passt:** The process could reach every `127.0.0.1` service on aiserver, because the unit allows localhost. For the guest itself, `--no-map-gw` is the control, and it is now tested.
- **Other host Unix sockets:** N2 hides three paths. Other sockets that any local user can open, such as systemd-resolved's, may still be reachable after an escape (inferred).
- **After a suspected escape:** Use `destroy` then `create`. Do not use `reset` or `start`.
- **Internet dependency:** Every `start` now needs `fedoraproject.org` to answer. An outage stops the VM, which is the safe direction.
- **First boot:** Check the journal and audit log for SELinux denials and for failures from the qemu sandbox or passt.

## Already solid

- **Installer:** It requires root-owned, non-symlink sources and writes to fixed destinations. Rollback is limited by markers and now reports failure honestly.
- **Unit:** The deny list, empty capability set and narrowed write path are sound.
- **Polkit rule:** One user, one unit, three verbs.
- **Image chain:** Signed checksum, verified download, then verified again at `create`.

## Verified and inferred

- **Verified by reading:** The B1 gap, R3-1, R3-2, R3-4 and the table results, except where the table says otherwise.
- **From the brief, not rechecked:** `/dev/kvm` mode, CHECKSUM format, systemd rule order, `passt(1)` syntax, the `/run` paths, and the clean `bash -n` and `systemd-analyze verify` results.
- **Inferred from experience:** qemu-img's exposure to crafted headers (R3-3), `dnf` behaviour without a terminal, and the other host sockets.

**To close the loop:** fix B1 and take R3-1 to R3-4 in the same commit. All of them can be done in `proving-ground`, so the next round only needs that file's diff.
