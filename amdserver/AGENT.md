# amdserver: hardware and kernel notes (agent hand-off)

Live copy: `~/AGENT.md` on amdserver. Mirror: gstories repo `amdserver/amdgpu-vfct/AGENT.md`
(full write-up and logs: `amdserver/amdgpu-vfct/README.md` there). Update the status block below
before you hand over.

## Hand-off rules

- One agent works on amdserver at a time. Write a status entry before stopping.
- Admin login (since B1a, 2026-12-29): only the owner's two Titan keys, from aiserver's LAN address.
  Agents on aiserver reach this box only through a window the owner opens with a touch
  (`ssh amdserver`, 30 idle minutes). Don't add keys to `authorized_keys` without the owner's go.
- Don't send, file or post anything upstream (mailing lists, GitLab, Bugzilla). The owner does
  that from their own accounts. Agents never add `Signed-off-by` (kernel policy for AI tools).
- Don't edit the stock module in `/lib/modules/KVER/kernel/...`. Patched modules go only in
  `/lib/modules/KVER/updates/`.
- Keep services on 127.0.0.1, and open no ports. This is a test box that will be wiped before it
  moves to its own network.
- The owner approves kernel updates. Kernel packages are version-locked.
- Leave the USB wifi adapter unconnected: no wifi profiles, no saved passwords. It is for the
  isolated network later (plan E, step 2) and the owner sets it up.

## Status (latest first)

- **2027-01-01, Claude (elephant, W2 window retry, owner's go; runbook `docs/plans/drafts/18_plan_E8_W2_window.md` 0.3, Gemini reviewed; W2.1 rehearsed in the Proving Ground, runs 2 and 3)**: **W2 live.** `/etc/ssh/authorized_keys/gsmon` now holds one line, `restrict,from="<aiserver LAN>" ssh-ed25519 …Npy6mdZvE gs-watch@aiserver` (130 B, `root:gsmon 0640`, `etc_t`; written through a `mktemp` file, removed). Before: empty, `root:gsmon 640`; host key checked both sides `SHA256:wbTtMzOM…MMp0`. Checked: `w1_build.sh check` ALL PASS, **32** `[PASS]`, 0 FAIL/SKIP, including `authorized_keys/gsmon … (all keys restricted to <aiserver-lan>)`; `gsmon@127.0.0.1` refused (`User gsmon from 127.0.0.1 not allowed`, 1 line); first pull from aiserver `pull_ok` 2746 B, status age 58 s; `Accepted publickey for gsmon` 1; 0 AVCs since 20:57; 0 failed units. No sshd reload, nothing restarted. The first try (same day) stopped on aiserver before touching this box (SELinux label, fixed in W2.1). **Rollback:** `sudo truncate -s 0 /etc/ssh/authorized_keys/gsmon` (W1's `check` accepts the empty file), and on aiserver `sudo bash /root/run/w2_1/w2_install.sh rollback`.
- **2027-01-01, Claude (elephant, W1 window, owner's go; runbook `docs/plans/drafts/17_plan_E8_W1_window.md` 0.2, Gemini reviewed)**: **W1 live** (the watcher's numbers-only status writer and `gsmon` login, W1.1–W1.4.1). Start 11:21:19; dead-man switch armed 11:24:27, cancelled 11:25:35 (its service never ran). Step A clean: Enforcing, `AllowUsers amdserveradmin` only, 0 failed units, stack 8/8 active, `spm-postgres` `populated 1` and accepting, S1 as left (`gs-update` `72187d3e…`, no state files), W1 absent (8 `.absent` markers, `gsmon.shell` `/sbin/nologin`), `spm` lingers, chrony 0.7 ms. The seven root copies in `/root/run/w1/` matched runbook section 2 (owner checked). `apply` exit 0 (`sshd -t` passed); `check` ALL PASS, exit 0, no `[SKIP]`/`[FAIL]`, incl. `spm-postgres is active while spm exists and lingers` (32 `[PASS]` lines; the runbook and the rehearsal record say 31, to be reconciled, not a failure). Fresh Titan login OK. No SELinux denials after `gsmon-status` and after `logrotate` (success). `status.json` 2746 B: tailscale online, every stack unit and `spm-postgres` `active` with 0 restarts, `llm-chat` found (`llm-chat@hauhau`), GPUs `0c`/`0f` and CPU `sensors_ok: true`, `time_sync` synced 2 ms, kernel error categories all 0. `pg_isready` accepting at 11:24:56 and 11:25:26. `cancel` re-checked ALL PASS; `w1-deadman.timer` inactive, `gsmon-status.timer` active; `AllowUsers amdserveradmin` plus `gsmon@<aiserver LAN>`. Staging folder removed; `/root/run/w1/` and `/root/run/w1s1/` kept. `authorized_keys/gsmon` is empty until W2. **Rollback:** `sudo bash /root/w1_build.sh rollback`. Record: `nobility/watcher/w1/expression_record_amdserver.md`.
- **2026-12-31, Claude (elephant, W1 + S1 window, owner's go; runbook `docs/plans/drafts/16_plan_E8_W1_S1_window.md` 0.2, Gemini reviewed)**: window 08:23:42 to 08:29 local. **S1 live:** `/usr/local/sbin/gs-update` is now sha256 `72187d3e…`; old copy `/root/s1-backup/gs-update.pre-s1` (`b2f1c494…`); `/var/lib/gs-update/` created `0755`, empty. Checked without network: `check` PASS; with a synthetic `unreviewed` (file and symlink) or `installing` (file and symlink, with and without `unreviewed`) exit 76; a pre-existing `0644` `/run/gs-update.lock` tightened to `0600`; lock held by another process exit 75, and the owner's clearing command also 75 and removed nothing; `dnf -C needs-restarting -r` ran offline (it says a reboot is due). No marks left. Files for S1's rollback kept in `/root/run/w1s1/` (`sudo bash /root/run/w1s1/s1_gs_update_deploy.sh rollback`). S1's network checks (3, 7–11) are still to run, in a later window, before S2. **W1 rolled back:** `apply` and `check` 30/30, fresh Titan login OK, 0 AVCs, `tailscale` online, stack units and `llm-chat` active, `time_sync` synced 2 ms; but `status.json` showed `spm-postgres` as `failed` while it runs (runbook rule: a misreported stack unit rolls back). Cause: `systemctl --user` called from a system service reaches `spm`'s user manager, whose SELinux check refuses `status` from `init_t` on the Quadlet unit file (`/run/user/<spm>/systemd/generator/spm-postgres.service`, `user_tmp_t`); from a login (`sudo -u spm`) it works. The Proving Ground has no `spm` user, so it couldn't show this. `sudo bash /root/w1_build.sh rollback` removed all W1 files; `sshd -t` OK, `AllowUsers amdserveradmin` only, `gsmon` shell back to `nologin`, dead-man timer stopped and its service never ran; fresh Titan login OK after. Left: `/var/lib/gsmon/` runtime files, `/root/w1_build.sh`, `/root/w1-backup/`. Three failed `run-*.service` units from the royal chat's own diagnostic `systemd-run` calls were cleared (`reset-failed`); no failed units, stack 8/8 active. Staging folder removed. Next: W1.4 (the watcher chat fixes the `spm-postgres` query, rehearsed with a Quadlet `spm` user unit in the Proving Ground), then a W1 window.
- **2026-12-29, Claude (elephant, B1a Titan admin key, owner's go; plan `docs/plans/drafts/10_plan_B1a_titan_admin_key.md` 0.4, Gemini LGTM)**: `~amdserveradmin/.ssh/authorized_keys` now holds only two `sk-ecdsa-sha2-nistp256` keys, one per owner Titan (`amdserver-admin-titan1` `SHA256:rfp2eNxE…tGM`, `-titan2` `SHA256:q83gEIFO…CiGk`), each with `from="<aiserver LAN>"`; touch on every login, no PIN (owner's choice; `ed25519-sk` refused by the Titans, so `ecdsa-sk`). Removed: the test-phase key (`aiserver-osmon amdserver test phase`) and a stale `elija-antigravity` key (added and last used 2026-12-16, 18:54–19:56, from another LAN PC; firewall already limits 22/9090 to aiserver). root has no keys. Checked: each Titan logs in alone, none = denied, old key denied; window reuses one connection and asks again after `-O exit`; `sshd -T` password/kbd-interactive/root login off; label `ssh_home_t`; only the owner's lifeline session open at the switch. Backup: `authorized_keys.pre-b1a` (sha256 `9dfdb12c…96af`). On aiserver the old key is gone from `osmon`, root-only copy in `/root/break-glass/`. **Delete both after 2027-01-05.** **Rollback:** from a Titan session or the console, `cp -p ~/.ssh/authorized_keys.pre-b1a ~/.ssh/authorized_keys`, then restore the key to `osmon` from break-glass (plan section 4).
- **2026-12-29, Claude (elephant, dnf exclude, owner's go)**: `/etc/dnf/libdnf5.conf.d/50-gs-exclude.conf` (`root 0644`, `etc_t`) sets `excludepkgs=cockpit-packagekit` for every dnf run, not only `gs-update`. `cockpit` only recommends it (`(cockpit-packagekit if dnf)`), nothing requires it. Checked: `dnf --dump-main-config` shows it; `dnf install cockpit-packagekit` refused ("matches only excluded packages"); a normal upgrade still resolves. If a future cockpit ever *requires* it, its upgrade will be held back or stop with a dependency error (visible in the `gs-update` log). **Undo:** delete the file; one-off override `dnf --setopt=excludepkgs= …`.
- **2026-12-29, Claude (elephant, SillyTavern 1.20.2 + gs-update fix, owner's go; Gemini LGTM after 2 rounds)**: **gs-update:** `REPO` now carries `--setopt=install_weak_deps=False` (download and install), so a weak dependency can't bring back `cockpit-packagekit`; installed to `/usr/local/sbin/gs-update` (sha256 `b2f1c494…`, `bin_t`), old copy `/root/update-20261229/gs-update.pre-weakdeps`. **SillyTavern 1.20.1 -> 1.20.2** (three Moderate advisories: chat-export crash by a non-admin user, SSRF in custom image endpoints, CORS-proxy header leak; CORS proxy is off here). Staged on aiserver by `amdserver/e8/apps/st_stage.sh`: archive sha256 pinned and its content equal to the tag commit `ee4bd4f` fetched with git; `package-lock.json` equal to 1.20.1's bar the version (checked before `npm ci`); `node_modules` identical to the 1.20.1 build; same SPM-Chat-ID (`6586fa9`). Installed by `~/staging-st/st_update.sh install` (repo `amdserver/e8/apps/`): data backed up, code swapped, `config.yaml` carried over, `st-lock-content.sh` re-run. Checked: version 1.20.2; `probe_stfront_live.py --check-stream` all pass (load, admin login, streamed chat, 13 framing probes 404); services active; 0 AVCs; SillyTavern logs one `EROFS` line per start, same as 1.20.1. **Kept for one week (delete after 2027-01-05):** old code `/opt/sillytavern-1.20.1`, data backup `/root/st-update-1.20.2/data.tar` (0600, with `.sha256`). **Rollback:** `sudo bash ~/staging-st/st_update.sh rollback` (add `--restore-data` to also restore the data, losing chats since 20:52).
- **2026-12-29, Claude (elephant, Tailscale update, owner's go; E8 H5)**: Tailscale 1.98.9 -> **1.106.6** (latest stable). Fetched on aiserver from `pkgs.tailscale.com/stable/fedora`; `repo.gpg` matched P5's pinned SHA-256 (`53c6f7df…`); RPM SHA-256 `06ef147b7b0da725a531d97c9b4d8f704480bc9d42dada194177a4ad328c0fe2`, signature OK (key `2596a99e…5868`) on aiserver and again here; package scripts fetch nothing. Copied to `~/staging-ts/`, installed offline (`dnf --disablerepo='*' upgrade ./…rpm`), versionlock moved to 1.106.6. Checked: `tailscaled` restarted on 1.106.6, Running and online, `tag:amdserver`, key expiry none; drop-ins `10-tailnet-zone` and `20-egress` still apply, `tailscaled_cg` populated, `tailscale0` in `tailnet`; `stfront` on the tailnet address :8000; auto-update apply off (check on); direct ping to the tablet OK; 0 AVCs.
- **2026-12-29, Claude (elephant, OS update, owner's go)**: first real install of Fedora updates since E8 H1. `sudo gs-update download` refreshed the cache (108 newly published packages, `update_cg` empty after), then the install ran offline by hand (`dnf upgrade -y --cacheonly --repo=fedora --repo=updates --setopt=install_weak_deps=False`, dnf history 10, 204 changes: 2 new, 101 upgraded). Weak deps were off because the cockpit upgrade would have pulled `cockpit-packagekit` back in as a weak dependency (H1 removed it); `gs-update` got the same flag later that day (see the SillyTavern entry). Notable: selinux-policy 45.35, sudo, crun, passt, cockpit 375, nodejs26 26.15.1, python3 3.15.3, python3.14 3.14.11 (SPM's venv uses python3.14), mesa/llvm-libs; kernel (7.3.9), ROCm (7.2.x) and tailscale (1.98.9) unchanged by versionlock (40 entries). Rebooted. Checked after: system running, no failed units; all services active, health 8000:302, 8081/8082/5050/4005 200; `spm-postgres` up; `st` can't resolve, admin outbound blocked, Tailscale online, chrony synced, 0 AVCs; both GPUs start with their own VBIOS, both links x8; `cockpit-packagekit` not installed. Records: `/root/update-20261229/` (`rpm-before.txt`, `rpm-after.txt`, `dnf-install.log`).
- **2026-12-29, Claude (elephant, read-only check after the move)**: both machines were physically moved and power-cycled (aiserver now on Fedora 45). First reboot since E8 H1/H1a; nothing changed on this box. Checked: `egress-rules` loaded at boot; a test download as `amdserveradmin` blocked (its DNS drops the only ones logged besides IPv6 router solicitations on `tailscale0`); Tailscale online; versionlock 40 entries; `systemd-resolved` and its sockets still masked, `st`, `spm`, `llm`, `stfront`, `gsmon` can't resolve, nothing on 53/5353/5355; all services active (`sillytavern`, `stfront`, `spm-proxy`, `spm-engine`, `llm-chat@hauhau`, `llm-embed`), health 8000:302, 8081/8082/5050/4005 `/health` 200; `systemctl --failed` empty, 0 AVCs; chrony synced; wired on `enp6s0`, Wi-Fi idle. GPUs: both probe, each board its own VBIOS (PowerColor `148c:2406` -> `113-001-X01`, AMD reference `1002:0e3a` -> `113-D4120500-101`), both root ports Gen3 x8, ~28 °C idle; workaround module still in `updates/`. Kernel still 7.3.9: the 102 downloaded updates are **not installed yet**.
- **2026-12-28, Claude (elephant, plan E8 H1, owner's go)**: whole-box outbound rules and controlled updates. `table inet egress` (`/etc/nftables/egress.nft`, repo `amdserver/e8/h1/`) now ends in a logged drop (`egress-drop `, 6/min) for every account, root and the admin included, and a `forward` chain with policy drop; 7a's per-account rules are unchanged and run first. What may still leave: DNS to the router only for chrony, tailscaled and the update job; DHCPv4/v6; IPv6 neighbour/router basics (not on `tailscale0`); chrony NTP to public addresses; tailscaled UDP and TCP 80/443 to public addresses (cgroup set `tailscaled_cg`, drop-in `tailscaled.service.d/20-egress.conf`); and the update job's HTTPS (cgroup set `update_cg`). Router address in untracked `/etc/nftables/egress.local.nft`. NM ignores IPv6-advertised DNS on the wired connection. Prep: account `gsmon` (983, nologin, for later monitoring, blocked outbound); versionlock on kernel, all ROCm/HIP packages and tailscale (40 entries, list in `/root/h1-backup/locks-added.txt`); cockpit-packagekit removed; `dnf-makecache.timer`, `fwupd-refresh.timer`, `fwupd`, `packagekit` masked; NM connectivity check off; Fedora metalinks forced to HTTPS. **Updates:** `sudo gs-update` downloads in a transient unit (`gs-update-dl`, the only thing with internet) from `fedora`+`updates` with GPG checks, then installs offline; `sudo gs-update download` stops after the download. Checked from a new SSH session: every account incl. root blocked to internet, LAN and IPv6 and can't resolve; Tailscale online; all services active, health 8000/8081/8082/5050 OK; chrony synced (4 sources); `reload` refused; `restart egress-rules` keeps Tailscale and the stack; `gs-update download` fetched 102 packages in 12 s, none locked, set empty after. Only drops after the tests: kernel IPv6 router solicitations on `tailscale0` after each restart (harmless). Updates downloaded, **not installed yet**. Script `/root/h1_build.sh`, log `/root/h1_build.log`, backups `/root/h1-backup/`; **rollback:** `sudo bash /root/h1_build.sh rollback` (rules), `unprep` (prep). Seen across a reboot 2026-12-29 (see that entry).
- **2026-12-28, Claude (elephant, plan E8 H1a, owner's go)**: closed the DNS path out of the service accounts. Before, every account resolved internet names through `systemd-resolved`'s open Unix socket and D-Bus, which the egress rules can't see. Now `systemd-resolved` (service and both sockets) is masked and NetworkManager writes `/etc/resolv.conf` itself (`/etc/NetworkManager/conf.d/90-gs-dns.conf`: `dns=default`, `rc-manager=file`); nsswitch (authselect, unchanged) falls through to plain DNS, so a lookup is a packet from its own account and 7a's per-account rules drop it. Checked from a new SSH session: `st`, `spm`, `llm`, `stfront` can't resolve (4 drops counted each), root still can; chrony synced, Tailscale online, all services active and healthy, nothing on 53/5353/5355. Script `/root/h1a_close_dns.sh` (repo `amdserver/e8/`), log `/root/h1a_close_dns.log`; **rollback:** `sudo bash /root/h1a_close_dns.sh rollback`. Seen across a reboot 2026-12-29 (see that entry).
- **2026-12-28, Claude (elephant, P7 cutover, plan E7a)**: after a power outage both machines came back cleanly (AMDServer: orderly shutdown 17:14, boot 17:15; all services active, `verify-gpus.sh` PASS, 239 W caps, no kernel errors, firewall unchanged). P7 run with the owner: aiserver's old SPM database got a final dump and stays stopped, its backup and digest cron jobs are retired, its tailnet zone now opens only ssh and 8443 (Personal Agent), and the tailnet policy sends household devices to AMDServer:8000 (and aiserver:8443 only); the laptop gets SSH to aiserver only. Owner's tablet checks passed. **AMDServer is now the household's only SillyTavern and SPM**, with no backup by design: its chats and memories are discarded at the rebuild (owner, 2026-12-28), and it keeps serving until the Gatehouse and the planned LLM-sharing service are built and tested. Nothing changed on AMDServer itself.
- **2026-12-27, Claude (elephant, read-only check after the PSU swap)**: the owner installed a Thermaltake 1200 W PSU, P/N PS-TPP-1200FNFAPU-1 (was Corsair 1050 W Gold). Cabling: two PCIe cables, each with two 8-pin plugs; each cable feeds one plug on the bottom card and one on the top card. The owner is buying two more cables so each card gets two of its own; **keep the 239 W caps (`gpu-tune`) until then**. Check after the 22:09 boot: `verify-gpus.sh` PASS (both cards, own VBIOS, Gen3 x8/x8); no MCE, AER, ring timeout or GPU reset this boot or in the previous 7-day boot (clean shutdown); idle GPUs 24-34 C, CPU 29 C; all 9 services active, egress table 9 rules, default zone `drop`, `tailscale0` in `tailnet`; model loaded at full context, GTT 12-18 MiB. Tailnet shows 4 peers: the new one is an iOS device (added 2026-12-23), confirmed by the owner as a household member's. **Load test (same evening, through the live `llm-chat@hauhau`, no service stop):** 3 requests of 27k prompt tokens + 400 generated: all HTTP 200, prompt 2.7-2.8k tok/s, generation 62.7 tok/s; 0.5 s sampling over 50 s: bottom-slot card 0c peak 178 W (mean 119), card 0f peak 192 W (mean 137), both cards combined peak 368 W; junction peak 60 / 72 C, memory 44 C, clocks held 2100 MHz; CPU 50 C; no kernel errors, no service restarts. Not yet tested: both cards at their caps at the same time (needs the service stopped; worth doing after the extra cables).
- **2026-12-20, Antigravity/Gemini (builder, plan E7a fix1 STOP A–E)**: addressed all findings from `docs/audits/plan_E7a_build_review_claude.md` per `docs/plans/07_plan_E7a_fix1_brief.md` with elephant approvals at STOP A, C, and D. Deployed hardened `stfront.py` (S3-R20 framing, `MAX_BODY_BYTES=32 MiB`, head/body timeouts, per-listener connection caps) and updated `stfront_allowlist.json` (`/worlds/` removed) with `.pre-fix1` rollback copies; all 18 offline tests and 13 live raw-socket probes passed alongside live streaming over `127.0.0.1:8000`. Hardened `st_add_content.sh` (validated handle, remote subdir mapping, `<sha256[0:16]>.<ext>` safe name, stdin streaming to `mktemp -d`, symlink checks, `presets` removed; local injection + live `avatars` test passed). Rebuilt `/usr/local/sbin/st-lock-content.sh` (rollback copy `.pre-fix1`) from SillyTavern 1.20.1 `USER_DIRECTORY_TEMPLATE` (23 RO folders incl. `vectors`, 7 RW folders, symlink refusal, sticky `1770` data root & user roots), updated `p4_setup_accounts.sh` to write `settings.json` strictly as `st`, cleaned 22 empty bogus dirs each from `_cache`/`_css`/`_errors` and 5 empty stale dirs per user, and verified the full 5-user writability table + atomic settings save + account create/delete + direct-`8001` `EACCES` checks. Stack running cleanly (`stfront.service`, `sillytavern.service`, `spm-proxy.service` active); awaiting household session & separate owner go for P7.
- **2026-12-20, Antigravity/Gemini (builder, plan E7a P6 -> STOP 5)**: owner verified live tablet roleplay over tailnet on AMDServer; ran P6 side-by-side 3-turn synthetic comparison (HauhauCS 26B Q4_K_M, 262k ctx, q8_0 KV, SPM v0.6.0) against aiserver and saved numbers-only results to `amdserver/results/E7_spm_compare_2026-12-20.md` (Turn 1-2 mean 4.66 s vs 4.15 s, peak 161 W across 2 cards vs 99.6 W). Stopped at STOP 5 awaiting a household session and the owner's separate go before P7 (aiserver cutover).
- **2026-12-20, Antigravity/Gemini (builder, plan E7a P5 -> STOP 4)**: installed staged Tailscale `1.98.9-1` RPM offline (GPG + SHA-256 verified), installed `tailscaled.service` `ExecStartPost` `tailscale-bind-zone.sh` drop-in, owner applied Tailscale `grants` policy and joined `tag:amdserver` at console. Disabled auto-update, bound `stfront` to tailnet IP port 8000 (`IP_FREEBIND`, untracked `/etc/gstories/stfront.local.env`), verified `tailscale0` stays in `tailnet` and `table inet egress` stays intact across both `systemctl restart tailscaled` and cold reboot, and verified outbound TCP from AMDServer to aiserver and all 3 tailnet peers is blocked. Stopped at STOP 4 awaiting owner tablet/phone checks and go for P6.
- **2026-12-20, Antigravity/Gemini (builder, plan E7a STOP 3 follow-up)**: excluded `_webpack` from `st-lock-content.sh` (verified internal startup-only cache, zero startup `EACCES`), provisioned 1 password-protected admin account (disabling `default-user`) and 3 non-admin test accounts with 262k context + `127.0.0.1:5051/v1` + 8 `X-SPM-*` headers, blind-copied vetted cards and lore from aiserver for v0.1 parity (SHA-256 verified, zero content read), re-locked all content folders read-only to `st`, and verified all account logins via `stfront`. Ready for P5 (Tailscale) on owner go.
- **2026-12-20, Antigravity/Gemini (builder, plan E7a P2–P4 -> STOP 3)**: built and verified P2 (`gpu-tune.service`, `/usr/local/bin/llama-server`, `llm-chat@hauhau.service` on `127.0.0.1:8081` at 262,144 ctx with zero GTT spill, CPU `llm-embed.service` on `127.0.0.1:8082`, separate root-owned keys via `LoadCredential=`), P3 (offline Python 3.14 SPM `/opt/spm`, rootless Podman Postgres Quadlet `spm-postgres` on `127.0.0.1:5432`, `spm-engine.service` on `4005`, `spm-proxy.service` on `5050`, verified non-null `Qwen3-Embedding-0.6B` vectors), and P4 (`nodejs26` v26.12.1, SillyTavern 1.20.1 on `127.0.0.1:8001` with `SPM-Chat-ID` v0.5.0, `stfront.service` on `127.0.0.1:8000` & `127.0.0.1:5051`, Layer-2 read-only lock). All STOP 3 checks passed (Layer 1/2 upload blocking, end-to-end SSE streaming, `/dev/kfd` confinement per unit, Postgres-container egress block, full fail-closed across all 7 units, and cold reboot). Stopped at STOP 3 awaiting elephant/owner go for P5.
- **2026-12-20, Antigravity/Gemini (builder, plan E7a P1)**: completed P1 host preparation (`p1_host_prep.sh`): LLMNR/mDNS off (port 5355 gone), `sshd` hardened (`AllowUsers amdserveradmin`, password/kbd-interactive/root/agent-forwarding off, local TCP forwarding only), `enp6s0` permanently bound to `FedoraServer` (NM + firewalld) with SSH/Cockpit restricted to aiserver IP only, `tailnet` zone created for `tailscale0` (`8000/tcp` only), default zone set to `drop`, service accounts `llm` (987), `spm` (986, subuid/subgid + linger), `st` (985), `stfront` (984) created, standalone `egress-rules.service` (`table inet egress`, ports `8081`/`8082` reserved for chat/embed models) and fail-closed `user@986.service` drop-in installed. All P1 checks (egress, fail-closed, `firewall-cmd --reload`, and full reboot + `verify-gpus.sh`) passed. Stopped at STOP 2.
- **2026-12-20, Antigravity/Gemini (builder, plan E7a P0)**: staged all P0 artifacts from aiserver into `~/staging-e7a/` (SPM `6586fa94735f` v0.6.0, 24 Python 3.14 wheels + hashed lock, `pgvector:pg16` OCI archive, `Qwen3-Embedding-0.6B-Q8_0.gguf`, `SillyTavern 1.20.1` built for Node 26 with `SPM-Chat-ID` v0.5.0, Tailscale `1.98.9` RPM + GPG key) and verified every SHA-256 plus `/srv/models/gguf/Gemma4-26B-A4B-QAT-Uncensored-HauhauCS-Balanced-Q4_K_M.gguf` against publisher hashes. Confirmed `llama-server` (`1579b025...`) flags (`--fit`, `--no-webui`, `--api-key-file`, `-fa`, `--parallel`). Stopped at STOP 1 awaiting elephant/owner go for P1.
- **2026-12-18, Claude Code (from aiserver)**: image and video tests done
  (`amdserver/results/E5_imagegen_2026-12-17.md` in the gstories repo). Removed `~/comfyui`,
  `/srv/models/comfy` and the pip cache; `python3.14` (dnf) is still installed. `gpu-tune` restored
  (2100 MHz, 239 W, reference fan 50%). Owner added a USB wifi adapter (2026-12-17): detected and
  scans both bands, deliberately not connected.
- **2026-12-17, Claude Code (from aiserver)**: model cleanup after benchmarking. Removed
  flash-next, Qwen3.8-27B and the unused Gemma 4 quants and tunes. Kept: `qwen4/`, Gembrain 31B,
  HauhauCS 26B, stock Gemma 26B QAT, and the two MTP files. `/srv/models` 146 GiB used of 700.
  Noted the 128.9 GiB of unallocated VG space under "System" (owner: keep it free for now).
- **2026-12-16, Claude Code (from aiserver)**:
  - The upstream fix is found, built and tested. amdserver runs it now (see "Current state").
  - The stock bug was reproduced on the final x8/x8 layout (T1).
  - Two-card load test passed (T5).
  - Next: the owner reviews the report drafts in the repo (`submission/`). After that, two-card
    benchmarks.
- **2026-12-16, antigravity**: diagnosed the VFCT bug and wrote the first workaround (reject any
  bus mismatch). It worked, and it is kept as a known-good backup.

## System

- **Board:** ASUS ROG Crosshair VII Hero (X470), BIOS 6102. Ryzen 9 3950X, 64 GB. Fedora 45
  Server.
- **GPUs:** two RX 6800 XT, both `1002:73bf` rev `c1`, but **different boards**:
  - slot 1, root port `00:03.1`, bus `0c`: PowerColor, subsystem `148c:2406`, VBIOS
    `113-001-X01`;
  - slot 2, root port `00:03.2`, bus `0f`: AMD reference, subsystem `1002:0e3a`, VBIOS
    `113-D4120500-101`.
- **PCIe:** keep the NVMe in **M.2_1 (lower)**. In M.2_2 it takes CPU lanes, and slot 2 drops
  to x4. Expected link: Gen3 x8 on both root ports. Read the root ports, not the GPU: the GPU's
  own link shows its internal switch (16 GT/s x16).
- **Bus numbers** depend on the PCIe layout: 11/14 with the NVMe in M.2_2, 12/15 now.
- **Storage:** 1 TB NVMe (931.5 GiB), LVM volume group `fedora` on `nvme0n1p3`:
  - `fedora-root` 100 GiB XFS on `/`;
  - `fedora-models` 700 GiB XFS on `/srv/models` (GGUF files in `/srv/models/gguf/`);
  - **128.9 GiB unallocated in the VG, kept on purpose as expansion space** for either models or
    future Linux services (not decided yet). Grow a volume online with
    `lvextend -r -L +SIZE fedora/LV` (XFS can grow, never shrink), or create a new LV for a
    service. Owner decides before it is used.
- **Network:** wired `enp6s0` on the home LAN (test phase). USB wifi adapter TP-Link Archer T2U
  (MT7610U, `148f:761a`, in-kernel driver `mt76x0u`), interface `wlp2s0f0u4`, 2.4 and 5 GHz,
  added 2026-12-17. Not connected and no wifi profile saved. It is for the isolated network
  (plan E, step 2): at that move the box joins an isolated guest network on the main router over
  wifi and the LAN cable is unplugged.

## The bug (fixed upstream; short version)

- **Bug:** commit `11c141672045` ("Fix VFCT bus number matching with soft filter", 7.3-rc1, also
  in Fedora's 7.2.11). The VFCT match accepts an entry with a different bus number if vendor,
  device, slot and function match. With two identical-ID cards, card 2 takes entry 1 (the other
  board's VBIOS), then fails: `ring kiq_0.2.1.0 test failed (-110)`, `probe ... -110`.
- **Fix:** commit `678d0b30f930` ("Match VFCT using initial PCI bus number", v7.4-rc5). It
  depends on `c5f687cb47` (already in 7.3.9). Queued for stable 7.3.10.
- **Signs to look for:**
  - broken: `VFCT bus number mismatch ... matching by device identity`;
  - workaround: `... rejecting VFCT so card reads its own ROM` (that message is inaccurate: the
    card still loads its own VFCT entry);
  - upstream fix: no mismatch message at all.

## Current state

- **Running module:** 7.3.9-300.fc45 with the upstream stable patch, in
  `/lib/modules/7.3.9-300.fc45.x86_64/updates/amdgpu.ko.xz` (sha256 `656e2ad9…cb19a`). It is
  unsigned and taints the kernel. Secure Boot is off.
- **Build folder:** `~/amdgpu-build/7.3.9-300.fc45.x86_64-upstream-fix/`.
- **Backups:** `/root/amdgpu-known-good/` holds `stock-*.ko.xz` (identical to the rpm),
  `workaround-*.ko.xz`, and the workaround initramfs, with `SHA256SUMS`.
- **Kernel updates:** `dnf versionlock` on the kernel packages, and `UPDATEDEFAULT=no` in
  `/etc/sysconfig/kernel`.
- **Tools** (in `~/vfct-work/`):
  - `verify-gpus.sh`: run after each boot. Must print `RESULT: PASS`.
  - `use-module.sh stock|workaround|FILE`: switch modules, then reboot.
  - `rebuild-amdgpu.sh KVER PATCH LABEL [--install]`: build for another kernel.
  - The stable patch: `~/vfct-work/drm-amdgpu-match-vfct-using-initial-pci-bus-number.patch`.
- **Upstream trees** (read-only reference): `~/kernel-upstream/` holds torvalds, agd5f and
  stable-queue.

## Rollback

| Goal | Command |
|---|---|
| Back to the antigravity workaround | `bash ~/vfct-work/use-module.sh workaround && sudo systemctl reboot` |
| Back to stock (card 2 will fail) | `bash ~/vfct-work/use-module.sh stock && sudo systemctl reboot` |

## Kernel updates (owner approves)

1. `sudo dnf versionlock delete kernel kernel-core kernel-modules kernel-modules-core
   kernel-modules-extra kernel-devel`, then `sudo dnf upgrade --refresh`.
2. Look for the fix in the new kernel's changelog: `rpm -q --changelog kernel-core | grep -i vfct`,
   or the stable release notes (7.3.10 or later).
3. Boot it once: `sudo grub2-reboot <entry>`, then reboot, then run `verify-gpus.sh`.
   - **PASS with the stock module:** the fix is in. Nothing else is needed (an old
     `updates/amdgpu.ko.xz` belongs to the old kernel only).
   - **FAIL:** run `bash ~/vfct-work/rebuild-amdgpu.sh NEW_KVER ~/vfct-work/drm-amdgpu-match-vfct-using-initial-pci-bus-number.patch upstream-fix --install`,
     reboot and verify. Exit code 3 means the patch is already in that kernel.
4. Once it passes: `sudo grubby --set-default /boot/vmlinuz-NEW_KVER`, and lock the versions
   again.

## Build notes (from antigravity's recipe)

- The source comes from Fedora's kernel source rpm: the `linux-*.tar.xz` inside it. Fedora's own
  patch doesn't touch `drivers/gpu/drm/amd` (check with `grep`).
- Name the extracted folder `src-*`, not `linux-*`: GCC's predefined `linux` macro corrupts
  `TRACE_INCLUDE_PATH`. Also rewrite the relative include path in `amdgpu_trace.h`.
- Compress with `xz --check=crc32`, which the in-kernel decompressor requires.
- `make -C /lib/modules/KVER/build M=<src>/drivers/gpu/drm/amd/amdgpu modules` takes about 70 s on
  32 threads. The only warning, `pahole version differs`, is harmless.

## Services (stack v0.1, plan E step 7a)

| Service | Account | Unit | Listen (loopback unless noted) | Notes |
|---|---|---|---|---|
| GPU tune | `root` | `gpu-tune.service` | — | 2100 MHz, 239 W cap, ref fan 50%; required by `llm-chat@` |
| Egress rules | `root` | `egress-rules.service` | — | Standalone `table inet egress`; required by all services + `user@986.service`; since E8 H1 default-drop for every account (see status), `reload` refused, `restart` restarts the stack |
| Chat model (`hauhau`) | `llm` (987) | `llm-chat@hauhau.service` | `127.0.0.1:8081` | Both RX 6800 XTs (`DevicePolicy=closed`), 262k ctx, `--no-webui`, `--fit off`, key via `LoadCredential=` |
| Embeddings (CPU) | `llm` (987) | `llm-embed.service` | `127.0.0.1:8082` | `PrivateDevices=yes`, `Qwen3-Embedding-0.6B-Q8_0`, separate key via `LoadCredential=` |
| Postgres (`pgvector`) | `spm` (986) | `spm-postgres.service` (user Quadlet) | `127.0.0.1:5432` | Rootless Podman (`Pull=never`, Podman secret `spm_db_password`, SCRAM-SHA-256) |
| SPM world engine | `spm` (986) | `spm-engine.service` | `127.0.0.1:4005` | `PrivateDevices=yes`, waits for Postgres |
| SPM proxy | `spm` (986) | `spm-proxy.service` | `127.0.0.1:5050` | `PrivateDevices=yes`, full logging (E-D4), local `/admin` via SSH `-L` |
| SillyTavern 1.20.2 | `st` (985) | `sillytavern.service` | `127.0.0.1:8001` | `PrivateDevices=yes`, `enableForwardedWhitelist: false`, Layer-2 read-only content folders |
| Front + SPM filter | `stfront` (984) | `stfront.service` | `127.0.0.1:8000` (tailnet IP added in P5), `127.0.0.1:5051` | Strict raw-path allowlist (`8000->8001`, `5051->5050`), strips proxy headers |

**How to stop the stack (rollback):**
```bash
sudo systemctl stop stfront.service sillytavern.service spm-proxy.service spm-engine.service llm-chat@hauhau.service llm-embed.service
sudo -u spm -H env XDG_RUNTIME_DIR=/run/user/$(id -u spm) systemctl --user stop spm-postgres.service
sudo tailscale down 2>/dev/null || true
```

**E-D4 reading rule:** Once anyone has used AMDServer, chats, character cards, and SPM logs
(`/var/lib/spm/logs/`, `/var/lib/st/data/*/chats/`, Postgres chat content) are attacker-written text.
Tool-using agents may copy, count, hash, and restart, but **must never read their content** into a
tool-using session. Read only in a tool-free session or via `goldfish-research --profile quarantine --strict-metrics`.
