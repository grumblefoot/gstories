# Rehearsal Runbook: Watcher W1.1 + Steward S1

Rehearses **Watcher W1.3** (`nobility/watcher/w1/`) and **Steward S1** (`amdserver/e8/s1_gs_update_deploy.sh` + `amdserver/e8/h1/gs-update`) on the disposable Fedora 45 Proving Ground VM (SELinux enforcing, tailnet/LAN fenced) before the AMDServer Titan deploy window.

- **Starting snapshot:** `clean` (`proving-ground reset`).
- **Castle build mode:** after both pass rehearsal, re-run from `clean` without `rollback` and save with `proving-ground save-castle` to produce the first `castle` snapshot (subsequent step runbooks start from `castle` via `proving-ground reset --castle`).

A failed rehearsal is a finding for the owning build chat (`AGENTS.md` step 6): record it and stop; do not edit W1 or S1 code in this cell.

---

## 0. Stand-Ins and What They Don't Prove

| Missing on VM | Stand-in used in guest | What this rehearsal does NOT prove |
|---|---|---|
| AMD GPUs (`0c`, `0f`) & `k10temp` sensors | None (`hwmon` absent) | Real GPU temperature/VRAM/reset telemetry and `sensors_ok: true` on AMDServer |
| Model server (`llm-chat@*.service`) | None | `llm-chat@*.service` unit discovery or model-backed checks |
| Live v0.1 stack (`spm-postgres`, SillyTavern, live SPM) | Synthetic `spm` user + empty `/var/lib/spm/logs/spm.log` | `spm-postgres` user-bus query under `NoNewPrivileges=yes`, live SPM log volume |
| `tailscale` / `tailscaled` | Not installed in guest | `gsmon-status` `tailscale` CLI call under SELinux `NoNewPrivileges=yes` (check in AMDServer window) |
| Real H1 `egress-rules.service` + full nftables ruleset | Minimal `/etc/nftables/standin-egress.nft` (`output` + `forward` hooks, `gsmon` drop) + enabled `egress-rules.service` | Real `cgroupsv2` `tailscaled_cg` set JSON canonicalization and full drop counter splits |
| Real `/etc/ssh/sshd_config.d/10-e7a-hardening.conf` | Synthetic drop-in with `AllowUsers amdserveradmin rehearsal` | Live Titan YubiKey login as `amdserveradmin` |
| Real pre-S1 `/usr/local/sbin/gs-update` | Synthetic placeholder script (`0755`) | Pre-S1 `gs-update` runtime behavior (only backup/restore/SHA-256 verification is proved) |

---

## 1. Package Provenance

| Component | Source | Verification |
|---|---|---|
| Guest base OS (`Fedora-Cloud-Base-Generic-45-1.4.x86_64.qcow2`) | Fedora 45 Cloud release | PGP-clearsigned `CHECKSUM` verified via `gpgv` + SHA-256 (`proving-ground fetch` & `create`) |
| `nftables`, `logrotate`, `audit` (installed inside guest if absent) | Fedora 45 official `dnf` repositories | RPM GPG signature check enabled by default in `dnf` |
| `python3`, `openssh-server`, `systemd`, `sudo`, `policycoreutils` | Pre-installed in Fedora 45 Cloud Base image | Covered by verified base image |
| W1.1 files (`nobility/watcher/w1/*`) | This git/jj repo (reviewed on `main`) | Staged directly from workspace commit |
| S1 files (`amdserver/e8/s1_gs_update_deploy.sh`, `amdserver/e8/h1/gs-update`) | This git/jj repo (reviewed on `main`) | Staged directly from workspace commit |
| npm / pip / Hugging Face packages | **None** | N/A for W1 + S1 |

---

## 2. Pre-Rehearsal (Host `aiserver`, as `osmon`)

1. Reset the VM to the `clean` snapshot:
   ```bash
   proving-ground reset
   ```
2. Refresh W8a host status and record baseline numbers (`collector_health.status`, `lines_capped`, `avc_since_last.proving_ground`, `ip_filter_unsupported_since_boot`):
   ```bash
   systemctl start gs-aiserver-status.service
   cat /var/lib/gs-aiserver-status/status.json
   ```
3. Boot the VM and verify all five fence probes pass (including `100.100.100.100/53` and `lan-gateway`):
   ```bash
   proving-ground start
   ```

---

## 3. Guest Stand-In Setup (Synthetic AMDServer Environment)

Run inside the guest via `proving-ground ssh`:

1. Verify SELinux is `Enforcing` and install missing Fedora packages (`nftables`, `logrotate`, `audit`):
   ```bash
   getenforce
   sudo dnf install -y --setopt=install_weak_deps=False nftables logrotate audit
   ```
2. Create stand-in accounts (`amdserveradmin`, `gsmon`, `spm`) and synthetic `/var/lib/spm/logs/spm.log`:
   ```bash
   id amdserveradmin >/dev/null 2>&1 || sudo useradd -m -s /bin/bash amdserveradmin
   id gsmon >/dev/null 2>&1 || sudo useradd --system --user-group --home-dir /nonexistent --no-create-home --shell /sbin/nologin gsmon
   id spm >/dev/null 2>&1 || sudo useradd --system --user-group --home-dir /var/lib/spm --no-create-home --shell /sbin/nologin spm
   sudo install -d -o spm -g spm -m 0750 /var/lib/spm /var/lib/spm/logs
   sudo install -o spm -g spm -m 0640 /dev/null /var/lib/spm/logs/spm.log
   ```
3. Create stand-in `/etc/ssh/sshd_config.d/10-e7a-hardening.conf` (keeping `rehearsal` in `AllowUsers` so `proving-ground ssh` remains reachable):
   ```bash
   printf 'AllowUsers amdserveradmin rehearsal\n' | sudo tee /etc/ssh/sshd_config.d/10-e7a-hardening.conf >/dev/null
   sudo chmod 0600 /etc/ssh/sshd_config.d/10-e7a-hardening.conf
   sudo sshd -t && sudo systemctl reload sshd
   ```
4. Create persistent stand-in H1 `inet egress` nftables table (both `output` and `forward` hooks, dropping `gsmon` outbound) and an enabled `egress-rules.service` (`gsmon-status` checks both, and enabling it keeps `castle` boot-ready):
   ```bash
   sudo install -d -o root -g root -m 0755 /etc/nftables
   sudo tee /etc/nftables/standin-egress.nft >/dev/null <<'NFT'
   table inet egress {
       chain output {
           type filter hook output priority 0; policy accept;
           meta skuid "gsmon" counter drop
       }
       chain forward {
           type filter hook forward priority 0; policy drop;
       }
   }
   NFT
   sudo chmod 0644 /etc/nftables/standin-egress.nft
   sudo tee /etc/systemd/system/egress-rules.service >/dev/null <<'UNIT'
   [Unit]
   Description=Proving Ground stand-in egress-rules (inet egress)
   Before=gsmon-status.service

   [Service]
   Type=oneshot
   RemainAfterExit=yes
   ExecStart=/usr/sbin/nft -f /etc/nftables/standin-egress.nft

   [Install]
   WantedBy=multi-user.target
   UNIT
   sudo chmod 0644 /etc/systemd/system/egress-rules.service
   sudo systemctl daemon-reload && sudo systemctl enable --now egress-rules.service
   ```
5. Create synthetic pre-S1 `/usr/local/sbin/gs-update` so S1 `apply` and `rollback` exercise backup and SHA-256 restore:
   ```bash
   printf '#!/usr/bin/env bash\necho PRE_S1_SYNTHETIC\n' | sudo tee /usr/local/sbin/gs-update >/dev/null
   sudo chmod 0755 /usr/local/sbin/gs-update
   sudo sha256sum /usr/local/sbin/gs-update
   ```

---

## 4. Stage Files Into Guest

Stream the repo's W1 and S1 files into `/tmp/rehearsal-w1/` and `/tmp/rehearsal-s1/` inside the guest via `tar` over `proving-ground ssh` (no SCP/SFTP or extra ports needed):

```bash
tar -C nobility/watcher/w1 -cf - . | proving-ground ssh 'mkdir -p /tmp/rehearsal-w1 && tar -C /tmp/rehearsal-w1 -xf -'
tar -C amdserver/e8 -cf - s1_gs_update_deploy.sh h1/gs-update | proving-ground ssh 'mkdir -p /tmp/rehearsal-s1 && tar -C /tmp/rehearsal-s1 -xf -'
```

---

## 5. Rehearse Watcher W1.1

Use RFC 5737 documentation IP `192.0.2.10` as synthetic `AISERVER_IP`:

1. **Apply:**
   ```bash
   proving-ground ssh 'sudo AISERVER_IP=192.0.2.10 bash /tmp/rehearsal-w1/w1_build.sh apply'
   ```
2. **Check:**
   ```bash
   proving-ground ssh 'sudo AISERVER_IP=192.0.2.10 bash /root/w1_build.sh check'
   ```
3. **Post-deploy checks (per `W1_NOTES.md` §2 step 3):**
   - Fresh SSH check (`proving-ground ssh true`).
   - Run `logrotate.service` once and check AVCs:
     ```bash
     proving-ground ssh 'sudo systemctl start logrotate.service && sudo ausearch --input-logs -m avc -ts recent 2>&1 || true'
     ```
4. **Cancel dead-man's switch:**
   ```bash
   proving-ground ssh 'sudo AISERVER_IP=192.0.2.10 bash /root/w1_build.sh cancel'
   ```
5. **Rollback and verify:**
   ```bash
   proving-ground ssh 'sudo bash /root/w1_build.sh rollback'
   proving-ground ssh 'sudo test ! -e /etc/ssh/sshd_config.d/20-gsmon.conf && sudo sshd -t && echo ROLLBACK_OK'
   ```

---

## 6. Rehearse Steward S1

1. **Apply:**
   ```bash
   proving-ground ssh 'sudo bash /tmp/rehearsal-s1/s1_gs_update_deploy.sh apply'
   ```
2. **Check:**
   ```bash
   proving-ground ssh 'sudo bash /tmp/rehearsal-s1/s1_gs_update_deploy.sh check'
   ```
3. **Rollback guard test (optional, confirms refusal when `/etc/sudoers.d/gsstew` exists):**
   ```bash
   proving-ground ssh 'sudo touch /etc/sudoers.d/gsstew && ! sudo bash /tmp/rehearsal-s1/s1_gs_update_deploy.sh rollback && sudo rm -f /etc/sudoers.d/gsstew && echo GUARD_OK'
   ```
4. **Rollback and verify restored pre-S1 SHA-256:**
   ```bash
   proving-ground ssh 'sudo bash /tmp/rehearsal-s1/s1_gs_update_deploy.sh rollback && sudo sha256sum /usr/local/sbin/gs-update'
   ```

---

## 7. Post-Rehearsal Teardown (Host `aiserver`, as `osmon`)

1. Stop and reset the VM to the `clean` snapshot:
   ```bash
   proving-ground reset
   ```
2. Refresh W8a host status and record post-rehearsal numbers:
   ```bash
   systemctl start gs-aiserver-status.service
   cat /var/lib/gs-aiserver-status/status.json
   ```
   Expect: `collector_health.status == "ok"`, `journal.lines_capped == false`, `selinux.avc_since_last.proving_ground == 0`, `journal.ip_filter_unsupported_since_boot == 0`, `proving_ground.last_stop == "graceful"`.

---

## 8. Recording Results

Record in `nobility/proving_ground/HANDOFF.md` (numbers and fixed words only):
- W8a before/after numbers
- Fence probe summary (confirming `100.100.100.100/53` and `lan-gateway` blocked while host-reachable)
- W1: `apply`, `check` (PASS/FAIL count + `status.json` byte size), `logrotate.service` + AVC count, `cancel`, `rollback`
- S1: `apply`, `check`, rollback guard, `rollback` (SHA-256 match)
- Any failure as a concrete finding for the owning build chat.

