All five files, the brief, the reviewer criteria, HANDOFF.md, and the two prior reviews read. I could not decompress the local `systemd.resource-control(5)` man page (no terminal in this cell), so systemd/passt/Fedora-runtime claims below are marked as inference; everything else is quoted from the files. Report follows.

---

# Security & Correctness Review: Proving Ground 0.3 (Round 1, goldfish)

## Verdict: **Changes required**

2 blocking (B1 is a functional/security-posture defect on the root route; B2 is a fail-safe break of `fetch` that will 100% fail on first owner run). 12 non-blocking findings. The core fence design is sound; the decided points (gs-proving system unit, address fence, 127.0.0.1:2222-only listener, polkit narrow grant) are implemented consistently across the five files.

---

## Blocking

**B1. `pg_host_setup.sh:82` + `proving-ground.service:37-38` — `/dev/kvm` access is unsolved: `check` demands a world-writable device that `apply` never creates, and the unit can't open a stock one either.**
- Verified from files: `check` requires `/dev/kvm` to exist with mode exactly `666` (line 82). `apply` never touches `/dev/kvm` and never associates `gs-proving` with the `kvm` group. The unit sets `DevicePolicy=closed` + `DeviceAllow=/dev/kvm rw`.
- Failure path (inference, high confidence): on stock Fedora, `/dev/kvm` is `0660 root:kvm`. `DeviceAllow=` only programs the cgroup device controller — it does not override DAC. So `qemu` running as `gs-proving` (not in `kvm`) gets `EACCES` and the VM never boots; and `check` fails on a default host with no remediation path in the script. The only way to satisfy `check` as written is to `chmod 666 /dev/kvm` by hand — making KVM world-usable by every local account, which is the wrong posture under this project's own threat model (a prompt-injected agent holds a normal account on the host).
- Fix: in `apply`, `usermod -aG kvm gs-proving` (guard with a marker file like the others so rollback removes it), and change the `check` line to: `/dev/kvm` exists, mode `0660`, and `id -nG gs-proving | grep -qx kvm`. Effort: ~5 lines.

**B2. `proving-ground:74-75` — the `gpgv` invocation expects a signed (clearsigned/binary-signed) CHECKSUM, but Fedora publishes plain-text CHECKSUM with a detached `.asc`; `fetch` will always die at "CHECKSUM signature did not verify".**
- Verified from files: the script downloads `$sums` (the CHECKSUM name from the listing, `.asc` deliberately excluded by the grep) and runs `gpgv --keyring … --output CHECKSUM.verified "$TMP/CHECKSUM"` — no detached-signature argument anywhere.
- Failure path: `gpgv` on an unsigned file returns non-zero → `die` at line 75. The HANDOFF sequence (`fetch` then `create`) stops at step one. Note this is fail-safe (no unsigned data is ever accepted), but it's a guaranteed break and the owner will likely "fix" it under pressure by loosening verification — the worst outcome. Confidence: high from experience (Fedora release dirs ship `*-CHECKSUM` + `*-CHECKSUM.asc` detached signatures); I could not fetch the site from this cell to re-confirm the 45 Cloud layout — **verify before merge**.
- Fix: also `curl … "$IMG_URL_BASE/$sums.asc"` (with `--max-filesize`), then `gpgv --keyring "$TMP/fedora.gpg" "$TMP/CHECKSUM.asc" "$TMP/CHECKSUM" >"$TMP/CHECKSUM.verified"`. If the signature is actually clearsigned on 45, keep current code — hence: verify, then apply whichever matches.

---

## Non-blocking findings

**N1. `proving-ground:161-166` — fence check can pass while the fence is broken (false negatives).**
The two probes (`100.100.100.100:53`, `192.168.1.1:80`) only require the connect to fail. A *refused* connect (nothing listening, or a router that RSTs) is indistinguishable from a *blocked* one, so a broken `IPAddressDeny` still yields "fence ok". Also only two addresses cover five deny classes. Fix: probe 3-4 addresses per class (a `10.x.y.1`, `172.16.x.1`, `169.254.x.1` in addition to the tailnet/LAN picks — all should fail regardless of listeners because the deny is destination-based), and state plainly in the log that this is a spot-check of the unit config, with `systemctl show -p IPAddressDeny` output echoed as the real evidence. The control is the unit, not the check; keep both honest.

**N2. `proving-ground.service:26` — deny list leaves small non-RFC1918 ranges allowed.**
Not denied and therefore allowed by default: `198.18.0.0/15` (benchmarking — some enterprise/CPE networks use it internally), `192.88.99.0/24`, `192.0.0.0/24`, and the TEST-NETs. Minimal fix: append `198.18.0.0/15 192.88.99.0/24`. Tailnet (`100.64.0.0/10`), RFC1918, link-local, `0/8`, multicast, class-E and all IPv6 (`::/0`, line 28) are correctly covered — verified from the file.

**N3. `proving-ground-run:51-52` — guest→host-loopback: `--no-map-gw` is a single control (residual risk, consistent with the 0.2 review's note).**
Inference from experience: in qemu/passt mode the guest's own `127.0.0.1` stays inside the guest; the path from guest to *aiserver's* loopback services is the gateway address, which `--no-map-gw` closes, and the gateway sits in a denied LAN range anyway. So the fence is two-deep (passt flag + ipfilter). But if a future passt version regresses `--no-map-gw`, nothing else stops guest→host-loopback, and the unit's `IPAddressAllow=localhost` (line 25) means the ipfilter would let it through regardless (loopback bind for the `:2222` forward is default-allowed even without the Allow line since `127/8` is in no deny entry). No cheap second layer exists inside this design; recommend: (a) keep it as an accepted, written-down residual, (b) during rehearsals bind any sensitive host service to a Unix socket or non-loopback address where feasible, (c) optionally enumerate host loopback listeners (`ss -tlnp`) as part of `check` so surprises are visible.

**N4. `proving-ground-run` / unit — sandbox hardening gaps worth closing (all cheap, verified from file):**
- qemu is launched without `-sandbox enable=on,on_error=core` — qemu's own seccomp layer is off; it's the most-exposed parser in the stack.
- `MemoryMax=9G` without `MemorySwap=0` lets up to 9G leak to swap (annoyance more than security).
- Consider `ProtectProc=invisible`, `ProcSubset=pid`, `PrivateIPC=yes` — defense-in-depth against a gs-proving foothold reading other processes.
- Verify-on-first-boot flag: `DevicePolicy=closed` interplay with `/dev/null`, `/dev/urandom` and ptys — I could not check systemd's implicit device allowances in this cell; if the unit dies `EPERM` on boot, add the matching `DeviceAllow=` lines (or `PrivateDevices=yes`). Marked unverified, not a claim of failure.

**N5. `pg_host_setup.sh:71` — `restorecon … 2>/dev/null || true` swallows real relabel failures.** A mislabeled `run`/unit on enforcing SELinux then surfaces as a confusing service start denial. Log a warning instead of silence (keep non-fatal if you like). `check` could also verify `stat -c %C` on the three installed files.

**N6. `pg_host_setup.sh:107-111` — rollback `dnf remove -y "${pkgs[@]}"` is not re-run safe and can cascade.** If the packages are already gone, dnf exits non-zero and `set -e` aborts before the state dir / marks cleanup; and `-y` can pull dependents down silently. Fix: `dnf remove -y "${pkgs[@]}" || true` (then `dnf autoremove` optionally by hand).

**N7. `pg_host_setup.sh:19-20` — package/tool inconsistency.** `apply` installs only `qemu-kvm-core qemu-img` but *dies* without `passt mkfs.vfat mcopy gpgv python3`, which it neither installs nor names in a remediation hint (`die "required tool missing"`). Either add them to `PKGS` (rollback then removes exactly what apply added — the list mechanism already handles it) or make the die message name the dnf packages (`passt mtools python3 gnupg`). Also `gpg` (used by the operator's `--dearmor`) is checked by neither installer path.

**N8. `proving-ground:85` — `--max-filesize 2147483648` (2 GiB) is tight for a Fedora Cloud-Base qcow2** that will grow across point releases; a mid-download `--max-filesize` abort is confusing. Raise to e.g. 4 GiB. Same line: the design it protects is genuinely good (see "Solid").

**N9. Version strings stale.** `pg_host_setup.sh:2` and `proving-ground:2` both say "Version 0.2" while this is 0.3; the brief and HANDOFF say 0.3. Trivial but exactly the drift focus-5 asks about — bump, or drop the inline version and let jj own it.

**N10. `proving-ground-run:18-25` — stop path is slow when `$MAINPID` is unset.** If systemd doesn't export `MAINPID` to the ExecStop process (inference — I believe it does for stop helpers; verify once), the loop sleeps the full 80s on every stop. A `systemctl show -p MainPID` fallback or short-circuit is a cheap guard. The `system_powerdown`-via-monitor approach itself is right, and `TimeoutStopSec=90` + `KillMode=control-group` backstops it correctly (verified from files).

**N11. `proving-ground` — `create` is not failure-idempotent.** Any failure after line 147 (`qemu-img create`) leaves `$DISK` present, and the next `create` dies at line 141 demanding manual `destroy`. Consider auto-`destroy`-of-own-partial-state on the failure paths of `create` (disk+seed+vm.env created *by this invocation*), or have line 141 accept "exists but no `clean` snapshot" as resumable.

**N12. Operator-visible guest content is an injection channel (residual, matches the threat model in `docs/reviewers/security-architect.md`).** `proving-ground:159` prints guest output (`getenforce`, release) into the operator's terminal, and `console.log` (`proving-ground-run:62`) accumulates arbitrary guest-controlled bytes that the runbook will later have humans and agents read. Both are fine by design, but: cap/rotate `console.log` (it is currently unbounded in `/var/lib/proving-ground`), and when the rehearsal runbooks (job 2) tell an agent to read `console.log` or `status` output, mark that content as untrusted in the runbook wording.

---

## Verified from files vs. inferred

- **Verified from files:** all five files' contents as quoted; cross-file consistency (paths `/usr/local/libexec/proving-ground/run`, `/run/proving-ground` vs `RuntimeDirectory=proving-ground`, unit name, `vm.env` integer-only parsing on *both* sides `proving-ground:24` / `proving-ground-run:30-41`, HANDOFF table vs code); polkit rule matches exactly `manage-units` + `proving-ground.service` + `osmon` + verb ∈ {start,stop,restart}; the fetch chain's trust ordering (only the *signed* payload supplies the image name+hash); 0.2-review findings 2, 3, 4, 5 are genuinely implemented in 0.3.
- **Inferred from experience (not executed here):** Fedora `/dev/kvm` default `0660 root:kvm`; `DeviceAllow=` ≠ DAC override; Fedora detached-`.asc` CHECKSUM signatures (B2); passt loopback/gateway semantics (N3); systemd implicit device allowances under `DevicePolicy=closed` (N4 — flagged as verify, not asserted); `$MAINPID` in ExecStop environment (N10). No web/terminal verification was possible in this read-only cell.

## Already solid (don't spend effort here)

- The fetch verification *architecture* is right: untrusted directory listing → candidate name → `gpgv`-verified payload supplies image name and SHA-256 → hash-pinned HTTPS download survives fedoraproject.org's mirror redirects. Only B2's mechanical detail is wrong.
- The fence placement (system unit because user units ignore `IPAddressDeny=` — per HANDOFF's test), deny coverage of tailnet/RFC1918/link-local/`0/8`/multicast/all-IPv6, `-4` + `::/0` double-close, `--no-map-gw`, and `-u none`.
- Socket isolation in `/run/proving-ground` at `0700` (fixes 0.2 #3), `RuntimeDirectory` lifecycle, `UMask=0007`, `ProtectSystem=strict` + narrow `ReadWritePaths`, `NoNewPrivileges`, empty `CapabilityBoundingSet`, `TasksMax`, `MemoryMax`.
- File-mode discipline throughout (2770 setgid dirs, 0440 base image, 0660 disk/seed, group-readable console for the operator, key material only in `osmon`'s `~/.ssh`).
- `apply`/`check` re-run idempotency, root-owned/non-symlink source checks (`src()`), marker-file-scoped rollback, `stop`-before-touching-disk discipline in `reset`/`destroy`, guest config (root disabled, password auth off, single key, single port).
- The polkit rule is as tight as this mechanism gets; not reopening the decided points.

**Summary for the loop:** fix B1 (kvm group + check mode) and B2 (detached-signature verify, after a one-minute live check of the 45 Cloud CHECKSUM layout) and this is LGTM-with-N-fixes; the N-list is one small commit plus the two verify-on-first-boot flags (N4 device allowances, N1 probe hardening).
