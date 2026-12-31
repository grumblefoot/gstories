<!-- Gemini (agy-goldfish), 2026-12-30, on rehearsal VM scripts 0.1. Royal check: finding 1 confirmed (grep reads the whole clearsigned file); finding 2 is worse than framed: guest traffic leaves as aiserver, so it carries aiserver's tailnet identity (AMDServer port 8000). Tested: IPAddressDeny is silently ignored in user units, so a fix needs a system unit. -->

**Verdict: LGTM with changes** (1 blocking fix before use; 4 non-blocking improvements).

---

### Findings

1. **`aiserver/rehearsal/rehearsal-vm:69-72` — Unsigned text accepted in clearsigned `CHECKSUM` (Blocking)**
   - **What:** `gpgv` verifies `$tmp/CHECKSUM`, then `grep` parses the raw `$tmp/CHECKSUM` instead of the verified payload extracted by `gpgv`.
   - **Failure scenario:** A compromised mirror or TLS-intercepting attacker wraps Fedora's real clearsigned `CHECKSUM` with an unsigned line outside the PGP armor (e.g. `SHA256 (Fedora-Cloud-Base-Generic-45-99.9.x86_64.qcow2) = <evil_hash>`) and advertises that higher version in `index.html`. `gpgv` exits `0` on the inner signature, `sort -uV | tail -n 1` selects the attacker's filename, `grep` matches the unsigned line, and `rehearsal-vm` downloads and boots an attacker-controlled image.
   - **Fix:** Extract only the signed payload with `gpgv --keyring "$tmp/fedora.gpg" --output "$tmp/CHECKSUM.verified" "$tmp/CHECKSUM"` and `grep` `$tmp/CHECKSUM.verified`. Also pass `--homedir "$tmp"` to `gpg --dearmor` to avoid touching `~/.gnupg`.

2. **`aiserver/rehearsal/rehearsal-vm:108` — Guest can reach LAN, tailnet (including AMDServer), and host non-loopback IPs (Non-blocking, owner risk decision)**
   - **What:** `--no-map-gw` blocks guest access to `aiserver`'s `127.0.0.1` services via the gateway, and `-t 127.0.0.1/${SSH_PORT}:22 -u none` keeps the only host listener on `127.0.0.1:2222`. However, `passt` runs as `osmon` in `aiserver`'s network namespace with no egress filtering.
   - **Failure scenario:** A misdirected rehearsal deploy or compromised guest process can connect to `aiserver`'s LAN/Tailscale IPs, LAN devices, and **AMDServer** over the tailnet.
   - **Fix:** Acceptable only if the owner accepts guest-to-LAN/tailnet egress (e.g., trusted rehearsal scripts only). Otherwise, run `passt` in a restricted network namespace with nftables dropping RFC1918 and `100.64.0.0/10` egress (unprivileged `passt` alone cannot filter egress).

3. **`aiserver/rehearsal/rehearsal-vm:54,125-133,157-161` — Stale PID kill and unverified shutdown before `reset`/`destroy` (Non-blocking)**
   - **What:** `cmd_stop` signals PIDs from `$QEMU_PID`/`$PASST_PID` without checking process identity, and after `SIGTERM` + `sleep 2` it deletes the PID files and returns `0` without escalating to `SIGKILL` or confirming exit.
   - **Failure scenario:** After a crash/reboot, a reused PID can cause `cmd_stop` to kill an unrelated `osmon` process (e.g., a model server). If QEMU ignores `SIGTERM`, `cmd_reset` runs `qemu-img snapshot -a clean` while QEMU still holds the disk, or `cmd_destroy` unlinks files under a live process.
   - **Fix:** Verify `/proc/$pid/comm` matches `qemu-*`/`passt` before signaling; escalate to `SIGKILL` if still alive after `SIGTERM`, and fail `cmd_stop` if the process still hasn't exited.

4. **`aiserver/rehearsal/rehearsal-vm:60,87` — Temp dirs leak on failure (Non-blocking)**
   - **What:** `trap 'rm -rf -- "$tmp"' RETURN` does not fire when `die` calls `exit 1` or `set -e` aborts.
   - **Failure scenario:** A failed download or hash mismatch leaves a ~500 MB unverified image in `/tmp`.
   - **Fix:** Track the active temp dir in a script-level variable cleaned by an `EXIT` trap (cleared on normal return).

5. **`aiserver/rehearsal/rehearsal-vm:85-100,108-122,151` — Fedora 45 operational rough edges (Non-blocking)**
   - **What:** (a) Missing preflight check for `passt`, `mkfs.vfat`, `mcopy`, `gpgv`: if `mtools` isn't installed, `cmd_create` fails after creating `$DISK`, blocking retries until `destroy`. (b) `cloud-init status --wait` exits `2` on recoverable warnings in cloud-init 24+, causing `cmd_create` to abort. (c) `cmd_start` leaves `passt` running if `qemu` fails to start or SSH times out.
   - **Fix:** Check required binaries before creating `$DISK`; handle `cloud-init` exit `2` deliberately (log warning or inspect); call `cmd_stop` on `cmd_start` failure.

---

### Already good enough

- **[rehearsal_host_setup.sh](file:///home/osmon/Desktop/Experiments/gstories/aiserver/rehearsal/rehearsal_host_setup.sh):** Minimal scope (`qemu-kvm-core`, `qemu-img`, weak deps off), root-only `0700` state dir, no daemons/bridges/firewall changes, and `rollback` removes only packages recorded by `apply` (standard `dnf remove` reverse-dep behavior applies).
- **[rehearsal-vm](file:///home/osmon/Desktop/Experiments/gstories/aiserver/rehearsal/rehearsal-vm) local hygiene:** `umask 077`, `0700` dirs, `0400` base image, host-key pinning via per-VM `known_hosts`, `ForwardAgent=no`, `IdentitiesOnly=yes`, HTTPS-only `curl`, and `destroy` safely scoped to `$ROOT/vm`.

*(Verified directly from [rehearsal_host_setup.sh](file:///home/osmon/Desktop/Experiments/gstories/aiserver/rehearsal/rehearsal_host_setup.sh) and [rehearsal-vm](file:///home/osmon/Desktop/Experiments/gstories/aiserver/rehearsal/rehearsal-vm); `passt`/Fedora 45 runtime behavior assessed from documentation/experience, not executed.)*
