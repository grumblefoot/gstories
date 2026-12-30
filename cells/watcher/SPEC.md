# Watcher cell spec (`gs-watch` / `gsmon`)

Version 0.3 (draft), 2026-12-29 (incorporates owner decisions on §8 items 1–6 and initial Carbon
pre-review fixes F1–F12, N1–N4). Needs formal D6 review (Claude, using
`.claude/agents/security-architect.md`) and the owner's go before any code is built. Format and
wording rules: `docs/specs/README.md`.

## 1. Purpose and boundary

The watcher is a deterministic, LLM-free basic cell (Seed 2a) that monitors AMDServer from aiserver,
and later monitors aiserver's own admin side. It has no model at runtime and no power to act on
AMDServer.

**What it does:**
- pulls a numbers-only status snapshot from AMDServer as `gsmon` every 15 minutes;
- validates the snapshot against a strict schema, size cap, freshness cap, thresholds, counter
  rules, and hash baselines (buckets P, U, and S);
- runs an on-host heat guard on AMDServer (independent of aiserver) that trips and stops the chat
  model if GPU thermals exceed limits;
- sends fixed-word alerts and one daily heartbeat to the owner's phone via self-hosted `ntfy`;
- writes the fixed-word state file that the steward cell (`gs-steward`) acts on
  (`cells/CONTRACT_state_file.md`), latching host-level triggers and Bucket-S stops until owner
  clear;
- exports a numbers-only copy of the latest status to a read-only folder for Royalty and other agent
  chats;
- watches aiserver's own admin-side files via root-computed digests;
- hosts the Gatehouse collector (`gatehouse.watcher_collector.WatcherCollector`) under `gs-watch`,
  supplying its transport through `gsmon`, its append-only mirror, its schedule, and its ntfy sink.

**Not its job:**
- acting on AMDServer (stopping/restarting units, closing the front door, running updates) — that is
  the steward cell (`cells/steward/`);
- the outside check of AMDServer port 8000 after closing the front door — waits for B1 step 2
  (aiserver per-account outbound firewall) and the owner's tailnet grant;
- reading any chat, character card, SPM log, Postgres chat content, unit description, process name,
  or raw journal line (E-D4) — counts of fixed patterns and digests only;
- modifying `gatehouse/src/` — any change needed there goes to the royal chat as a proposal.

**Discovery phase (pre-wipe, owner 2026-12-29):** The watcher starts on today's AMDServer over LAN
SSH before the 9a wipe. Every environmental finding (real sensor labels, idle counters, actual
status size, churning hash categories) is recorded in section 9 ("Found on the live box") and folded
into the spec, code, and E8 H4 rebuild recipe so 9a regrows the watcher from this repo alone.

## 2. Inherits

- `docs/specs/00_context.md` (mission, data rules, shared rules)
- `docs/specs/S5_host.md`
- Plan E revision 0.5 (`docs/plans/drafts/11_plan_E_rev_admin_seat.md`), sections 3, 5.2, 5.3, 5.8,
  5.9, 8, 9 (governs where newer than E8 or Seed)
- E8 rev 0.12 (`docs/plans/drafts/09_plan_E8_controls_v0.1.md`), H1, H2, H3
- Seed 0.8 (`docs/plans/drafts/nobility_seed.md`), sections 2a, 2d, 2e, 2f step 6, 4
- `cells/README.md` and `cells/CONTRACT_state_file.md` (draft v0.2)
- Gatehouse: `gatehouse/SPEC.md` (GH-R20, GH-R21, GH-R24), `gatehouse/CONTRACT.md` (section 7)

## 3. Assets, attackers, and trust boundary

**Protects:** `gsmon`'s SSH private key, ntfy publish and read tokens, hash baselines, the Gatehouse
append-only mirror, the watcher-to-steward state file, AMDServer GPU hardware (thermals), and the
owner's attention (anti-fatigue).

| Attacker | Reaches | Controls |
|---|---|---|
| Taken-over service account on AMDServer (`st`, `spm`, `llm`, `stfront`, `gh-home`, `gh-front`) | Its own files, logs, local sockets | Cannot write `/var/lib/gsmon/`, bucket P/U files, or `gsmon`'s key; text it writes is never read by watcher; `spm` user-bus query is time-bounded and clamped; bucket S changes stop only that service; outbound drops counted in `drop_service` |
| Compromised `osmon` (tricked agent or browser on aiserver) | `osmon`'s files, repo working tree, Royalty export folder | Cannot read `gs-watch`'s key, ntfy token, logs, or Gatehouse mirror; cannot write `state.json`, baselines, or watcher code (root-owned); self-watch drops privs to `osmon` with `O_NONBLOCK\|O_NOFOLLOW`; diagnostics input (if built) is isolated and fixed-word |
| Taken-over `gs-watch` on aiserver | `gsmon` read-only SSH, ntfy publish token, `state.json` | Cannot rewrite its own code or baselines (root-owned); cannot run shells or `sudo` on AMDServer; cannot clear unreviewed marks or trigger `gs-update`; worst case through `state.json` is closing front door, stopping/restarting a listed unit, or blocking updates (accepted, Seed 2f) |
| Hostile payload from AMDServer | `status.json`, `detail`, `gh-output.jsonl` | Hard byte caps, strict JSON schema (numbers/fixed words/64-hex only), `parse_record` chain verification, fixed error codes only (no raw exception strings); refusal is a latched host-level trigger |

**What H2 cannot see (explicit limit):** A root attacker on AMDServer can forge `status.json`, file
digests, and Gatehouse records. The watcher catches hardware faults, overheating, misconfigurations,
and taken-over service accounts, not a taken-over root. Off-host views (Tailscale admin console,
router connection table, missing daily heartbeat) and the 9a rebuild cover root compromise.

### Pre-wipe accepted gaps (closed before go-live)

| # | Gap on today's box | Closed by |
|---|---|---|
| 1 | No per-account network walls on aiserver (`osmon` and web cell can reach AMDServer:22 and Cockpit:9090; only `gsmon`'s unreadable key keeps agents out of `gsmon`) | B1 step 2 (aiserver per-account firewall) and Cockpit removal at 9a |
| 2 | Touchless `gsmon` key on aiserver (read-only; a hijacked `su` from `osmon` reaching root could read it) | Rev 0.5 section 4 switch (`pam_u2f`, `pam_wheel`, console-only admin) and W8 self-watch |
| 3 | No `gs-run`, manifest, or root-owned export yet (code installed via root route; owner checks hashes against the independent reviewer's output) | B1 steps 4–5 (`gs-run`, manifest, export) |
| 4 | Front-door closure confirmed over SSH only (no outside probe of AMDServer:8000) | B1 step 2 + owner's tailnet grant for `gs-watch` to AMDServer:8000 |

## 4. Requirements

### Accounts, code ownership, and isolation

- **W-R1 (Deterministic, root-owned code):** The watcher MUST run no AI model at runtime. All
  watcher executables and libraries MUST run from root-owned, non-cell-writable paths using pure
  Python standard library with `#!/usr/bin/python3 -sP` and `PYTHONDONTWRITEBYTECODE=1` (preventing
  `.pyc` churn in bucket P and preventing `PYTHONPATH` / user-site imports):
  - on aiserver: `/usr/local/lib/gs-watch/` (`root:root 0755`, files `0644`, entrypoints `0755`) as
    the interim path until B1 steps 4–5 replace it with the root-owned export;
  - on AMDServer: `/usr/local/bin/gsmon-dump`, `/usr/local/sbin/gsmon-status`,
    `/usr/local/sbin/gsmon-hash`, `/usr/local/sbin/gs-heat-guard`
    (`root:root 0755`, SELinux `bin_t`).
  Watcher code MUST NEVER execute from `gs-watch`'s home directory or `osmon`'s tree.

- **W-R2 (AMDServer `gsmon` account and SSH confinement):**
  - `gsmon` (UID 983, created in H1) MUST have no `sudo` entry, no `systemd-journal` group, and no
    outbound or loopback network access (H1 rule 2, jumping to `drop_other` in W6). It has no
    supplemental groups except a single owner-approved read-only group (`gh-watcher`, added at WG;
    see W-R18) for `/var/lib/gatehouse/watcher/output.jsonl`.
  - Its password hash field MUST be `*` (not `!!`, which blocks key logins on Fedora).
  - Both its login shell and `Match User gsmon` `ForceCommand` MUST be `/usr/local/bin/gsmon-dump`.
  - `/etc/ssh/sshd_config.d/20-gsmon.conf` (`root:root 0600`) MUST place global
    `AllowUsers gsmon@<aiserver>` (LAN address pre-wipe; tailnet addresses after 9b) **above**
    `Match User gsmon`, and MUST end with **`Match all`** (Fedora 45 includes `sshd_config.d/*.conf`
    at the top of `/etc/ssh/sshd_config`; omitting `Match all` traps subsequent drop-ins inside
    the `Match` block).
  - `Match User gsmon` MUST set `DisableForwarding yes`, `PermitTTY no`, `PermitUserRC no`,
    `AllowAgentForwarding no`, `AllowTcpForwarding no`, `AllowStreamLocalForwarding no`,
    `X11Forwarding no`, and `AuthorizedKeysFile /etc/ssh/authorized_keys/%u`.
  - `/etc/ssh/authorized_keys/gsmon` MUST be `root:gsmon 0640` (parent dir `root:root 0755`), with
    each key prefixed `restrict,from="<aiserver>"`.
  - Deploying `20-gsmon.conf` MUST use a 5-minute rollback timer and verify both
    `sshd -T -C user=gsmon,addr=<aiserver>` and `sshd -T -C user=amdserveradmin,addr=<aiserver>`
    plus a fresh admin SSH login before cancelling.

- **W-R3 (aiserver `gs-watch` account, keys, and directory layout):**
  - System account `gs-watch` (`--system --user-group --shell /usr/sbin/nologin`, no `sudo`, no
    `wheel`).
  - SSH key (`ed25519`, touchless) MUST be generated inside `gs-watch` by the root-route install
    script (`sudo -u gs-watch ssh-keygen ...`), stored at `/var/lib/gs-watch/ssh/id_ed25519`
    (`gs-watch:gs-watch 0600`, dir `0700`); only the `.pub` half leaves.
  - Known host key for AMDServer MUST be pinned in `/etc/gs-watch/known_hosts` (`root:gs-watch
    0640`).
  - Configuration (`/etc/gs-watch/config.json`) and hash baselines (`/var/lib/gs-watch/baselines/`)
    MUST be `root:gs-watch 0640` (directories `0750`) so `gs-watch` can read them and NEVER write
    them.
  - Internal state (including persistent trigger latches), 30-day status history, alert state, and
    the Gatehouse mirror MUST live under `/var/lib/gs-watch/data/` (`gs-watch:gs-watch 0700`).
  - `osmon` MUST NOT be able to read `/var/lib/gs-watch/` or `/etc/gs-watch/`, nor write
    `/var/lib/gs-cells/watcher-state/` or `/var/lib/gs-cells/export/`.

### AMDServer status writer and `gsmon-dump` (W1)

- **W-R4 (Root status writer):** A root systemd timer (`gsmon-status.timer`, every 5 minutes) MUST
  collect numbers-only status and atomically write `/var/lib/gsmon/status.json` (`root:gsmon 0640`,
  directory `/var/lib/gsmon/` `root:gsmon 0750`).
  - It MUST NOT read chats, cards, SPM logs, Postgres tables, unit descriptions, or raw journal
    lines (kernel error counts match fixed patterns only).
  - Querying `spm-postgres` (user Quadlet under untrusted service account `spm`, UID 986) MUST run
    under a hard **3-second timeout** with a sanitized environment and strict enum/int clamping; on
    timeout or unexpected output, emit `{"active": "failed", "sub": "unknown", "restarts": 0}` so a
    compromised `spm` user D-Bus socket cannot hang `gsmon-status` or poison `status.json` into a
    host-level `status_schema_invalid` trigger.
  - Missing `NRestarts` on `.timer` units defaults to `0`.

- **W-R5 (Exact `status.json` schema, version 1):** Strict JSON, max `16384` bytes, all top-level
  keys required, no unknown keys:
  - `schema_version`: integer `1`.
  - `generated_at`: UTC `YYYY-MM-DDThh:mm:ssZ`.
  - `boot_id`: UUID string from `/proc/sys/kernel/random/boot_id`.
  - `uptime_s`: non-negative integer.
  - `units`: object keyed by fixed unit names (`egress-rules`, `gpu-tune`, `llm-chat`, `llm-embed`,
    `spm-postgres`, `spm-engine`, `spm-proxy`, `sillytavern`, `stfront`, `tailscaled`, `chronyd`,
    `gs-heat-guard`, `gsmon-status.timer`, `gsmon-hash.timer`, and when Gatehouse is installed:
    `gatehouse-home`, `gatehouse-front`, `gatehouse-watcher`). Each value is `{ "active": <enum>,
    "sub": <enum>, "restarts": <int>=0 }` where `active` is one of systemd's fixed words
    (`"active"`, `"reloading"`, `"inactive"`, `"failed"`, `"activating"`, `"deactivating"`,
    `"maintenance"`, `"not-found"`) and `sub` is a fixed lowercase word matching
    `^[a-z0-9_-]{1,24}$`. Which units are required to be `"active"` is configured per increment in
    `/etc/gs-watch/config.json` (`required_units`) so unbuilt units (`gs-heat-guard`,
    `gsmon-hash.timer`, `gatehouse-*`) do not false-alert before their increment lands.
  - `gpus`: array of `0..4` objects (discovered by PCI vendor/device `0x1002:0x73bf`, sorted by
    2-hex bus id, e.g. `"0c"`, `"0f"`), each `{ "slot": <2-hex>, "edge_c": <int|null>,
    "junction_c": <int|null>, "mem_c": <int|null>, "power_w": <int|null>, "sclk_mhz": <int|null>,
    "mclk_mhz": <int|null>, "sensors_ok": <bool> }`. Allowing `0..4` prevents a dead/unprobed GPU
    from causing `status_schema_invalid`; `len(gpus) != 2` raises `gpu_count_mismatch` instead.
  - `cpu`: `{ "temp_c": <int|null>, "sensors_ok": <bool> }`.
  - `resources`: `{ "root_used_pct": <0..100>, "root_avail_mib": <int>, "models_used_pct":
    <0..100>, "mem_used_pct": <0..100>, "mem_avail_mib": <int>, "journal_mib": <int> }`.
  - `drops`: `{ "egress_rules_active": <bool>, "split_enabled": <bool>, "per_account": { "stfront":
    <int>, "st": <int>, "spm": <int>, "llm": <int>, "gsmon": <int>, "gsstew": <int>,
    "gh_home": <int>, "gh_front": <int>, "gh_watcher": <int> }, "drop_service": { "loopback":
    <int>, "tailnet": <int>, "lan_private": <int>, "public": <int> }, "drop_other": { "loopback":
    <int>, "tailnet": <int>, "lan_private": <int>, "public": <int> }, "kernel_ts_rs": <int>,
    "forward": <int> }`. (Before W6, `split_enabled` is `false` and split maps hold `0`; uncreated
    accounts hold `0`.)
  - `kernel_errors`: `{ "mce": <int>, "aer": <int>, "gpu_ring_timeout": <int>, "gpu_reset": <int> }`
    (current boot counts only).
  - `time_sync`: `{ "synced": <bool>, "offset_ms": <int|null> }`.
  - `tailscale`: `{ "online": <bool>, "key_expiry_disabled": <bool|null> }`.
  - `update`: `{ "unreviewed": <bool>, "last_run_at": <UTC|null>, "last_result": <enum|null>,
    "packages_count": <int>, "reboot_or_restart_waiting": <bool>, "needs_reboot": <bool>,
    "services_waiting_count": <int> }` (from `cells/CONTRACT_state_file.md` Interface 2; fails closed
    to `unreviewed: true, last_result: null` if `last-run.json` is malformed).
  - `heat_guard`: `{ "tripped": <bool>, "trip_reason": <"gpu_junction"|"gpu_mem"|null>,
    "trip_slot": <2-hex|null>, "trip_peak_c": <int|null>, "trip_at": <UTC|null>,
    "cpu_high_60s_at": <UTC|null> }`.
  - `hashes`: `{ "generated_at": <UTC|null>, "categories": { <fixed category name>: <64-hex> },
    "perm_checks_ok": <bool> }`. (`categories` is `{}` and `generated_at` is `null` before W4.)

- **W-R6 (`gsmon-dump` forced command):** `/usr/local/bin/gsmon-dump` MUST ignore `sys.argv`
  completely (OpenSSH executes `ForceCommand` as `<login_shell> -c "<ForceCommand>"`), suppress
  all tracebacks/stderr, and read ONLY `SSH_ORIGINAL_COMMAND`, matching it against an exact
  allowlist:
  1. `status` — emits up to `16385` bytes (`16384 + 1`) from `/var/lib/gsmon/status.json` so an
     oversize file deterministically triggers `status_oversize` on aiserver (`W-C4`) instead of
     looking like a silent transport error.
  2. `detail <category>` — where `<category>` is one of the exact fixed category names in W-R10 or
     `update_packages`; emits `/var/lib/gsmon/detail/<category>.txt` (hard cap `8388608` bytes /
     8 MiB for hash categories; `65536` bytes for `update_packages`).
  3. `gh-tail <from_seq>` (added in WG) — where `<from_seq>` matches `^[0-9]{1,9}$`, interpreted
     strictly as **1-based newline count to skip** (zero JSON parsing in `gsmon-dump`). Emits
     complete `\n`-terminated lines from `/var/lib/gatehouse/watcher/output.jsonl` up to `1000`
     lines and `1048576` bytes per call. If a line exceeds `4096` bytes (`MAX_LINE_BYTES`), emits
     its first `4097` bytes + `\n` and stops; if the file has fewer than `from_seq` lines (remote
     truncation), emits `TRUNCATED\n` so `WatcherCollector` deterministically raises
     `copy_tampered`.
  4. `diag <report_name>` (deferred — W9 not in current build) — if built later, fixed allowlist
     separate from `detail`, capped at `16384` bytes.
  Any other input MUST produce zero stdout/stderr bytes and exit non-zero. All files MUST be opened
  with `O_RDONLY | O_NOFOLLOW | O_NONBLOCK` and verified `S_ISREG`.

- **W-R7 (Disk and log caps on AMDServer):**
  - `/etc/systemd/journald.conf.d/50-gs-caps.conf` (in bucket P) MUST set `SystemMaxUse=2G` and
    `SystemKeepFree=10G`.
  - Any `logrotate` drop-ins under `/etc/logrotate.d/gs-*` MUST set `su spm spm` (and `su st st` if
    any file logs exist under `/var/lib/st/`) so root never races inside service-writable folders,
    and MUST prune by age/unrotated files without fighting SPM's own Python `RotatingFileHandler`.
  - Drop logging in `egress.nft` MUST remain rate-limited (`limit rate 6/minute`).

### Pull, validation, alerts, and heartbeat on aiserver (W2, W3)

- **W-R8 (15-minute pull, validation, freshness, counter rules, and retention):**
  - A systemd timer under `gs-watch` MUST pull `status` every 15 minutes (`ConnectTimeout=10`,
    `BatchMode=yes`, `IdentitiesOnly=yes`, `StrictHostKeyChecking=yes`, pinned `known_hosts`,
    `TimeoutStartSec=30s`).
  - The puller MUST abort and refuse any response over `16384` bytes or failing the strict W-R5
    schema (emitting fixed error codes only — never raw exception strings or offending tokens). A
    refusal MUST raise an alert (`status_oversize` or `status_schema_invalid`) and latch
    `front_door = "close"` in the state file (host-level trigger, Seed 2d).
  - **Freshness check (F4):** Reject any `status.json` where `now_utc - generated_at > 900` s
    (15 min) or `generated_at - now_utc > 60` s as `status_stale` (alerts immediately, blocks
    `update_gate`, and does NOT count as a fresh accepted pull).
  - **Missed pull:** If no fresh, valid `status.json` has been accepted in the last **60 minutes**,
    the watcher MUST raise `pull_missed`.
  - **Retention:** Retain 30 days of accepted snapshots under `/var/lib/gs-watch/data/history/` and
    prune older files daily.
  - **Counter rules:** Compare each counter with the previous accepted snapshot:
    - same `boot_id` and counter increased → raise that counter's alert (and if armed `drop_other`
      or `forward`, latch `front_door = "close"`);
    - same `boot_id` and counter decreased → raise `counter_reset_same_boot` (and if armed
      `drop_other` or `forward`, latch `front_door = "close"`);
    - new `boot_id` and counter > 0 → raise that counter's alert immediately (and if armed
      `drop_other` or `forward`, latch `front_door = "close"`).
  - **Thresholds:** Raise alerts on: any `required_units` entry not `active`; `len(gpus) != 2`
    (`gpu_count_mismatch`); `root_used_pct >= 85` or `models_used_pct >= 90` or `mem_used_pct >=
    90`; `sensors_ok == false`; `time_sync.synced == false` or `|offset_ms| > 1000`;
    `tailscale.online == false`; `kernel_errors` delta > 0; `heat_guard.tripped == true`;
    `heat_guard.cpu_high_60s_at` set/updated; `egress_rules_active == false`; (once W4 enabled)
    `hashes.generated_at` is `null` or `> 108000` s (30 h) old (`hashes_stale`);
    `hashes.perm_checks_ok == false` (latches `front_door = "close"`, `bucket_p_mismatch`).

- **W-R9 (ntfy, fixed-word alerts, de-duplication, and daily heartbeat):**
  - Self-hosted `ntfy` on aiserver runs under system account `ntfy` with
    `auth-default-access: deny-all`, `listen-http: "127.0.0.1:2586"`, `web-root: "disable"`,
    `enable-login: false`, `enable-signup: false`, `upstream-base-url: ""`, and
    `attachment-cache-dir: ""`.
  - Expose `<aiserver_tailnet_ip>:2586` exclusively via `systemd-socket-proxyd` (`FreeBind=yes`,
    forwarding to `127.0.0.1:2586`) so `ss -tlnp` binds ONLY `127.0.0.1:2586` and
    `<tailnet_ip>:2586`, and local publishing works even during `tailscaled` restarts. Opening
    `2586/tcp` on the `tailnet` firewalld zone and the phone tailnet grant are approved by the owner
    (2026-12-29) for W3.
  - Two tokens, never in git: publish token in `/etc/gs-watch/ntfy-pub.token` (`root:gs-watch 0440`)
    and read token on the owner's phone only.
  - Every alert MUST use fixed event codes and bounded numbers only (never free text, paths, or
    journal lines), e.g. `ALERT: bucket_p_mismatch cat=p_egress_files`, `ALERT: heat_trip
    reason=gpu_junction peak_c=102`, `ALERT: pull_missed age_min=60`.
  - **De-duplication and repeat rules:**
    - State/latched alerts: send once on transition to open; repeat every **1 hour** for latched
      host-level triggers and heat trip, or every **4 hours** for other alerts while still open;
      send `RESOLVED: <code>` once when cleared.
    - Counter-jump alerts (`drop_other`, `drop_service`, `forward`, `kernel_errors`): send once per
      pull cycle where delta > 0 (or non-zero after reboot).
  - **Daily heartbeat:** Once daily at **08:00 local time** (owner-approved, 2026-12-29), send one
    ntfy message: `HEARTBEAT: all_green last_pull_age_min=N` or `HEARTBEAT: alerts_open count=K
    codes=<comma-separated-fixed-codes>`.

### Hash categories, buckets P/U/S, update drift, and baseline refresh (W4)

- **W-R10 (Exhaustive hash partition — buckets P, U, S):** A daily root timer (`gsmon-hash.timer`,
  also triggered by `gs-update` after an install) hashes every path below. Every hashed path MUST
  belong to **exactly one** category and bucket (no overlap). Any path not explicitly listed in U or
  S defaults to **P**.
  - **Symlink-safe hashing & percent-encoding (F3):** `gsmon-hash` MUST NEVER follow symlinks
    (`lstat` / `follow_symlinks=False`). Regular files are hashed as
    `SHA256("REG\0<uid>:<gid>:<mode>\0" + content_sha256)`; symlinks are hashed by target as
    `SHA256("LNK\0" + readlink)` (so `/opt/spm/{logs,reports,state,run}` symlinks are verified as
    symlinks without ever touching `/var/lib/spm/`). Any byte in `<path>` outside
    `[A-Za-z0-9._/+:@~-]` (including `%`, spaces, and UTF-8 bytes such as Python 3.14's `bin/𝜋thon`)
    is percent-encoded (`%XX`, uppercase hex) before writing sorted `<64-hex>  <encoded_path>\n`
    lines to `/var/lib/gsmon/detail/<category>.txt` (`root:gsmon 0640`). The category digest in
    `status.json` is the SHA-256 of that file.

  | Bucket | Category | Paths covered | Mismatch action |
  |---|---|---|---|
  | **P** | `p_egress_files` | `/etc/nftables/egress.nft`, `/etc/nftables/egress.local.nft` | Latched host-level trigger (`bucket_p_mismatch`) |
  | **P** | `p_egress_live` | Normalized live `nft -s list table inet egress` (counters omitted, dynamic `set update_cg` elements stripped, static sets intact) | Latched host-level trigger (`live_rules_mismatch`) |
  | **P** | `p_gstories` | `/etc/gstories/` (incl. `stfront_allowlist.json`), `/etc/gatehouse/` (when present) | Latched host-level trigger |
  | **P** | `p_usr_local` | `/usr/local/bin/`, `/usr/local/sbin/` (incl. `stfront.py`, `gs-update`, `gsstew` wrappers, `st-lock-content.sh`), `/usr/local/lib/`, `/usr/local/lib64/` | Latched host-level trigger |
  | **P** | `p_spm_code` | `/opt/spm/` (installed code; symlinks hashed by target only, never followed) | Latched host-level trigger |
  | **P** | `p_st_code` | `/opt/sillytavern/` (installed code + server `config.yaml`; NEVER `/var/lib/st/data/`) | Latched host-level trigger |
  | **P** | `p_units` | Project units (`egress-rules`, `gpu-tune`, `llm-*`, `spm-*`, `sillytavern`, `stfront`, `gsmon-*`, `gs-heat-guard`, `h1-deadman`, `gatehouse-*`), their `<unit>.d/` drop-ins (incl. `tailscaled.service.d/`, `user@986.service.d/`), H1/H1a mask symlinks, `/etc/systemd/system/*.wants/<project unit>`, `/etc/systemd/journald.conf.d/50-gs-caps.conf` | Latched host-level trigger |
  | **P** | `p_net_dnf` | `/etc/NetworkManager/conf.d/9?-gs-*.conf`, `/etc/dnf/repos.override.d/`, `/etc/dnf/libdnf5.conf.d/50-gs-exclude.conf`, `/etc/dnf/versionlock.toml` | Latched host-level trigger |
  | **P** | `p_containers_cron` | `/etc/containers/systemd/` (root Quadlets), `/var/spool/cron/` | Latched host-level trigger |
  | **P** | `p_sudoers_d` | `/etc/sudoers.d/` (incl. `gsstew`'s file) | Latched host-level trigger |
  | **P** | `p_admin_auth` | `authorized_keys` of non-service accounts (`root`, `amdserveradmin`, `/etc/ssh/authorized_keys/gsmon`, `/etc/ssh/authorized_keys/gsstew`); root's and `amdserveradmin`'s user units | Latched host-level trigger |
  | **P** | `p_amdgpu_mod` | `/usr/lib/modules/*/updates/` (patched `amdgpu` module; canonical path on Fedora 45) | Latched host-level trigger |
  | **P** | `p_perms` | Deterministic digest of owner/group/mode checks on SillyTavern's read-only content folders and secret files (no contents read) | Latched host-level trigger |
  | **U** | `u_systemd` | Rest of `/etc/systemd/` (excluding `p_units`) | `update_drift` alert while `update.unreviewed == true`; latched host-level trigger (`bucket_u_mismatch_outside_update`) otherwise |
  | **U** | `u_net` | Rest of `/etc/NetworkManager/conf.d/`, `/etc/authselect/`, `/etc/nsswitch.conf` | Same as above |
  | **U** | `u_ssh_pam` | `/etc/ssh/` (excluding `authorized_keys/{gsmon,gsstew}`), `/etc/pam.d/` | Same as above |
  | **U** | `u_accounts_sudo` | `/etc/passwd`, `/etc/group`, `/etc/sudoers` (not `sudoers.d/`) | Same as above |
  | **U** | `u_cron` | `/etc/cron*` (excluding `/var/spool/cron/`) | Same as above |
  | **U** | `u_dnf_sysctl` | Rest of `/etc/dnf/`, `/etc/yum.repos.d/`, `/usr/share/dnf5/repos.d/`, `/etc/sysctl.d/` | Same as above |
  | **U** | `u_firewall` | `/etc/firewalld/`, normalized live `firewall-cmd --list-all-zones`, rest of `/etc/nftables/` | Same as above |
  | **S** | `s_st` | `st`'s `~/.config/systemd/user/`, `~/.config/containers/systemd/`, `~/.ssh/{authorized_keys,rc,config,environment}`, and explicit start files (`.bashrc`, `.bash_profile`, `.profile`, `.zshrc`, `.zshenv`, `.zprofile`, `.bash_logout`, `.pam_environment`) | Alert + latched `unit_actions["sillytavern"] = "stop"` (contained in place) |
  | **S** | `s_spm` | Same explicit paths for `spm` (incl. `spm-postgres` Quadlet; NEVER `.local/share/containers/`) | Alert + latched `"stop"` for `spm-proxy`, `spm-engine`, `spm-postgres` |
  | **S** | `s_llm` | Same explicit paths for `llm` | Alert + latched `"stop"` for `llm-chat`, `llm-embed` |
  | **S** | `s_stfront` | Same explicit paths for `stfront` | Alert + latched `"stop"` for `stfront` |

  Chats, cards, `/var/lib/st/data/`, `/var/lib/spm/logs/`, `/var/lib/spm/.local/share/containers/`,
  and Postgres data MUST NEVER be hashed.

- **W-R11 (Owner-only `detail` pull and baseline refresh):**
  - `detail <category>` MUST NEVER be pulled by the 15-minute job and MUST NEVER be exposed to an
    agent.
  - The owner's helper validates every line against
    `^[0-9a-f]{64}  /(?:[A-Za-z0-9._/+:@~-]|%[0-9A-F]{2})+$` (rejecting `..` path segments both raw
    and `%`-decoded) for hash categories, or `^[A-Za-z0-9._+:~-]{1,128}$` for `update_packages`,
    under the W-R6 byte caps.
  - Baseline refresh MUST follow `cells/CONTRACT_state_file.md` Interface 3: verify
    `hashes.generated_at >= unreviewed.installed_at`, write the new baseline to
    `/var/lib/gs-watch/baselines/amdserver.json` (`root:gs-watch 0640`), and ONLY THEN remove
    `/var/lib/gs-update/unreviewed` and `/var/lib/gs-steward/unreviewed`.

### Heat guard on AMDServer (W5)

- **W-R12 (Standalone heat guard):**
  - Runs as its own root service `gs-heat-guard.service` on AMDServer, sampling every **5 seconds**
    (independent of aiserver and the 5-minute status timer).
  - Resolves sensors by sysfs `temp*_label` (`junction`, `mem` on each `amdgpu` hwmon; `Tdie` if
    present else `Tctl` on `k10temp`), NEVER by hardcoded `hwmonN` numbers, comparing raw
    millidegrees (`> 100_000` / `> 90_000`). A missing expected sensor sets `sensors_ok = false` in
    status and raises an alert.
  - **Decided (owner, 2026-12-29; subject to tuning after real load-test sensor logs):**
    - GPU `junction` > **100 °C** (`100_000` m°C) or GPU `mem` > **100 °C** (`100_000` m°C) for 60
      consecutive seconds (12 samples) MUST:
      1. atomically write `/var/lib/gsmon/heat-trip` (`root:gsmon 0640`, JSON with `reason`, `slot`,
         `peak_c`, `tripped_at`);
      2. THEN stop `llm-chat@*.service`.
    - CPU > **90 °C** (`90_000` m°C) for 60 s atomically writes `cpu_high_60s_at` for `status.json`
      (alert only, no stop).
  - `llm-chat@.service` MUST get `/etc/systemd/system/llm-chat@.service.d/10-heat-guard.conf` with
    `AssertPathExists=!/var/lib/gsmon/heat-trip` so it stays stopped across reboots and fails
    visibly; `llm-switch.sh` MUST check `/var/lib/gsmon/heat-trip` **at the very top** (before
    stopping existing units) and print why. Only the owner removes `/var/lib/gsmon/heat-trip`.

### Named drop counters and arming week (W6)

- **W-R13 (Two-way split drop counters in `egress.nft`):**
  - Use **named `counter` objects** in `table inet egress` so `gsmon-status` reads them via
    `nft -j list counters table inet egress`.
  - Per-account drops in H1 rule 2 increment their named per-account counter, then `goto
    drop_service` (`st`, `spm`, `llm`, `stfront`, future Bailey users) or `goto drop_other`
    (`gsmon`, `gsstew`, and once G1 lands: `gh-watcher` → `drop_other`; `gh-home`/`gh-front` →
    `drop_service` unless owner specifies `drop_other`).
  - Kernel IPv6 router solicitations on `tailscale0` (`oifname "tailscale0" icmpv6 type
    nd-router-solicit ip6 daddr ff02::2 ip6 hoplimit 255`) increment named counter `kernel_ts_rs`
    and drop silently (never alert).
  - Everything else falls through unconditionally to `goto drop_other` (no `skuid != {...}` match).
  - **Standalone rate-limited logging (F2):** Inside both `drop_service` and `drop_other`, place
    `limit rate 6/minute log prefix "<chain> " level info` as a **standalone non-verdict rule** at
    the top of the chain, followed by unconditional `counter name "<name>" drop` rules in strict
    order:
    1. `oifname "lo"` → `loopback`;
    2. `ip daddr 100.64.0.0/10` / `ip6 daddr fd7a:115c:a1e0::/48` → `tailnet`;
    3. `ip daddr @nonpublic4` / `ip6 daddr @nonpublic6` → `lan_private`;
    4. unconditional final rule → `public` (guarantees no packet ever returns to `policy accept`).
  - `forward` chain uses a named `forward` counter reported in `status.json`.
  - Deploying W6's `egress.nft` MUST use H1's 5-minute `h1-deadman` rollback switch in a quiet
    household window (`systemctl restart egress-rules` restarts the chat stack).

- **W-R14 (Idle-counter arming week):** For 7 days after W6 deploys, `drop_other` and `forward`
  counter rises MUST alert only (NOT latch `front_door = "close"`). After the owner reviews the
  7-day idle record and fixes or documents any benign baseline traffic, the owner enables
  `counter_triggers_armed: true` in `/etc/gs-watch/config.json` (`root:gs-watch 0640`). Once armed,
  any unexplained `drop_other` or `forward` rise (or same-boot decrease) latches
  `front_door = "close"`; `drop_service` rises alert only (contained in place).

### State file, Royalty export, and aiserver self-watch (W7, W8)

- **W-R15 (State file, latches, `unit_actions` precedence, and Royalty export):**
  - After every pull cycle (including failed SSH or stale pulls), `gs-watch` atomically writes
    `/var/lib/gs-cells/watcher-state/state.json` (`gs-watch:gs-steward 0640`) per the frozen
    `cells/CONTRACT_state_file.md`, enforcing:
    1. **Host-level trigger latch:** any armed host-level trigger latches `front_door = "close"` in
       `/var/lib/gs-watch/data/latches.json` until cleared by an owner-only root-route command.
    2. **Bucket-S stop latch:** Bucket-S mismatches latch `unit_actions[u] = "stop"` until cleared
       by baseline refresh or owner-only unlatch.
    3. **`unit_actions` precedence:** zero `"restart"` actions while `front_door == "close"` or on a
       failed/stale pull; `"stop"` overrides `"restart"`; zero `"restart"` for `"llm-chat"` while
       `heat_guard.tripped == true`; otherwise emit `"restart"` for any of the 7 listed stack units
       whose `active != "active"` on a fresh, valid pull.
  - `gs-watch` atomically writes a numbers-only copy of the latest validated status + open fixed
    alert codes (never raw exception strings) to `/var/lib/gs-cells/export/latest_status.json`
    (`gs-watch:gs-watch 0644`, directory `gs-watch:gs-watch 0755`), readable by `osmon`, writable
    only by `gs-watch`.

- **W-R16 (aiserver self-watch):**
  - A daily root timer on aiserver at **04:00 local time** (owner-approved, 2026-12-29) hashes the
    watched paths and atomically writes `{ "version": 1, "generated_at": "<UTC>", "categories": {
    <name>: <64-hex> } }` to `/var/lib/gs-watch/aiserver-digests.json` (`root:gs-watch 0640`).
    `gs-watch` NEVER reads the underlying files (so ntfy config/tokens and `/etc/sudoers` stay
    unreadable to `gs-watch`).
  - **Safe traversal of `osmon`-writable paths (F6):** Any path under `~osmon` MUST be hashed after
    dropping privileges to `osmon` (`runuser -u osmon` / `seteuid`) with `O_NONBLOCK | O_NOFOLLOW`,
    `S_ISREG` (symlinks hashed by target), a `10 MiB` per-file cap, and a hard timeout, using an
    explicit fixed list of repo paths (never a recursive search of `~osmon`).
  - Watched paths:
    - **Decided:** the owner's manifest files (once B1 step 4 exists); `osmon`'s shell start files
      (`~/.bashrc`, `~/.bashrc.d/`, `~/.bash_profile`, `~/.profile`, `~/.zshrc`), `~osmon/bin/`,
      `~osmon/.local/bin/`, `~osmon/.ssh/{config,authorized_keys}`, and `~osmonadmin/.ssh/`; fixed
      list of repos' `.git/hooks/` and `.claude/` (plus `/etc/claude-code/`); `/etc/ssh/`,
      `/etc/sudoers`, `/etc/sudoers.d/`, ntfy's config (`/etc/ntfy/server.yml`); polkit rules
      (`/etc/polkit-1/`, `/usr/share/polkit-1/rules.d/`, `/etc/pam.d/polkit-1`) and `/etc/group`
      (incl. `empower`, `wheel`); `/etc/udev/rules.d/`, `/usr/lib/udev/rules.d/`, and the digest of
      `getfacl -p /dev/uinput`.
    - **Owner-approved additions (2026-12-29):** `/usr/local/lib/gs-watch/`,
      `/usr/local/lib/gs-steward/`, `/etc/systemd/system/gs-*.{service,timer}`, and
      `/etc/pam.d/{su,sddm,sudo}`.
  - `gs-watch` alerts `aiserver_selfwatch_stale` if `generated_at` is `> 108000` s (30 h) old, and
    compares digests against `/var/lib/gs-watch/baselines/aiserver.json` (`root:gs-watch 0640`,
    owner-refreshed via root route), sending `ALERT: aiserver_selfwatch_mismatch cat=<name>` on any
    mismatch.

### Optional diagnostics (W9 — deferred)

- **W-R17 (Read-only named diagnostics — deferred, owner 2026-12-29):** Not built in this cycle;
  revisited in a later build if `/var/lib/gs-cells/export/latest_status.json` proves insufficient.
  If built later, it MUST obey Plan E rev 0.5 section 3 conditions 1–4:
  - `osmon`'s sole input to the watcher: `/var/lib/gs-cells/diag-req/request.json` inside
    `/var/lib/gs-cells/diag-req/` (`gs-watch:gsdiag 2770`, dedicated group `gsdiag` containing only
    `gs-watch` and `osmon`, `request.json` `0640`), completely separate from `watcher-state/`.
    Opened with `O_RDONLY | O_NOFOLLOW | O_NONBLOCK`, verified `S_ISREG` and `st_nlink == 1`, max
    `256` bytes, strict JSON `{"report": "<name>"}`, and unlinked immediately after reading.
  - Fixed allowlist (separate from `detail`): `"unit_states"`, `"gpu_detail"`, `"drop_summary"`,
    `"kernel_error_counts"`.
  - Cooldown: `300` s per report name; global limit: `12` requests/hour.
  - Pre-written by root timers on AMDServer into `/var/lib/gsmon/diag/` (`gsmon` gets no new
    rights); validated on aiserver against strict schema + `16384` byte cap; written to
    `/var/lib/gs-cells/export/diag/<name>.json` (`0644`); excluded from alert baselines.

### Gatehouse collector inside the watcher (WG)

- **W-R18 (Gatehouse collector integration):**
  - Runs `gatehouse.watcher_collector.WatcherCollector` unmodified (imported from root-owned
    `/usr/local/lib/gatehouse` on aiserver; watcher chat MUST NOT edit `gatehouse/src/`) under
    `gs-watch`.
  - **AMDServer handoff (owner decision, 2026-12-29 — revisit later if needed):** Add `gsmon` to
    the read-only `gh-watcher` group so `gsmon-dump`'s `gh-tail` reads
    `/var/lib/gatehouse/watcher/output.jsonl` (`gh-watcher:gh-watcher 0640` inside `0750` folder;
    `state.json` stays `0600`, unreadable to `gsmon`) directly, without a separate sync daemon.
    *Noted exception:* this bends the "no extra groups for `gsmon`" pattern for simplicity; if
    stricter separation is ever wanted, replace with a root `systemd.path` append-sync into
    `/var/lib/gsmon/gh-output.jsonl`.
  - **Schedule & liveness (F5):** Runs in a persistent daemon (`gs-watch-gh.service`, 60 s sleep
    loop, keeping `WatcherCollector`'s monotonic `_last_heard` clock alive) calling `pull_once()`
    followed by `check_liveness()` every **60 seconds**, plus `check_prefix()` once daily
    (paginating from `gh-tail 0`).
  - **Transport (`pull(from_seq)`):** Calls `ssh gsmon@<amdserver> "gh-tail <from_seq>"` with the
    W-R6 line/byte caps (`1000` lines, `1048576` bytes per pull). Enforces the same `1048576` byte
    cap on aiserver before passing lines to `WatcherCollector.pull_once()`.
  - **Storage:** Append-only mirror at `/var/lib/gs-watch/data/gatehouse/mirror.jsonl` and state at
    `/var/lib/gs-watch/data/gatehouse/collector_state.json` (`gs-watch:gs-watch 0600`, dir `0700`).
  - **ntfy sink and ordering:** `WatcherCollector` already delivers `single` before `summed`. The
    sink formats fixed-word messages only (using `event` and validated fields per GH-R21; handling
    synthetic `copy_tampered` / `watcher_stopped` dicts that have no `seq` key):
    - `single` channel (incl. `copy_tampered` and `watcher_stopped`) → high-priority ntfy message
      prefixed `GH-SINGLE:`;
    - `summed` channel (`burst_summary`) → normal-priority ntfy message prefixed `GH-SUMMED:`.
    Gatehouse's `delivered` byte-offset cursor is independent of H2's alert de-duplication table so
    neither can suppress the other.

## 5. Checks

| ID | Proves | What must be observed |
|---|---|---|
| W-C1 | W-R8, W-R9 | Each threshold (unit down, `gpu_count_mismatch`, disk/mem, time offset, tailscale offline, kernel error, `cpu_high_60s_at`, `status_stale`, `hashes_stale`) fires on a synthetic test value and reaches the owner's phone via ntfy with fixed words only. |
| W-C2 | W-R10, W-R13, W-R15 | Stopping a unit, raising a drop counter (`drop_service`, `drop_other`, `forward`, verifying >6 pkt/min still drops in `egress.nft`), changing a hashed file in P, U (during and outside an update window), and S, and changing a live egress rule each produce the exact expected alert and latched state-file word; a subsequent clean pull does NOT unlatch `front_door = "close"` or emit `"restart"` for `stfront`. |
| W-C3 | W-R8 | Stopping the pull (or freezing `status.json` `generated_at`) for 60 minutes raises `pull_missed`. |
| W-C4 | W-R6, W-R8 | An oversize (>16 KB) or malformed `status.json` is refused with a fixed-code alert (no raw exception text) and latches `front_door = "close"`; a hung/garbage `spm` user D-Bus clamps cleanly to `spm-postgres` `failed` without poisoning `status.json`. |
| W-C5 | W-R2, W-R6 | `sshd -T -C user=gsmon,addr=<aiserver>` and `user=amdserveradmin,addr=<aiserver>` both show expected settings (`Match all` intact); `gsmon` from any other address is refused; `ssh gsmon@ 'id'`, shell, TCP/streamlocal forward, and unknown commands return 0 bytes and non-zero exit; `gsmon` has no `sudo`, no `systemd-journal`, and zero outbound/loopback access. |
| W-C6 | W-R12 | With a lowered test limit, `gs-heat-guard` writes `/var/lib/gsmon/heat-trip` first, then stops `llm-chat@*.service`; the unit stays stopped after a reboot (`AssertPathExists=!`); `llm-switch.sh` refuses at the top and reports the trip until the owner removes the trip file; `state.json` does NOT emit `"restart"` for `llm-chat` while tripped; a missing sensor raises an alert. |
| W-C7 | W-R8 | A reboot with non-zero drops immediately after raises an alert; a counter decreasing with the same `boot_id` raises `counter_reset_same_boot` (and latches `front_door = "close"` when armed). |
| W-C8 | W-R9 | ntfy refuses reads and publishes without valid tokens (`401`/`403`); web UI disabled; `ss -tlnp` shows listening sockets ONLY on `127.0.0.1:2586` and `<tailnet_ip>:2586`. |
| W-C9 | W-R1, W-R3, W-R15 | As `osmon`: reading `gs-watch`'s key, ntfy token, logs, mirror, or state fails; writing `/var/lib/gs-cells/watcher-state/state.json` or `/var/lib/gs-cells/export/` fails; reading `/var/lib/gs-cells/export/latest_status.json` succeeds. As `gs-watch`: writing `/usr/local/lib/gs-watch/`, `/etc/gs-watch/`, or `/var/lib/gs-watch/baselines/` fails. |
| W-C10 | W-R7, W-R8 | A week of status snapshots stays under a few MB; journald caps and `su`-scoped logrotate configs pass `logrotate --debug` without errors. |
| W-C11 | W-R11 | Owner's baseline refresh verifies `hashes.generated_at >= unreviewed.installed_at` and writes the new baseline before removing both unreviewed marks; neither `gs-watch` nor `gs-steward` can run it; `detail` handles `%`-encoded paths (e.g. `bin/𝜋thon`) and rejects malformed lines or raw/decoded `..` paths. |
| W-C12 | W-R16 | Modifying a watched aiserver path (incl. `~/.local/bin`, `~/.bashrc.d`, `~/.ssh/config`) raises `aiserver_selfwatch_mismatch`; a planted FIFO in `~osmon` does not hang self-watch; `gs-watch` cannot read `/etc/ntfy/server.yml` or `/etc/sudoers`. |
| W-C13 | W-R18 | `gh-tail` rejects non-digits, enforces line/byte caps, and signals truncation/overlong lines; tampering or truncation raises `GH-SINGLE: event=copy_tampered`; stopping Gatehouse watcher for >180 s raises `GH-SINGLE: event=watcher_stopped`; `single` alerts are not delayed by `summed` bursts. |
| W-C14 | W-R17 | (If W9 built) Unknown report names, symlinks, hardlinks (`st_nlink > 1`), oversize requests, and rate-limit excess are refused; `detail <category>` is unreachable via diagnostics. |

## 6. Interfaces

- **Watcher → Steward:** `/var/lib/gs-cells/watcher-state/state.json` (`cells/CONTRACT_state_file.md`, Interface 1).
- **Steward S1 (`gs-update`) → Watcher:** `/var/lib/gs-update/{unreviewed,last-run.json}` (`cells/CONTRACT_state_file.md`, Interface 2).
- **Owner → Watcher & Steward:** Owner's baseline refresh (`cells/CONTRACT_state_file.md`, Interface 3).
- **Watcher → Royalty / Agents:** `/var/lib/gs-cells/export/latest_status.json` (read-only numbers and fixed alert codes).
- **Gatehouse (`gh-watcher`) → Watcher:** `/var/lib/gatehouse/watcher/output.jsonl` (`0640`, `gh-watcher` group) → `gh-tail` → `WatcherCollector`.

## 7. Increments (each needs D6 review and owner's go)

| # | Increment | Where | Deployed by | Depends on |
|---|---|---|---|---|
| W1 | Status writer (`gsmon-status.timer`), `gsmon-dump`, `20-gsmon.conf` (`Match all`), root-owned `authorized_keys`, journald caps, `su`-scoped logrotate (optional `w2_install.sh prep-key` first so key installs in one Titan window) | AMDServer | Royal chat (Titan window) | — |
| W2 | `gs-watch` account, key made inside it, 15-minute pull job, 16 KB cap, freshness & strict schema check, 30-day history, missed-pull alert (logged until W3) | aiserver | Owner (root route) | W1 |
| W3 | Self-hosted `ntfy` (`127.0.0.1:2586` + `systemd-socket-proxyd` on tailnet), fixed-word alerts, de-dup/repeat rules, daily heartbeat | aiserver | Owner (after port & grant OK) | W2 |
| W4 | Daily hash timer (`gsmon-hash.timer`, symlink-safe + `%`-encoded), buckets P/U/S (incl. `gsstew` paths), baselines, update-drift rule, owner-only `detail` pull, owner's baseline refresh | Both | Both | W3, Steward S1 |
| W5 | `gs-heat-guard.service`, `AssertPathExists=!` trip file on `llm-chat@.service`, `llm-switch.sh` top-of-script check | AMDServer | Royal chat | W1 |
| W6 | Named drop counters (`drop_service` / `drop_other`, standalone rate-limited log rule, destination classes, `kernel_ts_rs`, `gsmon`/`gsstew` → `drop_other`), 7-day idle-counter arming week | AMDServer (`egress.nft`, bucket P) | Royal chat (coordinate `gsstew` UID with S2) | W3 |
| W7 | State file writer (with latches + precedence) for steward; Royalty read-only export folder | aiserver | Owner | W3, frozen `CONTRACT_state_file.md` |
| W8 | aiserver self-watch root timer (priv-dropped for `~osmon`) + digest comparison | aiserver | Owner | W3 |
| W9 | *(Deferred, owner 2026-12-29)* Read-only named diagnostics | Both | Both | W7 |
| WG | Gatehouse collector: `gsmon` in `gh-watcher` read-only group + `gh-tail` in `gsmon-dump`, persistent 60 s `WatcherCollector` daemon under `gs-watch`, daily `check_prefix()`, ntfy sink | Both | Royal chat + Owner | W3, Gatehouse G1 |

## 8. Owner decisions (2026-12-29) and remaining open items

**Decided (owner, 2026-12-29):**
1. **More heat limits (Settle #3):** Approved — GPU `mem` > 100 °C for 60 s stops
   `llm-chat@*.service` (same as `junction`), and CPU > 90 °C for 60 s raises an alert only. Note:
   thresholds may be modified once real sensor data/logs under load are collected in discovery.
2. **ntfy port and phone tailnet grant (Settle #4):** Approved — TCP port `2586` on aiserver's
   `tailnet` zone and a tailnet grant from the owner's phone to aiserver:2586 at W3.
3. **Diagnostics option W9 (Settle #5):** Deferred — follow up in a later build if needed.
4. **Daily heartbeat time (Settle #7):** Approved — `08:00` local time.
5. **Gatehouse output handoff on AMDServer (Settle #11):** Approved simpler option for now — add
   `gsmon` to read-only group `gh-watcher` for `/var/lib/gatehouse/watcher/output.jsonl` (`0640`;
   `state.json` stays `0600`). Noted so it can be revisited later and replaced with root
   append-sync if desired.
6. **aiserver self-watch additions and schedule (Settle #9):** Approved — daily at `04:00` local
   time, including `/usr/local/lib/gs-{watch,steward}/`, `/etc/systemd/system/gs-*.{service,timer}`,
   `/etc/pam.d/{su,sddm,sudo}`, `~osmon/.local/bin/`, `~/.bashrc.d/`, `~/.ssh/config`, and
   `~osmonadmin/.ssh/`.

**Still open:**
1. **Contract freeze:** After the steward chat reviews `cells/CONTRACT_state_file.md` and D6 review
   passes, freeze it as v1.0 before W7 or S4 code is built.
2. **Gatehouse drop bucket (WG / G1):** When Gatehouse deploys on AMDServer, confirm whether
   `gh-home` and `gh-front` outbound drops count in `drop_service` (default in W-R13) or
   `drop_other` (`gh-watcher` goes to `drop_other`).

## 9. Found on the live box (DNA discovery log)

Record dated environmental findings here during pre-wipe discovery (W1–W8) so 9a regrows the watcher
from this repo alone:

- *(None yet — nothing built.)*

## 10. Changelog

- `0.3` (2026-12-29): Recorded owner decisions on §8 items 1–6 (heat limits approved with load-test
  tuning note; ntfy port 2586 + phone grant approved; W9 diagnostics deferred; 08:00 heartbeat
  approved; WG uses simpler read-only `gh-watcher` group for `output.jsonl` with revisit note;
  04:00 aiserver self-watch and extra paths approved). Ready for formal D6 review.
- `0.2` (2026-12-29): Folded in initial Carbon pre-review findings (F1–F12, N1–N4): latched
  host-level triggers and Bucket-S stops + `unit_actions` precedence; standalone rate-limited
  logging and named counters in W6 `egress.nft`; symlink-safe hashing, `%`-encoded `detail` paths,
  split `p_spm_code`/`p_st_code` and `p_egress_files`/`p_egress_live`, Fedora 45 paths, 8 MiB
  `detail` cap, and post-update `gsmon-hash` sync; `spm-postgres` 3 s timeout/clamping and
  `status_stale`/`hashes_stale`/`aiserver_selfwatch_stale` checks; line-skip `gh-tail`, `\n`-aligned
  `gsmon-gh-sync`, persistent 60 s `WatcherCollector` daemon + daily `check_prefix()`; priv-dropped
  self-watch + `~/.local/bin`/`~/.bashrc.d`/`~/.ssh/config`; `Match all` in `20-gsmon.conf`;
  `systemd-socket-proxyd` for `ntfy` tailnet bind; `su`-scoped `logrotate`; `gsdiag` group for W9.
- `0.1` (2026-12-29): Initial draft of `cells/watcher/SPEC.md` and `cells/CONTRACT_state_file.md`
  for review and owner decisions.
