# Bailey Build Specification (Plan E7b Step G2)

Draft 0.2, 2026-12-30. Translates `docs/plans/drafts/13_plan_E7b_G2_bailey.md` (draft 0.4, especially
§8 "Open for the build chat's spec") and the Royal chat's answers in `castle/bailey/ANSWERS.md`
(Q1–Q8, including the owner's 2026-12-30 decisions) into concrete host paths, image specs, Quadlet
units, nftables rules, and `inst` lifecycle behavior.

---

## 1. Host Layout on AMDServer

| Path | Owner / Mode | SELinux type | Purpose |
|---|---|---|---|
| `/var/lib/bailey/imagestore/` | `root:root 0755` | `container_ro_file_t` (via `semanage fcontext -a -e /var/lib/containers/storage`) | Shared read-only Podman `additionalimagestores` populated with `force_mask = "shared"` |
| `/var/lib/bailey/library/` | `root:root 0755` (files `0644`) | `container_ro_file_t` | Single curated SillyTavern content library + `_uploads/` (empty dir, `0755`), mounted `:ro` (no `:z`/`:Z`) |
| `/var/lib/bailey/users/bu-<8>/` | `bu-<8>:bu-<8> 0700` | default home | Per-user home dir, Podman volumes, `~/.config/containers/` |
| `/usr/local/share/bailey/` | `root:root 0755` (files `0644`) | `container_ro_file_t` | Shared read-only templates/helpers (`postgres-init-role.sh`, default `config.yaml`) |
| `/usr/local/libexec/bailey/check-egress.sh` | `root:root 0755` | `bin_t` | Fail-closed `ExecStartPre=+` check for `user@<uid>.service` |
| `/usr/local/sbin/inst` | `root:root 0755` | `bin_t` | Root lifecycle CLI (`create`, `start`, `stop`, `delete`, `status`, `check`) |
| `/etc/bailey/instances.json` | `root:root 0644` | `etc_t` | Authoritative instance table (user id, slot, uid, `p_st`, `p_sp`, mode, created_at) |
| `/etc/nftables/egress.bailey.nft` | `root:root 0644` | `etc_t` | Generated `add element` lines for `bailey_uids` and `front_ports` (valid when empty) |
| `/var/log/bailey/inst.jsonl` | `root:root 0600` | `var_log_t` | Fixed-word enumerated lifecycle event log (numbers and fixed words only; Q7) |

---

## 2. Images (B0, Built on `aiserver`, Exported as OCI Archives)

All images are built or pulled on `aiserver`, exported as `oci-archive:` tarballs with SHA-256 hashes
recorded in `HANDOFF.md`, and loaded into `/var/lib/bailey/imagestore` on AMDServer with `Pull=never`.

1. **PostgreSQL + pgvector (`localhost/bailey-pgvector:pg16`):**
   - Pinned digest: `docker.io/pgvector/pgvector:pg16@sha256:1d533553fefe4f12e5d80c7b80622ba0c382abb5758856f52983d8789179f0fb`
   - Already cached on `aiserver`.
2. **SPM (`localhost/bailey-spm:v0.6.0`):**
   - Built strictly from `git archive` of tag `v0.6.0` (`6586fa94735f3649463eb731d346b53d6728919e`,
     Q1; `dev` stays out) using `config/Containerfile` (`python:3.13-slim@sha256:70729b46...`,
     `USER 10001:10001`, `pip install --require-hashes -r requirements.lock`).
3. **SillyTavern 1.20.2 (`localhost/bailey-st:1.20.2`):** (Q1)
   - Base: digest-pinned `docker.io/library/node:26-slim@sha256:<digest>` pulled on `aiserver` (E-D8),
     with the exact digest recorded in `HANDOFF.md` when B0 builds the image; strips `npm`, `npx`,
     and `corepack` in the final layer.
   - Dedicated unprivileged user: `USER 10002:10002` (`st`).
   - Code installed from the SHA-256-verified staged `SillyTavern-1.20.2-built-node26.tar.gz`
     (`b0dbb959...`, pure JS, zero native `.node`/`.so` binaries, includes `SPM-Chat-ID` from `6586fa94735f`).
   - `/app` owned `root:root`, read-only at runtime (`ReadOnly=true`).
   - Pre-creates `/var/lib/st/data` owned `10002:10002` (so Podman named volume initialization copies
     ownership) and pre-seeds `_errors/` and `_css/` out of `/app/public/error/` so
     `migratePublicOverrides()` does not trigger `EROFS` on `ReadOnly=true`.
   - Entrypoint: `["node", "server.js"]` with `NODE_ENV=production` and `/app/config.yaml` mounted `:ro`
     setting `listenAddress.ipv4: 127.0.0.1`, `port: 8001`, `dataRoot: /var/lib/st/data`,
     `whitelistMode: true`, `whitelist: ["127.0.0.1"]`, `enableForwardedWhitelist: false`,
     `enableUserAccounts: false`, `enableCorsProxy: false`, `skipContentCheck: true`.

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

Each user `u_<8>` gets Linux account `bu-<8>`, deterministic slot `N` (`1..MAX_INSTANCES`),
`subuid`/`subgid` range `300000 + (N-1)*65536 : 65536`, `p_st = 18000 + N`, `p_sp = 19000 + N`.

### Unit 1: `bailey.pod` (Pod for SillyTavern + SPM Proxy)
- `Network=pasta:--ipv4-only,--host-lo-to-ns-lo,--map-guest-addr,none,-T,127.0.0.1/8081,-T,127.0.0.1/8082`
  - `--host-lo-to-ns-lo` ensures host `127.0.0.1:<p_st>`/`<p_sp>` reach pod loopback `127.0.0.1`
    (required because ST and SPM bind `127.0.0.1`).
  - `DNS=none` and `PodmanArgs=--no-hosts` eliminate stray DNS/host lookups that would hit
    `bailey_uids`'s drop rule.
- `PublishPort=127.0.0.1:<p_st>:8001` (omitted in `--spm-only` mode).
- `PublishPort=127.0.0.1:<p_sp>:5050` (always published on host loopback and reserved in
  `/etc/bailey/instances.json`, but in G2 `<p_sp>` is **not** added to `front_ports` and
  `spm_upstreams` stays `{}` in `front.json` until G3; Q4).

### Unit 2: `bailey-postgres.container` (Outside Pod, `Network=none`)
- `Image=localhost/bailey-pgvector:pg16`, `Pull=never`, `Network=none`.
- `User=999:999`, `NoNewPrivileges=true`, `DropCapability=ALL`,
  `AddCapability=CHOWN DAC_OVERRIDE FOWNER SETGID SETUID`, `PidsLimit=256`,
  `PodmanArgs=--memory=2g --memory-swap=2g`.
- `[Service] ExecStartPre=/usr/bin/podman unshare sh -ceu 'mkdir -p %t/bailey/pg && chown 999:10001 %t/bailey/pg && chmod 0750 %t/bailey/pg'`
  (re-creates the tmpfs socket dir on every boot with container-mapped `999:10001` ownership).
- Volumes:
  - `bailey_pgdata:/var/lib/postgresql/data:Z`
  - `%t/bailey/pg:/var/run/postgresql:rw,z`
  - `/usr/local/share/bailey/postgres-init-role.sh:/docker-entrypoint-initdb.d/01-spm-role.sh:ro`
    (pre-labelled `container_ro_file_t`, **no `:z`**; copied from SPM repo at `v0.6.0` via
    `git show v0.6.0:config/postgres-init-role.sh` with source commit and SHA-256 recorded at the top
    of the copy in `castle/bailey/`, Q2).
- Secrets (`uid=999,gid=999,mode=0400`): `pg_admin`, `pg_spm` (fresh random per instance).

### Unit 3: `bailey-engine.container` (Outside Pod, `Network=none`)
- `Image=localhost/bailey-spm:v0.6.0`, `Pull=never`, `Network=none`, `Exec=python -m evennia_world.app`.
- `User=10001:10001`, `ReadOnly=true`, `NoNewPrivileges=true`, `DropCapability=ALL`, `PidsLimit=256`,
  `LogDriver=none`, `PodmanArgs=--memory=2g --memory-swap=2g`.
- `Tmpfs=/tmp:rw,noexec,nosuid,size=64m`, `Tmpfs=/app/run:rw,noexec,nosuid,size=8m,mode=1777`.
- `[Service] ExecStartPre=/usr/bin/podman unshare sh -ceu 'mkdir -p %t/bailey/engine && chown 10001:10001 %t/bailey/engine && chmod 0700 %t/bailey/engine'`.
- Volumes: `%t/bailey/engine:/run/bailey/engine:rw,z`, `%t/bailey/pg:/run/bailey/pg:ro,z`,
  `bailey_spm_logs:/app/logs:z` (shared with proxy).
- Secret (`uid=10001,gid=10001,mode=0400`): `pg_spm` (never `pg_admin`, never keep keys).

### Unit 4: `bailey-proxy.container` (Inside `bailey.pod`)
- `Pod=bailey.pod`, `Image=localhost/bailey-spm:v0.6.0`, `Pull=never`, `Exec=python -m proxy.main`.
- `User=10001:10001`, `ReadOnly=true`, `NoNewPrivileges=true`, `DropCapability=ALL`, `PidsLimit=256`,
  `LogDriver=none`, `PodmanArgs=--memory=2g --memory-swap=2g`.
- **Transport:** `SPM_UNIX_SOCKET` is **unset**; `SPM_HOST=127.0.0.1`, `SPM_PORT=5050` (reachable by
  SillyTavern inside the pod and by `front` via `<p_sp>`). Engine and Postgres remain on Unix sockets
  (`SPM_ENGINE_UNIX_SOCKET=/run/bailey/engine/engine.sock`, `POSTGRES_HOST=/run/bailey/pg`).
- **Tester profile & model env** (Q3): `SPM_PROFILE=tester`, `SPM_ADMIN_ENABLED=0`,
  `SPM_V1_CORS_ORIGINS=`, `SPM_REWRITE_LOCALHOST=0`, `SPM_LOCK_MODEL=1`,
  `SPM_DEFAULT_MODEL=gstories-chat`, `SPM_CONTEXT_WINDOW_OVERRIDE=262144`,
  `SPM_MAX_TOKENS_CAP=1024` (**owner decision**: trial users share GPUs with the household),
  `BACKEND_LLM_URL=http://127.0.0.1:8081/v1`, `EMBEDDING_URL=http://127.0.0.1:8082/v1`,
  `EMBEDDING_PROVIDER=openai_compat`, `EMBEDDING_MODEL=Qwen3-Embedding-0.6B`,
  `SPM_SHADOW_ENABLED=false`, `SPM_LOG_CONSOLE=0`, `SPM_CONTENT_LOG_LEVEL=WARNING`,
  `SPM_EVENT_LOG_PATH=/app/logs/events.jsonl`, `SPM_EVENT_HASH_SALT=<per-instance-random>`,
  `SPM_CONFIG_PATH=/app/state/config.local.json`.
- **Secrets (ONLY this container receives the keep keys, `uid=10001,gid=10001,mode=0400`):**
  `pg_spm`, `backend_key`, `embedding_key`, `admin_pw`.
- Volumes: `%t/bailey/engine:/run/bailey/engine:rw,z`, `%t/bailey/pg:/run/bailey/pg:ro,z`,
  `bailey_spm_state:/app/state:Z`, `bailey_spm_logs:/app/logs:z`.

### Unit 5: `bailey-st.container` (Inside `bailey.pod`, omitted for `--spm-only`)
- `Pod=bailey.pod`, `Image=localhost/bailey-st:1.20.2`, `Pull=never`.
- `User=10002:10002`, `ReadOnly=true`, `NoNewPrivileges=true`, `DropCapability=ALL`, `PidsLimit=256`,
  `PodmanArgs=--memory=2g --memory-swap=2g`, `Tmpfs=/tmp:rw,noexec,nosuid,size=64m`.
- **No secrets** (never mounts `backend_key`, `embedding_key`, `pg_spm`, or Unix socket dirs).
- Volumes:
  - `bailey_st_data:/var/lib/st/data:Z` (user's writable chats, settings, thumbnails, caches)
  - `/usr/local/share/bailey/st-config.yaml:/app/config.yaml:ro` (no `:z`)
  - `/var/lib/bailey/library/_uploads:/var/lib/st/data/_uploads:ro` (no `:z`)
  - The 20 top-level curated library `:ro` mounts under `/var/lib/st/data/default-user/` (covering all
    23 RO entries of `USER_DIRECTORY_TEMPLATE`; see `b0_st_1.20.2_audit.md` §4).

---

## 4. Network Walls (`egress.nft`) & Fail-Closed Guard

### `egress.nft` Additions (B1 Single Full Reload, Q5 & Q8)

B1 delivers **`castle/bailey/egress.bailey.nft`** (the persisted `add element` lines, valid when
empty) and a **patch against `amdserver/e8/h1/egress.nft`** (`castle/bailey/egress.nft.patch`) rather
than a full duplicate of `egress.nft`. The Royal chat applies the patch at deploy after G1's D2 lines
are in (rebasing if G1 lands first) and re-runs Gatehouse's `check-egress.sh`.

Inside `table inet egress`:
```nft
set bailey_uids { type uid; }
set front_ports { type inet_service; }
```
In `chain output`, section 2 (before `oifname "lo" accept`):
```nft
# gh-front: allowlist of active Bailey upstream ports, directly above G1's unconditional drop
meta skuid "gh-front" ip daddr 127.0.0.1 tcp dport @front_ports accept
meta skuid "gh-front" counter drop

# Bailey per-user accounts: keep's two IPv4 loopback ports only
meta skuid @bailey_uids ip daddr 127.0.0.1 tcp dport { 8081, 8082 } accept
meta skuid @bailey_uids counter drop
```
Single rule-level `meta skuid @bailey_uids counter drop` only (no per-user drop-counter set; Q8).
Gatehouse's `/etc/gatehouse/watcher.json` stays untouched; `/etc/nftables/egress.bailey.nft` goes
into H2's bucket P in B5 (Q8).

At the **very bottom of `egress.nft`, after the closing `}` of `table inet egress`**:
```nft
include "/etc/nftables/egress.bailey.nft"
```
`/etc/nftables/egress.bailey.nft` contains only `add element inet egress ...` lines (an empty file is
valid nftables syntax).

### Fail-Closed `user@<uid>.service.d/bailey.conf`
```ini
[Unit]
Requires=egress-rules.service
After=egress-rules.service

[Service]
ExecStartPre=+/usr/local/libexec/bailey/check-egress.sh %i
MemoryMax=8G
TasksMax=1024
```
`check-egress.sh <uid>` verifies both:
1. `nft get element inet egress bailey_uids "{ ${uid} }"` succeeds; and
2. `nft -nn list chain inet egress output` contains `meta skuid @bailey_uids counter ... drop`.

---

## 5. `inst` Lifecycle Script & Gatehouse Integration

- **Commands:** `create [--spm-only] <u_id>`, `start <u_id>`, `stop <u_id>`, `delete <u_id>`, `status`,
  `check <u_id>`.
- **Validation & limits (Q7):** `<u_id>` strictly matches `^u_[a-z0-9]{8}$`; unknown commands/flags
  refused and logged to `/var/log/bailey/inst.jsonl` (`root:root 0600`, numbers and fixed words only);
  cap **`MAX_INSTANCES=4`** (**owner decision**: AMDServer has 64 GB RAM; defined as a single
  constant so it can be raised after real use is measured); one instance per user; idempotent.
  Per-instance disk quota and per-instance storage encryption (`S11-R7`) are deferred to after the
  alpha.
- **`create` ordering (critical for fail-closed linger):**
  1. Acquire root lock (`/run/bailey-inst.lock`), validate id and cap, allocate deterministic slot `N`
     (recording both `p_st` and reserved `p_sp`; Q4).
  2. Create `bu-<8>` account (`--shell /sbin/nologin`, locked password) + deterministic `subuid`/`subgid`
     range + home dir (`0700`) + `~/.config/containers/storage.conf`.
  3. Install `/etc/systemd/system/user@<uid>.service.d/bailey.conf` + `systemctl daemon-reload`.
  4. `nft add element` to `bailey_uids` and add `p_st` (only; `p_sp` is not added until G3, Q4) to
     `front_ports`, then atomically rewrite `/etc/nftables/egress.bailey.nft`.
  5. Stage Quadlet units under `~/.config/containers/systemd/`, enable linger (`loginctl enable-linger`),
     create Podman secrets (`pg_admin`, `pg_spm`, `admin_pw`, and copies of the keep's `backend_key` /
     `embedding_key` read root-only from `/etc/gstories/keys/` without logging or env exposure).
  6. Start `bailey-postgres.service`, run oneshot `python -m spm init --existing --yes --no-setup`
     (`--network=none`), then start `bailey-engine`, `bailey-proxy`, and (unless `--spm-only`) `bailey-st`.
  7. Update `/etc/bailey/instances.json`, regenerate `user_upstreams` (keeping `spm_upstreams: {}` in
     G2; Q4) in `/etc/gatehouse/front.json` atomically (`root:root 0644` + `restorecon`), and run
     `systemctl try-restart gatehouse-front.service`.
- **`delete` cleanup (S10-C5 alpha):**
  1. `loginctl disable-linger bu-<8>`, `systemctl stop user@<uid>.service`,
     `systemctl kill --kill-who=all user-<uid>.slice`, wait and remove `/run/user/<uid>`.
  2. Remove `/etc/systemd/system/user@<uid>.service.d/` + `systemctl daemon-reload`.
  3. Remove elements from `bailey_uids` and `front_ports` + atomically rewrite `egress.bailey.nft`.
  4. Remove row from `/etc/bailey/instances.json`, regenerate `/etc/gatehouse/front.json`, and
     `systemctl try-restart gatehouse-front.service`.
  5. `userdel`, purge `^bu-<8>:` from `/etc/subuid` and `/etc/subgid`, and `rm -rf` `/var/lib/bailey/users/bu-<8>`.
- **Content intake (`st_add_content.sh` adapted in B2):** targets `/var/lib/bailey/library/<subdir>`
  with `root:root 0644` (dirs `0755`), `<sha256[0:16]>.<ext>`, symlink refusal, and `restorecon` to
  `container_ro_file_t`.

