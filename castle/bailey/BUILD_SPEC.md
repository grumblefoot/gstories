# Bailey Build Specification (Plan E7b Step G2)

Draft 0.3, 2026-12-30. Translates `docs/plans/drafts/13_plan_E7b_G2_bailey.md` (draft 0.4, especially
§8 "Open for the build chat's spec"), the Royal chat's answers in `castle/bailey/ANSWERS.md` (Q1–Q8,
including owner decisions `SPM_MAX_TOKENS_CAP=1024` and `MAX_INSTANCES=4`), and Claude's D6 review
of draft 0.2 (`docs/audits/g2_bailey_build_spec_0.2_review_claude.md`, LGTM with changes, findings
1–14; map in §6) into concrete host paths, image specs, Quadlet units, nftables rules, and `inst`
lifecycle behavior.

---

## 1. Host Layout on AMDServer

| Path | Owner / Mode | SELinux type | Purpose |
|---|---|---|---|
| `/var/lib/bailey/imagestore/` | `root:root 0755` | `container_ro_file_t` (via `semanage fcontext -a -e /var/lib/containers/storage`) | Shared read-only Podman `additionalimagestores` populated with `force_mask = "shared"` |
| `/var/lib/bailey/library/` | `root:root 0755` (files `0644`) | `container_ro_file_t` | Single curated SillyTavern content library + `_uploads/` (empty dir, `0755`), mounted `:ro` (no `:z`/`:Z`) |
| `/var/lib/bailey/users/` | `root:root 0755` | `semanage fcontext -a -e /home /var/lib/bailey/users` (`home_root_t` / `user_home_dir_t`; verified with `ls -Z` in B1/B4) | Parent of per-user home directories (`bu-<8>`) |
| `/var/lib/bailey/users/bu-<8>/` | `bu-<8>:bu-<8> 0700` | `user_home_dir_t` (via `/home` equivalence above) | Per-user home dir, Podman volumes, `~/.config/containers/` |
| `/usr/local/share/bailey/` | `root:root 0755` (files `0644`) | `container_ro_file_t` | Shared read-only templates/helpers (`postgres-init-role.sh`, `st-config.yaml`) |
| `/usr/local/libexec/bailey/check-egress.sh` | `root:root 0755` | `bin_t` | Fail-closed `ExecStartPre=+` check for `user@<uid>.service` and `inst start` |
| `/usr/local/sbin/inst` | `root:root 0755` | `bin_t` | Root lifecycle CLI (`create`, `start`, `stop`, `delete`, `status`, `check`) |
| `/etc/bailey/instances.json` | `root:root 0644` | `etc_t` | Authoritative instance table (user id, slot, uid, `p_st`, reserved `p_sp`, mode, created_at) |
| `/etc/nftables/egress.bailey.nft` | `root:root 0644` | `etc_t` | Generated `add element` lines for `bailey_uids` and `front_ports` (valid when empty) |
| `/var/log/bailey/inst.jsonl` | `root:root 0600` | `var_log_t` | Fixed-word enumerated lifecycle event log (numbers and fixed words only; Q7) |

**Bucket P (H2 integrity list, added at B5):** `/usr/local/sbin/inst`,
`/usr/local/libexec/bailey/check-egress.sh`, `/etc/bailey/instances.json`,
`/etc/nftables/egress.bailey.nft`, `/etc/systemd/system/user@*.service.d/bailey.conf`, and
`/usr/local/share/bailey/*`.

---

## 2. Images & Host Stores (B0, Built on `aiserver`, Exported as OCI Archives)

All images are built or pulled on `aiserver` only (E-D8), exported as `oci-archive:` tarballs with
SHA-256 hashes recorded in `castle/bailey/HANDOFF.md`, and loaded into `/var/lib/bailey/imagestore`
on AMDServer with `Pull=never`.

1. **PostgreSQL + pgvector (`localhost/bailey-pgvector:pg16`):**
   - Pinned digest: `docker.io/pgvector/pgvector:pg16@sha256:1d533553fefe4f12e5d80c7b80622ba0c382abb5758856f52983d8789179f0fb`
   - Already cached on `aiserver`.
2. **SPM (`localhost/bailey-spm:v0.6.0`):**
   - Built strictly from `git archive` of tag `v0.6.0` (`6586fa94735f3649463eb731d346b53d6728919e`,
     Q1; `dev` stays out) using `config/Containerfile` (`python:3.13-slim@sha256:70729b46...`,
     `USER 10001:10001`, `pip install --require-hashes -r requirements.lock`).
3. **SillyTavern 1.20.2 (`localhost/bailey-st:1.20.2`):** (Q1, Finding 6)
   - Base: digest-pinned `docker.io/library/node:26-slim@sha256:<digest>` pulled on `aiserver` (E-D8),
     with the exact digest recorded in `HANDOFF.md` in B0; removes `npm`, `npx`, and `corepack` in
     the final layer.
   - Dedicated unprivileged user: `USER 10002:10002` (`st`).
   - Code installed from the SHA-256-verified staged `SillyTavern-1.20.2-built-node26.tar.gz`
     (`b0dbb9594e549987bd5fbdb8f4b78dc36a0f150a20770f77f657e727f5ded3c0`, pure JS, zero native
     `.node`/`.so` binaries, includes `SPM-Chat-ID` from `6586fa94735f`).
   - `/app` owned `root:root`, read-only at runtime (`ReadOnly=true`, `ReadOnlyTmpfs=false`).
   - Pre-creates `/var/lib/st/data` owned `10002:10002` (so Podman named volume initialization copies
     ownership) and pre-seeds `_errors/` and `_css/` out of `/app/public/error/` so
     `migratePublicOverrides()` does not trigger `EROFS` on `ReadOnly=true`.
   - Entrypoint: `["node", "server.js"]` with `NODE_ENV=production`.
   - **Pinned `st-config.yaml`** (mounted `:ro` at `/app/config.yaml`; every key verified against
     SillyTavern `1.20.2`'s `default/config.yaml` in B0):
     - `dataRoot: /var/lib/st/data`
     - `listen: false`, `listenAddress.ipv4: 127.0.0.1`, `protocol.ipv4: true`, `protocol.ipv6: false`, `port: 8001`
     - `browserLaunch.enabled: false`
     - `whitelistMode: true`, `whitelist: ["127.0.0.1"]`, `whitelistDockerHosts: false`, `enableForwardedWhitelist: false`
     - `basicAuthMode: false`, `perUserBasicAuth: false`, `enableUserAccounts: false`, `enableDiscreetLogin: false`
     - `sso.autheliaAuth: false`, `sso.authentikAuth: false`
     - `disableCsrfProtection: false`, `securityOverride: false`
     - `enableCorsProxy: false`, `requestProxy.enabled: false`, `allowKeysExposure: false`
     - `skipContentCheck: true`, `whitelistImportDomains: []`
     - `extensions.autoUpdate: false`, `extensions.models.autoDownload: false`, `enableDownloadableTokenizers: false`
     - `enableServerPlugins: false`, `enableServerPluginsAutoUpdate: false`
     - `logging.enableAccessLog: false`, `backups.allowFullDataBackup: false`
   - **Seeded `default-user/settings.json`:** `inst create` seeds `default-user/settings.json` inside
     the user's `bailey_st_data` volume with the pod-local Chat Completion OpenAI-compatible custom
     endpoint `http://127.0.0.1:5050/v1` and model `gstories-chat`.
   - **SillyTavern → SPM proxy authentication:** SPM `v0.6.0`'s proxy checks no client API key on
     `/v1/*` (Plan E7b §2). Inside `bailey.pod`, only SillyTavern and the proxy share the pod network
     namespace; in G2, port `5050` is not published to the host at all, so nothing outside the pod
     can reach it.

### Shared Image Store (`additionalimagestores`) Configuration

Because rootless `bu-<id>` accounts read `/var/lib/bailey/imagestore` as unprivileged users, root
populates the store with a dedicated `CONTAINERS_STORAGE_CONF`:
- `driver = "overlay"`
- `mount_program = "/usr/bin/fuse-overlayfs"`
- `force_mask = "shared"` (stores real modes/UIDs in `user.containers.override_stat` xattrs while
  keeping on-disk lowerdirs world-readable `0755`/`0644`).

Each `bu-<id>` receives a full `~/.config/containers/storage.conf` (Podman does not merge user and
system `storage.conf`) specifying `driver = "overlay"`, `mount_program = "/usr/bin/fuse-overlayfs"`,
and `additionalimagestores = ["/var/lib/bailey/imagestore"]`.

### Initial Curated Library Seed (B0, Q6)

B0's setup script seeds `/var/lib/bailey/library/` (`root:root`, dirs `0755`, files `0644`,
`container_ro_file_t`) from the pinned SillyTavern `1.20.2` release archive with:
- stock non-card defaults (themes, backgrounds, presets, and `sysprompt/.migrated`);
- stock `default_Seraphina.png` (so B3/B4 have a clean stock card without touching live 7a data);
- empty `_uploads/` directory (`0755`, mounted `:ro` to `/var/lib/st/data/_uploads`).

Existing 7a cards and worlds are added later via B2's adapted `st_add_content.sh`, by hash, on the
owner's request (never reading card content).

---

## 3. Per-User Container Topology & Quadlet Units (B1)

Each user `u_<8>` gets Linux account `bu-<8>` (created with `useradd -K SUB_UID_COUNT=0 -K SUB_GID_COUNT=0`
so `useradd` assigns no automatic subid range), deterministic slot `N` (`1..MAX_INSTANCES`),
`subuid`/`subgid` range **`1000000000 + (N-1)*65536 : 65536`** (above all host/system ranges; `inst
create` parses `/etc/subuid` and `/etc/subgid` and refuses on any overlap; B1 check and `inst check`
verify zero overlaps and a single range per `bu-<8>`), `p_st = 18000 + N`, and reserved
`p_sp = 19000 + N`.

### Unit 1: `bailey.pod` (Pod for SillyTavern + SPM Proxy)
- `Network=pasta:--ipv4-only,--no-map-gw,--host-lo-to-ns-lo,--map-guest-addr,none,-T,127.0.0.1/8081,-T,127.0.0.1/8082`
  - `--no-map-gw` is passed explicitly alongside `--map-guest-addr,none`.
  - `--host-lo-to-ns-lo` ensures host `127.0.0.1:<p_st>` reaches pod loopback `127.0.0.1` (required
    because SillyTavern binds `127.0.0.1`).
  - `DNS=none` and `PodmanArgs=--no-hosts` eliminate stray DNS/host lookups that would hit
    `bailey_uids`'s drop rule.
- `PublishPort=127.0.0.1:<p_st>:8001` (omitted in `--spm-only` mode).
- **`p_sp` is NOT published in G2** (Finding 2, Q4): `p_sp` is allocated and recorded in
  `/etc/bailey/instances.json` only. Nothing listens on host loopback `127.0.0.1:<p_sp>` in G2. G3
  adds `PublishPort=127.0.0.1:<p_sp>:5050`, the `front_ports` entry, and `spm_upstreams` together.

### Unit 2: `bailey-postgres.container` (Outside Pod, `Network=none`)

Derived directly from SPM `v0.6.0`'s `config/quadlet/gst-tester-postgres.container`:
- **Carried verbatim from tester unit:**
  - `Network=none`, `User=999:999`, `NoNewPrivileges=true`, `DropCapability=ALL`,
    `AddCapability=CHOWN DAC_OVERRIDE FOWNER SETGID SETUID`, `PidsLimit=256`.
  - `Exec=postgres -c log_min_error_statement=PANIC -c log_statement=none -c log_min_duration_statement=-1 -c log_error_verbosity=terse`
  - `Environment=POSTGRES_INITDB_ARGS=--auth-local=scram-sha-256 --auth-host=reject`
  - `Environment=POSTGRES_DB=spm_tester`
  - `Environment=POSTGRES_USER=postgres`
  - `Environment=POSTGRES_PASSWORD_FILE=/run/secrets/pg_admin`
  - `Environment=SPM_DB_USER=spm_tester`
  - `Environment=SPM_DB_PASSWORD_FILE=/run/secrets/pg_spm`
  - Secrets (`uid=999,gid=999,mode=0400`): `pg_admin`, `pg_spm` (fresh random per instance).
- **Delta for Bailey:**
  - `Image=localhost/bailey-pgvector:pg16`, `Pull=never`, `LogDriver=none`,
    `PodmanArgs=--memory=2g --memory-swap=2g`.
  - `[Service] ExecStartPre=/usr/bin/podman unshare sh -ceu 'mkdir -p %t/bailey/pg && chown 999:10001 %t/bailey/pg && chmod 0750 %t/bailey/pg'`
    (re-creates the tmpfs socket dir on every boot with container-mapped `999:10001` ownership).
  - Volumes:
    - `bailey_pgdata:/var/lib/postgresql/data:Z`
    - `%t/bailey/pg:/var/run/postgresql:rw,z`
    - `/usr/local/share/bailey/postgres-init-role.sh:/docker-entrypoint-initdb.d/01-spm-role.sh:ro`
      (pre-labelled `container_ro_file_t`, **no `:z`**; copied from SPM `v0.6.0` via
      `git show v0.6.0:config/postgres-init-role.sh` with source commit `6586fa94735f` and blob
      SHA-256 `27c3f32ffe3eb098246d43117a1a969a744815f6457ae9bad14bf5aff0381e94` recorded in its
      header; Q2).

### Unit 3: `bailey-engine.container` (Outside Pod, `Network=none`)

Derived directly from SPM `v0.6.0`'s `config/quadlet/gst-tester-engine.container`:
- **Unit ordering:** `Requires=bailey-postgres.service`, `After=bailey-postgres.service`.
- **Carried verbatim from tester unit:**
  - `Exec=python -m evennia_world.app`, `User=10001:10001`, `ReadOnly=true`, `NoNewPrivileges=true`,
    `DropCapability=ALL`, `PidsLimit=256`, `LogDriver=none`.
  - `Tmpfs=/tmp:rw,noexec,nosuid,size=64m`, `Tmpfs=/app/run:rw,noexec,nosuid,size=8m,mode=1777`.
  - `Environment=SPM_PROFILE=tester`
  - `Environment=POSTGRES_DB=spm_tester`
  - `Environment=POSTGRES_USER=spm_tester`
  - `Environment=POSTGRES_PASSWORD_FILE=/run/secrets/pg_spm`
  - `Environment=SPM_LOG_CONSOLE=0`
  - `Environment=SPM_CONTENT_LOG_LEVEL=WARNING`
  - `Environment=SPM_REWRITE_LOCALHOST=0`
  - Secret (`uid=10001,gid=10001,mode=0400`): `pg_spm` (never `pg_admin`, never keep keys).
- **Delta for Bailey:**
  - `Image=localhost/bailey-spm:v0.6.0`, `Pull=never`, `Network=none` (replaces `ns:/run/netns/gst-t`),
    `ReadOnlyTmpfs=false`, `PodmanArgs=--memory=2g --memory-swap=2g`.
  - Socket paths updated to per-user `%t/bailey/`:
    `Environment=SPM_ENGINE_UNIX_SOCKET=/run/bailey/engine/engine.sock`,
    `Environment=POSTGRES_HOST=/run/bailey/pg`.
  - `[Service] ExecStartPre=/usr/bin/podman unshare sh -ceu 'mkdir -p %t/bailey/engine && chown 10001:10001 %t/bailey/engine && chmod 0700 %t/bailey/engine'`.
  - Volumes: `%t/bailey/engine:/run/bailey/engine:rw,z`, `%t/bailey/pg:/run/bailey/pg:ro,z`,
    `bailey_spm_logs:/app/logs:z` (shared with proxy).

### Unit 4: `bailey-proxy.container` (Inside `bailey.pod`)

Derived directly from SPM `v0.6.0`'s `config/quadlet/gst-tester-spm.container`:
- **Unit ordering:** `Requires=bailey-postgres.service bailey-engine.service`,
  `After=bailey-postgres.service bailey-engine.service`.
- **Carried verbatim from tester unit:**
  - `Exec=python -m proxy.main`, `User=10001:10001`, `ReadOnly=true`, `NoNewPrivileges=true`,
    `DropCapability=ALL`, `PidsLimit=256`, `LogDriver=none`.
  - `Tmpfs=/tmp:rw,noexec,nosuid,size=64m`, `Tmpfs=/app/run:rw,noexec,nosuid,size=8m,mode=1777`.
  - `Environment=SPM_PROFILE=tester`
  - `Environment=SPM_ADMIN_ENABLED=0`
  - `Environment=SPM_V1_CORS_ORIGINS=`
  - `Environment=SPM_REWRITE_LOCALHOST=0`
  - `Environment=SPM_LOCK_MODEL=1`
  - `Environment=SPM_MAX_TOKENS_CAP=1024` (**owner decision**: trial users share GPUs with the household)
  - `Environment=BACKEND_LLM_URL=http://127.0.0.1:8081/v1`
  - `Environment=EMBEDDING_URL=http://127.0.0.1:8082/v1`
  - `Environment=POSTGRES_DB=spm_tester`
  - `Environment=POSTGRES_USER=spm_tester`
  - `Environment=POSTGRES_PASSWORD_FILE=/run/secrets/pg_spm`
  - `Environment=BACKEND_API_KEY_FILE=/run/secrets/backend_key`
  - `Environment=EMBEDDING_API_KEY_FILE=/run/secrets/embedding_key`
  - `Environment=SPM_ADMIN_PASSWORD_FILE=/run/secrets/admin_pw`
  - `Environment=SPM_BULK_IMPORT_MAX_PER_HOUR=3`
  - `Environment=SPM_CARD_PASS_MAX_PER_HOUR=6`
  - `Environment=SPM_DEBUG_HEADERS=0`
  - `Environment=SPM_LOG_HEADERS=0`
  - `Environment=SPM_LOG_CONSOLE=0`
  - `Environment=SPM_CONTENT_LOG_LEVEL=WARNING`
  - `Environment=SPM_EVENT_HASH_SALT=<per-instance-random>` *(visible via `podman inspect`; acceptable)*
  - `Environment=SPM_CONFIG_PATH=/app/state/config.local.json`
  - **Secrets (ONLY this container receives the keep keys, `uid=10001,gid=10001,mode=0400`):**
    `pg_spm`, `backend_key`, `embedding_key`, `admin_pw`.
- **Delta for Bailey:**
  - `Pod=bailey.pod` (replaces `Network=ns:/run/netns/gst-t`), `Image=localhost/bailey-spm:v0.6.0`,
    `Pull=never`, `ReadOnlyTmpfs=false`, `PodmanArgs=--memory=2g --memory-swap=2g`.
  - **Transport:** drops `SPM_UNIX_SOCKET` and `/run/gst-t/proxy` volume; adds
    `Environment=SPM_HOST=127.0.0.1` and `Environment=SPM_PORT=5050` (pod-local loopback for
    SillyTavern). Engine and Postgres stay on Unix sockets
    (`Environment=SPM_ENGINE_UNIX_SOCKET=/run/bailey/engine/engine.sock`,
    `Environment=POSTGRES_HOST=/run/bailey/pg`).
  - **Live AMDServer model/embedding settings (Q3):** adds
    `Environment=SPM_DEFAULT_MODEL=gstories-chat`,
    `Environment=SPM_CONTEXT_WINDOW_OVERRIDE=262144`,
    `Environment=EMBEDDING_PROVIDER=openai_compat`,
    `Environment=EMBEDDING_MODEL=Qwen3-Embedding-0.6B`,
    `Environment=SPM_SHADOW_ENABLED=false`.
  - **Event log:** drops `SPM_EVENT_LOG_NO_CREATE=1` and host bind-mount `/var/log/gst-t/events.jsonl`;
    sets `Environment=SPM_EVENT_LOG_PATH=/app/logs/events.jsonl` inside `bailey_spm_logs`.
  - Volumes: `%t/bailey/engine:/run/bailey/engine:rw,z`, `%t/bailey/pg:/run/bailey/pg:ro,z`,
    `bailey_spm_state:/app/state:Z`, `bailey_spm_logs:/app/logs:z`.

### Unit 5: `bailey-st.container` (Inside `bailey.pod`, omitted for `--spm-only`)
- `Pod=bailey.pod`, `Image=localhost/bailey-st:1.20.2`, `Pull=never`.
- `User=10002:10002`, `ReadOnly=true`, `ReadOnlyTmpfs=false`, `NoNewPrivileges=true`,
  `DropCapability=ALL`, `PidsLimit=256`, `LogDriver=none`,
  `PodmanArgs=--memory=2g --memory-swap=2g`, `Tmpfs=/tmp:rw,noexec,nosuid,size=64m`.
- **No secrets** (never mounts `backend_key`, `embedding_key`, `pg_spm`, or Unix socket dirs).
- Volumes:
  - `bailey_st_data:/var/lib/st/data:Z` (user's writable chats, settings, thumbnails, caches)
  - `/usr/local/share/bailey/st-config.yaml:/app/config.yaml:ro` (no `:z`)
  - `/var/lib/bailey/library/_uploads:/var/lib/st/data/_uploads:ro` (no `:z`)
  - The 20 top-level curated library `:ro` mounts under `/var/lib/st/data/default-user/` (covering all
    23 RO entries of `USER_DIRECTORY_TEMPLATE`; see `b0_st_1.20.2_audit.md` §4).

### Oneshot `spm init` Container (Run Once During `inst create`, Finding 4)

Executed as `bu-<8>` after `bailey-postgres.service` is ready and before starting `bailey-engine`:
- `podman run --rm --pull=never --network=none --user=10001:10001 --read-only --read-only-tmpfs=false`
  `--cap-drop=ALL --security-opt=no-new-privileges --log-driver=none --pids-limit=256`
  `--memory=2g --memory-swap=2g`
- Tmpfs: `/tmp:rw,noexec,nosuid,size=64m`, `/app/run:rw,noexec,nosuid,size=8m,mode=1777`.
- Mounts: `%t/bailey/pg:/run/bailey/pg:ro,z`, `bailey_spm_state:/app/state:Z`,
  `bailey_spm_logs:/app/logs:z`.
- Secret: **`pg_spm` ONLY** (`uid=10001,gid=10001,mode=0400`); **never `pg_admin`**, never keep keys.
- Env: `SPM_PROFILE=tester`, `POSTGRES_HOST=/run/bailey/pg`, `POSTGRES_DB=spm_tester`,
  `POSTGRES_USER=spm_tester`, `POSTGRES_PASSWORD_FILE=/run/secrets/pg_spm`,
  `SPM_CONFIG_PATH=/app/state/config.local.json`, `SPM_LOG_CONSOLE=0`,
  `SPM_CONTENT_LOG_LEVEL=WARNING`.
- Command: `localhost/bailey-spm:v0.6.0 python -m spm init --existing --yes --no-setup`.

### Secret Storage & Rotation Note (Finding 14)

- `inst create` pipes every secret into `podman secret create <name> -` over stdin (never argv or
  temp files).
- Rootless Podman's default `file` secret driver stores secret payloads plaintext on disk under
  `~bu-<8>/.local/share/containers/storage/secrets/filedriver/secretsdata.json` (`0600` to `bu-<8>`),
  so a container escape within the user's account gets the keep keys (already accepted in Plan §4).
- Rotating the keep's `backend_key` or `embedding_key` touches every active `bu-<8>` account's
  Podman secrets and restarts their proxies; this procedure goes in the B5 runbook.

---

## 4. Network Walls (`egress.nft`) & Fail-Closed Guard

### `egress.nft` Patch (B1 Single Full Reload, Q5, Q8, Findings 7 & 12)

B1 delivers **`castle/bailey/egress.bailey.nft`** (persisted `add element` lines, valid when empty)
and a **patch against `amdserver/e8/h1/egress.nft`** (`castle/bailey/egress.nft.patch`) rather than
a duplicate copy of `egress.nft`. The Royal chat applies the patch at deploy after G1's D2 lines are
in (rebasing if G1 lands first) and re-runs Gatehouse's `check-egress.sh`.

1. Inside `table inet egress`:
   ```nft
   set bailey_uids { type uid; }
   set front_ports { type inet_service; }
   ```
2. In `chain output`, section 2 — **directly above G1's existing `meta skuid "gh-front" counter drop`**
   (the patch adds ONLY the accept line and does not duplicate G1's drop):
   ```nft
   meta skuid "gh-front" ip daddr 127.0.0.1 tcp dport @front_ports accept
   ```
3. In `chain output`, section 2 — Bailey per-user accounts (single rule-level drop counter, no
   per-user counter set; Q8) and loopback port wall blocking every account except `gh-front` from
   reaching Bailey's published ports (ahead of `oifname "lo" accept`; Finding 7):
   ```nft
   # Bailey per-user accounts: keep's two IPv4 loopback ports only
   meta skuid @bailey_uids ip daddr 127.0.0.1 tcp dport { 8081, 8082 } accept
   meta skuid @bailey_uids counter drop

   # Only gh-front may connect to Bailey loopback ports (18001-18099 ST, 19001-19099 SPM)
   ip daddr 127.0.0.1 tcp dport { 18001-18099, 19001-19099 } meta skuid != "gh-front" counter drop
   ```
   *(No root exception: `inst check` inspects systemd/Podman state rather than opening TCP
   connections to `127.0.0.1:<p_st>` as root.)*
4. At the **very bottom of `egress.nft`, after the closing `}` of `table inet egress`**:
   ```nft
   include "/etc/nftables/egress.bailey.nft"
   ```

Gatehouse's `/etc/gatehouse/watcher.json` stays untouched; `/etc/nftables/egress.bailey.nft` goes
into H2's bucket P in B5 (Q8).

### Safe Rewrite of `/etc/nftables/egress.bailey.nft` (Finding 5)

Because `egress-rules.service` deletes and reloads `table inet egress` as one transaction on restart
or boot, a malformed `egress.bailey.nft` would leave no egress table at all. Whenever `inst` updates
`egress.bailey.nft`:
1. Write the new lines to a root-only temporary file in `/etc/nftables/`.
2. Generate a temporary copy of `/etc/nftables/egress.nft` with its `include` line pointing to the
   candidate temp file, and run `nft -c -f <tmp_egress>` (aborting without modifying the live file
   on failure).
3. Atomically `mv` the validated candidate onto `/etc/nftables/egress.bailey.nft` (`root:root 0644`),
   then run `nft -c -f /etc/nftables/egress.nft` to confirm the live file pair parses cleanly.

`inst check` also runs `nft -c -f /etc/nftables/egress.nft`.

### Fail-Closed `user@<uid>.service.d/bailey.conf` (Findings 8 & 9)
```ini
[Unit]
Requires=egress-rules.service
After=egress-rules.service

[Service]
ExecStartPre=+/usr/local/libexec/bailey/check-egress.sh %i
IPAddressAllow=localhost
IPAddressDeny=any
MemoryMax=8G
TasksMax=1024
OOMScoreAdjust=500
CPUWeight=20
```
- `IPAddressAllow=localhost` / `IPAddressDeny=any` provides a second systemd cgroup wall to the LAN,
  tailnet, and internet behind `nft` (tested in B4).
- `OOMScoreAdjust=500` and `CPUWeight=20` protect the household stack under memory/CPU pressure.
- `check-egress.sh <uid>` verifies:
  1. `nft get element inet egress bailey_uids "{ ${uid} }"` succeeds; and
  2. `nft -nn list chain inet egress output` contains the `@bailey_uids` drop rule (matching the
     counter fields printed by `-nn`, e.g. `meta skuid @bailey_uids counter packets [0-9]+ bytes [0-9]+ drop`)
     **before** `oifname "lo" accept` (rule-order check; Finding 5 & 12).
- `inst start` also runs `check-egress.sh <uid>` directly before starting user units (because linger
  keeps `user@<uid>.service` running across container stop/start; Finding 8).

### `egress-rules` Full Restart Scope (Note 13)

Any full restart of `egress-rules.service` (B1 deploy, H1, G1) stops every dependent unit, including
every active `user@<uid>.service`. All restart lists (B1, H1, G1) must start each active
`user@<uid>.service` from `/etc/bailey/instances.json` and then run
`systemctl try-restart gatehouse-front.service`.

---

## 5. `inst` Lifecycle Script & Gatehouse Integration

- **Commands:** `create [--spm-only] <u_id>`, `start <u_id>`, `stop <u_id>`, `delete <u_id>`, `status`,
  `check <u_id>`.
- **Validation & limits (Q7, Findings 1 & 9):**
  - `<u_id>` strictly matches `^u_[a-z0-9]{8}$`; unknown commands/flags refused and logged to
    `/var/log/bailey/inst.jsonl` (`root:root 0600`, numbers and fixed words only).
  - Cap **`MAX_INSTANCES=4`** (**owner decision**: AMDServer has 64 GB RAM; defined as a single
    constant so it can be raised after real use is measured); one instance per user; idempotent.
  - Per-instance disk quota and per-instance storage encryption (`S11-R7`) are deferred to after the
    alpha; `inst status` and `inst check` report numbers-only free space (bytes and percent) for
    `/var/lib/bailey/users` (watcher alerts on low free space in B5; a periodic root `inst check`
    timer reporting numbers only can be wired in B5).
- **`create` ordering (critical for fail-closed linger):**
  1. Acquire root lock (`/run/bailey-inst.lock`), validate id and cap, allocate deterministic slot `N`
     (recording `p_st` and reserved `p_sp`; Q4), and verify zero overlap in `/etc/subuid` and
     `/etc/subgid` for `1000000000 + (N-1)*65536 : 65536` (refuse on any overlap).
  2. Create `bu-<8>` account (`useradd -K SUB_UID_COUNT=0 -K SUB_GID_COUNT=0 --shell /sbin/nologin`
     with locked password, home `/var/lib/bailey/users/bu-<8>` mode `0700`), append the single
     `subuid`/`subgid` range, `restorecon -R` the home dir, and write `~/.config/containers/storage.conf`.
  3. Install `/etc/systemd/system/user@<uid>.service.d/bailey.conf` + `systemctl daemon-reload`.
  4. `nft add element` to `bailey_uids` and add `p_st` (only; `p_sp` is not added until G3, Q4) to
     `front_ports`, then validate-and-rename `/etc/nftables/egress.bailey.nft` (§4).
  5. Stage Quadlet units under `~/.config/containers/systemd/`, enable linger (`loginctl enable-linger`),
     and create Podman secrets (`pg_admin`, `pg_spm`, `admin_pw`, and copies of the keep's
     `backend_key` / `embedding_key` read root-only from `/etc/gstories/keys/` and piped via stdin to
     `podman secret create <name> -`).
  6. Start `bailey-postgres.service`, run the oneshot `spm init` container (§3, `pg_spm` secret only),
     seed `default-user/settings.json` in `bailey_st_data` (unless `--spm-only`), then start
     `bailey-engine`, `bailey-proxy`, and (unless `--spm-only`) `bailey-st`.
  7. Update `/etc/bailey/instances.json`, regenerate `user_upstreams` (keeping `spm_upstreams: {}` in
     G2; Q4) in `/etc/gatehouse/front.json` atomically (`root:root 0644` + `restorecon`), and run
     `systemctl try-restart gatehouse-front.service`.
- **`start`:** runs `check-egress.sh <uid>` as root before starting the user's units (Finding 8).
- **`delete` cleanup (S10-C5 alpha, Finding 10):**
  1. `loginctl disable-linger bu-<8>`, `systemctl stop user@<uid>.service`,
     `systemctl kill --kill-who=all user-<uid>.slice`, wait and remove `/run/user/<uid>`.
  2. Remove `/etc/systemd/system/user@<uid>.service.d/` + `systemctl daemon-reload`.
  3. Remove elements from `bailey_uids` and `front_ports` + validate-and-rename `egress.bailey.nft`.
  4. Remove row from `/etc/bailey/instances.json`, regenerate `/etc/gatehouse/front.json`, and
     `systemctl try-restart gatehouse-front.service`.
  5. `userdel`, purge `^bu-<8>:` from `/etc/subuid` and `/etc/subgid`, remove user journal files
     (`user-<uid>*.journal*` under `/var/log/journal/` and `/run/log/journal/`, after
     `journalctl --flush`), and `rm -rf` `/var/lib/bailey/users/bu-<8>`.
- **Content intake (`st_add_content.sh` adapted in B2):** targets `/var/lib/bailey/library/<subdir>`
  with `root:root 0644` (dirs `0755`), `<sha256[0:16]>.<ext>`, symlink refusal, and `restorecon` to
  `container_ro_file_t`.
- **E-D4 hygiene in B3/B4 scripts (Finding 10):** all check and isolation scripts print only HTTP
  status codes, byte sizes, timings, and hashes — never chat or card content. (The Royal chat adds
  Bailey's user data and journal paths to `AGENTS.md`'s E-D4 list at B5.)

---

## 6. Review Map (Claude D6 Round 1 on 0.2 → 0.3)

| # | Severity | Finding | Where addressed in 0.3 |
|---|---|---|---|
| 1 | Blocking | Subuid range overlap & automatic `useradd` ranges | §3 intro, §5 `create` steps 1–2 (`-K SUB_UID_COUNT=0`, base `1000000000`, overlap refusal, `/etc/sub{u,g}id` check) |
| 2 | Blocking | `p_sp` published on host loopback in G2 | §3 Unit 1 (`p_sp` not published in G2; reserved in `instances.json` only) |
| 3 | Blocking | Postgres unit missing tester `Exec`, `Environment`, `LogDriver=none` | §3 Unit 2 (verbatim `Exec` & `Environment` from `gst-tester-postgres.container` + `LogDriver=none`) |
| 4 | Blocking | Proxy/engine not explicit superset of tester units; missing ordering & `spm init` spec | §3 Units 3–4 (explicit "tester unit ± delta", `Requires=`/`After=`, all env/tmpfs lines) & §3 Oneshot `spm init` (`pg_spm` only) |
| 5 | Should-fix | `egress.bailey.nft` syntax risk & Bucket P list | §4 Safe Rewrite (`nft -c -f` before rename; `inst check` tests it), §1 Bucket P |
| 6 | Should-fix | SillyTavern config partly pinned; `settings.json`; ST→proxy auth; `ReadOnlyTmpfs=false` | §2.3 (all keys verified against 1.20.2 `default/config.yaml`, `settings.json` seed, ST→proxy auth), §3 Unit 5 (`ReadOnlyTmpfs=false`) |
| 7 | Should-fix | Loopback access to 18001–18099 / 19001–19099 by non-`gh-front` accounts | §4 `egress.nft` Patch rule 3 (`meta skuid != "gh-front" counter drop` ahead of `oifname "lo" accept`) |
| 8 | Should-fix | Single egress wall; `--no-map-gw`; `inst start` check | §4 drop-in (`IPAddressAllow=localhost` / `IPAddressDeny=any`), §3 Unit 1 (`--no-map-gw`), §4 & §5 `start` |
| 9 | Should-fix | Disk bound & household stack protection | §4 drop-in (`OOMScoreAdjust=500`, `CPUWeight=20`), §5 free-space numbers in `inst status`/`check` |
| 10 | Should-fix | E-D4 & S10-C5 log/journal coverage | §3 Unit 5 (`LogDriver=none`), §5 `delete` (user journal cleanup) & B3/B4 script output rule |
| 11 | Note | SELinux home label under `/var/lib/bailey/users` | §1 (`semanage fcontext -a -e /home /var/lib/bailey/users` + `ls -Z` checks) |
| 12 | Note | Patch must not duplicate G1's `gh-front` drop; rule-order check | §4 Patch item 2 & `check-egress.sh` order check |
| 13 | Note | `egress-rules` restart stops all `user@<uid>` instances | §4 Restart Scope |
| 14 | Note | `SPM_EVENT_HASH_SALT`, plaintext rootless secrets, stdin creation, key rotation | §3 Unit 4 & Secret Storage/Rotation Note, §5 `create` step 5 |
