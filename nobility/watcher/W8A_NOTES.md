# Watcher Increment W8a Notes (aiserver log status)

Implements `nobility/watcher/SPEC.md` v0.13 (`W-R19` / `W-C15`) on **aiserver** through the
owner's root route (`/root/run/`). **No aiserver or AMDServer system changes have been made.**
Has zero dependency on W1–W3 and no network access.

## 1. Files installed on aiserver by `w8a_install.sh apply`

| Repo source | aiserver destination | Owner:Group | Mode | Notes |
|---|---|---|---|---|
| `nobility/watcher/w8a/gs-aiserver-status` | `/usr/local/sbin/gs-aiserver-status` | `root:root` | `0755` | `python3 -IB`, stdlib only; writes numbers-only `status.json` (`<= 16384` B) and root-only `state/cursors.json` |
| `nobility/watcher/w8a/gs-aiserver-status.service` | `/etc/systemd/system/gs-aiserver-status.service` | `root:root` | `0644` | Root `Type=oneshot`, `PrivateNetwork=yes`, `ProtectSystem=strict`, `StartLimitBurst=12/60s`, `ReadWritePaths=/var/lib/gs-aiserver-status` |
| `nobility/watcher/w8a/gs-aiserver-status.timer` | `/etc/systemd/system/gs-aiserver-status.timer` | `root:root` | `0644` | Every 5 min (`OnBootSec=1min`, `OnUnitActiveSec=5min`) |
| `nobility/watcher/w8a/50-gs-aiserver-status.rules` | `/etc/polkit-1/rules.d/50-gs-aiserver-status.rules` | `root:root` | `0644` | Grants `osmon` `verb == "start"` on `gs-aiserver-status.service` only |

Runtime paths created by `apply`:
- `/var/lib/gs-aiserver-status/` (`root:root 0755`) → `status.json` (`root:root 0644`, readable by `osmon`, agents, and `gs-watch`)
- `/var/lib/gs-aiserver-status/state/` (`root:root 0700`) → `cursors.json` (`root:root 0600`, root-only)

## 2. Root-route deploy & checks

1. Copy `nobility/watcher/w8a/` into `/root/run/w8a/` and verify every SHA-256 against Royalty's
   output.
2. Run as root (`osmonadmin`):
   ```bash
   sudo bash /root/run/w8a/w8a_install.sh apply
   sudo bash /root/run/w8a/w8a_install.sh check
   ```
3. As `osmon` (verifies polkit rule + Proving Ground gate):
   ```bash
   systemctl start gs-aiserver-status.service   # should succeed without password
   systemctl stop gs-aiserver-status.service    # should be refused by polkit
   cat /var/lib/gs-aiserver-status/status.json
   ```
4. Run one Proving Ground start/stop cycle (`proving-ground start && systemctl start gs-aiserver-status.service`,
   then `proving-ground stop && systemctl start gs-aiserver-status.service`) and confirm
   `status.json` reports `collector_health.status == "ok"`, `proving_ground.fence == "verified"`
   while running, `last_stop == "graceful"`, `selinux.avc_since_last.proving_ground == 0`,
   `journal.ip_filter_unsupported_since_boot == 0`, and `journal.lines_capped == false`.
   Also exercise one deliberate forced stop and confirm `proving_ground.last_stop == "forced"`
   across two consecutive collector runs.

## 3. Rollback

`sudo bash /root/run/w8a/w8a_install.sh rollback` disables and stops `gs-aiserver-status.timer`
and stops `gs-aiserver-status.service`, verifies the timer is neither active nor enabled and the
service is not active, restores/removes installed files from `/root/w8a-backup/initial/`, reloads
systemd, and preserves `/var/lib/gs-aiserver-status/` unless `PURGE_DATA=1` is passed. Mid-apply
errors roll back to `/root/w8a-backup/last-apply/`.

