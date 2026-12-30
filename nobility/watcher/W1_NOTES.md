# Watcher Increment W1 Notes

Implements `nobility/watcher/SPEC.md` v0.8 (W-R1, W-R2, W-R4–W-R7) and `nobility/watcher/ANSWERS.md`
(2026-12-30 owner go to build W1). **No AMDServer changes have been made.** Deployed by the royal
chat in a Titan window only after Claude D6 code review and the owner's separate deploy go.

## 1. Files installed on AMDServer by `w1_build.sh apply`

| Repo source | AMDServer destination | Owner:Group | Mode | SELinux / Notes |
|---|---|---|---|---|
| `nobility/watcher/w1/gsmon-dump` | `/usr/local/bin/gsmon-dump` | `root:root` | `0755` | `bin_t`; `gsmon` login shell & `ForceCommand` (`python3 -IB`, stdlib only) |
| `nobility/watcher/w1/gsmon-status` | `/usr/local/sbin/gsmon-status` | `root:root` | `0755` | `bin_t`; 5-minute numbers-only status writer (`python3 -IB`, stdlib only) |
| `nobility/watcher/w1/gsmon-status.service` | `/etc/systemd/system/gsmon-status.service` | `root:root` | `0644` | `Type=oneshot`, `After=egress-rules.service` |
| `nobility/watcher/w1/gsmon-status.timer` | `/etc/systemd/system/gsmon-status.timer` | `root:root` | `0644` | Runs `gsmon-status.service` every 5 min (`OnBootSec=1min`) |
| `nobility/watcher/w1/50-gs-caps.conf` | `/etc/systemd/journald.conf.d/50-gs-caps.conf` | `root:root` | `0644` | Bucket P: `SystemMaxUse=2G`, `SystemKeepFree=10G` |
| `nobility/watcher/w1/gs-app-logs.logrotate` | `/etc/logrotate.d/gs-app-logs` | `root:root` | `0644` | Bucket P: `su spm spm`, 50M / 14-day safety net on `/var/lib/spm/logs/*.log` |
| *(generated from `AISERVER_IP`)* | `/etc/ssh/sshd_config.d/20-gsmon.conf` | `root:root` | `0600` | Global `AllowUsers gsmon@<AISERVER_IP>` + `Match User gsmon` + `Match all` |
| *(empty file; key added at W2)* | `/etc/ssh/authorized_keys/gsmon` | `root:gsmon` | `0640` | Inside `/etc/ssh/authorized_keys` (`root:root 0755`) |
| *(directories)* | `/var/lib/gsmon/`, `/var/lib/gsmon/detail/` | `root:gsmon` | `0750` | Holds atomic `status.json` (`0640`) and `detail/p_egress_live.txt` (`0640`) |

Account change on AMDServer: `usermod --shell /usr/local/bin/gsmon-dump -p '*' gsmon` (previous
shell backed up to `/root/w1-backup/gsmon.shell`).

## 2. Checks (`w1_build.sh check` + royal chat verification)

1. `sudo AISERVER_IP=<aiserver_lan_ip> bash /root/w1_build.sh apply`
   - Runs `sshd -t` before reloading `sshd`.
   - Arms a 5-minute `w1-deadman.timer` rollback switch before `systemctl reload sshd`.
2. `sudo AISERVER_IP=<aiserver_lan_ip> bash /root/w1_build.sh check`
   - Proves `sshd -T -C user=amdserveradmin,addr=<ip>` includes `amdserveradmin` in `AllowUsers` and
     does **not** inherit `gsmon`'s `ForceCommand`.
   - Proves `sshd -T -C user=gsmon,addr=<ip>` includes `gsmon@<ip>` (no bare `gsmon`) and all
     required `Match User gsmon` restrictions (`DisableForwarding`, `PermitTTY no`, `PermitUserRC no`,
     `AllowStreamLocalForwarding no`, `AuthorizedKeysFile /etc/ssh/authorized_keys/%u`).
   - Proves `gsmon` has shell `/usr/local/bin/gsmon-dump`, password `*`, no supplemental groups,
     and no `sudo`.
   - Proves `/etc/ssh/authorized_keys/gsmon` is `root:gsmon 0640` and 0 bytes.
   - Proves `/var/lib/gsmon/status.json` is `root:gsmon 0640`, `<= 16384` bytes, valid v1 JSON,
     and `detail/p_egress_live.txt` exists.
   - Proves `gsmon-dump` serves `status` and returns 0 bytes + non-zero exit for `id`.
   - Proves journald caps (`SystemMaxUse=2G`, `SystemKeepFree=10G`), `logrotate -d`, and
     `gsmon-status.timer` active.
3. **Royal chat fresh login check (before `cancel`):** Open a **new** Titan SSH session to
   AMDServer (`ssh -S none amdserver true`) and check `ausearch -m avc -ts recent` for 0 AVCs.
4. `sudo bash /root/w1_build.sh cancel` — cancels `w1-deadman.timer` once all checks pass.
5. Record deployment in `amdserver/AGENT.md` (live + repo mirror) and write expression record.

## 3. Rollback

`sudo bash /root/w1_build.sh rollback` (also triggered automatically by `w1-deadman.timer` after
5 minutes if not cancelled):
- stops/disables `gsmon-status.timer` and `gsmon-status.service`;
- restores every replaced file from `/root/w1-backup/` or removes every file added by `apply`
  (`20-gsmon.conf`, `authorized_keys/gsmon`, `gsmon-dump`, `gsmon-status`, units, `50-gs-caps.conf`,
  `gs-app-logs`);
- restores `gsmon`'s original login shell from `/root/w1-backup/gsmon.shell`;
- validates `sshd -t` and reloads `sshd`, `systemd-journald`, and `systemd`.

## 4. Discovery to record in `SPEC.md` §9 after W1 deploy

- Actual `status.json` byte size on today's AMDServer (verify ample headroom under `16384` bytes).
- Exact `hwmon` sensor labels and readings exposed by both RX 6800 XTs (`0c`, `0f`) and `k10temp`
  (`Tdie` vs `Tctl`), confirming `sensors_ok: true` on all three.
- Exact `llm-chat@*.service` unit discovery and `spm-postgres` user-bus query behavior under root.
- Actual `p_egress_live.txt` line count and size, and whether `tailscaled_cg` matches
  `system.slice/tailscaled.service` in `nft -j list table inet egress`.
- Whether `/var/lib/st/` writes any file logs outside journald (currently SillyTavern logs to
  journald only).
