<!-- Gemini (agy-goldfish), 2026-12-30, on rehearsal VM 0.2 (now the Proving Ground, nobility/proving_ground/). Royal check: finding 1 is WRONG: systemd.resource-control(5) on aiserver says allow-list match grants, else deny-list match denies, else access is granted; IPAddressAllow=localhost does not deny public egress. Findings 2-5 applied in 0.3. -->

**Verdict: LGTM with changes** (1 blocking fix before use; 4 non-blocking improvements).

All five round-1 findings are resolved (`gpgv --output` verified payload, system-unit fence, systemd-owned process lifecycle, script-level `EXIT` trap, preflight checks and `cloud-init` exit 2). The polkit rule ([50-gs-rehearsal.rules](file:///home/osmon/Desktop/Experiments/gstories/aiserver/rehearsal/50-gs-rehearsal.rules#L2-L11)) is exact (`osmon` + `gs-rehearsal.service` + `start|stop|restart` only), `vm.env` parsing ([gs-rehearsal-run](file:///home/osmon/Desktop/Experiments/gstories/aiserver/rehearsal/gs-rehearsal-run#L28-L39)) safely rejects non-integers and unknown keys, and `rehearsal_host_setup.sh` checks root ownership/non-symlink on source files and rolls back cleanly.

---

### Findings

1. **[gs-rehearsal.service:21-23](file:///home/osmon/Desktop/Experiments/gstories/aiserver/rehearsal/gs-rehearsal.service#L21-L23) — `IPAddressAllow=localhost` implicitly denies all public egress (Blocking)**
   - **What:** In `systemd.resource-control(5)`, configuring any `IPAddressAllow=` flips the default policy to deny-all (`IPAddressDeny=any`). Setting `IPAddressAllow=localhost` without `IPAddressAllow=any` blocks every non-loopback address.
   - **Failure scenario:** `passt` gets `EPERM` connecting to `9.9.9.9`, `149.112.112.112`, and `fedoraproject.org`; guest DNS, `rehearsal-vm create`'s internet check, and `dnf` installs all fail.
   - **Fix:** Replace `IPAddressAllow=localhost` with `IPAddressAllow=any` (or drop the `IPAddressAllow=` line; `localhost` is not in any `IPAddressDeny=` prefix).

2. **[gs-rehearsal.service:23](file:///home/osmon/Desktop/Experiments/gstories/aiserver/rehearsal/gs-rehearsal.service#L23), [gs-rehearsal-run:51](file:///home/osmon/Desktop/Experiments/gstories/aiserver/rehearsal/gs-rehearsal-run#L51) — IPv6 global-unicast (GUA) LAN/host bypass (Non-blocking)**
   - **What:** `IPAddressDeny=` blocks IPv6 ULA (`fc00::/7`), link-local (`fe80::/10`), and multicast (`ff00::/8`), but not ISP-delegated public IPv6 addresses. `passt` enables IPv6 by default.
   - **Failure scenario:** If the LAN has public IPv6 GUAs, a compromised guest can reach `aiserver` or LAN peers via IPv6 GUA. (Also note: unit-level `localhost` egress remains allowed so `127.0.0.1:2222` works, making `passt --no-map-gw` the sole control protecting `aiserver`'s loopback services.)
   - **Fix:** Pass `-4` to `passt` and add `IPAddressDeny=::/0` (or remove `AF_INET6` from `RestrictAddressFamilies=`) unless the guest needs IPv6.

3. **[gs-rehearsal.service:15](file:///home/osmon/Desktop/Experiments/gstories/aiserver/rehearsal/gs-rehearsal.service#L15), [gs-rehearsal-run:10](file:///home/osmon/Desktop/Experiments/gstories/aiserver/rehearsal/gs-rehearsal-run#L10) — QEMU monitor and passt sockets are group-writable by `osmon` (Non-blocking)**
   - **What:** `UMask=0007` inside `2770` `/var/lib/gs-rehearsal/vm` makes `monitor.sock` and `passt.sock` writable by group `gs-rehearsal` (`osmon`).
   - **Failure scenario:** `osmon` can issue QEMU HMP commands (e.g., `migrate "exec:..."`) to run arbitrary commands as `gs-rehearsal`. The unit's sandbox (`NoNewPrivileges=yes`, `ProtectSystem=strict`, empty caps, `IPAddressDeny=`) contains the impact, so this does not escape the fence, but it exposes unnecessary control beyond start/stop.
   - **Fix:** Add `RuntimeDirectory=gs-rehearsal` and `RuntimeDirectoryMode=0700` to [gs-rehearsal.service](file:///home/osmon/Desktop/Experiments/gstories/aiserver/rehearsal/gs-rehearsal.service), and move `PASST_SOCK` and `MON_SOCK` to `/run/gs-rehearsal/`.

4. **[rehearsal_host_setup.sh:67-70](file:///home/osmon/Desktop/Experiments/gstories/aiserver/rehearsal/rehearsal_host_setup.sh#L67-L70) — Missing SELinux relabeling on installed files (Non-blocking)**
   - **What:** `install` without `-Z` or `restorecon` relies on parent-directory inheritance for labels.
   - **Failure scenario:** On Fedora 45 (SELinux Enforcing), if `/usr/local/libexec/gs-rehearsal/run` inherits `usr_t` instead of `bin_t`, `systemd` (`init_t`) may be denied executing `ExecStart`.
   - **Fix:** Pass `-Z` to `install` or run `restorecon -RF "$RUN_DST" "$UNIT_DST" "$RULE_DST" "$BASE"` in `cmd_apply`.

5. **[rehearsal-vm:23,114,157-159](file:///home/osmon/Desktop/Experiments/gstories/aiserver/rehearsal/rehearsal-vm#L157-L159) — `vm.env` not read back on `start`/`ssh`, and `create` ignores failed fence check (Non-blocking)**
   - **What:** (a) `create` writes `GS_RV_SSH_PORT`/`GS_RV_MEM_MB` to `vm.env`, but `start`/`ssh`/`status` don't read it back, causing port mismatches on subsequent commands if overridden. (b) `cmd_create`'s tailnet/internet check ends with `|| true` and takes the `clean` snapshot even if the tailnet is reachable.
   - **Fix:** Parse `vm.env` in `rehearsal-vm` when present, and abort `cmd_create` if the tailnet probe succeeds or internet probe fails.

*(Verified from the five files in `aiserver/rehearsal/`; `systemd.resource-control(5)` `IPAddressAllow=` semantics, `passt` IPv6/`--no-map-gw`, and Fedora 45 SELinux behavior assessed from documentation/experience, not executed.)*
