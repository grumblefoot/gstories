# Watcher Increment W2 / W2.1 Notes

Implements `nobility/watcher/SPEC.md` v0.16 (W-R1, W-R3, W-R5, W-R8) on **aiserver** through the
owner's root route (`/root/run/`). (W2's first try on 2027-01-01 rolled back cleanly, leaving the
`gs-watch` account, its key, and the empty data directory on aiserver; AMDServer was untouched.)

## 1. Files installed on aiserver by `w2_install.sh apply`

| Repo source | aiserver destination | Owner:Group | Mode | Notes |
|---|---|---|---|---|
| `nobility/watcher/w2/schema.py` | `/usr/local/lib/gs-watch/schema.py` | `root:root` | `0644` | Strict `status.json` v1 validator & freshness checker (`[-60s, +900s]`, 16 KB cap, fixed error codes only); imported from this fixed path |
| `nobility/watcher/w2/gs-watch-pull` | `/usr/local/sbin/gs-watch-pull` | `root:root` | `0755` | `python3 -IB`, SELinux `bin_t` (transitions to `unconfined_service_t`), 20 s in-process SSH timeout, streaming 16 KB cap, DEVNULL remote stderr, atomic 30-day history, logged alerts until W3 |
| `nobility/watcher/w2/gs-watch-liveness` | `/usr/local/sbin/gs-watch-liveness` | `root:root` | `0755` | `python3 -IB`, SELinux `bin_t` (transitions to `unconfined_service_t`), 10-min independent `pull_missed` check surviving a killed pull job |
| `nobility/watcher/w2/gs-watch-pull.service` | `/etc/systemd/system/gs-watch-pull.service` | `root:root` | `0644` | `ExecStart=/usr/local/sbin/gs-watch-pull`, `User=gs-watch`, `TimeoutStartSec=60s`, `ProtectSystem=strict`, `PrivateDevices=yes`, `CapabilityBoundingSet=`, `RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6`, `UMask=0077`, `ReadWritePaths=/var/lib/gs-watch/data` |
| `nobility/watcher/w2/gs-watch-pull.timer` | `/etc/systemd/system/gs-watch-pull.timer` | `root:root` | `0644` | Every 15 min (`OnBootSec=2min`, `OnUnitActiveSec=15min`) |
| `nobility/watcher/w2/gs-watch-liveness.service` | `/etc/systemd/system/gs-watch-liveness.service` | `root:root` | `0644` | `ExecStart=/usr/local/sbin/gs-watch-liveness`, `User=gs-watch`, `PrivateNetwork=yes`, `PrivateDevices=yes`, `CapabilityBoundingSet=`, `RestrictAddressFamilies=AF_UNIX`, `UMask=0077`, `InaccessiblePaths=/var/lib/gs-watch/ssh`, read-only on `/var/lib/gs-watch/data` |
| `nobility/watcher/w2/gs-watch-liveness.timer` | `/etc/systemd/system/gs-watch-liveness.timer` | `root:root` | `0644` | Every 10 min (`OnBootSec=5min`, `OnUnitActiveSec=10min`) |
| *(generated from `AMDSERVER_IP`)* | `/etc/gs-watch/config.json` | `root:gs-watch` | `0640` | Strict JSON config (no IPs in git) |
| *(pinned from `AMDSERVER_HOSTKEY_FILE`)* | `/etc/gs-watch/known_hosts` | `root:gs-watch` | `0640` | Pinned AMDServer SSH host key |
| *(generated inside `gs-watch`)* | `/var/lib/gs-watch/ssh/id_ed25519` | `gs-watch:gs-watch` | `0600` | Touchless ed25519 key; only `.pub` leaves |

### SELinux layout lesson (W2 first-try rollback, 2027-01-01)

W2's first try installed `gs-watch-pull` and `gs-watch-liveness` under `/usr/local/lib/gs-watch/`,
which Fedora's default policy labels `lib_t` (`/usr/local/libexec/` is `usr_t`, also not a fix).
When systemd starts a `lib_t` executable, it does **not** transition out of `init_t`, so both
services ran in `init_t` and `gs-watch-pull` was denied `{ execute }` on `ssh_exec_t`
(`ALERT: ssh_failed reason=spawn_error`). Placing executables in `/usr/local/sbin/` (`bin_t`,
matching W1) transitions cleanly to `unconfined_service_t` with no custom `semanage` rule, while
`schema.py` stays in `/usr/local/lib/gs-watch/` (`0644`) and is imported from that fixed path.
(Note: on Fedora 45 aiserver, `/usr/local/sbin` is a symlink to `bin`, so the programs physically
live in `/usr/local/bin` (`bin_t`) and both scripts resolve `INSTALLED_SBIN_DIR` before matching.)
`w2_install.sh apply` removes any legacy `/usr/local/lib/gs-watch/gs-watch-{pull,liveness}`,
`rollback` removes the `/usr/local/sbin/` binaries and restores any backed-up legacy copies, and
`check` verifies `bin_t` labels (`stat -c '%C'` + `matchpathcon -V`), proves both units run
post-exec in `unconfined_service_t` (failing on `init_t`) via each root-owned executable's
`/proc/self/attr/current` line (`SELINUX_DOMAIN=<type>`) under `_SYSTEMD_UNIT=<unit>`, and
requires `auditd` active + 0 SELinux denials via `ausearch --input-logs -m avc,user_avc -ts <start>`.

Directory layout created by `apply`:
- `/var/lib/gs-watch` (`root:gs-watch 0750` — prevents `gs-watch` from renaming `baselines/` or `control/`)
- `/var/lib/gs-watch/ssh` (`gs-watch:gs-watch 0700`)
- `/var/lib/gs-watch/baselines` (`root:gs-watch 0750`)
- `/var/lib/gs-watch/control` (`root:gs-watch 0750`)
- `/var/lib/gs-watch/data` & `/var/lib/gs-watch/data/history` (`gs-watch:gs-watch 0700`)

## 2. Root-route deploy & checks

1. Copy `nobility/watcher/w2/` into `/root/run/w2/`, verify every SHA-256 against the independent
   reviewer's / Royalty's output.
2. Run as root (`osmonadmin`):
   ```bash
   sudo AMDSERVER_IP=<amdserver_lan_ip> [AMDSERVER_HOSTKEY_FILE=/root/run/amdserver_hostkey.pub] \
     bash /root/run/w2/w2_install.sh apply
   sudo bash /root/run/w2/w2_install.sh check
   ```
3. Copy the printed `/var/lib/gs-watch/ssh/id_ed25519.pub` line (prefixed with
   `restrict,from="<aiserver_lan_ip>"`) into AMDServer's `/etc/ssh/authorized_keys/gsmon` (`root:gsmon 0640`)
   once W1.1 is deployed on AMDServer.
4. Once W1.1 + `authorized_keys/gsmon` + `known_hosts` are in place, test a live pull via systemd
   (`sudo systemctl start gs-watch-pull.service && journalctl -u gs-watch-pull.service -n 5`;
   expect `EVENT=pull_ok ...`). *Troubleshooting note (N3):* a host-key mismatch logs the same
   `ALERT: ssh_failed reason=nonzero_exit` as an unreachable server; if pulls fail unexpectedly,
   verify `/etc/gs-watch/known_hosts` against AMDServer's `/etc/ssh/ssh_host_ed25519_key.pub` by
   hand.
5. Re-running `w2_install.sh apply` preserves existing valid `/etc/gs-watch/config.json` fields
   (such as `w4_enabled` and `required_units`) and updates only `amdserver_host` unless
   `RESET_CONFIG=1` is passed.

## 3. Rollback

`sudo bash /root/run/w2/w2_install.sh rollback` stops and disables both timers/services, restores
or removes installed units/code/config from `/root/w2-backup/initial/` (failing loudly if any
restore fails or no backup exists), and intentionally preserves the `gs-watch` user/group,
`/var/lib/gs-watch/ssh/`, and `/var/lib/gs-watch/data/` by default (pass `PURGE_DATA=1` to remove
`/var/lib/gs-watch` and `/etc/gs-watch`; user removal is always manual). If `id_ed25519.pub` was
already added to AMDServer `/etc/ssh/authorized_keys/gsmon`, remove it there as well. Mid-apply
errors roll back to `/root/w2-backup/last-apply/` (restoring the previous working watcher rather
than wiping to pre-W2).

## 4. Handoff to W3

- In W2, alerts (`status_oversize`, `status_schema_invalid`, `status_stale`, `ssh_timeout`,
  `ssh_failed`, `pull_missed`) are logged as fixed-word lines to journal (`SyslogIdentifier=gs-watch-pull`
  and `gs-watch-liveness`).
- W3 adds self-hosted `ntfy` (`/run/gs-ntfy/ntfy.sock` via `2750` `tmpfiles.d`), `alert_queue_h2.json`
  with `flock`, 5-second delivery budget + in-memory fallback, de-duplication/repeats, and the daily
  `08:00` heartbeat.

