# Bailey Build Specification (Plan E7b Step G2)

Draft 0.6, 2026-12-30. Translates `docs/plans/drafts/13_plan_E7b_G2_bailey.md` (draft 0.4, especially
§8 "Open for the build chat's spec"), the Royal chat's answers in `castle/bailey/ANSWERS.md` (Q1–Q8,
including owner decisions `SPM_MAX_TOKENS_CAP=1024` and `MAX_INSTANCES=4`), and Claude's D6 reviews
of drafts 0.2 (`docs/audits/g2_bailey_build_spec_0.2_review_claude.md`), 0.3
(`docs/audits/g2_bailey_build_spec_r2_claude.md`), 0.4
(`docs/audits/g2_bailey_build_spec_r3_claude.md`), and 0.5
(`docs/audits/g2_bailey_build_spec_r4_claude.md`, Round 4 findings 1–8; map in §6) into concrete
host paths, image specs, Quadlet units, nftables rules, and `inst` lifecycle behavior.

---

## 1. Host Layout on AMDServer

| Path | Owner / Mode | SELinux type | Purpose |
|---|---|---|---|
| `/var/lib/bailey/imagestore/` | `root:root 0755` | `container_ro_file_t` (via `semanage fcontext -a -e /var/lib/containers/storage`) | Shared read-only Podman `additionalimagestores` populated with `force_mask = "shared"` |
| `/var/lib/bailey/library/` | `root:root 0755` (files `0644`) | `container_ro_file_t` | Single curated SillyTavern content library + `_uploads/` (empty dir, `0755`), mounted `:ro` (no `:z`/`:Z`) |
| `/var/lib/bailey/users/` | `root:root 0755` | `semanage fcontext -a -e /home /var/lib/bailey/users` (`home_root_t` / `user_home_dir_t`; verified with `ls -Z` in B1/B4) | Parent of per-user home directories (`bu-<8>`) |
| `/var/lib/bailey/users/bu-<8>/` | `bu-<8>:bu-<8> 0700` | `user_home_dir_t` (via `/home` equivalence above) | Per-user home dir, Podman volumes, `~/.config/containers/` |
| `/usr/local/share/bailey/` | `root:root 0755` (`0644` for data files; **`0755`** for `postgres-init-role.sh`) | `container_ro_file_t` | Shared read-only templates/helpers (`postgres-init-role.sh` mode `0755`, `st-config.yaml` mode `0644`, `uds-relay.py` mode `0644`) |
| `/usr/local/libexec/bailey/check-egress.sh` | `root:root 0755` | `bin_t` | Fail-closed `ExecStartPre=+` check for `user@<uid>.service` and `inst start` |
| `/usr/local/sbin/inst` | `root:root 0755` | `bin_t` | Root lifecycle CLI (`create`, `start`, `stop`, `delete`, `status`, `check`) |
| `/etc/bailey/instances.json` | `root:root 0644` | `etc_t` | Authoritative instance table (`user_id`, `slot`, `uid`, `p_st`, reserved `p_sp`, `mode`, `state`: `creating`\|`active`\|`stopped`\|`deleting`, `created_at`) |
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
   - Also reused by `bailey-relay.container` to execute `/usr/local/share/bailey/uds-relay.py`
     (stdlib-only Python `asyncio` TCP→UDS relay, keeping SPM `v0.6.0` completely unmodified).
3. **SillyTavern 1.20.2 (`localhost/bailey-st:1.20.2`):** (Q1, R1 Finding 6)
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
   - **Seeded `default-user/settings.json` (R2 Finding 3):** `inst create` seeds
     `/var/lib/st/data/default-user/settings.json` (`10002:10002`, mode `0600`) via a one-off
     `--network=none` container from `localhost/bailey-st:1.20.2` running as `10002:10002` with
     `bailey_st_data:/var/lib/st/data:Z` mounted (through `systemd-run --user --machine=bu-<8>@`),
     so Podman's automatic initial volume copy (`10002:10002` ownership, `_errors/`, `_css/`) runs
     first on the empty volume. `inst create` verifies ownership (`10002:10002`) and the presence of
     `_errors/` and `_css/` afterward. The seeded `settings.json` points Chat Completion's custom
     OpenAI-compatible endpoint to `http://127.0.0.1:5050/v1` (pod-local `bailey-relay`) and model
     `gstories-chat`.
   - **SillyTavern → SPM proxy authentication:** SPM `v0.6.0`'s proxy checks no client API key on
     `/v1/*` (Plan E7b §2). Inside `bailey.pod`, SillyTavern connects to `bailey-relay` on pod
     loopback `127.0.0.1:5050`, which forwards bytes to the proxy's Unix socket
     `/run/bailey/proxy/proxy.sock`. SillyTavern never mounts any socket directory. In G2, port
     `5050` is not published to the host at all, so nothing outside the pod can reach it.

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
verify zero overlaps and a single range per `bu-<8>`), `p_st = 18000 + N` (omitted in `--spm-only`),
and reserved `p_sp = 19000 + N`.

**5-container topology (R2 Finding 1 — keeps SPM `v0.6.0` strictly unmodified):**
- Inside `bailey.pod` (shared `pasta` loopback): `bailey-proxy` (UDS server + keep egress),
  `bailey-relay` (minimal TCP `127.0.0.1:5050` → proxy UDS forwarder, no secrets), and `bailey-st`
  (omitted in `--spm-only`).
- Outside `bailey.pod` (`Network=none`): `bailey-postgres` and `bailey-engine`.
- **Per-container resource sums stay strictly inside `user@<uid>` caps (`MemoryMax=8G`, `TasksMax=1152`):**
  - Memory: `2g` (Postgres) + `2g` (engine) + `2g` (proxy) + `1920m` (ST) + `64m` (relay) = **8128 MiB < 8192 MiB (`8G`)** (initial caps; tuned from B3's real measurements, R3 Note 6).
  - PIDs: `256` (Postgres) + `256` (engine) + `256` (proxy) + `192` (ST) + `64` (relay) = **1024 < 1152 (`TasksMax`)**, leaving 128 PIDs of overhead for pod infra, `conmon`, `pasta`, `fuse-overlayfs`, and `systemd --user` (R3 Note 6).
- **B4 per-container isolation checks** cover all 5 containers (including `bailey-relay`).

### Unit 1: `bailey.pod` (Pod for Proxy + Relay + SillyTavern)
- `[Pod]`
  - `Network=pasta:--ipv4-only,--no-map-gw,--host-lo-to-ns-lo,--map-guest-addr,none,-T,127.0.0.1/8081,-T,127.0.0.1/8082`
    - `--no-map-gw` is passed explicitly alongside `--map-guest-addr,none`.
    - `--host-lo-to-ns-lo` ensures host `127.0.0.1:<p_st>` reaches pod loopback `127.0.0.1` (required
      because SillyTavern binds `127.0.0.1`).
  - `DNS=none`, `PodmanArgs=--no-hosts` (eliminates stray DNS/host lookups that would hit
    `bailey_uids`'s drop rule).
  - `PublishPort=127.0.0.1:<p_st>:8001` (omitted in `--spm-only` mode).
  - **`p_sp` is NOT published in G2** (R1 Finding 2, Q4): `p_sp` is allocated and recorded in
    `/etc/bailey/instances.json` only. Nothing listens on host loopback `127.0.0.1:<p_sp>` in G2.
    G3 adds `PublishPort=127.0.0.1:<p_sp>:5050` (reaching `bailey-relay`), the `front_ports` entry,
    and `spm_upstreams` together.
- `[Service]`
  - `Restart=on-failure`, `RestartSec=5`, `TimeoutStopSec=20`.
- `[Install]`
  - `WantedBy=default.target`.

### Unit 2: `bailey-postgres.container` (Outside Pod, `Network=none`)

Derived directly from SPM `v0.6.0`'s `config/quadlet/gst-tester-postgres.container`:
- **Carried verbatim from tester unit:**
  - `Network=none`, `User=999:999`, `NoNewPrivileges=true`, `DropCapability=ALL`,
    `AddCapability=CHOWN DAC_OVERRIDE FOWNER SETGID SETUID`, `PidsLimit=256`.
  - `Exec=postgres -c log_min_error_statement=PANIC -c log_statement=none -c log_min_duration_statement=-1 -c log_error_verbosity=terse`
  - `Environment="POSTGRES_INITDB_ARGS=--auth-local=scram-sha-256 --auth-host=reject"` *(quoted so Quadlet preserves the space; verified in generated unit in B1, R4 Note 7)*
  - `Environment=POSTGRES_DB=spm_tester`
  - `Environment=POSTGRES_USER=postgres`
  - `Environment=POSTGRES_PASSWORD_FILE=/run/secrets/pg_admin`
  - `Environment=SPM_DB_USER=spm_tester`
  - `Environment=SPM_DB_PASSWORD_FILE=/run/secrets/pg_spm`
  - Secrets (`uid=999,gid=999,mode=0400`): `pg_admin`, `pg_spm` (fresh random per instance).
  - `[Service]`: `Restart=on-failure`, `RestartSec=5`, `TimeoutStopSec=30`.
- **Delta for Bailey:**
  - `ContainerName=bailey-postgres`, `Image=localhost/bailey-pgvector:pg16`, `Pull=never`,
    `LogDriver=none`, `PodmanArgs=--memory=2g --memory-swap=2g`.
  - `[Service] ExecStartPre=/usr/bin/podman unshare sh -ceu 'mkdir -p %t/bailey/pg && chown 999:10001 %t/bailey/pg && chmod 0750 %t/bailey/pg'`
    (re-creates the tmpfs socket dir on every boot with container-mapped `999:10001` ownership).
  - `[Install]`: `WantedBy=default.target`.
  - Volumes:
    - `bailey_pgdata:/var/lib/postgresql/data:Z`
    - `%t/bailey/pg:/var/run/postgresql:rw,z`
    - `/usr/local/share/bailey/postgres-init-role.sh:/docker-entrypoint-initdb.d/01-spm-role.sh:ro`
      (installed mode **`0755`** so Postgres entrypoint executes rather than sources it, R2 Finding 6;
      pre-labelled `container_ro_file_t`, **no `:z`**; copied from SPM `v0.6.0` via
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
  - `[Service]`: `Restart=on-failure`, `RestartSec=5`, `TimeoutStopSec=20`.
- **Delta for Bailey:**
  - `Image=localhost/bailey-spm:v0.6.0`, `Pull=never`, `Network=none` (replaces `ns:/run/netns/gst-t`),
    `ReadOnlyTmpfs=false`, `PodmanArgs=--memory=2g --memory-swap=2g`.
  - Socket paths updated to per-user `%t/bailey/`:
    `Environment=SPM_ENGINE_UNIX_SOCKET=/run/bailey/engine/engine.sock`,
    `Environment=POSTGRES_HOST=/run/bailey/pg`.
  - `[Service] ExecStartPre=/usr/bin/podman unshare sh -ceu 'mkdir -p %t/bailey/engine && chown 10001:10001 %t/bailey/engine && chmod 0700 %t/bailey/engine'`.
  - `[Install]`: `WantedBy=default.target`.
  - Volumes: `%t/bailey/engine:/run/bailey/engine:rw,z`, `%t/bailey/pg:/run/bailey/pg:ro,z`,
    `bailey_spm_logs:/app/logs:z` (shared with proxy).

### Unit 4: `bailey-proxy.container` (Inside `bailey.pod`)

Derived directly from SPM `v0.6.0`'s `config/quadlet/gst-tester-spm.container` (satisfies all
`SPM_PROFILE=tester` import-time checks in `v0.6.0` `proxy/main.py:231-240`; R2 Finding 1):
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
  - `Environment=SPM_EVENT_LOG_NO_CREATE=1` (pre-created by `inst create` as `10001:10001` `0600` in `bailey_spm_logs`)
  - `Environment=SPM_EVENT_HASH_SALT=<per-instance-random>` *(visible via `podman inspect`; acceptable)*
  - `Environment=SPM_CONFIG_PATH=/app/state/config.local.json`
  - **Secrets (ONLY this container receives the keep keys, `uid=10001,gid=10001,mode=0400`):**
    `pg_spm`, `backend_key`, `embedding_key`, `admin_pw`.
  - `[Service]`: `Restart=on-failure`, `RestartSec=5`, `TimeoutStopSec=20`.
- **Delta for Bailey:**
  - `Pod=bailey.pod` (replaces `Network=ns:/run/netns/gst-t`), `Image=localhost/bailey-spm:v0.6.0`,
    `Pull=never`, `ReadOnlyTmpfs=false`, `PodmanArgs=--memory=2g --memory-swap=2g`.
  - **Unix socket paths updated to per-user `%t/bailey/`:**
    `Environment=SPM_UNIX_SOCKET=/run/bailey/proxy/proxy.sock`,
    `Environment=SPM_ENGINE_UNIX_SOCKET=/run/bailey/engine/engine.sock`,
    `Environment=POSTGRES_HOST=/run/bailey/pg`.
  - `[Service] ExecStartPre=/usr/bin/podman unshare sh -ceu 'mkdir -p %t/bailey/proxy && chown 10001:10001 %t/bailey/proxy && chmod 0700 %t/bailey/proxy'`
    (satisfies `uds_security.py` strict owner/mode check).
  - **Live AMDServer model/embedding settings (Q3):** adds
    `Environment=SPM_DEFAULT_MODEL=gstories-chat`,
    `Environment=SPM_CONTEXT_WINDOW_OVERRIDE=262144`,
    `Environment=EMBEDDING_PROVIDER=openai_compat`,
    `Environment=EMBEDDING_MODEL=Qwen3-Embedding-0.6B`,
    `Environment=SPM_SHADOW_ENABLED=false`.
  - **Event log:** `Environment=SPM_EVENT_LOG_PATH=/app/logs/events.jsonl` inside `bailey_spm_logs`
    (pre-created in `inst create` so `SPM_EVENT_LOG_NO_CREATE=1` succeeds without host bind-mount).
  - `[Install]`: `WantedBy=default.target`.
  - Volumes: `%t/bailey/proxy:/run/bailey/proxy:rw,z`, `%t/bailey/engine:/run/bailey/engine:rw,z`,
    `%t/bailey/pg:/run/bailey/pg:ro,z`, `bailey_spm_state:/app/state:Z`, `bailey_spm_logs:/app/logs:z`.

### Unit 5: `bailey-relay.container` (Inside `bailey.pod`, TCP→UDS Relay, R2 Finding 1, R3 Note 5)
- **Unit ordering:** `Requires=bailey-proxy.service`, `After=bailey-proxy.service`.
- `Pod=bailey.pod`, `Image=localhost/bailey-spm:v0.6.0`, `Pull=never`, `HealthCmd=none` (disables
  the SPM image's default `HEALTHCHECK` so it never spawns a second Python process inside the 64 MB cap).
- `Exec=python -I /usr/local/share/bailey/uds-relay.py --listen 127.0.0.1:5050 --unix /run/bailey/proxy/proxy.sock`
  (short, reviewed, stdlib-only Python `asyncio` stream forwarder). Required behavior for B1 review:
  - opens a fresh Unix socket connection to `/run/bailey/proxy/proxy.sock` per accepted TCP client
    (survives proxy restarts transparently);
  - applies backpressure (`writer.drain()`) and enforces a hard connection cap (`MAX_CONNS=32`;
    connections beyond 32 are closed immediately on accept, R4 Note 6) to stay well within the
    64 MB memory limit;
  - on normal proxy EOF, flushes all remaining buffered bytes to the client before closing; on
    client disconnect or error on either side, closes/aborts the peer promptly so a cancelled chat
    stops consuming shared GPU time (R4 Note 6);
  - logs nothing from request or response traffic (E-D4).
- `User=10001:10001`, `ReadOnly=true`, `ReadOnlyTmpfs=false`, `NoNewPrivileges=true`,
  `DropCapability=ALL`, `PidsLimit=64`, `LogDriver=none`,
  `PodmanArgs=--memory=64m --memory-swap=64m`, `Tmpfs=/tmp:rw,noexec,nosuid,size=8m`.
- **No secrets**, **no Postgres/engine sockets**, **no state/log volumes**.
- Volumes:
  - `/usr/local/share/bailey/uds-relay.py:/usr/local/share/bailey/uds-relay.py:ro` (`container_ro_file_t`, no `:z`)
  - `%t/bailey/proxy:/run/bailey/proxy:ro,z` (read-only dir mount; `connect()` to `proxy.sock` works without write access to the directory).
- `[Service]`: `Restart=on-failure`, `RestartSec=5`, `TimeoutStopSec=20`.
- `[Install]`: `WantedBy=default.target`.

### Unit 6: `bailey-st.container` (Inside `bailey.pod`, omitted for `--spm-only`)
- **Unit ordering:** `Requires=bailey-relay.service`, `After=bailey-relay.service`.
- `Pod=bailey.pod`, `Image=localhost/bailey-st:1.20.2`, `Pull=never`.
- `User=10002:10002`, `ReadOnly=true`, `ReadOnlyTmpfs=false`, `NoNewPrivileges=true`,
  `DropCapability=ALL`, `PidsLimit=192`, `LogDriver=none`,
  `PodmanArgs=--memory=1920m --memory-swap=1920m`, `Tmpfs=/tmp:rw,noexec,nosuid,size=64m`.
- **No secrets** (never mounts `backend_key`, `embedding_key`, `pg_spm`, or any Unix socket dir).
- Volumes:
  - `bailey_st_data:/var/lib/st/data:Z` (user's writable chats, settings, thumbnails, caches)
  - `/usr/local/share/bailey/st-config.yaml:/app/config.yaml:ro` (no `:z`)
  - `/var/lib/bailey/library/_uploads:/var/lib/st/data/_uploads:ro` (no `:z`)
  - The 20 top-level curated library `:ro` mounts under `/var/lib/st/data/default-user/` (covering all
    23 RO entries of `USER_DIRECTORY_TEMPLATE`; see `b0_st_1.20.2_audit.md` §4).
- `[Service]`: `Restart=on-failure`, `RestartSec=5`, `TimeoutStopSec=20`.
- `[Install]`: `WantedBy=default.target`.

### Oneshot Helpers (Run Through `bu-<8>`'s User Manager, R2 Findings 3, 4 & 7)

Every per-user Podman command run by `inst` executes inside `bu-<8>`'s own systemd user manager via
`systemd-run --user --machine=bu-<8>@ --wait --pipe` (inheriting `user@<uid>.service.d/bailey.conf`'s
`IPAddressDeny=any`, `MemoryMax=8G`, `CPUQuota=200%`, and `OOMScoreAdjust=500`), using explicit
`/run/user/<uid>` instead of `%t`:

1. **`events.jsonl` pre-creation (before starting proxy):**
   - `podman run --rm --pull=never --network=none --user=10001:10001 --read-only --read-only-tmpfs=false`
     `--cap-drop=ALL --security-opt=no-new-privileges --log-driver=none --pids-limit=64`
     `--memory=64m --memory-swap=64m -v bailey_spm_logs:/app/logs:z`
     `localhost/bailey-spm:v0.6.0 python -I -c "import os; fd=os.open('/app/logs/events.jsonl', os.O_CREAT|os.O_WRONLY, 0o600); os.close(fd); os.chmod('/app/logs/events.jsonl', 0o600)"`
2. **SillyTavern `settings.json` seed (unless `--spm-only`, R2 Finding 3):**
   - `podman run --rm --pull=never --network=none --user=10002:10002 --read-only --read-only-tmpfs=false`
     `--cap-drop=ALL --security-opt=no-new-privileges --log-driver=none --pids-limit=64`
     `--memory=128m --memory-swap=128m -v bailey_st_data:/var/lib/st/data:Z`
     `localhost/bailey-st:1.20.2 node -e "..."` (creates `/var/lib/st/data/default-user/settings.json`
     mode `0600` pointing to `http://127.0.0.1:5050/v1` and `gstories-chat`, and asserts that
     `/var/lib/st/data/_errors` and `/var/lib/st/data/_css` exist and are owned by `10002:10002`).
3. **Oneshot `spm init` (after Postgres is ready, R1 Finding 4 & R2 Finding 4):**
   - `podman run --rm --pull=never --network=none --user=10001:10001 --read-only --read-only-tmpfs=false`
     `--cap-drop=ALL --security-opt=no-new-privileges --log-driver=none --pids-limit=256`
     `--memory=2g --memory-swap=2g`
   - Tmpfs: `/tmp:rw,noexec,nosuid,size=64m`, `/app/run:rw,noexec,nosuid,size=8m,mode=1777`.
   - Mounts: `/run/user/<uid>/bailey/pg:/run/bailey/pg:ro,z`, `bailey_spm_state:/app/state:Z`,
     `bailey_spm_logs:/app/logs:z`.
   - Secret: **`pg_spm` ONLY** (`uid=10001,gid=10001,mode=0400`); **never `pg_admin`**, never keep keys.
   - Env: `SPM_PROFILE=tester`, `POSTGRES_HOST=/run/bailey/pg`, `POSTGRES_DB=spm_tester`,
     `POSTGRES_USER=spm_tester`, `POSTGRES_PASSWORD_FILE=/run/secrets/pg_spm`,
     `SPM_CONFIG_PATH=/app/state/config.local.json`, `SPM_LOG_CONSOLE=0`,
     `SPM_CONTENT_LOG_LEVEL=WARNING`.
   - Command: `localhost/bailey-spm:v0.6.0 python -m spm init --existing --yes --no-setup`.
   - `inst create` aborts if `spm init` exits non-zero.

### Secret Storage & Rotation Note (R1 Finding 14)

- `inst create` pipes every secret into `podman secret create <name> -` over stdin via
  `systemd-run --user --machine=bu-<8>@ --wait --pipe` (never argv or temp files).
- Rootless Podman's default `file` secret driver stores secret payloads plaintext on disk under
  `~bu-<8>/.local/share/containers/storage/secrets/filedriver/secretsdata.json` (`0600` to `bu-<8>`),
  so a container escape within the user's account gets the keep keys (already accepted in Plan §4).
- Rotating the keep's `backend_key` or `embedding_key` touches every active `bu-<8>` account's
  Podman secrets and restarts their proxies; this procedure goes in the B5 runbook.

---

## 4. Network Walls (`egress.nft`) & Fail-Closed Guard

### `egress.nft` Patch (B1 Single Full Reload, Q5, Q8, R1 Findings 7 & 12, R2 Finding 9)

**Hard prerequisites before applying B1's `egress.nft.patch`:**
1. **G1 (Gatehouse deploy) is live** on AMDServer so the `gh-front` Linux account exists and G1 D2's
   `meta skuid "gh-front" counter drop` anchor line is present in `/etc/nftables/egress.nft`.
2. **`/etc/nftables/egress.bailey.nft` already exists** (`root:root 0644`, empty initially) before
   the patched `egress.nft` is validated or loaded (a missing literal `include` fails the whole table).

B1 delivers **`castle/bailey/egress.bailey.nft`** and a **patch against `amdserver/e8/h1/egress.nft`**
(`castle/bailey/egress.nft.patch`) rather than a duplicate copy of `egress.nft`. The Royal chat
applies the patch at deploy after G1's D2 lines are in (rebasing onto the post-G1 file) and re-runs
Gatehouse's `check-egress.sh`.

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
   reaching Bailey's published ports (ahead of `oifname "lo" accept`; R1 Finding 7):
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

### Safe Rewrite of `/etc/nftables/egress.bailey.nft` (R1 Finding 5, R2 Finding 10)

Because `egress-rules.service` deletes and reloads `table inet egress` as one transaction on restart
or boot, a malformed `egress.bailey.nft` would leave no egress table at all. Whenever `inst` updates
`egress.bailey.nft`:
1. Copy the existing `/etc/nftables/egress.bailey.nft` to a root-only backup file
   (`/etc/nftables/.egress.bailey.nft.prev`, mode `0600`).
2. Write the new lines to a root-only temporary candidate file in `/etc/nftables/`.
3. Generate a temporary copy of `/etc/nftables/egress.nft` with its `include` line pointing to the
   candidate temp file, and run `nft -c -f <tmp_egress>` (aborting without modifying the live file
   on failure).
4. Atomically `mv` the validated candidate onto `/etc/nftables/egress.bailey.nft` (`root:root 0644`),
   then run `nft -c -f /etc/nftables/egress.nft`. If this post-rename check fails for any reason,
   immediately restore `.egress.bailey.nft.prev` over `/etc/nftables/egress.bailey.nft` and exit
   non-zero.

`inst check` also runs `nft -c -f /etc/nftables/egress.nft`.

### Fail-Closed `user@<uid>.service.d/bailey.conf` (R1 Findings 8–9, R2 Finding 2)
```ini
[Unit]
Requires=egress-rules.service
After=egress-rules.service

[Service]
ExecStartPre=+/usr/local/libexec/bailey/check-egress.sh %i
IPAddressAllow=localhost
IPAddressDeny=any
MemoryMax=8G
TasksMax=1152
OOMScoreAdjust=500
CPUQuota=200%
```
- `IPAddressAllow=localhost` / `IPAddressDeny=any` provides a second systemd cgroup wall to the LAN,
  tailnet, and internet behind `nft` (tested in B4).
- `OOMScoreAdjust=500` and `CPUQuota=200%` (2 of AMDServer's 32 threads on Ryzen 9 3950X, capping
  all `MAX_INSTANCES=4` combined at 8/32 threads; replaces sibling-only `CPUWeight=20`) protect the
  household stack and CPU embeddings under load.
- `check-egress.sh <uid>` verifies:
  1. `nft get element inet egress bailey_uids "{ ${uid} }"` succeeds; and
  2. `nft -nn list chain inet egress output` contains the `@bailey_uids` drop rule (matching the
     counter fields printed by `-nn`, e.g. `meta skuid @bailey_uids counter packets [0-9]+ bytes [0-9]+ drop`)
     **before** `oifname "lo" accept` (rule-order check; R1 Findings 5 & 12).
- `inst start` also runs `check-egress.sh <uid>` directly before enabling linger / starting user units.

### `egress-rules` Full Restart Scope (R1 Note 13)

Any full restart of `egress-rules.service` (B1 deploy, H1, G1) stops every dependent unit, including
every active `user@<uid>.service`. All restart lists (B1, H1, G1) must start `user@<uid>.service`
**only** for rows with `state == "active"` in `/etc/bailey/instances.json` (never reviving
`state == "stopped"` instances; R3 Note 3), and then run
`systemctl try-restart gatehouse-front.service`.

---

## 5. `inst` Lifecycle Script & Gatehouse Integration

- **Commands:** `create [--spm-only] <u_id>`, `start <u_id>`, `stop <u_id>`, `delete <u_id>`, `status`,
  `check [<u_id>]` (`<u_id>` optional so `inst check` scans the whole host and works for a B5
  periodic timer; R4 Note 8).
- **Locking (R4 Note 3):** all mutating commands (`create`, `start`, `stop`, `delete`) acquire the
  exclusive root lock `/run/bailey-inst.lock`. Internal failure cleanup inside `create` calls the
  unlocked cleanup helper while holding the already-acquired lock (no deadlock).
- **Validation & limits (Q7, R1 Findings 1 & 9):**
  - `<u_id>` strictly matches `^u_[a-z0-9]{8}$`; unknown commands/flags refused and logged to
    `/var/log/bailey/inst.jsonl` (`root:root 0600`, numbers and fixed words only).
  - Cap **`MAX_INSTANCES=4`** (**owner decision**: AMDServer has 64 GB RAM; defined as a single
    constant so it can be raised after real use is measured); one instance per user; idempotent.
  - Per-instance disk quota and per-instance storage encryption (`S11-R7`) are deferred to after the
    alpha; `inst status` and `inst check` report numbers-only free space (bytes and percent) for
    `/var/lib/bailey/users` (watcher alerts on low free space in B5; a periodic root `inst check`
    timer reporting numbers only can be wired in B5).
- **`create` ordering (critical for fail-closed linger, R2 Findings 3–5, 7, 11; R3 Findings 1–2, 4; R4 Finding 1):**
  - **Idempotency & cleanup guard (R4 Finding 1):** in step 1, if a row already exists in
    `/etc/bailey/instances.json` in **any** state (`creating`, `active`, `stopped`, `deleting`), or
    if a `bu-<8>` account or `/var/lib/bailey/users/bu-<8>` directory already exists without a row,
    `inst create` exits before changing anything (`active` returns `0` idempotently; `stopped`,
    `creating`, `deleting`, or orphan account/home fails non-zero and logs; a stuck `creating` row
    is cleared only by an explicit `inst delete`). Automatic failure cleanup runs **only** if this
    invocation wrote the `creating` row (calling the unlocked `delete` helper under the held lock on
    any error in steps 2–8, including Postgres readiness timeout or non-zero `spm init`).
  1. Acquire `/run/bailey-inst.lock`, validate id, check existing-row/account/home guard above,
     check cap, allocate deterministic slot `N` (allocating `p_st = 18000 + N` only when NOT
     `--spm-only`, and always reserving `p_sp = 19000 + N`; R2 Finding 11), verify zero overlap in
     `/etc/subuid` and `/etc/subgid` for `1000000000 + (N-1)*65536 : 65536` (refuse on any overlap),
     and write the row to `/etc/bailey/instances.json` with **`state: "creating"`** (`uid: null`).
  2. Create `bu-<8>` account (`useradd -K SUB_UID_COUNT=0 -K SUB_GID_COUNT=0 --shell /sbin/nologin`
     with locked password, home `/var/lib/bailey/users/bu-<8>` mode `0700`), record `uid` in the
     `instances.json` row, append the single `subuid`/`subgid` range, `restorecon -R` the home dir,
     and write `~/.config/containers/storage.conf`.
  3. Install `/etc/systemd/system/user@<uid>.service.d/bailey.conf` + `systemctl daemon-reload`.
  4. `nft add element` to `bailey_uids` and (unless `--spm-only`) add `p_st` to `front_ports`
     (`p_sp` is not added until G3, Q4), then validate-and-rename `/etc/nftables/egress.bailey.nft` (§4).
  5. **Enable linger and wait for the user manager (with zero Quadlets staged yet, R3 Note 4):** run
     `loginctl enable-linger bu-<8>`, then blocking `systemctl start user@<uid>.service`, and verify
     `systemctl is-active --quiet user@<uid>.service` (immediately surfacing any `check-egress.sh`
     refusal before any `systemd-run`).
  6. **Create secrets & pre-seed volumes** (all via `systemd-run --user --machine=bu-<8>@ --wait --pipe`):
     - Create Podman secrets (`pg_admin`, `pg_spm`, `admin_pw`, and copies of the keep's
       `backend_key` / `embedding_key` read root-only from `/etc/gstories/keys/` and piped via stdin).
     - Pre-create `/app/logs/events.jsonl` (`10001:10001`, `0600`) in `bailey_spm_logs` (§3 Oneshot 1).
     - Unless `--spm-only`, seed `default-user/settings.json` in `bailey_st_data` via the ST image
       oneshot and verify `10002:10002` ownership + `_errors/` + `_css/` (§3 Oneshot 2).
  7. **Stage Quadlets & initialize Postgres/SPM (R3 Finding 1):**
     - Stage Quadlet unit files under `~/.config/containers/systemd/` (omitting `bailey-st.container`
       and `PublishPort` in `--spm-only`), then run `systemctl --user --machine=bu-<8>@ daemon-reload`.
     - Start `bailey-postgres.service` and wait (bounded 60 s timeout; timeout aborts `create` and
       triggers cleanup) until BOTH commands succeed via `systemd-run --user --machine=bu-<8>@ --wait --pipe`:
       - `podman exec bailey-postgres head -n1 /var/lib/postgresql/data/postmaster.pid` returns `1`; and
       - `podman exec bailey-postgres pg_isready -h /var/run/postgresql -U postgres` exits `0`.
     - Run oneshot `spm init` (`pg_spm` secret only; §3 Oneshot 3). Non-zero exit aborts `create`
       and triggers cleanup.
     - Start `bailey-engine.service`, `bailey-proxy.service`, `bailey-relay.service`, and (unless
       `--spm-only`) `bailey-st.service`.
  8. Set `state: "active"` in `/etc/bailey/instances.json`, regenerate `user_upstreams` from
     `state == "active"` rows only (keeping `spm_upstreams: {}` in G2; Q4, R4 Note 5) in
     `/etc/gatehouse/front.json` atomically (`root:root 0644` + `restorecon`), and run
     `systemctl try-restart gatehouse-front.service`.
- **`stop` & `start` reboot semantics (R2 Finding 5, R3 Notes 3–4, R4 Notes 3–5):**
  - `inst stop <u_id>`: acquires `/run/bailey-inst.lock`, sets `state: "stopped"` in
    `/etc/bailey/instances.json`, regenerates `/etc/gatehouse/front.json` (excluding stopped rows)
    + `systemctl try-restart gatehouse-front.service` (restarting `front` signs active browser
    sessions out; R4 Note 5), disables linger (`loginctl disable-linger bu-<8>`), and stops
    `user@<uid>.service`, so a stopped instance **stays stopped across reboots and `egress-rules`
    restarts** and its freed loopback port is not routable through `front`.
  - `inst start <u_id>`: acquires `/run/bailey-inst.lock`, refuses rows in `creating` or `deleting`
    state (R4 Note 4), runs `check-egress.sh <uid>` as root, re-enables linger
    (`loginctl enable-linger bu-<8>`), runs blocking `systemctl start user@<uid>.service` +
    `is-active` check, starts the instance's units, sets `state: "active"` in `instances.json`, and
    regenerates `/etc/gatehouse/front.json` + `systemctl try-restart gatehouse-front.service`. If
    any step after enabling linger fails, disables linger and stops `user@<uid>.service` so
    `state: "stopped"` stays consistent across reboots (R4 Note 4).
- **`delete` cleanup (S10-C5 alpha, R1 Finding 10, R2 Finding 8, R3 Finding 2, R4 Finding 2 & Note 3):**
  - Acquires `/run/bailey-inst.lock` (unless called via the unlocked internal helper from `create`).
    Idempotent and safe on partial instances (tolerates missing account, missing drop-in, missing
    nft elements, or missing row).
  - `inst check [<u_id>]` flags any `bu-*` account in `/etc/passwd` without a row, any directory
    under `/var/lib/bailey/users/` without a row, and any row stuck in `creating` or `deleting`
    (R4 Finding 2 & Note 8).
  1. Mark the row **`state: "deleting"`** in `/etc/bailey/instances.json` (if present), regenerate
     `/etc/gatehouse/front.json` (from `state == "active"` rows only), and run
     `systemctl try-restart gatehouse-front.service`.
  2. `loginctl disable-linger bu-<8>`, `systemctl stop user@<uid>.service`,
     `systemctl kill --kill-who=all user-<uid>.slice`, wait and remove `/run/user/<uid>`.
  3. Remove `/etc/systemd/system/user@<uid>.service.d/` + `systemctl daemon-reload`.
  4. Remove elements from `bailey_uids` and `front_ports` (if `p_st` was allocated) +
     validate-and-rename `egress.bailey.nft`.
  5. Remove `/var/lib/bailey/users/bu-<8>` (`rm -rf`) **before** `userdel` (so a later UID/subuid
     reuse can never inherit leftover files; R4 Finding 2), then `userdel`, purge `^bu-<8>:` from
     `/etc/subuid` and `/etc/subgid`, and run `journalctl --rotate` + remove only exact user journal
     files (`user-<uid>.journal` and `user-<uid>@*.journal*` under `/var/log/journal/` and
     `/run/log/journal/`).
  6. Remove the row from `/etc/bailey/instances.json` **last**, only after steps 1–5 succeed.
- **Content intake (`st_add_content.sh` adapted in B2):** targets `/var/lib/bailey/library/<subdir>`
  with `root:root 0644` (dirs `0755`), `<sha256[0:16]>.<ext>`, symlink refusal, and `restorecon` to
  `container_ro_file_t`.
- **E-D4 hygiene in B3/B4 scripts (R1 Finding 10):** all check and isolation scripts print only HTTP
  status codes, byte sizes, timings, and hashes — never chat or card content. (The Royal chat adds
  Bailey's user data and journal paths to `AGENTS.md`'s E-D4 list at B5.)

---

## 6. Review Map

### Round 4 (Claude Opus D6 on 0.5 → 0.6, `docs/audits/g2_bailey_build_spec_r4_claude.md`)

| # | Severity | Finding | Where addressed in 0.6 |
|---|---|---|---|
| 1 | Should-fix | Automatic cleanup could delete a live user's data on repeated `create` | §5 `create` guard (exits before changing anything if any row/account/home exists; cleanup runs only if this invocation wrote `creating`; stuck `creating` cleared only by explicit `inst delete`) |
| 2 | Should-fix | `delete` drops row before home removal (`rm -rf`) and `userdel` | §1 & §5 `delete` (`state: "deleting"` first, `rm -rf` home before `userdel`, drop row last; `inst check` flags `deleting` rows and orphan homes) |
| 3 | Note | Root lock needed on `start`, `stop`, `delete`; avoid deadlock on `create` cleanup | §5 Locking (all mutating commands lock `/run/bailey-inst.lock`; `create` cleanup calls unlocked helper) |
| 4 | Note | `start` failure leaves linger on; must refuse `creating`/`deleting` | §5 `start` (refuses `creating`/`deleting`; disables linger and stops `user@<uid>` on failure) |
| 5 | Note | Stopped instances stayed in `front.json` | §5 `stop`/`start`/`create`/`delete` (upstreams from `active` rows only; regenerate + try-restart `front` on `stop`/`start`) |
| 6 | Note | Relay shutdown could truncate replies; define connection 33 | §3 Unit 5 (flush on normal proxy EOF, abort promptly on client disconnect/error, close connection 33+ immediately) |
| 7 | Note | Quadlet quoting for `POSTGRES_INITDB_ARGS` | §3 Unit 2 (quoted `Environment="POSTGRES_INITDB_ARGS=..."`, verified in B1) |
| 8 | Note | `inst check` needs whole-host scan without `<u_id>` | §5 Commands (`check [<u_id>]`) |

### Round 3 (Claude Opus D6 on 0.4 → 0.5, `docs/audits/g2_bailey_build_spec_r3_claude.md`)

| # | Severity | Finding | Where addressed in 0.5 |
|---|---|---|---|
| 1 | Should-fix | `pg_isready -h /run/bailey/pg` wrong path/container; timeout behavior | §3 Unit 2 (`ContainerName=bailey-postgres`), §5 step 7 (`podman exec bailey-postgres head -n1 /var/lib/postgresql/data/postmaster.pid` == `1` + `podman exec bailey-postgres pg_isready -h /var/run/postgresql -U postgres`, timeout aborts) |
| 2 | Should-fix | Failed `create` leaves untracked account + keep keys | §1 & §5 (`state: creating\|active\|stopped` written in step 1, `uid` in step 2, `active` in step 8; failure runs `delete` cleanup; `delete` handles partial instances; `inst check` flags orphan `bu-*` / stuck `creating`) |
| 3 | Note | Restart lists could revive stopped instances | §4 Restart Scope & §5 `stop`/`start` (starts only `state == "active"` rows) |
| 4 | Note | Wait for `user@<uid>.service` after `enable-linger` | §5 step 5 & `start` (blocking `systemctl start user@<uid>.service` + `is-active` check) |
| 5 | Note | `bailey-relay` behavioral rules & `HealthCmd=none` | §3 Unit 5 (`HealthCmd=none`, new UDS conn per client, `drain()` + `MAX_CONNS=32`, prompt peer close, zero traffic logging) |
| 6 | Note | Cgroup overhead headroom above container sums | §3 intro & §4 drop-in (`TasksMax=1152` for 128-PID headroom; memory caps tuned from B3) |
| 7 | Note | `HANDOFF.md` missing 0.4/0.5 entry, hash, and plan-update flag | Added to `castle/bailey/HANDOFF.md` |

### Round 2 (Claude Opus D6 on 0.3 → 0.4, `docs/audits/g2_bailey_build_spec_r2_claude.md`)

| # | Severity | Finding | Where addressed in 0.4 |
|---|---|---|---|
| 1 | Blocking | `SPM_PROFILE=tester` requires `SPM_UNIX_SOCKET` & `SPM_EVENT_LOG_NO_CREATE=1` | §3 Units 4–5 (`bailey-proxy` back on UDS + `SPM_EVENT_LOG_NO_CREATE=1`, pre-created `events.jsonl`, new minimal `bailey-relay` container `64m`, memory sum `8128m < 8G`, PID sum `1024`) |
| 2 | Should-fix | `CPUWeight=20` ineffective across cgroup subtrees | §4 drop-in (`CPUQuota=200%` on 32-thread Ryzen 9 3950X) |
| 3 | Should-fix | Seeding `settings.json` before ST first start defeats volume init | §2.3 & §3 Oneshot 2 (seed via one-off `--network=none` ST container as `10002:10002`, verify `_errors/`, `_css/`, ownership) |
| 4 | Should-fix | Postgres temporary init-server race; `spm init` exit check | §5 step 7 (wait for `postmaster.pid` == 1 **and** `pg_isready`, bounded 60 s; abort `create` on `spm init` failure) |
| 5 | Should-fix | Missing `[Service]`/`[Install]` lines; unsafe staging order; `stop` reboot behavior | §3 Units 1–6 (`Restart=on-failure`, `RestartSec=5`, `TimeoutStopSec`, `WantedBy=default.target`); §5 steps 5–7 & `stop`/`start` reboot semantics |
| 6 | Should-fix | `postgres-init-role.sh` mode `0644` causes sourcing instead of execution | §1 & §3 Unit 2 (installed mode **`0755`**) |
| 7 | Should-fix | Root `runuser` escapes `user@<uid>` cgroup & `%t` expansion | §3 Oneshot Helpers & §5 step 6 (`systemd-run --user --machine=bu-<8>@ --wait --pipe`, `/run/user/<uid>`) |
| 8 | Note | Journal glob `user-<uid>*.journal*` too broad | §5 `delete` step 5 (`journalctl --rotate`, exact `user-<uid>.journal` and `user-<uid>@*.journal*`) |
| 9 | Note | Patch prerequisites (`egress.bailey.nft`, `gh-front`, G1 anchor) | §4 Patch prerequisites |
| 10 | Note | Restore previous `egress.bailey.nft` if post-rename `nft -c` fails | §4 Safe Rewrite steps 1 & 4 |
| 11 | Note | `--spm-only` allocates/adds no `p_st` | §3 intro & §5 steps 1, 4, 7 |
| 12 | Note | Plan §4 line 179 (`IPAddressDeny=`) & Plan §3 (5-container topology) need Royal update | Flagged in `HANDOFF.md` for Royal chat (build chat does not edit Royalty's plan doc) |

### Round 1 (Claude D6 on 0.2 → 0.3, `docs/audits/g2_bailey_build_spec_0.2_review_claude.md`)

All 14 findings (blocking 1–4, should-fix 5–10, notes 11–14) remain resolved in 0.4.
