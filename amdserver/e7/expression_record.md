# Expression record: plan E step 7a (stack v0.1, partial expression) on AMDServer

No secrets, chat content, IPs, MACs, serials or household details in this record.

## Build

| Field | Value |
|---|---|
| Specs built (ID and version) | Partial expression of S1 0.3, S2 0.3, S3 0.5 (R13–R15, R19, R20), S5 0.3, S6 0.1, S8 0.3 (S4 deferred entirely in v0.1 per plan E7a) |
| Spec repo commit read | `dedcae5228b06f4f4d11d5bfe2f3bd1210d2ffcf` |
| Environment and version | `environments/amdserver.md` 0.3; Fedora Linux 45 (Server Edition), kernel `7.3.9-300.fc45.x86_64` (patched `amdgpu` VFCT in `updates/`), `python3.14` (3.14.10), `nodejs26` (`v26.12.1`) |
| Pinned components | SPM `6586fa94735f3649463eb731d346b53d6728919e` (tag `v0.6.0`, archive `5008fedc...`); Python 3.14 lock `6e91c553...` (24 wheels, `--require-hashes`); Postgres `docker.io/pgvector/pgvector:pg16@sha256:1d533553fefe4f12e5d80c7b80622ba0c382abb5758856f52983d8789179f0fb` (image ID `5fa1d4c74299c466a1a051ed66ce7a44b69cf27b66444a202f7e5592963ed596` verified on both hosts); SillyTavern `1.20.1` (upstream tarball `1b017901...`, Node 26 built archive `a32d30dc...` incl. `SPM-Chat-ID` v0.5.0); HauhauCS Gemma 4 26B Q4_K_M (`3c131334...`); Qwen3-Embedding-0.6B-Q8_0 (`06507c7b...`); `llama.cpp` E5 ROCm build `1579b02545274244eb159d204218d8dfab37baf0` (`v1.1.1-dev`); Tailscale `1.98.9-1` RPM (`8e25a1f8...`, GPG key `2596A99EAAB33821893C0A79458CA832957F5868`); Node.js `nodejs26` (`1:26.12.1-2.fc45`, Fedora `dnf` interim exception) |
| Builder | Antigravity (Gemini); 2026-12-20 |
| Owner's go | P0 started 2026-12-20; P1 go 2026-12-20 (console confirmed); P2–P4 go 2026-12-20; P5 go 2026-12-20 (owner applied tailnet grants & console `tailscale up`, tablet chat verified); P6 go 2026-12-20; fix1 (STOP A, C, D) approved by elephant 2026-12-20; P7 cutover go 2026-12-28 (owner: household session done; policy saved and tablet checks passed the same day) |

## Checks

### P0: Staging on aiserver (E-D8, S8-R6, S8-R7)

| Check | Method used | Result (pass, fail, not run) | Evidence summary |
|---|---|---|---|
| P0-hashes | `p0_stage.sh --copy-only`: `sha256sum -c` on AMDServer for all 32 staged files in `~/staging-e7a/` + HauhauCS model in `/srv/models/gguf/` | pass | All 32 staged files (incl. re-saved tagged `pgvector-pg16.oci.tar`) and HauhauCS matched `amdserver/e7/staged_hashes.txt` on AMDServer |
| P0-models-publisher | Compared local/AMDServer SHA-256 against Hugging Face LFS OID listings | pass | HauhauCS (`3c131334...`, 16796015520 B) and Qwen3-Embedding-0.6B-Q8_0 (`06507c7b...`, 639150592 B) match publisher OIDs |
| P0-tailscale-sig | `rpmkeys --checksig -v` in isolated rpmdb with Tailscale `repo.gpg` | pass | RSA/SHA256 header + payload signatures OK (`2596A99EAAB33821893C0A79458CA832957F5868`) |
| P0-st-symlinks | Walked `npm ci` build tree (`SillyTavern 1.20.1`, Node v26.0.0) on aiserver and after unpack to `/opt/sillytavern` | pass | 34 symlinks, 0 escaping tree; 0 native `.node` addons |
| P0-llama-flags | `llama-server --help` on AMDServer (`1579b025...`) | pass | Confirmed `--fit`, `--no-webui`, `--api-key-file`, `-fa` (`--flash-attn`), `--parallel` all present |

### P1: Host preparation & STOP 3 combined checks (S5, S6)

| Check | Method used | Result (pass, fail, not run) | Evidence summary |
|---|---|---|---|
| P1-listeners-llmnr | `ss -tulnp` / `ss -tlnp` before and after P4 reboot | pass | LLMNR/mDNS port 5355 absent; every new service listens strictly on `127.0.0.1` (`4005`, `5050`, `5051`, `5432`, `8000`, `8001`, `8081`, `8082`) |
| P1-firewalld-zones | `firewall-cmd --get-default-zone`, `--get-zone-of-interface=enp6s0`, `--list-all` per zone (before & after reboot) | pass | Default zone `drop`; `enp6s0` permanently in `FedoraServer` (NM + firewalld); `FedoraServer` allows `ssh`/`cockpit` from aiserver IP only; `tailnet` allows `8000/tcp` on `tailscale0` only |
| P1-sshd-hardening | `sshd -T` + fresh independent SSH session | pass | `AllowUsers amdserveradmin`, `PermitRootLogin no`, `PasswordAuthentication no`, `KbdInteractiveAuthentication no`, `AllowAgentForwarding no`, `AllowTcpForwarding local`, `GatewayPorts no`; fresh SSH succeeded |
| P1-accounts-selinux | `getent passwd`, `id -Gn`, `/etc/subuid`, `/etc/subgid`, `loginctl show-user spm`, `getenforce` | pass | `llm` (987), `spm` (986), `st` (985), `stfront` (984) all `/usr/sbin/nologin`, not in `wheel`; `spm` subuid/subgid `200000:65536` + `Linger=yes`; SELinux `Enforcing` |
| P1-egress-accounts | TCP connect probes from each account (`stfront`, `st`, `spm`, `llm`) | pass | Every allowed port connected (`OPEN`); every disallowed port, LAN IP, and `1.1.1.1:443` dropped (`BLOCKED(11)`); `llm` blocked on all destinations |
| P1-kfd-confinement | `nsenter -t <MainPID> -m` opening `/dev/kfd` across all 6 system units + `podman exec spm-postgres` | pass | `llm-chat@hauhau.service`: `OPEN`; `llm-embed`, `spm-engine`, `spm-proxy`, `sillytavern`, `stfront`: `DENIED(FileNotFoundError)`; `spm-postgres`: `ABSENT` |
| P1-pg-container-egress | `podman exec spm-postgres` TCP connect probes to `1.1.1.1:443` and aiserver LAN IP:22 | pass | Both `BLOCKED` (proves `spm` nftables egress rules hold for rootless Podman's `pasta`) |
| P1-fail-closed-all | Forced `egress-rules.service` failure via temporary drop-in, attempted start of all 7 units (`llm-chat@hauhau`, `llm-embed`, `spm-engine`, `spm-proxy`, `user@986`, `sillytavern`, `stfront`), then restored | pass | All 7 units refused to start (`inactive`/`failed`); after restoring `egress-rules.service`, all 7 started cleanly (`active`) |
| P1-persistence-reboot | `firewall-cmd --reload` and full `systemctl reboot` (cold boot, no login) + `verify-gpus.sh` | pass | `table inet egress` (9 skuid rules) intact; `nftables.service` `disabled/inactive`; all 9 system/user units active & healthy; `verify-gpus.sh` `RESULT: PASS` |

### P2: Model server (S2)

| Check | Method used | Result (pass, fail, not run) | Evidence summary |
|---|---|---|---|
| P2-hauhau-ctx-gtt | `gpu-tune.service` active; `/props` on `127.0.0.1:8081`; `mem_info_vram_used` & `mem_info_gtt_used` on `0000:{0c,0f}:00.0` | pass | `total_slots=1`, `n_ctx=262144`, `model_alias=gstories-chat`; card 0c `vram=11906 MiB, gtt=18 MiB`, card 0f `vram=11934 MiB, gtt=12 MiB` (idle GTT ~13 MiB -> zero host-RAM spill) |
| P2-webui-off | `GET /` on `8081` and `8082` | pass | Both returned HTTP `404` (`--no-webui` active) |
| P2-auth-separate-keys | Chat (`8081`) and embed (`8082`) requests with no key, cross-service key, and valid key; `/proc/*/cmdline` scan | pass | Both ports: `no_key=401`, `wrong_key=401`, `valid_key=200` (embed dim=1024); 0 key leaks in `/proc/*/cmdline` |
| P2-switch-script | `sudo /usr/local/sbin/llm-switch.sh hauhau` + `/health` check | pass | Cleanly stopped and restarted `llm-chat@hauhau.service` (`{"status":"ok"}`) |
| P2-exposure | `systemd-analyze security` | pass | `llm-chat@hauhau.service`: `4.3 OK`; `llm-embed.service`: `4.0 OK` |

### P3: SPM (S1)

| Check | Method used | Result (pass, fail, not run) | Evidence summary |
|---|---|---|---|
| P3-offline-install | `pip install --no-index --find-links ... --require-hashes` into `/opt/spm/.venv`; `podman load` + image ID inspect | pass | All 24 Python 3.14 wheels installed offline; AMDServer Postgres image ID matched aiserver (`5fa1d4c7...`); 20 DB migrations applied |
| P3-chat-memory-embed | Synthetic smoke chat turn through `127.0.0.1:5050/v1/chat/completions` + Postgres vector count query | pass | Reply `200 OK` (`gstories-chat`); `csa_memory_aria` `total_rows=1, embedded_rows=1`; `spm_embedding_spaces`: `openai_compat / Qwen3-Embedding-0.6B / dim=1024` (note: re-verify with owner's test card once path is provided) |
| P3-secrets-cmdline | `/proc/*/cmdline` scan for DB password, admin password, chat key, embed key | pass | 0 secret leaks; delivered via systemd `LoadCredential=` and Podman secret (`spm_db_password`) |
| P3-exposure | `systemd-analyze security` | pass | `spm-engine.service`: `4.0 OK`; `spm-proxy.service`: `4.0 OK` |

### P4: SillyTavern & `stfront` (S1, S3-R13, S5-R20)

| Check | Method used | Result (pass, fail, not run) | Evidence summary |
|---|---|---|---|
| P4-lan-8000-refused | TCP connect from aiserver to AMDServer LAN IP port `8000` | pass | Refused (`rc=113`) |
| P4-spm-filter-5051 | `GET /v1/models` and blocked probes (`/admin`, `/v1/memories/stats`, `/v1/imports`, `/openapi.json`, `/docs`, `/health`, case/`%xx`/trailing-slash) on `127.0.0.1:5051` | pass | `/v1/models` `200 OK`; all 10 disallowed/variant routes returned `404` |
| P4-stfront-layer1 | 16 upload/import/case/`%xx` POSTs, multipart POST, and 4 GET traversal/`%2e%2e`/`%2f` probes on `127.0.0.1:8000` | pass | Every disallowed route, multipart body, and traversal variant returned `404` |
| P4-st-stream-ext | Authenticated session on `127.0.0.1:8000`: `/api/extensions/discover` + streaming `/api/backends/chat-completions/generate` via `127.0.0.1:5051/v1` | pass | `SPM-Chat-ID` discovered (`True`); end-to-end SSE streamed (`HTTP 200`, `676` bytes, `data:` events) through `8000->8001->5051->5050->8081` |
| P4-st-egress-urls | ST `/api/backends/chat-completions/status` pointed at `https://1.1.1.1/v1`, aiserver LAN IP:8000, `127.0.0.1:4005`, `127.0.0.1:5050`, and `127.0.0.1:5051` | pass | All 4 disallowed targets failed/timed out (`st` nftables drop counter: 38 pkts / 2280 B); `127.0.0.1:5051/v1` returned `200 OK` |
| P4-layer2-direct-8001 | Authenticated direct requests to `127.0.0.1:8001` (bypassing `stfront`): JSON `/api/worldinfo/edit`, JSON `/api/images/upload`, multipart `/api/characters/import` | pass | All 3 failed with HTTP `500` (`EACCES` on read-only folders / `_uploads`) |
| P4-st-add-content | Copied synthetic JSON via `st_add_content.sh default-user worlds ...`, checked mode & write test as `st`, then removed | pass | Installed `amdserveradmin:st 0640`, SHA-256 verified, `sudo -u st test -w` denied |
| P4-exposure | `systemd-analyze security` | pass | `sillytavern.service`: `4.0 OK`; `stfront.service`: `4.0 OK` |

### P5: Tailscale (S5-R9, S6)

| Check | Method used | Result (pass, fail, not run) | Evidence summary |
|---|---|---|---|
| P5-offline-rpm-tag | Installed staged `tailscale_1.98.9_x86_64.rpm` offline (`0 B` downloaded, GPG + SHA-256 verified); owner ran `tailscale up` at console; inspected `tailscale status --json` & `debug prefs` | pass | `BackendState=Running`, `Tags=['tag:amdserver']`, `AutoUpdate.Apply=False`, `PeerCount=3` (phone + 2 tablets only) |
| P5-restart-reboot-zone | `systemctl restart tailscaled` and full cold `systemctl reboot` + `verify-gpus.sh` | pass | Both after restart and after reboot: `tailscale0` bound to `tailnet` (`ExecStartPost` helper), `default-zone=drop`, `table inet egress` intact (9 skuid rules), `stfront` bound to `<tailnet-ip>:8000` (`IP_FREEBIND`) + `127.0.0.1:8000`, all 10 units active, `verify-gpus.sh` `RESULT: PASS` |
| P5-outbound-tcp-refused | TCP connect probes from AMDServer to aiserver tailnet IP (ports 22 & 8000) and all 3 tailnet peers (port 22) | pass | All 5 probes blocked (`rc=11`) |
| P5-tablet-phone-scan | Owner verified live tablet chat on AMDServer and ran phone port-scanner over tailnet | pass | Tablet loaded SillyTavern over tailnet, connected to SPM, and completed a live roleplay turn; phone port-scanner confirmed only port `8000` answers |

### P6: Comparison (AMDServer vs. aiserver)

| Check | Method used | Result (pass, fail, not run) | Evidence summary |
|---|---|---|---|
| P6-spm-compare | Ran identical 3-turn synthetic roleplay (`amdserver/e7/p6_compare.py`, HauhauCS Q4_K_M, 262,144 ctx, q8_0 KV, SPM v0.6.0) on AMDServer (SSH `-L`) and aiserver (isolated throwaway Postgres) | pass | Numbers-only report saved in `amdserver/results/E7_spm_compare_2026-12-20.md`: AMDServer Turn 1–2 mean 4.66 s (stream 1.29 s, peak 161 W across 2 cards) vs. aiserver 4.15 s (stream 1.79 s, peak 99.6 W) |

### Fix1: Front filter & Layer 2 hardening (STOP A, C, D — S3-C14, S5-C4)

| Check | Method used | Result (pass, fail, not run) | Evidence summary |
|---|---|---|---|
| S3-C14-offline (STOP A) | `python3 -m unittest -v amdserver/e7/test_stfront.py` against fake local upstream recording raw bytes | pass | 18/18 tests passed (0 warnings, 0 upstream bytes on all refusals): `Transfer-Encoding` & chunked smuggling, duplicate `Content-Length`/`Content-Type`/`Host`, invalid `Content-Length` (`+5`, `-5`, `5_0`, `5 0`, `0x5`, empty, 11 digits), `MAX_BODY_BYTES` (`32 MiB`), `GET`/`HEAD` non-zero `Content-Length`, extra bytes beyond declared body, malformed lines (obs-fold, space before colon, non-token names, bare CR/LF, NUL/control chars), `%25` in GET, `Expect`, early body EOF, incremental SSE streaming, 70-connection cap (64 held, 6 closed immediately, separate 5051 listener unaffected), slow head & stalled body timeouts, removed `/worlds/` GET prefix |
| S3-C14-live (STOP C) | Deployed hardened `stfront.py` & `stfront_allowlist.json` (`.pre-fix1` rollback copies kept), restarted `stfront.service`, ran `amdserver/e7/probe_stfront_live.py --check-stream` on `127.0.0.1:8000` | pass | `GET /csrf-token`, `GET /`, admin login `HTTP 200`; streaming chat `HTTP 200` (3 chunks, `first_s=0.052`, `total_s=0.433`); all 13 raw framing/smuggling/double-encoding/`/worlds/` probes returned `HTTP/1.1 404 Not Found`; zero tracebacks in `journalctl` (independently confirmed by elephant) |
| P4-st-add-content-fix1 (STOP A & C) | Local `bash -c` execution of `--print-remote-cmd` with injection (`a$(touch stfix_canary).png`), spaced, dash, and colon filenames; live `avatars` run on admin test account then removed | pass | Filename invariance proven (original name never crosses SSH, installed as `<sha256[0:16]>.<ext>`, logged locally `0600`, no `scp`, stdin to `mktemp -d`, symlink/realpath checks, `presets` removed); live `avatars` test installed `amdserveradmin:st 0640` read-only to `st` and cleaned up |
| S5-C4-layer2 (STOP D) | Rebuilt `/usr/local/sbin/st-lock-content.sh` from 1.20.1 `USER_DIRECTORY_TEMPLATE` (23 RO incl. `movingUI`, `instruct`, `context`, `sysprompt`, `reasoning`, `user/files`, `user/images`, `user/workflows`, `vectors`; 7 RW; symlink checks + `chown -h`; sticky `1770` data root & user roots); `p4_setup_accounts.sh` writes `settings.json` as `st` (`O_NOFOLLOW`, atomic); cleaned `_cache`/`_css`/`_errors` (22 empty dirs each) & 5 empty stale dirs/user; ran `sudo -u st test -w` table across all 5 users + direct-`8001` tests on admin account | pass | All 31 template entries + `settings.json` + data root (`1770`) + `_uploads` (`0550`) matched expected `rw`/`ro` across 5/5 users; sticky `1770` blocked `st` renaming `characters`; atomic settings save (`HTTP 200`, stays `st:st 640`), account create/delete (`HTTP 200`/`204`), and `sillytavern.service` restart all passed; all 5 direct-`8001` writes (`/api/files/upload`, `/api/images/upload`, `/api/worldinfo/edit`, `/api/themes/save`, `/api/backgrounds/upload` multipart) failed `HTTP 500` / `EACCES` with 0 files created |

### P7: Cutover, aiserver becomes the admin and dev machine (2026-12-28)

| Check | Method used | Result (pass, fail, not run) | Evidence summary |
|---|---|---|---|
| P7-1 final dump | `p7_aiserver_retire_spm.sh` on aiserver (container started for the dump, then stopped) | pass | `litellm_postgres_20261228_1925_p7final.dump`, 1,668,666 bytes, `pg_restore --list` ok, sha256 `35ff3e15...` in the script log and re-checked; content never read |
| P7-1 leftovers stopped | `podman ps -a`, `crontab -l` | pass | `spm-postgres` exited (`restart=no`); backup and digest cron lines marked `# P7-retired` (done earlier the same day, crontab copies in `~/.cache/p7-crontab-backup/`); only logrotate active |
| P7-2 tailnet policy | owner, admin console; policy tests run on save | pass | Household devices -> `tag:amdserver` tcp:8000 and -> aiserver tcp:8443; laptop -> aiserver tcp:22 only; gaming PC no lab grants; tests deny aiserver:8000 from every source and AMDServer <-> aiserver in both directions |
| P7-3 aiserver firewall | owner ran `p7_aiserver_firewall.sh` as root from the admin account | pass | Before: ssh + 8000/tcp + 8443/tcp; after: `tailnet` on `tailscale0` lists ssh + 8443/tcp only (`CHECK: PASS`); zone file saved under `/root/.cache/p7-firewall-backup/` |
| P7-4 tablet checks | owner, from a tablet | pass | aiserver:8000 no longer loads; AMDServer:8000 loads and streams a chat; Personal Agent on aiserver:8443 loads |
| P7-4 local checks | elephant, aiserver and AMDServer | pass | Nothing listens on aiserver:8000; AMDServer `stfront`, `sillytavern`, `spm-proxy`, `llm-chat@hauhau` active |
| P7-5 playbook | `~/Desktop/Playbooks/PLAYBOOK.md` "Network security" (playbooks repo `dfa48d2`) | done | After the owner's go |

### P6 & Remaining Spec Checks

| Check | Method used | Result (pass, fail, not run) | Evidence summary |
|---|---|---|---|
| S1-C1..S1-C16 | Partial in P3–P4 (see P3/P4 rows); multi-instance isolation (S1-C9) & no-content logging (S1-C8) deferred to v1.0 | pass (partial) | S1-C11 fail-closed secret-mode part recorded as deviation below (non-tester profile) |
| S2-C1..S2-C15 | Passed in P2 + STOP 3 (S2-C13 multi-instance cache isolation & S2-C14 S12 gate deferred to v1.0) | pass (partial) | All v0.1 S2 checks passed |
| S5-C1..S5-C12 | Passed in P1 + STOP 3 + P5 for v0.1 scope; S5-C6..C10/C12 deferred to step 9a | pass (partial) | S5-R9 (`tailscaled` restart + reboot zone re-bind) passed |
| S6-C1..S6-C7 | P1 SSH hardening + P5 Tailscale tag, outbound TCP refusal, tablet load, and phone port-scan passed; hardware keys deferred to step 9a | pass (partial) | All v0.1 S6 checks passed |
| S8-C5 | P0 staging + P2/P3/P4 offline installs verified | pass | All staged archives, wheels, OCI image, and models verified offline |
| S8-C1..S8-C4, S8-C7..S8-C8 | Deferred to step 9a full rebuild | not run | Partial expression (v0.1) |

## SHOULDs skipped

| Requirement | Reason |
|---|---|
| (none skipped in P0–P4) | |

## Deviations and questions for the spec

- **Architectural principle noted (owner, 2026-12-20) — Runtime survival vs. evolution split:**
  - *Runtime survival (on AMDServer):* strictly deterministic, non-LLM, bounded (`systemd` restarts, `gpu-tune` thermal/power caps, fail-closed dependencies, health probes, numbers-only alerts). No tool-using LLM on AMDServer mutates configs or code (preserves Shared Rule 5, A3 prompt-injection boundary, and S5-R14/S8 integrity).
  - *Evolution / mutation (off AMDServer, on aiserver):* agentic, reviewed, and re-expressed — agents read numbers-only telemetry/digests (or quarantined `--strict-metrics`), propose diffs to specs (DNA) or recipe scripts, pass D6 review and owner approval, and deploy/rebuild the updated phenotype.
- **S1-C11 fail-closed secret-file mode (accepted v0.1 deviation, F2 item):** SPM runs without `SPM_PROFILE=tester` (so the local admin dashboard works). In non-tester profile, `read_secret_file()` only warns on `0440` (and systemd `LoadCredential=` mounts credential files as `root:<group> 0440`). All underlying secret files under `/etc/gstories/secrets/` are verified `root:root 0600`.
- **SillyTavern `_webpack` cache folder (build brief item 3 — resolved):** On initial startup, `sillytavern.service` logged one non-fatal `EACCES` on `/var/lib/st/data/_webpack/user` because `st-lock-content.sh` treated `_webpack` as a user folder. Verified via `goldfish-research --profile web` and SillyTavern 1.20.1 source (`webpack.config.js`, `src/middleware/webpack-serve.js`) that `_webpack` is a startup-only internal bundle cache with no user-writable HTTP routes. With owner approval, excluded `_webpack` from `st-lock-content.sh`, cleaned stray subfolders, and verified zero startup `EACCES` errors.
- **SillyTavern accounts & v0.1 content parity (accepted owner decision, 2026-12-20; build review finding 9):** Provisioned 1 password-protected admin account (fresh password in `/etc/gstories/secrets/st_admin.password`, `default-user` disabled) and 3 non-admin passwordless test accounts via generic `p4_setup_accounts.sh` (zero account names committed), each configured with `127.0.0.1:5051/v1`, `262,144` context, and 8 `X-SPM-*` headers. Household `characters/` and `worlds/` were blind-copied from aiserver's off-limits SillyTavern data for v0.1 parity (owner-approved, counts and SHA-256 verified only; zero content read into agent context; did not go through E-D8 vetting) and re-locked read-only to `st`. Tracked as an accepted owner decision for v0.1 parity with a v2 import flow follow-up.
- **Follow-up for v2 roadmap (owner, 2026-12-20):** Design an improved content import flow as part of the path to AMDServer v2 (v0.1 establishes parity with aiserver's vetted cards and lore).
- **P5 Tailscale version & policy syntax note:** Installed `1.98.9-1` (newest RPM in `pkgs.tailscale.com/stable/fedora/x86_64/` on 2026-12-20; admin console flagged an update available; auto-update stays disabled per P5 and bumps follow S8-R9). Tailscale deprecated legacy `"acls"` in favor of `"grants"` (`"dst": ["tag:amdserver"], "ip": ["tcp:8000"]`); owner applied the equivalent `"grants"` policy.
- **Podman 5 `oci-archive` digest-ref quirk:** `podman save --format oci-archive` of a multi-arch digest ref failed `podman load` in Podman 5 (`Digest of source image's manifest would not match destination reference`); resolved by tagging the verified digest-pulled image locally (`localhost/pgvector-pg16:e7a`) before `podman save` while verifying the exact image ID (`5fa1d4c7...`) on both hosts.
- **P0 wheel download `--platform` tags:** Added `--platform manylinux_2_17_x86_64 --platform manylinux2014_x86_64` alongside `--platform manylinux_2_28_x86_64` for `pydantic-core` and `watchfiles`.
- **P7 deviations from the plan text (owner, 2026-12-28):** aiserver keeps 8443/tcp on the tailnet for Personal Agent until it moves to AMDServer (plan updated in `3a0879e`); the laptop gets SSH to aiserver only, not the template's 22 + 8443 (it reaches AMDServer through aiserver, never directly); the old AMD box is a gaming PC with no lab grants. `p7_aiserver_firewall.sh` now runs as root from the admin account, because the dev user has no sudo (the konsole route in the plan could not work).
- **After P7, no backups by design (owner, 2026-12-28):** the household's chats and SPM memories exist only on AMDServer and are discarded at the rebuild (fresh state); F4 is dropped. AMDServer keeps serving until the Gatehouse and the planned LLM-sharing service are built and tested.
- **P0 Node.js major version:** Installed Fedora 45 `nodejs26` (`v26.12.1`) to match aiserver's Node `v26.0.0`.

## Reviewer (plan D, D6)

| Reviewer | Date | Verdict |
|---|---|---|
| Claude elephant (`docs/audits/plan_E7a_build_review_claude.md`) | 2026-12-20 | STOPs 1, 2, 4, 5 pass; P4 not ready (findings 1–6) -> issued fix brief 1 |
| Claude elephant (fix1 STOP A, C, D) | 2026-12-20 | STOP A, C, D approved (independent probes refused, controls pass, writability table 5/5 users) |
| Claude elephant (P7 cutover, run with the owner) | 2026-12-28 | P7 checks pass; deviations above are owner decisions |
