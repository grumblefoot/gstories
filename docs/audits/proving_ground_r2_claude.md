# Security & Correctness Review: Proving Ground 0.3 (Round 2, Claude goldfish)

## Verdict: **Changes required** (1 blocking, small)

The root installer, network fence and polkit rule are sound, and I found no privilege escalation in the root route. The blocker is in the operator script: a VM that fails the fence check can still be started and used.

N1, N2 and N4 change the root-installed unit or run script. Fix them before `apply` to avoid a second trip through the root route.

My file tools were confined to the worktree and I had no shell. I ran nothing and could not check host files, man pages or installed versions.

---

## Blocking

### B1. The fence check is not enforced after it fails
**Where:** `proving-ground:114-117`, `:157`, `:163-169`

- **Weakness:** `create` stops the VM and prints `FENCE FAILED`, but leaves the disk and seed in place. `cmd_start` only checks that those two files exist.
- **Failure path 1:** The fence check fails. The owner or an agent then runs `proving-ground start`, which succeeds, and rehearses as root in an unfenced guest. This breaks the decided rule that the fence check "must pass before any rehearsal".
- **Failure path 2:** If cloud-init fails (line 157), the script dies without `cmd_stop`. The VM stays running and its fence was never checked. Ctrl-C or a dropped session during `create` does the same.
- **Fix:**
  1. Move the probes into a `fence_check` function and call it from `cmd_start` on every boot. Stop the VM on failure. This also catches a unit that changed after `create`.
  2. Have `start` refuse a disk with no `clean` snapshot, except when called from `create`.
  3. Call `cmd_stop` before the `die` on line 157, and stop the VM from the exit trap while `create` is incomplete.
- **Cost:** About 15 lines, plus a few seconds per start. The probes can take up to 3 s each.

---

## Non-blocking: fix before `apply`

### N1. The service can rewrite its own "verified" image and settings
**Where:** `proving-ground.service:35`, `proving-ground:57`, `:88`, `:142-147`

- **Weakness:** `ReadWritePaths=` covers all of `/var/lib/proving-ground`, including `images/` and `vm.env`. The `.sha256` file is written on line 88 but never read, and `create` does not re-verify the image.
- **Attack, persistence:** After a qemu or passt escape, `gs-proving` replaces the base image. `destroy` keeps images, so the next `create` boots the attacker's image.
- **Attack, reaching `osmon`:** `gs-proving` replaces `vm.env` with a symlink. After a `destroy` removes it, a surviving process could plant it again. The redirect on line 145 would then overwrite a file as `osmon`.
- **Fix:** Set `ReadWritePaths=/var/lib/proving-ground/vm`. The run script writes only there and in `/run/proving-ground`. `create` already makes `vm/` before starting the unit.
- **Residual:** `reset` still opens a service-writable qcow2 as `osmon`. A crafted header could point at `osmon`'s files. After a suspected escape, use `destroy` and `create`, not `reset`.
- **Cost:** One line.

### N2. Address rules do not cover host Unix sockets
**Where:** `proving-ground.service:25-28`, `:47`

- **Weakness:** `IPAddressDeny=` filters IP traffic only. `AF_UNIX` is needed, so an escaped process can also connect to any host socket whose permissions allow it.
- **Attack (inferred):** tailscaled's local socket is normally connectable by all local users. An escaped process could read tailnet status, and may be able to have tailscaled dial tailnet hosts from outside this unit's cgroup. The guest alone cannot do this.
- **Fix:** Add `InaccessiblePaths=-/run/tailscale -/run/dbus -/run/user`, plus any container-engine sockets on the host.
- **Cost:** One line and one test boot.

### N3. The fence check never tests host loopback, and its passes can be empty
**Where:** `proving-ground:163-167`

- **Weakness:** "Refused", "no such host" and "ssh failed" all count as blocked. No probe covers `--no-map-gw`, which is the only control between the guest and aiserver's `127.0.0.1` services.
- **Failure path:** If that flag regresses, port 80 on the gateway maps to the host's port 80. With nothing listening there, the check still passes.
- **Fix:**
  1. Probe the guest's default gateway on `$SSH_PORT`. passt itself listens on that host loopback port, so the probe has a known listener.
  2. Try each target from the host first. Log "inconclusive" if the host cannot reach it either.
  3. Treat ssh exit 255 as an error, not as blocked.
- **Cost:** About 10 lines.

### N4. passt may pass the host's DNS search domain to the guest
**Where:** `proving-ground-run:55-56`

- **Weakness (inferred):** `-D` replaces the resolvers but not the search list, which passt reads from the host's `resolv.conf`.
- **Failure path:** If the tailnet's domain is in that list, the guest learns it. Short-name lookups would then send it to the public resolver.
- **Fix:** Add `-S none`, after confirming the syntax in the installed `passt(1)`.
- **Cost:** One flag.

### N5. Graceful shutdown may be unreliable, and nobody would notice
**Where:** `proving-ground-run:21-27`, `proving-ground:171-172`

- **Weakness (inferred):** The helper sends `system_powerdown` and closes the socket at once. qemu may handle the hang-up before reading the command. Errors are discarded.
- **Failure path:** Stop waits 80 s, then systemd terminates qemu. `create` then snapshots an uncleanly stopped disk as `clean`.
- **Fix:** Read until the `(qemu)` prompt, send the command, then read once more before closing. Log a line if the 80 s wait runs out.
- **Cost:** About 5 lines.

---

## Non-blocking: any time

- **N6. Silent exits (`proving-ground:70`, `:77`, `:142`).** With `set -e` and `pipefail`, a failed match exits the script before the `die` on the next line. Running `create` before `fetch` therefore fails with no message. Add `|| true` inside each of the three substitutions. It still fails closed.
- **N7. Wrong low-memory advice (`proving-ground:25`, `:120`, `:145`).** The error says to lower `GS_RV_MEM_MB`, but `vm.env` overrides it and always exists by then. Tell the user to edit `MEM_MB` in `vm.env`.
- **N8. Inherited SSH config (`proving-ground:58-59`).** `Host *` settings such as forwards or connection sharing apply to this untrusted guest. Add `-F none` and `-o ClearAllForwardings=yes`.
- **N9. qemu's own sandbox is off (`proving-ground-run:62`).** Round 1 suggested this, and it is not in the applied list. Add `-sandbox on,obsolete=deny,elevateprivileges=deny,spawn=deny,resourcecontrol=deny`, then test one boot.
- **N10. `check` is shallow (`pg_host_setup.sh:86-90`).** It checks owner and existence, and one deny range. Also check file modes, and `cmp` the installed files against the source folder when it is present.
- **N11. Rollback can overstate success (`pg_host_setup.sh:97`, `:104-105`, `:115`).** Failures from `stop` and `userdel` are hidden, the marker is removed, and it prints "done". Stop if the unit is still active, and keep the marker if the account still exists.
- **N12. Rollback can remove dependents (`pg_host_setup.sh:111`).** `dnf remove -y` also removes anything installed later that needs qemu. Print the transaction first, or drop `-y`.
- **N13. Unbounded `console.log` (`proving-ground-run:66`).** Guest root can fill the host's `/var` through it. The runbooks should also tell agents to treat this file as untrusted.

---

## Round 1 fixes

| Item | Result |
|---|---|
| `$MAINPID` passed, short stop if unset | Correct |
| Symlink checks on `vm.env` and `console.log` | Present; N1 closes the wider `vm.env` problem |
| Extra deny ranges, `MemorySwapMax=0`, `PrivateIPC`, `ProtectProc` | Present |
| `gpg` in `NEEDED_TOOLS`, `restorecon` warning | Correct |
| Rollback filters to installed packages | Correct; the loop does not trip `set -e` |
| 4 GiB limit, version strings | Correct |
| Wider fence probes | Present, with the gaps in N3 and B1 |

Round 1's two blockers, `/dev/kvm` mode and CHECKSUM format, are settled by the host facts in your brief. I did not recheck them.

## Already solid

- **Root installer:** Sources must be root-owned and not symlinks, destinations are fixed root-owned paths, and rollback is limited by markers.
- **Network fence:** The deny list covers tailnet, private, link-local, multicast and all IPv6. It applies to all IP traffic from the unit, not just TCP.
- **Listener:** SSH is bound to `127.0.0.1` only, with no UDP forwards and public resolvers set explicitly.
- **Privilege boundary:** The service has no capabilities and `NoNewPrivileges`. Its control sockets sit in a 0700 directory.
- **Polkit rule:** It matches one user, one unit and three verbs, with no wildcard.
- **Image fetch:** The image name and hash come only from the signed payload, and the image is hashed before installation.
- **`vm.env` parsing:** Integers only, unknown keys rejected, never sourced.

## Verified and inferred

- **Verified by reading the files:** B1, N1's write scope and unused `.sha256`, N3's logic, N6 to N8, and N10 to N13. The shell behaviour comes from reading the code, not running it.
- **From the brief, not rechecked:** `/dev/kvm` at 0666, clearsigned CHECKSUM files, and systemd's allow/deny order.
- **Inferred from experience:** tailscaled socket access (N2), passt's search-list behaviour (N4), qemu's hang-up race (N5), and the qcow2 header risk (N1).
- **Unknown until first boot:** whether passt and qemu run cleanly in this unit with SELinux enforcing. Check the journal and audit log for denials.

**To close the loop:** fix B1, and take N1 to N5 in the same commit. The next round then only needs to check that diff.
