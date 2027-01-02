# Watcher cell spec (`gs-watch` / `gsmon`)

Version 0.16 (draft — W2.1 SELinux executable layout + WA access & activity monitoring spec),
2027-01-01 (moves aiserver W2 executables to `/usr/local/sbin/` (`bin_t`) while keeping shared
modules in `/usr/local/lib/gs-watch/` (`0644`), records the 2027-01-01 W2 first-try SELinux
rollback in §9; retains Increment WA `W-R20` / `W-C16` from v0.15). Format and wording rules:
`docs/specs/README.md`.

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
  (`nobility/CONTRACT_state_file.md`), latching host-level triggers and Bucket-S stops until owner
  clear (Interface 4);
- exports a numbers-only copy of the latest status to a read-only folder for Royalty and other agent
  chats;
- watches aiserver's own admin-side files via root-computed digests;
- hosts the Gatehouse collector (`gatehouse.watcher_collector.WatcherCollector`) under `gs-watch`,
  supplying its transport through `gsmon`, its append-only mirror, its schedule, and its ntfy sink.

**Not its job:**
- acting on AMDServer (stopping/restarting units, closing the front door, running updates) — that is
  the steward cell (`nobility/steward/`);
- the outside check of AMDServer port 8000 after closing the front door — waits for B1 step 2
  (aiserver per-account outbound firewall) and the owner's tailnet grant;
- reading any chat, character card, SPM log, Postgres chat content, unit description, process name,
  or raw journal line (E-D4) — counts of fixed patterns and digests only;
- modifying `gatehouse/src/` — any change needed there goes to the royal chat as a proposal.

**Discovery phase (pre-wipe, owner 2026-12-29):** The watcher starts on today's AMDServer over LAN
SSH before the 9a wipe. Every environmental finding (real sensor labels, idle counters, actual
status size, churning hash categories, `nftables` JSON stability across updates) is recorded in
section 9 ("Found on the live box") and folded into the spec, code, and E8 H4 rebuild recipe so 9a
regrows the watcher from this repo alone.

## 2. Inherits

- `docs/specs/00_context.md` (mission, data rules, shared rules)
- `docs/specs/S5_host.md`
- Plan E revision 0.5 (`docs/plans/drafts/11_plan_E_rev_admin_seat.md`), sections 3, 5.2, 5.3, 5.8,
  5.9, 8, 9 (governs where newer than E8 or Seed)
- E8 rev 0.13 (`docs/plans/drafts/09_plan_E8_controls_v0.1.md`), H1, H2, H3
  - *Noted adjustments to fold back into E8:* `detail <category>` cap raised from 2 MB to 8 MiB
    (for Python 3.14 `.venv` + `node_modules`), and armed `forward` chain counter rises latch
    `front_door = "close"` (stricter than E8's alert-only).
- Seed 0.8 (`docs/plans/drafts/nobility_seed.md`), sections 2a, 2d, 2e, 2f step 6, 4
- `nobility/README.md`, `nobility/CONTRACT_state_file.md` (v1.1 draft; v1.0 frozen), and `nobility/CONTRACT_state_file_examples.json`
- Gatehouse: `gatehouse/SPEC.md` (GH-R20, GH-R21, GH-R24), `gatehouse/CONTRACT.md` (section 7)

## 3. Assets, attackers, and trust boundary

**Protects:** `gsmon`'s SSH private key, ntfy publish and read tokens, hash baselines, the Gatehouse
append-only mirror, the watcher-to-steward state file, AMDServer GPU hardware (thermals), and the
owner's attention (anti-fatigue).

| Attacker | Reaches | Controls |
|---|---|---|
| Taken-over service account on AMDServer (`st`, `spm`, `llm`, `stfront`, `gh-home`, `gh-front`) | Its own files, logs, local sockets, `spm` subuids, unprivileged multicast joins | Cannot write `/var/lib/gsmon/`, bucket P/U files, or `gsmon`'s key; text it writes is never read by watcher; `spm-postgres` is read from kernel cgroup2 `cgroup.events` (`O_NOFOLLOW`, 512 B cap, availability-only, no user-bus query); `spm` subuids `200000-265535` caught in rule 2 (`drop_service`); kernel IGMP/MLD multicast reports caught in `kernel_mcast` (alert only, no latch); bucket S hashed in per-UID capped child (`s_st_perms` contained to `sillytavern`) |
| Compromised `osmon` (tricked agent or browser on aiserver) | `osmon`'s files, repo working tree, Royalty export folder | Cannot read `gs-watch`'s key, ntfy token, logs, or Gatehouse mirror; cannot reach ntfy's publish Unix socket or share a loopback IP with the phone (ntfy binds tailnet IP + Unix socket only); cannot write `state.json`, baselines, control files, or watcher code (root-owned); self-watch forks and calls `setgroups([])` + `setresgid`/`setresuid` with `O_NONBLOCK\|O_NOFOLLOW` |
| Taken-over `gs-watch` on aiserver | `gsmon` read-only SSH, ntfy publish Unix socket, `state.json` | Cannot rewrite its own code, baselines, or control files (parent `/var/lib/gs-watch/` is `root:gs-watch 0750`); cannot run shells or `sudo` on AMDServer; cannot clear unreviewed marks or trigger `gs-update`; worst case through `state.json` is closing front door, stopping/restarting a listed unit, or blocking updates (accepted, Seed 2f) |
| Hostile payload from AMDServer | `status.json`, `detail`, `output.jsonl` | Hard byte caps, strict JSON schema (numbers/fixed words/64-hex only), `parse_record` chain verification, fixed error codes only (no raw exception strings); refusal is a latched host-level trigger |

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
  Python standard library with `#!/usr/bin/python3 -IB` (isolated mode: ignores `PYTHONPATH`,
  user-site, and script directory, and suppresses `.pyc` bytecode writes so bucket P never churns;
  `gh_collector.py` appends `/usr/local/lib/gatehouse/src` explicitly in code):
  - on aiserver: executables in `/usr/local/sbin/` (`gs-watch-pull`, `gs-watch-liveness`,
    `root:root 0755`, SELinux `bin_t` so systemd transitions to `unconfined_service_t` rather than
    staying in `init_t`) and shared Python modules in `/usr/local/lib/gs-watch/` (`root:root 0755`,
    files `0644`, imported from that fixed path) as the interim path until B1 steps 4–5 replace it
    with the root-owned export;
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
    `Match User gsmon`, and MUST end with `Match all`.
  - `Match User gsmon` MUST set `DisableForwarding yes`, `PermitTTY no`, `PermitUserRC no`,
    `AllowAgentForwarding no`, `AllowTcpForwarding no`, `AllowStreamLocalForwarding no`,
    `X11Forwarding no`, and `AuthorizedKeysFile /etc/ssh/authorized_keys/%u`.
  - `/etc/ssh/authorized_keys/gsmon` MUST be `root:gsmon 0640` (parent dir `root:root 0755`), with
    each key prefixed `restrict,from="<aiserver>"`.
  - Deploying `20-gsmon.conf` MUST use a 10-minute rollback timer and verify both
    `sshd -T -C user=gsmon,addr=<aiserver>` and `sshd -T -C user=amdserveradmin,addr=<aiserver>`
    plus a fresh admin SSH login before cancelling.

- **W-R3 (aiserver `gs-watch` account, keys, and directory layout):**
  - System account `gs-watch` (`--system --user-group --shell /usr/sbin/nologin`, no `sudo`, no
    `wheel`, NOT in group `gs-steward`).
  - Parent directory `/var/lib/gs-watch/` MUST be `root:gs-watch 0750` (prevents `gs-watch` from
    renaming `baselines/` or `control/`).
  - SSH key (`ed25519`, touchless) MUST be generated inside `gs-watch` by the root-route install
    script (`sudo -u gs-watch ssh-keygen ...`), stored at `/var/lib/gs-watch/ssh/id_ed25519`
    (`gs-watch:gs-watch 0600`, dir `0700`); only the `.pub` half leaves.
  - Known host key for AMDServer MUST be pinned in `/etc/gs-watch/known_hosts` (`root:gs-watch
    0640`).
  - Configuration (`/etc/gs-watch/config.json`), hash baselines (`/var/lib/gs-watch/baselines/`),
    and owner control files (`/var/lib/gs-watch/control/`) MUST be `root:gs-watch 0640`
    (directories `0750`) so `gs-watch` can read them and NEVER write them.
  - Internal state (including `data/latches.json`), 30-day status history, alert queue/state, and
    the Gatehouse mirror MUST live under `/var/lib/gs-watch/data/` (`gs-watch:gs-watch 0700`). Root
    NEVER writes inside `data/`.
  - `osmon` MUST NOT be able to read `/var/lib/gs-watch/` or `/etc/gs-watch/`, nor write
    `/var/lib/gs-cells/watcher-state/` or `/var/lib/gs-cells/export/`.

### AMDServer status writer and `gsmon-dump` (W1)

- **W-R4 (Root status writer):** A root systemd timer (`gsmon-status.timer`, every 5 minutes;
  `gsmon-status.service` `Type=oneshot`, ordered `After=egress-rules.service`) MUST collect
  numbers-only status and atomically write `/var/lib/gsmon/status.json` (`root:gsmon 0640`,
  directory `/var/lib/gsmon/` `root:gsmon 0750`).
  - It MUST NOT read chats, cards, SPM logs, Postgres tables, unit descriptions, or raw journal
    lines. Kernel error counts (`mce`, `aer`, `gpu_ring_timeout`, `gpu_reset`) MUST filter strictly
    on kernel-sourced journal entries (`_TRANSPORT=kernel`) so no service account can spoof them.
  - Querying `spm-postgres` (user Quadlet under untrusted service account `spm`, UID 986) MUST NOT
    invoke `systemctl --user` or drop privileges to `spm` (from a system service, `spm`'s user
    manager hits an SELinux `service` `status` denial on Quadlet's generator output). Instead, root
    `gsmon-status` reads `populated` from
    `/sys/fs/cgroup/user.slice/user-<uid>.slice/user@<uid>.service/app.slice/spm-postgres.service/cgroup.events`
    (`O_NOFOLLOW`, `S_ISREG`, `512` B cap, symlink check, strict ASCII `^populated ([01])\Z`):
    `populated 1` → `{"active": "active", "sub": "running", "restarts": 0}`; `populated 0` or unit
    dir absent while `user@<uid>.service/cgroup.events` has `populated 1` →
    `{"active": "inactive", "sub": "dead", "restarts": 0}`; `spm` account absent →
    `{"active": "not-found", "sub": "dead", "restarts": 0}`; anything unreadable, symlinked,
    malformed, oversized, or manager absent/unpopulated → `{"active": "failed", "sub": "unknown",
    "restarts": 0}`. **Meaning and limits (W1.4.1):** `populated 1` means "has processes", not
    "healthy" (a starting unit reads `active`, a crash-looping unit with `Restart=on-failure` can
    read `active`, and `restarts` is always `0` because cgroup2 does not expose `NRestarts` — no
    watcher alert may be built on `spm-postgres.restarts`). Because systemd delegates
    `user@<uid>.service` to `spm`, a compromised `spm` could create a matching cgroup and spoof
    `active`; treat `units["spm-postgres"]` as availability information only, never as evidence
    that `spm` is intact.
  - Missing `NRestarts` on `.timer` units defaults to `0`.
  - **Live egress verification every 5 minutes (B6, R2-S3, R3-B1):** `gsmon-status` checks that
    `egress-rules.service` is `active` AND that `nft -j list table inet egress` succeeds with both
    `output` and `forward` hook chains present and that dynamic cgroup sets `tailscaled_cg` and
    `update_cg` hold only their expected cgroup or nothing. If `nft` fails or a cgroup set holds an
    unexpected value, `gsmon-status` MUST **retry once after 10 seconds**. If it still fails, it
    writes `drops.egress_rules_active = false`, records `drops.egress_last_bad_at = <UTC>` (so a
    transient bad 5-minute check between 15-minute pulls stays visible), and sets
    `hashes.categories["p_egress_live"] = SHA256("NFT_CHECK_FAILED")`. On success, it renders each
    canonicalized object/rule from `nft -j list table inet egress` (stripping `metainfo`, `handle`,
    `counter` packet/byte counts, and dynamic `tailscaled_cg`/`update_cg` elements) as one line
    `<64-hex>  /live/nft/<type>/<name>/<n>\n` (e.g. `/live/nft/chain/forward/0`,
    `/live/nft/set/nonpublic4/0`, `/live/nft/counter/forward/0`), atomically writes
    `/var/lib/gsmon/detail/p_egress_live.txt` (`root:gsmon 0640`) **before** writing `status.json`,
    and sets `hashes.categories["p_egress_live"] = sha256(p_egress_live.txt)`.

- **W-R5 (Exact `status.json` schema, version 1):** Strict JSON, max `16384` bytes, all top-level
  keys required, no unknown keys:
  - `schema_version`: integer `1`.
  - `generated_at`: UTC `YYYY-MM-DDThh:mm:ssZ`.
  - `boot_id`: UUID string from `/proc/sys/kernel/random/boot_id`.
  - `uptime_s`: non-negative integer.
  - `units`: object keyed by fixed unit names (`egress-rules`, `gpu-tune`, `llm-chat`, `llm-embed`,
    `spm-postgres`, `spm-engine`, `spm-proxy`, `sillytavern`, `stfront`, `tailscaled`, `chronyd`,
    `gs-heat-guard`, `gsmon-status.timer`, `gsmon-hash.timer`, `gatehouse-home`, `gatehouse-front`,
    `gatehouse-watcher`, and — once Contract v1.1 is frozen and aiserver's validator is deployed
    first per §4.2 — `forebuilding`, emitted with `active: "not-found"` until F1 deploys and added
    to `required_units` at F1). Each value is `{ "active": <enum>,
    "sub": <enum>, "restarts": <int>=0 }` where `active` is one of systemd's fixed words
    (`"active"`, `"reloading"`, `"inactive"`, `"failed"`, `"activating"`, `"deactivating"`,
    `"maintenance"`, `"not-found"`) and `sub` is a fixed lowercase word matching
    `^[a-z0-9_-]{1,24}$`. Which units are required to be `"active"` is configured per increment in
    `/etc/gs-watch/config.json` (`required_units`) so unbuilt units do not false-alert before their
    increment lands.
  - `gpus`: array of `0..4` objects (discovered by PCI vendor/device `0x1002:0x73bf`, sorted by
    2-hex bus id, e.g. `"0c"`, `"0f"`), each `{ "slot": <2-hex>, "edge_c": <int|null>,
    "junction_c": <int|null>, "mem_c": <int|null>, "power_w": <int|null>, "sclk_mhz": <int|null>,
    "mclk_mhz": <int|null>, "sensors_ok": <bool> }`. Allowing `0..4` prevents a dead/unprobed GPU
    from causing `status_schema_invalid`; `len(gpus) != 2` raises `gpu_count_mismatch` instead.
  - `cpu`: `{ "temp_c": <int|null>, "sensors_ok": <bool> }`.
  - `resources`: `{ "root_used_pct": <0..100>, "root_avail_mib": <int>, "models_used_pct":
    <0..100>, "mem_used_pct": <0..100>, "mem_avail_mib": <int>, "journal_mib": <int> }`.
  - `drops`: `{ "egress_rules_active": <bool>, "egress_last_bad_at": <UTC|null>, "split_enabled":
    <bool>, "per_account": { "stfront": <int>, "st": <int>, "spm": <int>, "llm": <int>, "gsmon":
    <int>, "gsstew": <int>, "gh_home": <int>, "gh_front": <int>, "gh_watcher": <int>,
    "forebuilding": <int> (v1.1) },
    "drop_service": { "loopback": <int>, "tailnet": <int>, "lan_private": <int>, "public": <int> },
    "drop_other": { "loopback": <int>, "tailnet": <int>, "lan_private": <int>, "public": <int> },
    "kernel_ts_rs": <int>, "kernel_mcast": <int>, "forward": <int> }`. (Before W6, `split_enabled`
    is `false` and split/mcast maps hold `0`; uncreated accounts hold `0`; if `egress_rules_active
    == false`, counters report `0` and `egress_rules_active` triggers `live_rules_mismatch`.)
  - `kernel_errors`: `{ "mce": <int>, "aer": <int>, "gpu_ring_timeout": <int>, "gpu_reset": <int> }`
    (current boot counts only, `_TRANSPORT=kernel`).
  - `time_sync`: `{ "synced": <bool>, "offset_ms": <int|null> }` (read via read-only kernel
    `adjtimex(2)` with `modes=0` to keep `NoNewPrivileges=yes` without SELinux `nnp_transition` on
    `chronyc`: `offset_ms` is a non-negative upper bound on the clock error, `max(|offset|,
    esterror)` in ms, `null` when unsynced — it errs high relative to the measured offset so the
    `1000` ms alert still fires safely, and `synced` requires chrony's `rtcsync` to clear
    `STA_UNSYNC`).
  - `tailscale`: `{ "online": <bool>, "key_expiry_disabled": <bool|null> }`.
  - `update`: `{ "unreviewed": <bool>, "active_run_started_at": <UTC|null>, "installing_since":
    <UTC|null>, "run_started_at": <UTC|null>, "run_finished_at": <UTC|null>, "installed_at":
    <UTC|null>, "last_result": <enum|null>, "packages_count": <int>, "reboot_or_restart_waiting":
    <bool>, "needs_reboot": <bool>, "services_waiting_count": <int> }` (from
    `nobility/CONTRACT_state_file.md` Interface 2; `unreviewed` is `true` if `unreviewed` OR
    `installing` exists, or if `last-run.json` is malformed).
  - `front_closed`: `<bool>` (M3, N7: `true` if `/var/lib/gs-front/closed` exists on AMDServer;
    emitted by W1.1 `gsmon-status` — next increment replaces `os.path.lexists` with `os.lstat`
    treating only `FileNotFoundError` as absent so disk errors fail closed to `true`; N-e).
  - `heat_guard`: `{ "tripped": <bool>, "trip_reason": <"gpu_junction"|"gpu_mem"|null>,
    "trip_slot": <2-hex|null>, "trip_peak_c": <int|null>, "trip_at": <UTC|null>,
    "cpu_high_60s_at": <UTC|null>, "last_sample_at": <UTC|null> }`.
  - `forebuilding` *(v1.1, S12-R15/R20; deployed to aiserver validator before AMDServer emits it per
    Contract §4.2)*: `{ "cred_mismatch_total": <int|null> }`. Root `gsmon-status` reads
    `/var/lib/forebuilding/counters.json` (`forebuilding:gsmon 0640`) with
    `O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC`, verifies `S_ISREG`, enforces a `4096`-byte
    hard cap, and parses strict JSON expecting integer `0 <= cred_mismatch_total <= 2**63 - 1`
    (F-2): reports `0` when `units["forebuilding"].active == "not-found"` (pre-F1), and `null` if
    missing, oversize, symlinked, or malformed once `forebuilding` is installed (raising
    non-latching `ALERT: fb_counters_invalid`).
  - `hashes`: `{ "generated_at": <UTC|null>, "categories": { <fixed category name>: <64-hex> },
    "perm_checks_ok": <bool> }`. (`generated_at` is recorded *before* `gsmon-hash` reads its first
    file; `categories` holds only `p_egress_live` before W4, and MUST contain the exact expected
    set of all categories once W4 is enabled — a missing category fails schema validation.)
  - `access` *(WA, W-R20; optional during rollout — aiserver's strict `status.json` validator MUST
    accept `access` present or absent before AMDServer begins emitting it so rollout cannot trigger
    `status_schema_invalid` and close the front door; once aiserver has seen `access`, a later
    missing `access` field is treated as `seq` not advancing and triggers `wa_logger_silent`)*:
    numbers-only access & activity counts plus the owner-only detail chain head (`ssh`,
    `gatehouse`, `model_requests`, `zero_session_activity`, `sources`, `chain`).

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
     strictly as **1-based newline count to skip** (zero JSON parsing in `gsmon-dump`), under a
     **15-second wall-clock timeout**. Emits complete `\n`-terminated lines from
     `/var/lib/gatehouse/watcher/output.jsonl` up to `1000` lines and `1048576` bytes per call. If
     a line exceeds `4096` bytes (`MAX_LINE_BYTES`), emits its first `4097` bytes + `\n` and stops;
     if the file has fewer than `from_seq` lines (remote truncation), emits `TRUNCATED\n` so
     `WatcherCollector` deterministically raises `copy_tampered`.
  4. `wa-tail <after_seq>` (added in WA.1, W-R20) — where `<after_seq>` matches `^[0-9]{1,12}$`
     (digits only), under a **15-second wall-clock timeout**. Emits complete `\n`-terminated JSONL
     lines from `/var/lib/gsmon/wa-detail/current.jsonl` (and rotated segments covering
     `seq > after_seq`) up to `1000` lines and `1048576` bytes per call; if a line exceeds `4096`
     bytes, emits its first `4097` bytes + `\n` and stops (same as `gh-tail`; leaves W-R11's
     owner-only `detail <category>` rule untouched). On aiserver, `wa-tail` runs after `status` and
     `state.json` (isolated budget) so a hung or failing `wa-tail` MUST NOT delay or fail the
     15-minute `status` pull or `state.json` write.
  5. `diag <report_name>` (deferred — W9 not in current build) — if built later, fixed allowlist
     separate from `detail`, capped at `16384` bytes.
  Any other input MUST produce zero stdout/stderr bytes and exit non-zero. All files MUST be opened
  with `O_RDONLY | O_NOFOLLOW | O_NONBLOCK` and verified `S_ISREG`.

- **W-R7 (Disk and log caps on AMDServer):**
  - `/etc/systemd/journald.conf.d/50-gs-caps.conf` (in bucket P) MUST set `SystemMaxUse=2G` and
    `SystemKeepFree=10G`.
  - Any `logrotate` drop-ins under `/etc/logrotate.d/gs-*` (in bucket P) MUST set `su spm spm` (and
    `su st st` if any file logs exist under `/var/lib/st/`) so root never races inside
    service-writable folders, and MUST prune by age/unrotated files without fighting SPM's own
    Python `RotatingFileHandler`.
  - Drop logging in `egress.nft` MUST remain rate-limited (`limit rate 6/minute`).

### Pull, validation, alerts, and heartbeat on aiserver (W2, W3)

- **W-R8 (15-minute pull, validation, freshness, counter rules, and retention):**
  - A systemd timer under `gs-watch` MUST pull `status` every 15 minutes (`ConnectTimeout=10`,
    `BatchMode=yes`, `IdentitiesOnly=yes`, `StrictHostKeyChecking=yes`, pinned `known_hosts`,
    `TimeoutStartSec=60s`; R4 Note 1) with a hard in-process **20-second timeout** on the SSH call
    (well below `TimeoutStartSec=60s`; R2-1) so a post-login hang is handled as a failed pull and
    the job still writes `state.json` and updates alert state.
  - The puller MUST abort and refuse any response over `16384` bytes or failing the strict W-R5
    schema (including any missing expected hash category once W4 is enabled; emitting fixed error
    codes only — never raw exception strings or offending tokens). Outside a valid change-window
    hold (Interface 4), a refusal MUST raise an alert (`status_oversize` or
    `status_schema_invalid`) and latch `front_door = "close"` in the state file.
  - **Freshness check:** Reject any `status.json` where `now_utc - generated_at > 900` s (15 min)
    or `generated_at - now_utc > 60` s as `status_stale` (alerts immediately, blocks `update_gate`,
    and does NOT count as a fresh accepted pull).
  - **Missed pull (R2-1, R3-3, R3 Note 3, R4-1, R5 Note 1):** If no fresh, valid `status.json` has
    been accepted in the last **60 minutes**, the watcher MUST raise `pull_missed`. This check MUST
    run in a path that survives a killed pull job: a separate lightweight liveness timer under
    `gs-watch` running every **10 minutes** (which checks `last_accepted_pull_at`, queues
    `pull_missed` under the H2 queue `flock`, and then **delivers the H2 queue itself** within the
    5 s budget — if its `flock` wait times out or queue save fails, it still tries to deliver
    `pull_missed` from memory; it NEVER writes `latches.json` or `state.json`; R3-3, R4-1, R5 Note
    1) AND the daily heartbeat, which MUST never send `HEARTBEAT: all_green` when
    `last_pull_age_min > 60`.
  - **Retention:** Retain 30 days of accepted snapshots under `/var/lib/gs-watch/data/history/` and
    prune older files daily.
  - **Counter rules (R2-B1, R2-B5, R3-S1, R4-S2, Notes 1, 6):**
    - **Skip counter comparisons when `egress_rules_active == false` (R4-S2):** If a snapshot has
      `drops.egress_rules_active == false` (counters are reported as `0`), skip all counter
      comparisons for that snapshot and keep the previous good snapshot's counters as the baseline
      for the next snapshot with `egress_rules_active == true`. This prevents a brief `nft` failure
      during an update from tripping `counter_reset_same_boot` (N → 0) or a false post-recovery
      rise (0 → N), while still catching any real reset once `egress_rules_active` returns `true`.
    - **Bounded update-overlap guard (R2-B1, R3-S1, R5-S1):** A non-null `active_run_started_at`
      or `installing_since` counts as active ONLY while
      `-60 <= status.generated_at - mark < 10800` s (at most 60 s in the future and under 3 hours
      old). If a mark is `>= 10800` s old OR `> 60` s ahead of `status.generated_at`, raise
      `update_stuck` and stop suppressing latches. Define `update_active` as true when a valid
      bounded `active_run_started_at` or `installing_since` is present in either `T_prev` or
      `T_now`, OR when `[T_prev, T_now]` overlaps `[run_started_at, run_finished_at]`.
    - **`drop_other` and `forward` evaluated independently:** Compare each counter with the last
      good snapshot (`egress_rules_active == true`):
      - For `drop_other`: if it rose while `update_active` is true, raise `drop_other_during_update`
        (alert only, NO latch). Otherwise, on increase, same-boot decrease (`counter_reset_same_boot`),
        or non-zero after new `boot_id` → alert, and if armed (and no valid hold), latch
        `front_door = "close"`.
      - For `forward` (always evaluated independently of `drop_other` and never muted by
        `update_active`): on increase, same-boot decrease (`counter_reset_same_boot`), or non-zero
        after new `boot_id` → alert, and if armed (and no valid hold), latch `front_door = "close"`.
    - For `drop_service` and `kernel_mcast`: treat rises as events that close automatically on the
      next pull without a rise; deliver `drop_service` as a 4-hour summary and do NOT let
      `drop_service`, `kernel_mcast`, `steward_update_overdue`, `update_failed`, `fb_cred_mismatch`,
      or `fb_counters_invalid` (S1, F4, v1.1) latch `front_door` or block `update_gate`.
  - **Thresholds & alert closing (R2-S3, R3-S4, Note 4, S1, S2, F2–F4):** Raise alerts on: any
    `required_units` entry not `active`; `len(gpus) != 2` (`gpu_count_mismatch`); `root_used_pct >=
    85` or `models_used_pct >= 90` or `mem_used_pct >= 90`; `sensors_ok == false`; `time_sync.synced
    == false` or `|offset_ms| > 1000`; `tailscale.online == false`; `kernel_errors` delta > 0
    (closes on the next pull with zero delta so old boot errors don't permanently block
    `update_gate`); `heat_guard.tripped == true`; `heat_guard.cpu_high_60s_at` set/updated (closes
    once `now_utc - cpu_high_60s_at > 3600` s without a newer high-CPU event); (once W5 enabled)
    `heat_guard.last_sample_at` is `null` or `> 60` s older than `status.generated_at`
    (`heat_guard_stale`); `drops.egress_rules_active == false` or `drops.egress_last_bad_at` newer
    than `T_prev` (alerts without latching while `update_active` is true; outside `update_active`
    and outside a valid hold, latches `front_door = "close"`, `live_rules_mismatch`); (once W4
    enabled) `hashes.generated_at` is `null` or `> 108000` s (30 h) old (`hashes_stale`);
    `hashes.perm_checks_ok == false` (latches `front_door = "close"`, `bucket_p_mismatch`);
    `forebuilding.cred_mismatch_total` is `null` (`fb_counters_invalid`, non-latching; F-2) or
    changes with delta > 0 or same-boot decrease (`fb_cred_mismatch`, non-latching, resets baseline
    on same-boot decrease, closes on next pull with zero delta; note: `cred_mismatch_total` is a
    self-reported counter for honest misconfiguration / stray container calls per S12-R15, not
    proof against a compromised `forebuilding` account; v1.1, F-3); (once WG enabled) `/var/lib/gs-watch/data/gatehouse/last_cycle_at` missing or `> 600` s (10 min) old
    (`gh_collector_stale`, blocks `HEARTBEAT: all_green`); `state_file_perm_bad`,
    `state_file_schema_invalid`, or `state_file_write_failed` if W7's pre-rename `fstat`,
    strict-validator, or write step fails (S6, N-c, R3 Note 4); `latches_write_failed` (keeping
    `update_gate = "blocked"`) if saving `latches.json` fails (R3-1);
    `config_invalid_steward_armed_at` if `steward_armed_at > now_utc + 60` s (F2);
    **silent-steward, update-failure, and containment alerts (M7, S1, S2, F2–F4):**
    - `steward_update_overdue` (**non-blocking**, listed with `drop_service`/`kernel_mcast`/
      `update_failed` so it never blocks `update_gate` or flaps; S1, F2): armed by root-owned
      `steward_armed_at` (UTC, set by the owner in `/etc/gs-watch/config.json` as part of S4 deploy
      and check, or `null` before S4 is active; N6); fires when `steward_armed_at` is non-null, the
      reference timestamp (`steward_armed_at` alone when `update.run_finished_at` is `null`, else
      `max(update.run_finished_at, steward_armed_at)`) is `> 8 days` (`> 691200` s) before
      `status.generated_at`, AND `update_gate` has been `"clear"` for `>= 7 days` (`>= 604800` s,
      tracked via `gate_clear_since` in `/var/lib/gs-watch/data/`, resetting `gate_clear_since`
      ONLY after `update_gate` has been `"blocked"` for `> 2 hours` in a row); once open, closes
      ONLY when `update.run_finished_at` is `<= 8 days` old or `steward_armed_at` becomes `null`
      (gate changes must not close it); sent once on transition to open then listed in the daily
      heartbeat until cleared (N3); runbook includes checking aiserver-side
      `/var/lib/gs-steward/unreviewed`;
    - `update_failed result=<enum>` (**non-blocking**, listed with `drop_service`/`kernel_mcast`/
      `steward_update_overdue`; F4): fires when `update.last_result` is any `failed_*` or
      `refused_egress_inactive`, staying open until a later `ok_*` result; sent once on transition
      to open (and again if `result` changes to a different failure enum; R3 Note 2) then listed in
      the daily heartbeat until cleared (N3);
    - `containment_stfront_still_up` (S2, F3): evaluated on **every** fresh pull whose
      `status.generated_at` is `> 60` s after the **first** emission of the `front_door == "close"`
      latch while latched; fires if `units["stfront"].active ∈ {"active", "activating", "reloading",
      "deactivating"}` and closes when false on a fresh pull or when the latch is cleared;
    - `containment_unit_still_up unit=<key>` (S2, F3): evaluated on **every** fresh pull whose
      `status.generated_at` is `> 60` s after the **first** emission of the `unit_actions[key] ==
      "stop"` latch while latched; fires if `units[key].active ∈ {"active", "activating",
      "reloading", "deactivating"}` and closes when false on a fresh pull or when the latch is
      cleared;
    - `containment_mark_missing` (S2, F3): evaluated on **every** fresh pull whose
      `status.generated_at` is `> 60` s after the **first** emission of the `front_door == "close"`
      latch while latched; fires if `front_closed == false` and closes when `front_closed == true`
      on a fresh pull or when the latch is cleared.

- **W-R9 (ntfy, Unix-socket publish, tailnet-only HTTP, de-dup, and heartbeat — R2-B4, R2-S2):**
  - Self-hosted `ntfy` on aiserver runs under system account `ntfy` with
    `auth-default-access: deny-all`, `listen-http: "<aiserver_tailnet_ip>:2586"` (NO loopback
    listener and NO `systemd-socket-proxyd`, so the phone connects with its own tailnet IP and
    `osmon` cannot exhaust loopback rate limits against the phone),
    `listen-unix: "/run/gs-ntfy/ntfy.sock"` (`listen-unix-mode: 0660`), `web-root: "disable"`,
    `enable-login: false`, `enable-signup: false`, `upstream-base-url: ""`, and
    `attachment-cache-dir: ""`. Unit ordered `After=tailscaled.service` with `Restart=on-failure`,
    `RestartSec=5`.
  - `/run/gs-ntfy` MUST be created via `tmpfiles.d` as `d /run/gs-ntfy 2750 ntfy gs-watch` (setgid
    `2750` so `ntfy.sock` inherits group `gs-watch`; do NOT use `RuntimeDirectory=`, which resets
    the group). `gs-watch` publishes exclusively over `/run/gs-ntfy/ntfy.sock`; `osmon` has no
    access (`EACCES`).
  - Opening `2586/tcp` on the `tailnet` firewalld zone and the phone tailnet grant are approved by
    the owner (2026-12-29) for W3.
  - Two tokens, never in git: publish token in `/etc/gs-watch/ntfy-pub.token` (`root:gs-watch 0440`)
    and read token on the owner's phone only.
  - **Delivery reliability, separate queues, locking, and timeout (R3-S3, Note 3, R3-2, R3-3):**
    The H2 jobs (15-minute pull, 10-minute liveness timer, and daily heartbeat) share
    `/var/lib/gs-watch/data/alert_queue_h2.json`, separate from Gatehouse's `alert_queue_gh.json`
    (Gatehouse's 20/5 min cap protects ntfy capacity for H2). Every read-modify-write of
    `alert_queue_h2.json` and H2 alert state MUST be serialized with a single `flock` lockfile
    (`/var/lib/gs-watch/data/alert_queue_h2.lock`, short wait limit e.g. 5 s); NEVER hold the lock
    during socket/network I/O (R3-3). Bound ntfy delivery to a total wall-clock budget of **5
    seconds per run** (with a per-request socket timeout); anything unsent stays queued for the
    next cycle (R3-2). Mark an alert delivered ONLY on HTTP `200`; on any error, timeout, or
    non-200 response, keep it queued and retry on the next cycle.
  - Every alert MUST use fixed event codes and bounded numbers only (never free text, paths, or
    journal lines), e.g. `ALERT: bucket_p_mismatch cat=p_egress_files`, `ALERT: heat_trip
    reason=gpu_junction peak_c=102`, `ALERT: pull_missed age_min=60`.
  - **De-duplication and repeat rules:**
    - State/latched alerts: send once on transition to open; repeat every **1 hour** for latched
      host-level triggers and heat trip, or every **4 hours** for other blocking alerts while still
      open; send `RESOLVED: <code>` once when cleared.
    - `update_failed` and `steward_update_overdue` (N3, R3 Note 2): send **once** on transition to
      open (NO 4-hour repeat; for `update_failed`, a changed failure `result` enum also sends once),
      include in the daily heartbeat while open, and send `RESOLVED: <code>` once when cleared.
    - `drop_service`: summed and sent at most once every **4 hours** while rising; closes on the
      next pull with zero delta.
    - Other counter-jump alerts (`drop_other`, `forward`, `kernel_errors`, `kernel_mcast`,
      `fb_cred_mismatch`): send once per pull cycle where delta > 0 (or non-zero after reboot).
  - **Daily heartbeat (N4, R2-1, R3 Note 3):** Once daily at **08:00 local time** (owner-approved,
    2026-12-29; timer `Persistent=true`), send one ntfy message where `last_pull_age_min` is the
    minutes elapsed since the last **accepted** (fresh, valid) pull:
    - `HEARTBEAT: all_green last_pull_age_min=N` ONLY when there are **zero open alerts of any
      kind** (including non-blocking alerts), `last_pull_age_min <= 60`, `update.unreviewed ==
      false`, and `gh_collector_stale` is not open (once WG enabled);
    - otherwise `HEARTBEAT: alerts_open count=K codes=<comma-separated-fixed-codes>
      last_pull_age_min=N` (appending `unreviewed_days=D` whenever `update.unreviewed == true`,
      computed from `now_utc - unreviewed_first_seen_at` recorded in `/var/lib/gs-watch/data/` when
      `gs-watch` first observed `update.unreviewed == true` and cleared when it becomes `false`, so
      a forgotten review stays visible even if `last-run.json` is malformed; N4, R3 Note 3).

### Hash categories, buckets P/U/S, update drift, and baseline refresh (W4)

- **W-R10 (Exhaustive hash partition — buckets P, U, S):** A daily root timer (`gsmon-hash.timer`,
  `Persistent=true`, `gsmon-hash.service` `Type=oneshot`; also restarted by `gs-update` after an
  install and by Interface 3 refresh) hashes every path below. `hashes.generated_at` MUST be
  recorded **before** the first file is read. Every hashed path MUST belong to **exactly one**
  category and bucket (no overlap). Any path not explicitly listed in U or S defaults to **P**,
  except that **nothing under `/var/lib/{st,spm,llm,stfront}` is ever in bucket P**.
  - **Unified `detail` line format (R3-B1):** Every category digest in `status.json` is the SHA-256
    of its `/var/lib/gsmon/detail/<category>.txt` file (`root:gsmon 0640`), where every line has
    the exact format `<64-hex>  /<encoded_path>\n`. Non-file items use fixed pseudo-paths:
    `/live/nft/<type>/<name>/<n>` (`p_egress_live`), `/live/firewalld/<zone>` (`u_firewall`), and
    `/check/st_perms/<rule>` (`s_st_perms`).
  - **Entry types, symlink safety, and percent-encoding:** `gsmon-hash` MUST NEVER follow symlinks
    (`O_NOFOLLOW | O_NONBLOCK` on every path component, `lstat` / `follow_symlinks=False`). Hash
    entries by type:
    - regular file: `SHA256("REG\0<uid>:<gid>:<mode>\0" + content_sha256)`;
    - symlink: `SHA256("LNK\0" + readlink)` (so `/opt/spm/{logs,reports,state,run}` symlinks are
      verified as symlinks without ever touching `/var/lib/spm/`);
    - directory: `SHA256("DIR\0<uid>:<gid>:<mode>")` (catches world-writable `/usr/local/sbin`);
    - other (FIFO, socket, device): `SHA256("OTHER\0<type>:<uid>:<gid>:<mode>")` (never opened).
    Any byte in `<path>` outside `[A-Za-z0-9._/+:@~-]` (including `%`, spaces, and UTF-8 bytes such
    as Python 3.14's `bin/𝜋thon`) is percent-encoded (`%XX`, uppercase hex) before writing sorted
    `<64-hex>  <encoded_path>\n` lines to `/var/lib/gsmon/detail/<category>.txt` (`root:gsmon
    0640`). The category digest in `status.json` is the SHA-256 of that file.
  - **Bucket-S isolation and caps (B3, R2-S4, Note 2):** `gsmon-hash` MUST hash and publish **all P
    and U categories first**, and THEN hash each Bucket-S category in its own forked child process
    that calls `os.setgroups([])`, `setresgid`, `setresuid` to that service's UID/GID, opening each
    path component with `O_NOFOLLOW | O_NONBLOCK`, with hard per-category caps: **1 MiB per file**,
    **2,000 entries**, and **10 seconds** wall-clock time. **Any child result other than a clean
    finish** (cap exceeded, crash, timeout, or killed by the service UID) writes a fixed marker
    digest (`SHA256("S_HASH_FAILED:<cat>")`) — never leaving a stale digest in place — so it
    mismatches the baseline and stops ONLY that service without delaying P/U.

  | Bucket | Category | Paths covered | Mismatch action |
  |---|---|---|---|
  | **P** | `p_egress_files` | `/etc/nftables/egress.nft`, `/etc/nftables/egress.local.nft`, `/etc/nftables/egress.forebuilding.nft` (when present; v1.1) | Latched host-level trigger (`bucket_p_mismatch`) |
  | **P** | `p_egress_live` | Computed every 5 min in `gsmon-status` (W-R4): canonical JSON rules of `nft -j list table inet egress` (no `metainfo`, handles, counters, or dynamic `tailscaled_cg`/`update_cg` elements) written to `detail/p_egress_live.txt` using `/live/nft/<type>/<name>/<n>` pseudo-paths | Latched host-level trigger (`live_rules_mismatch`; alert-only during `update_active`) |
  | **P** | `p_gstories` | `/etc/gstories/` **excluding `/etc/gstories/secrets/`** (incl. `stfront_allowlist.json`), `/etc/gatehouse/` **excluding `/etc/gatehouse/secrets/` and `/etc/gatehouse/tls/`** (when present; R2-S7) | Latched host-level trigger |
  | **P** | `p_usr_local` | `/usr/local/bin/`, `/usr/local/sbin/` (incl. `stfront.py`, `gs-update`, `gsstew` wrappers, `st-lock-content.sh`), `/usr/local/lib/`, `/usr/local/lib64/`, `/usr/local/libexec/` | Latched host-level trigger |
  | **P** | `p_spm_code` | `/opt/spm/` (installed code; symlinks hashed by target only, never followed) | Latched host-level trigger |
  | **P** | `p_st_code` | `/opt/sillytavern/` (installed code + server `config.yaml`; NEVER `/var/lib/st/data/`) | Latched host-level trigger |
  | **P** | `p_units` | Project units (`egress-rules`, `gpu-tune`, `llm-*`, `spm-*`, `sillytavern`, `stfront`, `gsmon-*`, `gs-heat-guard`, `h1-deadman`, `gatehouse-*`, `forebuilding` (v1.1)), their `<unit>.d/` drop-ins (incl. `tailscaled.service.d/`, `user@986.service.d/`, `forebuilding.service.d/`), H1/H1a mask symlinks, `/etc/systemd/system/*.wants/<project unit>`, `/etc/tmpfiles.d/forebuilding.conf` (when present; v1.1), `/etc/systemd/journald.conf.d/50-gs-caps.conf`, `/etc/logrotate.d/gs-*` | Latched host-level trigger |
  | **P** | `p_net_dnf` | `/etc/NetworkManager/conf.d/9?-gs-*.conf`, `/etc/dnf/repos.override.d/`, `/etc/dnf/libdnf5.conf.d/50-gs-exclude.conf`, `/etc/dnf/versionlock.toml`, `/etc/ld.so.conf.d/llama-cpp.conf`, `/etc/ld.so.preload` (if present; R2-B1) | Latched host-level trigger |
  | **P** | `p_containers_cron` | `/etc/containers/systemd/` (root Quadlets), `/var/spool/cron/` (check during W4 discovery whether `cronie` is installed and restrict `/etc/cron.allow` to `root` only; Note 4) | Latched host-level trigger |
  | **P** | `p_sudoers_d` | `/etc/sudoers.d/` (incl. `gsstew`'s file) | Latched host-level trigger |
  | **P** | `p_admin_auth` | `authorized_keys` of non-service accounts (`root`, `amdserveradmin`, `/etc/ssh/authorized_keys/gsmon`, `/etc/ssh/authorized_keys/gsstew`); `/etc/ssh/sshd_config.d/20-gsmon.conf` and `25-gsstew.conf` (E8 rev 0.13); root's and `amdserveradmin`'s user units | Latched host-level trigger |
  | **P** | `p_amdgpu_mod` | `/usr/lib/modules/*/updates/` (patched `amdgpu` module; canonical path on Fedora 45) | Latched host-level trigger |
  | **P** | `p_perms` | Explicit metadata-only (owner/group/mode, no contents read) checks on `/etc/gstories/secrets/`, and `/etc/gatehouse/secrets/` and `/etc/gatehouse/tls/` when present (Note 3: `authorized_keys/{gsmon,gsstew}` are already covered with owner+mode in `p_admin_auth`; nothing under `/var/lib/{st,spm,llm,stfront}`) | Latched host-level trigger |
  | **U** | `u_systemd` | Rest of `/etc/systemd/` (excluding `p_units`) | `update_drift` alert while `update.unreviewed == true`; latched host-level trigger (`bucket_u_mismatch_outside_update`) otherwise |
  | **U** | `u_net` | Rest of `/etc/NetworkManager/conf.d/`, `/etc/authselect/`, `/etc/nsswitch.conf` | Same as above |
  | **U** | `u_ssh_pam` | `/etc/ssh/` (excluding `authorized_keys/{gsmon,gsstew}` and `sshd_config.d/{20-gsmon,25-gsstew}.conf`), `/etc/pam.d/` | Same as above |
  | **U** | `u_accounts_sudo` | `/etc/passwd`, `/etc/group`, `/etc/subuid`, `/etc/subgid` (Note 7), `/etc/sudoers` (not `sudoers.d/`) | Same as above |
  | **U** | `u_cron` | `/etc/cron*` (excluding `/var/spool/cron/`) | Same as above |
  | **U** | `u_dnf_sysctl` | Rest of `/etc/dnf/`, `/etc/yum.repos.d/`, `/usr/share/dnf5/repos.d/`, `/etc/sysctl.d/`, rest of `/etc/ld.so.conf.d/` (excluding `llama-cpp.conf`; R2-B1) | Same as above |
  | **U** | `u_firewall` | `/etc/firewalld/`, normalized live `firewall-cmd --list-all-zones` (emitted as `/live/firewalld/<zone>` pseudo-paths), rest of `/etc/nftables/` | Same as above |
  | **S** | `s_st` | `st`'s `~/.config/systemd/user/`, `~/.config/systemd/user.control/`, `~/.local/share/systemd/user/`, `~/.config/environment.d/`, `~/.config/containers/systemd/`, `~/.ssh/{authorized_keys,rc,config,environment}`, and explicit start files (`.bashrc`, `.bash_profile`, `.profile`, `.zshrc`, `.zshenv`, `.zprofile`, `.bash_logout`, `.pam_environment`) | Alert + latched `unit_actions["sillytavern"] = "stop"` (contained in place) |
  | **S** | `s_st_perms` | **Directories only** under `/var/lib/st/data/` checked against `st-lock-content.sh`'s fixed 23-RO / 7-RW folder rules; emitted as `<hash>  /check/st_perms/<rule>` where `<hash>` is `SHA256("ST_PERMS_PASS:<rule>")` or `SHA256("ST_PERMS_FAIL:<rule>")` (NOT the list of user folders or card files; R2-S6, R3-B1, R4-S1). Adding a user follows (R3-S5, N2): hold → create → `st-lock-content.sh` → `systemctl restart gsmon-hash.service && systemctl restart gsmon-status.service` (kept chained so the flow stops if hashing fails) → 1 pull whose `status.generated_at` is later and `s_st_perms` matches baseline → release hold | Alert + latched `unit_actions["sillytavern"] = "stop"` |
  | **S** | `s_spm` | Same explicit user-unit/env/ssh/start paths for `spm`, plus `~/.config/containers/*.conf` (Note 8) and `spm-postgres` Quadlet (NEVER `.local/share/containers/`) | Alert + latched `"stop"` for `spm-proxy`, `spm-engine` (`spm-postgres` stays manual per owner decision; `s_spm` alert runbook includes stopping `spm-postgres` by hand; M1, N10) |
  | **S** | `s_llm` | Same explicit paths for `llm` | Alert + latched `"stop"` for `llm-chat`, `llm-embed` |
  | **S** | `s_stfront` | Same explicit paths for `stfront` | Alert + latched `front_door = "close"` (`stfront_s_mismatch`; never `unit_actions["stfront"] = "stop"`; M1) |
  | **S** | `s_forebuilding` | Same explicit user-unit/env/ssh/start paths for `forebuilding` (v1.1; when present) | Alert + latched `unit_actions["forebuilding"] = "stop"` (contained in place) |

  Chats, cards, `/var/lib/st/data/` file contents, `/var/lib/spm/logs/`,
  `/var/lib/spm/.local/share/containers/`, secret file contents, and Postgres data MUST NEVER be
  hashed.

- **W-R11 (Owner-only `detail` pull and baseline refresh):**
  - `detail <category>` MUST NEVER be pulled by the 15-minute job and MUST NEVER be exposed to an
    agent.
  - The owner's helper validates every line against
    `^[0-9a-f]{64}  /(?:[A-Za-z0-9._/+:@~-]|%[0-9A-F]{2})+$` (rejecting `..` path segments both raw
    and `%`-decoded) for hash categories, or `^[A-Za-z0-9._+:~^-]{1,128}$` for `update_packages`,
    under the W-R6 byte caps.
  - Baseline refresh MUST follow `nobility/CONTRACT_state_file.md` Interface 3: always restart
    `gsmon-hash.service` + `gsmon-status.service` at `T_refresh`, take one snapshot `S` verifying
    `S.hashes.generated_at >= T_refresh` and `sha256(detail) == S.hashes.categories[cat]`, reject
    Bucket-S failure markers (allowing partial acceptance of P/U while leaving failing S latched),
    write accepted digests to `/var/lib/gs-watch/baselines/amdserver.json` (`root:gs-watch 0640`),
    and ONLY THEN remove `/var/lib/gs-update/unreviewed` and `/var/lib/gs-steward/unreviewed`.

### Heat guard on AMDServer (W5)

- **W-R12 (Standalone heat guard):**
  - Runs as its own root service `gs-heat-guard.service` (`Restart=always`, `RestartSec=2`) on
    AMDServer, sampling every **5 seconds** (independent of aiserver and the 5-minute status timer)
    and atomically updating `last_sample_at` in `/var/lib/gsmon/heat-state.json` (`root:gsmon 0640`)
    so `gsmon-status` can detect a hung guard.
  - Resolves sensors by sysfs `temp*_label` (`junction`, `mem` on each `amdgpu` hwmon; `Tdie` if
    present else `Tctl` on `k10temp`), NEVER by hardcoded `hwmonN` numbers, comparing raw
    millidegrees (`> 100_000` / `> 90_000`). A missing or unreadable sample sets `sensors_ok =
    false` and **MUST NOT reset** an in-progress 60-second consecutive high-temperature count.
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
    drop_service` (`st`, `spm`, `llm`, `stfront`, `forebuilding` (v1.1), future Bailey users) or
    `goto drop_other`
    (`gsmon`, `gsstew`, and once G1 lands: `gh-watcher` → `drop_other`; `gh-home`/`gh-front` →
    `drop_service` unless owner specifies `drop_other`).
  - **Subordinate UID confinement for `spm`:** In rule 2, before the general loopback accept, add
    `meta skuid 200000-265535 counter name "spm" goto drop_service` so `spm`'s subuid range cannot
    escape into loopback or trigger `drop_other` (`front_door = "close"`). Verify during W6 that
    `spm-postgres` (rootless Podman `pasta` running as `spm`) still connects normally.
  - Kernel IPv6 router solicitations on `tailscale0` (`oifname "tailscale0" icmpv6 type
    nd-router-solicit ip6 daddr ff02::2 ip6 hoplimit 255`) increment named counter `kernel_ts_rs`
    and drop silently (never alert).
  - **Kernel-sent multicast reports (R2-B5):** Before the final `goto drop_other`, drop
    `ip protocol igmp` and ICMPv6 multicast listener types (`mld-listener-report`,
    `mld-listener-done`, `mld2-listener-report`) under named counter `kernel_mcast` (alert only,
    never latches, so an unprivileged multicast join by a service account cannot close the front
    door).
  - Everything else falls through unconditionally to `goto drop_other` (no `skuid != {...}` match).
  - **Standalone rate-limited logging:** Inside both `drop_service` and `drop_other`, place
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
  counter rises MUST alert only (NOT latch `front_door = "close"`). Before arming, the observation
  week MUST exercise: **one reboot, one `egress-rules` restart, one `tailscaled` restart, one
  `gs-update` run, one model switch (`llm-switch.sh`), and an unprivileged multicast join as `st`
  on both interfaces** (verifying `drop_other` stays 0 and recording any other unowned kernel
  packets; R2-B5). After the owner reviews the 7-day record, the owner enables
  `counter_triggers_armed: true` in `/etc/gs-watch/config.json` (`root:gs-watch 0640`). Once armed,
  any unexplained `drop_other` or `forward` rise (or same-boot decrease outside a valid hold)
  latches `front_door = "close"`; `drop_service` rises alert as a 4-hour summary (contained in
  place).

### State file, Royalty export, and aiserver self-watch (W7, W8)

- **W-R15 (State file, latches, `unit_actions` precedence, write order, and Royalty export):**
  - Every pull cycle (including failed SSH or stale pulls) MUST execute its persistence and
    delivery steps in this exact order (R3-2): (1) atomically save
    `/var/lib/gs-watch/data/latches.json` (on failure, raise `latches_write_failed` and keep
    `update_gate = "blocked"`; an unreadable, malformed, or post-setup missing `latches.json`
    likewise alerts and keeps `update_gate = "blocked"`, never treated as "no latches"; R3-1, R4
    Note 4), (2) atomically write and rename `/var/lib/gs-cells/watcher-state/state.json`, (3)
    atomically write `/var/lib/gs-cells/export/latest_status.json` (showing a latch as cleared ONLY
    if step 2 succeeded; N-b), (4) persist `alert_queue_h2.json` under its `flock` (R3-3), and (5)
    deliver queued alerts over `/run/gs-ntfy/ntfy.sock` within the 5-second total budget (R3-2).
    **Failure handling across steps (R4-2):** A failure in any step MUST NOT skip the later steps.
    If the queue cannot be saved or its lock times out, still try to deliver this cycle's alerts
    from memory. If saving `latches.json` fails, build `state.json` from the stored latches plus
    any new ones, and do not advance the counter baseline or the processed unlatch `issued_at`;
    advance them only after `latches.json` is saved.
  - All atomic writes follow the contract's shared rule (random temp suffix, or unlinking any stale
    fixed-name temp file before `O_CREAT | O_EXCL | O_NOFOLLOW`; R3-1). For `state.json` inside the
    `gs-watch:gs-steward 2750` setgid dir, `gs-watch` MUST validate the serialized bytes against
    the strict contract validator before rename, call `fchmod(fd, 0o640)` on the open temp fd, and
    call `fstat(fd)` to verify `st_gid == gs-steward` — on any validation, permission, or write
    failure, unlink the temporary file, do NOT rename, and raise `state_file_schema_invalid`,
    `state_file_perm_bad`, or `state_file_write_failed` (M2, S6, N-c, R2-1, R3 Note 4). Per
    `nobility/CONTRACT_state_file.md` v1.0 (tested against
    `nobility/CONTRACT_state_file_examples.json`; N9), `gs-watch` enforces:
    1. **Host-level trigger latch:** any armed host-level trigger outside a valid Interface 4 hold
       and outside the `update_active` exemptions (W-R8) latches `front_door = "close"` with one
       compact lowercase `latch_id` per `(reason, category)`
       (`fd:<epoch_s>:<reason>:<category_or_none>`) in `/var/lib/gs-watch/data/latches.json` until
       cleared via `/var/lib/gs-watch/control/unlatch.json` (followed by removing
       `/var/lib/gs-front/closed` on AMDServer in the exact §4.3 order; M3, S3).
    2. **Bucket-S stop latch:** Bucket-S mismatches (including `s_st_perms` and child failure
       markers) latch `unit_actions[u] = "stop"` (`stop:<unit>:<epoch_s>:<category>`) for listed
       units (`sillytavern`, `spm-proxy`, `spm-engine`, `llm-chat`, `llm-embed`, `forebuilding`
       (v1.1); NEVER `spm-postgres` or `stfront`, M1; `s_stfront` latches `front_door = "close"`
       with `stfront_s_mismatch`) until cleared via Interface 3 or Interface 4.
    3. **`unit_actions` precedence:** zero `"restart"` actions while `front_door == "close"`,
       `egress_rules_active == false`, a valid hold is active, or on a failed/stale pull; `"stop"`
       overrides `"restart"`; zero `"restart"` for `"llm-chat"` while `heat_guard.tripped == true`;
       zero `"restart"` for `"stfront"` while `front_closed == true` (M3); otherwise emit
       `"restart"` ONLY when one of the listed stack units (`stfront`, `sillytavern`, `spm-proxy`,
       `spm-engine`, `llm-chat`, `llm-embed`, `forebuilding` (v1.1)) that is **also in
       `required_units`**
       (S4) reports `"failed"` or `"inactive"` on **two consecutive fresh, valid pulls**. (To close
       the front door by hand without automation reopening it, the owner runs
       `/usr/local/sbin/gs-stop-front`; while `stfront` stays in `required_units`, this raises the
       required-unit alert and blocks `update_gate` until reopened or removed from
       `required_units`; S4, N-g.)
  - **Only after `state.json` is atomically renamed** (N-b), `gs-watch` atomically writes a
    numbers-only copy of the latest validated status + open fixed alert codes + active `latch_id`s
    (never raw exception strings; a latch is shown as cleared ONLY if the `state.json` rename
    succeeded) to `/var/lib/gs-cells/export/latest_status.json` (`gs-watch:gs-watch 0644`,
    directory `gs-watch:gs-watch 0755`), readable by `osmon`, writable only by `gs-watch`.

- **W-R16 (aiserver self-watch):**
  - A daily root timer on aiserver at **04:00 local time** (`Persistent=true`,
    `RandomizedDelaySec=1h`; owner-approved 2026-12-29) hashes the watched paths and atomically
    writes `{ "version": 1, "generated_at": "<UTC>", "categories": { <name>: <64-hex> } }` to
    `/var/lib/gs-watch/aiserver-digests.json` (`root:gs-watch 0640`). `gs-watch` NEVER reads the
    underlying files (so ntfy config/tokens and `/etc/sudoers` stay unreadable to `gs-watch`).
  - **Safe traversal of `osmon`-writable paths (Note 2):** Any path under `~osmon` MUST be hashed
    in a forked child process that calls `os.setgroups([])`, `setresgid`, `setresuid` directly (no
    `exec` / `runuser`, preventing `osmon` ptrace/environment tampering) with
    `O_NONBLOCK | O_NOFOLLOW` per component, `S_ISREG` (symlinks hashed by target), a `10 MiB`
    per-file cap, and a hard timeout, using an explicit fixed list of repo paths (never a recursive
    search of `~osmon`).
  - Watched paths:
    - **Decided:** the owner's manifest files (once B1 step 4 exists); `osmon`'s shell start files
      (`~/.bashrc`, `~/.bashrc.d/`, `~/.bash_profile`, `~/.profile`, `~/.zshrc`), `~osmon/bin/`,
      `~osmon/.local/bin/`, `~osmon/.ssh/{config,authorized_keys}`, and `~osmonadmin/.ssh/`; fixed
      list of repos' `.git/hooks/` and `.claude/` (plus `/etc/claude-code/`; expect churn in
      `.claude/settings.local.json` and `~/.local/bin/` during discovery); `/etc/ssh/`,
      `/etc/sudoers`, `/etc/sudoers.d/`, ntfy's config (`/etc/ntfy/server.yml`); polkit rules
      (`/etc/polkit-1/`, `/usr/share/polkit-1/rules.d/`, `/etc/pam.d/polkit-1`) and `/etc/group`
      (incl. `empower`, `wheel`); `/etc/udev/rules.d/`, `/usr/lib/udev/rules.d/`, and the digest of
      `getfacl -p /dev/uinput`.
    - **Owner-approved additions (2026-12-29):** `/usr/local/lib/gs-watch/`,
      `/usr/local/lib/gs-steward/`, `/usr/local/lib/gatehouse/`,
      `/etc/systemd/system/gs-*.{service,timer}`, and `/etc/pam.d/{su,sddm,sudo}`.
  - `gs-watch` alerts `aiserver_selfwatch_stale` if `generated_at` is `> 108000` s (30 h) old, and
    compares digests against `/var/lib/gs-watch/baselines/aiserver.json` (`root:gs-watch 0640`,
    owner-refreshed via root route), sending `ALERT: aiserver_selfwatch_mismatch cat=<name>` on any
    mismatch.

- **W-R19 (W8a: aiserver log status — numbers-only local health & Proving Ground visibility):**
  - **Purpose & boundary:** Gives `osmon`, agents, and later `gs-watch` a safe, numbers-only view
    of aiserver unit health, Proving Ground stop/fence status, SELinux AVC denials, unit journal
    warnings, and auth failures without giving `osmon` read access to the journal or audit log.
    W8a has **no dependency on W1–W3, no network access, and no ntfy alerting** (W3 adds alerts
    from this file later; W8's digest timer may share the unit later).
  - **Unit, timer, and polkit:**
    - Root oneshot `gs-aiserver-status.service` (`Type=oneshot`,
      `ExecStart=/usr/local/sbin/gs-aiserver-status`, `#!/usr/bin/python3 -IB`, pure stdlib,
      `TimeoutStartSec=60s`, `MemoryMax=128M`, `TasksMax=16`, `StartLimitIntervalSec=60s`,
      `StartLimitBurst=12`, `NoNewPrivileges=yes`, `PrivateNetwork=yes`, `PrivateTmp=yes`,
      `PrivateDevices=yes`, `ProtectSystem=strict`, `ProtectHome=yes`,
      `ProtectKernelTunables=yes`, `ProtectKernelModules=yes`, `ProtectControlGroups=yes`,
      `RestrictNamespaces=yes`, `RestrictSUIDSGID=yes`, `LockPersonality=yes`,
      `ReadWritePaths=/var/lib/gs-aiserver-status`, `ReadOnlyPaths=/var/log/audit -/var/lib/proving-ground`).
    - Timer `gs-aiserver-status.timer` (`OnBootSec=1min`, `OnUnitActiveSec=5min`).
    - Polkit rule `/etc/polkit-1/rules.d/50-gs-aiserver-status.rules` (`root:root 0644`): permits
      `osmon` to run `verb == "start"` on `gs-aiserver-status.service` ONLY (same pattern as
      `nobility/proving_ground/50-proving-ground.rules`; never `stop` or `restart`).
  - **Paths and permissions:**
    - `/var/lib/gs-aiserver-status/` (`root:root 0755`)
    - `/var/lib/gs-aiserver-status/status.json` (`root:root 0644`, hard cap `16384` bytes, written
      atomically with random-suffix `O_CREAT | O_EXCL | O_NOFOLLOW` at mode `0600`, `fchmod 0644`,
      `fsync`, `rename`, parent dir `fsync`; if serialized output exceeds `16384` bytes, fail closed
      and keep the previous `status.json` rather than writing truncated JSON). Readable by `osmon`,
      agents, and `gs-watch`.
    - `/var/lib/gs-aiserver-status/state/` (`root:root 0700`, `cursors.json` `root:root 0600`):
      root-only cursor state (`boot_id`, `journal_cursor`, `avc_cursor`, `auth_cursor`,
      `avc_since_boot`, `ip_filter_unsupported_since_boot`, `last_run_at`, `last_pg_stop`,
      `last_pg_stop_at`, `last_pg_stop_inv`, `pg_timeout_invocations`) so `osmon` can neither read
      nor tamper with cursors.
  - **Numbers and fixed words only (E-D4):** MUST NEVER emit raw log lines, `comm=`, file paths,
    usernames, or free-form messages. Anything outside fixed enums counts as `other`.
  - **Exact `status.json` v1 schema (`schema_version: 1`, max `16384` bytes):**
    - `schema_version`: `1`
    - `generated_at`: UTC `YYYY-MM-DDThh:mm:ssZ`
    - `boot_id`: UUID from `/proc/sys/kernel/random/boot_id`
    - `window`: `{ "since_at": <UTC|null>, "cursor_reset": <bool> }` (`cursor_reset == true` on
      first run, reboot, or corrupt cursor file).
    - `units`: object keyed by fixed, root-owned system unit list (`proving-ground.service`,
      `gs-watch-pull.service`, `gs-watch-pull.timer`, `gs-watch-liveness.service`,
      `gs-watch-liveness.timer`, `gs-aiserver-status.timer`; `gufo-flash.service` is excluded
      because it is `osmon`'s on-demand user unit rather than a system unit, so `osmon` can
      inspect it directly without a hardened root service querying an unprivileged user D-Bus),
      each `{ "active": <enum>, "sub": <enum>, "result": <enum>, "restarts": <int>,
      "last_start_at": <UTC|null>, "last_stop_at": <UTC|null> }` (strictly clamped enums,
      `0 <= restarts <= 4294967295`; timestamps from `systemctl show --timestamp=unix`
      `ActiveEnterTimestamp` / `InactiveEnterTimestamp`).
    - `proving_ground`: `{ "last_stop": <"graceful"|"forced"|"unknown">,
      "fence": <"verified"|"unverified"|"stopped"> }`:
      - `last_stop`: tracks `proving-ground.service` stops per `InvocationID` using systemd's
        unforgeable `init.scope` + `_UID == "0"` per-invocation result entries
        (`MESSAGE_ID=7ad2d189f7e94e70a38c781354912448` "Unit succeeded" and
        `MESSAGE_ID=d9b373ed55a64feb8242e02dbe79a49c` "Unit failed" with `UNIT_RESULT`) plus
        `proving-ground.service` timeout warnings (`_SYSTEMD_INVOCATION_ID` with exact prefix
        `proving-ground-run: warning: graceful powerdown timed out`). `"forced"` if that
        invocation logged a timeout warning or failed with `timeout`/`signal`; `"graceful"` if it
        deactivated cleanly (`result == "success"`) with no timeout warning for that invocation;
        else `"unknown"`. When no journal stop event appears in the window, falls back to
        `systemctl show` properties only when the journal read succeeded and was not capped
        (never re-judging an already-handled invocation), while an ID-less timeout warning treats
        any stop in that window as `"forced"` and records the running `InvocationID` in
        `pg_timeout_invocations` if known. Persisted with `pg_timeout_invocations` in root-only
        `state/cursors.json` across runs (survives split-window runs, unit unload, and reboot).
      - `fence`: when `proving-ground.service` `active ∈ {"active", "activating", "reloading",
        "deactivating"}`, reads `/var/lib/proving-ground/fence.invocation` (`O_RDONLY | O_NOFOLLOW
        | O_NONBLOCK | O_CLOEXEC`, `S_ISREG`, max `64` bytes, matching `^[0-9a-f]{32}\n?\Z` after
        allowing the producer's single trailing newline; S1) and compares the 32-hex ID against
        `InvocationID` → `"verified"` on exact match, else `"unverified"`; when
        inactive/failed/not-found → `"stopped"`. *Trust boundary (S3):* because
        `/var/lib/proving-ground/` is `gs-proving` group-writable (`2770`) and `osmon` is in
        `gs-proving`, `fence == "verified"` confirms the mark written by `proving-ground` matches
        the running unit (informational; not proof against a compromised `osmon`).
    - `selinux`: `{ "enforcing": <bool|null>, "avc_since_last": <avc_counts>,
      "avc_since_boot": <avc_counts> }` where `<avc_counts>` is
      `{ "proving_ground": <int>, "system_other": <int>, "user_session": <int>, "other": <int> }`.
      `enforcing` reads `/sys/fs/selinux/enforce` (`"1"` → `true`, `"0"` → `false`, absent/error →
      `null`). Audit AVC records are matched strictly by fixed `type=AVC`, `msg=audit(<sec>.<ms>:<serial>):`,
      and `scontext=<user>:<role>:<type>:<level>` fields (NEVER `comm=` or `path=`):
      `system_u` + `type ∈ {"passt_t", "svirt_t", "svirt_tcg_t", "virt_qemu_ga_t", "qemu_t"}` →
      `proving_ground`; other `system_u` → `system_other`; `unconfined_u` → `user_session`;
      everything else → `other`.
    - `journal`: `{ "warn_or_worse_since_last": { <each listed unit>: <int> },
      "ip_filter_unsupported_since_last": <int>, "ip_filter_unsupported_since_boot": <int>,
      "lines_capped": <bool> }`. Read via
      `/usr/bin/journalctl --quiet -o json --output-fields=__CURSOR,_SYSTEMD_UNIT,_UID,_TRANSPORT,SYSLOG_IDENTIFIER,PRIORITY,MESSAGE,_SYSTEMD_INVOCATION_ID,INVOCATION_ID,UNIT,MESSAGE_ID,UNIT_RESULT`
      (with `--after-cursor=<cursor>` when valid, else `-b`), filtered in journald via `+`
      disjunctions to only what W8a needs: (1) `_SYSTEMD_UNIT=proving-ground.service` (all
      priorities), (2) the remaining listed units at `PRIORITY=0..4`, (3) `_SYSTEMD_UNIT=init.scope`
      + `_UID=0` + `UNIT=proving-ground.service` (all priorities), (4) `_SYSTEMD_UNIT=init.scope`
      + `_UID=0` at `PRIORITY=0..5`, and (5) `_TRANSPORT=kernel` + `SYSLOG_IDENTIFIER=systemd` at
      `PRIORITY=0..5`. Capped at `10000` lines, `4 MiB` stdout, and `15 s` timeout per run. Counts
      per listed unit where `_SYSTEMD_UNIT == <unit>` and `PRIORITY ∈ {"0","1","2","3","4"}`;
      counts `ip_filter_unsupported_since_last` (and accumulates `ip_filter_unsupported_since_boot`
      in `state/cursors.json`, since systemd emits the BPF/cgroup firewall warning only once per
      boot) strictly when (`_SYSTEMD_UNIT == "init.scope"` **AND** `_UID == "0"`) **OR**
      (`_TRANSPORT == "kernel"` **AND** `SYSLOG_IDENTIFIER == "systemd"`, covering early-boot
      `/dev/kmsg`) and `MESSAGE` contains a systemd `bpf-firewall.c` unsupported phrase
      (`"unit configures an IP firewall"`, `"BPF firewalling not supported"`, or
      `"does not support BPF/cgroup"`; never matching unprivileged `SYSLOG_IDENTIFIER` or
      `comm=`; S2).
    - `system`: `{ "failed_units_count": <int>, "auth_failures_since_last": { "sudo": <int>,
      "su": <int>, "other": <int> } }`. `failed_units_count` counts lines from
      `systemctl --failed --no-legend --no-pager --plain`; `auth_failures_since_last` counts
      `USER_AUTH` audit records with `res=failed` classified strictly by exact `exe="/usr/bin/sudo"`
      → `sudo`, `exe="/usr/bin/su"` → `su`, else `other` (never `comm=`).
    - `collector_health`: `{ "status": <"ok"|"degraded">, "parse_errors": <int>,
      "collector_errors": <int> }`. Every collector is isolated; malformed/hostile lines increment
      `parse_errors` and set `status = "degraded"` without crashing or echoing input.

- **W-R20 (WA: access and activity monitoring — two tiers, tamper-evident chain, retention, privacy):**
  - **Purpose & readiness gate:** Gives the owner visibility into **who** is using AMDServer and
    **how** (SSH logins, Gatehouse sign-ins, open sessions, model activity with zero sessions,
    source classes, and countries) so a bad actor or bug shows up before any external tester joins.
    WA MUST be in place before anything on AMDServer opens to the internet (plan D's two-reviewer
    rule applies before internet exposure). Today AMDServer is reachable only over Tailscale and LAN.
  - **Two tiers (strict E-D4 separation):**
    1. **Numbers tier (agent-safe, inside `status.json` `access` object, pulled every 15 minutes;
       aiserver's strict validator MUST accept `access` present or absent before AMDServer emits it
       so rollout cannot trigger `status_schema_invalid`):**
       Counts, fixed enums, bounded keyed hashes, 2-letter ISO-3166-1 alpha-2 country codes, and
       the chain head ONLY. MUST NEVER contain raw IP addresses, usernames, emails, user-agents,
       URLs, tokens, or chat text:
       - `ssh`: `{ "accepted": { "admin": <int>, "gsmon": <int>, "gsstew": <int>, "other": <int> },
         "refused": { "admin": <int>, "gsmon": <int>, "gsstew": <int>, "other": <int> } }`
         (since last run, cursor persisted root-only in `/var/lib/gsmon/wa-state/cursors.json`
         `0600`).
       - `gatehouse` *(populates after G1 + WG; zeros until then)*: `{ "signin_accepted": <int>,
         "signin_refused": <int>, "open_sessions": { "owner": <int>, "household": <int>,
         "tester": <int> } }`.
       - `model_requests` *(populates after F5; empty map until then)*: `{ "by_instance_hash": {
         "<16-hex-keyed-id>": <int>, ... } }` (bounded to at most `16` keys; overflow rolled into
         `"_other"`).
       - `zero_session_activity`: `{ "active_minutes": <int>, "model_generations": <int>,
         "spm_writes": <int>, "outbound_attempts": <int> }` — counts activity observed while total
         open interactive/tester/owner sessions `== 0` (in WA.1 before G1/F5, active interactive
         SSH/logind sessions + `llm-chat`/`spm-engine` activity proxy and egress drops, kept
         **count-only** so ordinary household chat does not false-alarm before Gatehouse sessions
         exist; once G1/F5 land, exact Gatehouse open-session count + forebuilding/SPM counters).
       - `sources` *(firewall class splits arrive with W6; MMDB `by_country` arrives with WA.3 —
         until then `by_class` holds SSH/local counts and `by_country` is `{}` or `{"LOCAL": N}`)*:
         `{ "by_class": { "tailnet": <int>, "lan": <int>, "internet": <int> }, "by_country": {
         "<ISO-3166-1-alpha-2|LOCAL|ZZ>": <int>, ... } }` (bounded to at most `16` country keys +
         `"_other"`; `"LOCAL"` for loopback/RFC1918/Tailscale CGNAT `100.64.0.0/10`; `"ZZ"` for
         unmapped). AMDServer emits `by_country` as `{}` (or `{"LOCAL": N}`), accepted by
         aiserver's strict `status.json` validator; aiserver augments `by_country` via its offline
         MMDB at pull time when writing `/var/lib/gs-cells/export/latest_status.json`.
       - `chain`: `{ "seq": <int>, "head_sha256": <64-hex>, "last_record_at": <UTC|null> }` —
         numbers-only head of the owner-only detail hash chain (agent-safe).
    2. **Owner-only detail tier (NEVER exported to `/var/lib/gs-cells/export/`, NEVER read by any
       tool-using agent):**
       - Stored on AMDServer in `/var/lib/gsmon/wa-detail/` (`root:gsmon 0750`, JSONL files
         `root:gsmon 0640`), pulled off-box every 15 minutes to aiserver
         `/var/lib/gs-watch/data/wa-detail/` (`gs-watch:gs-watch 0700`, matching W-R3 `data/`) via
         the dedicated `gsmon-dump` allowlist command `wa-tail <after_seq>` (W-R6 item 4; leaves
         W-R11's owner-only `detail <category>` rule untouched).
       - **Reading rule (E-D4):** Household/owner-only while no tester exists. Once any external
         tester joins, source IP addresses in the `pii` envelope are attacker-written text (E-D4)
         and MUST NEVER be read into a tool-using agent session (inspect only in a tool-free
         session or via `goldfish-research --profile quarantine --strict-metrics`).
  - **Sources and arrival timeline:**
    - *Available now (WA.1, post-W1):* `sshd` in system journal (`_SYSTEMD_UNIT=sshd.service`,
      `_UID=0`, fixed accept/refuse/invalid-user patterns; never echoes raw usernames, classifies
      strictly into `admin`/`gsmon`/`gsstew`/`other`); system unit states and W1 egress drop
      counters; active interactive SSH/logind sessions for initial count-only
      `zero_session_activity`.
    - *Arrives with G1 + WG:* Gatehouse `gh-watcher` `output.jsonl` (sign-ins accepted/refused,
      open sessions per role, 64-hex `source` per-device/source field per `gatehouse/CONTRACT.md:43`).
    - *Arrives with W6:* Split egress and input firewall drop counters by source class (`tailnet`,
      `lan`, `internet`).
    - *Arrives with F1 + F5:* Forebuilding `/var/lib/forebuilding/counters.json` per-instance
      request/token counters (hashed by keyed instance ID).
  - **Source addresses, offline country lookup, and `GH-R21` fit:**
    - **Anonymization:** Raw source IP addresses appear ONLY in the sibling `pii` envelope of the
      owner-only detail tier for days 1–30. WA records NO arbitrary client-sent strings (such as
      user-agents) in either tier. The numbers tier never holds raw IPs (only `by_class`, 2-letter
      `by_country`, and burst detection keyed by monthly-rotating HMAC-SHA256 `source_hash`).
    - **Offline country lookup (ZERO network lookups from AMDServer):**
      - Recommended database: **DB-IP Country Lite MMDB** (`CC BY 4.0` — note attribution
        requirement in repo docs/notice; ~7 MB, no account or API key required; MaxMind
        GeoLite2-Country is an acceptable alternative if an account is kept).
      - Update route: fetched monthly on aiserver (owner download or `goldfish-research`),
        SHA-256 verified, and installed read-only (`root:root 0644`, `/usr/local/share/gs-watch/country.mmdb`)
        through the owner's root route like any reviewed package. Never auto-fetched by AMDServer.
      - Execution location: **runs on aiserver at pull time** inside `gs-watch` when processing
        pulled WA detail records and populating `by_country` for `latest_status.json` (keeps
        AMDServer's root collector minimal and avoids deploying/updating the MMDB on AMDServer;
        RFC1918/Tailscale/loopback classify locally as `"LOCAL"` with no database). To preserve
        hash-chain immutability, aiserver NEVER mutates pulled chained JSONL records in place:
        AMDServer writes `country: "LOCAL"` (for local/tailnet/LAN) or `country: null` (for public
        IPs) inside the chained record, and aiserver writes MMDB-resolved country codes into a
        separate enrichment sidecar (`/var/lib/gs-watch/data/wa-detail/country.jsonl`, keyed by
        `(seq, record_hash)`).
    - **Gatehouse `GH-R21` boundary & re-HMAC:** `gatehouse/SPEC.md` `GH-R21` restricts Gatehouse
      logs to fixed event names, internal/stand-in IDs (`source`, a 64-hex HMAC using an
      installation-static key per `gatehouse/CONTRACT.md:43-46`), times, and outcomes — raw client
      IP addresses do **not** fit `GH-R21`. Because Gatehouse's `source` key never rotates, WA
      MUST apply HMAC-SHA256 a second time with WA's monthly rotating key
      (`HMAC(wa_month_key, gatehouse_source)`) before writing `source_hash` to WA detail records
      (using Gatehouse's stable `source` only in memory for new-device checks). Raw client IP /
      country for Gatehouse web sign-ins (`wa_new_country` for testers) comes from the
      front-door/firewall layer or requires a Gatehouse-chat decision (e.g. emitting a pre-mapped
      2-letter ISO country code or a separate owner-only stream — WA.3 dependency).
  - **Tamper-evident detail records (per-record SHA-256 hash chain with out-of-band `pii` envelope):**
    - **Envelope & hashing (prevents `/24` IPv4 preimage recovery):** Each JSONL line is a wrapper
      `{"record": <chained_obj>, "pii": <pii_obj|null>}`. Raw `source_ip` is NEVER included in
      the hashed bytes of `record`:
      - `record` carries monotonic `seq` (`uint64`, starting at `1`), `prev_hash` (`64-hex`,
        genesis = `0`*64), `source_prefix` (IPv4 `/24` or IPv6 `/48`, or `null` for local),
        `source_hash` (`64-hex` monthly-keyed HMAC), `key_id` (`YYYY-MM`), `pii_commit`
        (`SHA256(nonce_hex + ":" + canonical_json(pii))` when `pii` is present, else `null`), and
        `record_hash = SHA256(canonical_json(record without record_hash))` where `canonical_json`
        is `json.dumps(..., sort_keys=True, separators=(",", ":"), ensure_ascii=True)`.
      - `pii` (days 1–30 only) holds `{"source_ip": "<ip>", "nonce": "<64-hex random 32B>"}`.
        Deleting `pii` (setting `"pii": null`) at day 30 destroys both `source_ip` and the 256-bit
        `nonce`, making the 256 IPv4 `/24` candidates unrecoverable from `pii_commit` while leaving
        `record` and `record_hash` completely untouched.
    - **Off-box verification:** `status.json` publishes `access.chain` (`seq`, `head_sha256`,
      `last_record_at`), and each 15-minute `wa-tail` pull copies new lines to aiserver. Aiserver
      verifies **full per-record SHA-256 hash links for every retained record** (days 1–90),
      recomputes and verifies `pii_commit` on receipt and on every re-walk whenever `pii` is
      present (flagging `pii: null` with a non-null `pii_commit` on a record `< 30` days old as
      `wa_chain_tampered`), checks that whenever `delivered_through_seq` reaches a published
      `access.chain.seq` its `record_hash` equals that published `head_sha256`, and alerts via W3
      (`ALERT: wa_chain_tampered`) on any hash mismatch, `seq` rewind, or sequence gap. *Backlog
      vs. stall:* if a pull hits its per-pull byte/line cap so `access.chain.seq >
      delivered_through_seq`, that is a **backlog** (not a gap), drained on subsequent pulls; if
      `access.chain.seq > delivered_through_seq` and `delivered_through_seq` fails to advance for
      **two consecutive pulls** OR the oldest unpulled backlog exceeds **60 minutes**, aiserver
      raises `ALERT: wa_detail_stalled`. Before internet exposure (WA.3), add multi-batch `wa-tail`
      draining within a pull time budget, a disk cap on `wa-detail`, and aggregation of repeated
      refusals so floods cannot outrun the pull.
    - **Silence detection:** The WA writer appends a `heartbeat` record every 15 minutes even when
      0 access events occurred so `access.chain.seq` advances continuously. If `access.chain.seq`
      does not advance for `> 60` minutes by **aiserver's own clock** across **two consecutive
      evaluations** while AMDServer `uptime_s` advances (including if `access` disappears after
      having been observed), aiserver raises `ALERT: wa_logger_silent` (basing silence on `seq` +
      aiserver's clock prevents a future-dated `last_record_at` from suppressing the alert).
      (W3's `pull_missed` detects a stopped pull on aiserver, NOT a stopped WA writer on AMDServer
      while `gsmon-status` keeps running — both alerts are required.)
    - **Explicit threat-model limit:** Hash chaining + off-box pulls are **tamper-evident
      (detective), not tamper-preventive**. A compromised root on AMDServer can still stop writing
      new records, alter unpulled local files, append brand-new, consistently-chained forged
      records (post-foothold fabrication is not detectable by the chain), or use a live monthly
      HMAC key to brute-force 256 IPv4 `/24` candidates against `source_hash` until that key is
      unlinked after the 90-day purge. Off-box copying every 15 minutes prevents silent rewriting
      of already-pulled history, `wa_detail_stalled` catches a blocked pull, and `wa_logger_silent`
      surfaces a stopped writer within ~60–75 minutes.
  - **Automated retention, single-writer checkpoints, and key rotation (CIS Controls v8 Control 8;
    ships in WA.1 before record 1 turns 30 days old and before any tester joins):**
    - **Both-host enforcement, single chain writer, shared lock:** The automated daily retention
      job runs on **both** AMDServer (`/var/lib/gsmon/wa-detail/`) and aiserver
      (`/var/lib/gs-watch/data/wa-detail/` + `country.jsonl` sidecar once WA.3 lands) on the same
      30-day / 90-day schedule so neither box retains raw `source_ip` past ~31 days. On AMDServer,
      both the regular WA writer and the daily retention job acquire a shared `flock` lock
      (`/run/gsmon-wa.lock`, `root:root 0600`) before appending any record or rewriting files to
      strip `pii`, preventing `seq` collisions. **Only AMDServer** appends `retention_cut` records
      to its live chain; aiserver runs its own 30-day `pii`-strip and 90-day purge by **aiserver's
      own clock** and records its local cuts only in its own checkpoint ledger
      (`/var/lib/gs-watch/data/wa-detail/checkpoints.json`, `gs-watch:gs-watch 0600`, written by
      `gs-watch`; no separate root seal needed because aiserver's copy is off-box and
      `gs-watch`-isolated).
    - **Days 1–30 (full owner-only detail):** Wrapper holds `"pii": {"source_ip", "nonce"}`.
    - **Days 31–90 (anonymized owner-only detail, meeting CIS Controls v8 Control 8 ≥90-day audit
      log retention):** Daily retention sets `"pii": null` on both hosts for records aged `> 30`
      days, leaving `record` (`source_prefix`, `source_hash`, `record_hash`) intact so **full
      per-record hash verification continues uninterrupted across days 1–90**.
    - **> 90 days:** Purged automatically on both hosts (including corresponding `country.jsonl`
      sidecar rows on aiserver in WA.3).
    - **Aiserver verification of AMDServer `retention_cut` records & re-walk anchors:**
      - Before aiserver purges any record at 90 days, it saves that record's `(seq, record_hash,
        ts)` (zero PII) in `checkpoints.json` pending-cut anchors until AMDServer's matching
        `purge_90d` cut has been evaluated, and keeps the last purged record's `(seq, record_hash)`
        as the re-walk starting anchor.
      - Each AMDServer `retention_cut` (`cut_type: "anonymize_30d" | "purge_90d"`,
        `pruned_through_seq`, `pruned_head_hash` — hash of the last anonymized/purged record) is
        evaluated **once, on first receipt**, and its verified result is saved in `checkpoints.json`
        keyed by the cut's own `(seq, record_hash)` (subsequent re-walks use the saved result).
      - On first receipt, aiserver accepts an AMDServer `retention_cut` ONLY if (1)
        `pruned_through_seq` exists in aiserver's retained copy **OR** in its saved pre-purge
        `(seq, record_hash, ts)` anchors, (2) that boundary record's verified `record_hash` equals
        `pruned_head_hash`, and (3) its verified `ts` is at least 30 days (`anonymize_30d`) or 90
        days (`purge_90d`) old by aiserver's clock; otherwise aiserver raises `ALERT:
        wa_chain_tampered` (blocking forged early cuts).
      - Records covered by aiserver's own ledger purge **OR** a verified AMDServer `purge_90d` cut
        are legitimately absent; re-walks begin from the ledger's last purged `(seq, record_hash)`
        and verify every retained link above it.
    - **Numbers tier retention:** Follows the watcher's existing 30-day `status.json` history
      policy (W-R5 / W2).
    - **Monthly HMAC key rotation (secret handling):** The HMAC-SHA256 key (`key_id = YYYY-MM`) is
      stored root-only (`0600` in `/etc/gsmon/wa-hmac.key.d/YYYY-MM.key`, generated from
      `os.urandom(32)`), rotated on the 1st of each month, and unlinked (best-effort overwrite;
      CoW filesystems/SSDs do not guarantee physical erasure, so security relies on destroying the
      key only after its 90-day record window is purged) so old `source_hash` and `user_hash`
      values cannot be reversed. The key is a secret: NEVER in git, NEVER in an agent session,
      NEVER in a review brief.
  - **Detail record format (OWASP Logging Cheat Sheet & NIST SP 800-53 Rev. 5 AU-3):**
    - Every JSONL wrapper `{"record": ..., "pii": ...}` in the owner-only detail tier includes:
      - **When:** `ts` (UTC `YYYY-MM-DDThh:mm:ssZ`, synced clock via `adjtimex`/chrony)
      - **Where:** `host` (`"amdserver"|"aiserver"`), `service` (`"sshd"|"gatehouse"|"forebuilding"|"firewall"|"wa"`)
      - **Who:** `account_class` (`"admin"|"gsmon"|"gsstew"|"owner"|"household"|"tester"|"other"`),
        `user_hash` (`16-hex|null`, monthly-keyed HMAC-SHA256 using `key_id`, never unkeyed),
        `source_prefix` (IPv4 `/24` or IPv6 `/48` or `null` for local), `source_hash` (`64-hex`,
        monthly-keyed HMAC-SHA256), `key_id` (`YYYY-MM`), `country` (`"LOCAL"|null` in AMDServer's
        immutable chained record; public-IP ISO country codes live in aiserver's `country.jsonl`
        sidecar keyed by `(seq, record_hash)`), plus sibling `pii` (`{"source_ip", "nonce"}` on
        days 1–30, `null` on days 31–90)
      - **What:** `event` (`"ssh_login"|"gatehouse_signin"|"session_open"|"session_close"|"model_request"|"zero_session_activity"|"firewall_drop"|"heartbeat"|"retention_cut"`),
        plus on `retention_cut` records only: `cut_type` (`"anonymize_30d"|"purge_90d"`),
        `pruned_through_seq` (`uint64`), and `pruned_head_hash` (`64-hex`)
      - **Outcome:** `outcome` (`"accepted"|"refused"|"error"|"info"`)
      - **Chain:** `seq` (`uint64`), `prev_hash` (`64-hex`), `pii_commit` (`64-hex|null`),
        `record_hash` (`64-hex`)
    - **Strict exclusions (S11, GH-R21):** MUST NEVER record passwords, tokens, API keys, cookies,
      raw emails, user-agents, request URLs/query strings, or chat/prompt content.
  - **Alerts through W3 ntfy (proposed thresholds — owner decides in §8):**
    - `ALERT: wa_refused_burst`: `>= 10` refused attempts from one `source_hash` within 15 minutes
      (ships in WA.1 for SSH; extended to Gatehouse in WA.2; before internet exposure in WA.3, add
      a total-refusals threshold across all sources for distributed floods).
    - `ALERT: wa_new_country cc=<ISO>`: any accepted sign-in from a country code not in the
      owner's root-owned allowlist (`/etc/gs-watch/wa_known_countries.json`, proposed default
      `["LOCAL", "US"]`).
    - `ALERT: wa_zero_session_activity`: model generations (`>= 5`), SPM writes (`>= 1`), or
      unexpected outbound attempts (`>= 1`) while open sessions `== 0`, persisting across `> 15`
      minutes (two consecutive pulls; count-only in WA.1, alerting enabled in WA.2 once Gatehouse
      open sessions exist).
    - `ALERT: wa_odd_hour_tester` *(optional, disabled by default unless owner enables)*: tester
      sign-in during configured quiet hours (proposed `01:00–06:00` local time).
    - `ALERT: wa_chain_tampered`: hash mismatch, `pii_commit` mismatch (or premature `pii: null`
      under 30 days), `seq` rewind, sequence gap, head-hash mismatch, or forged early
      `retention_cut` during aiserver's detail verification.
    - `ALERT: wa_detail_stalled`: published `access.chain.seq` ahead of `delivered_through_seq`
      with no pull advancement for two consecutive pulls OR oldest unpulled backlog `> 60` minutes.
    - `ALERT: wa_logger_silent`: `access.chain.seq` fails to advance for `> 60` minutes by
      aiserver's clock across two consecutive evaluations while AMDServer `uptime_s` advances.
    - `ALERT: wa_retention_stale`: either host still holds non-null `pii` on records aged `> 32`
      days (checked directly on aiserver's copy and inferred for AMDServer from missing
      `anonymize_30d` cuts).
  - **Tester privacy notice (required before first tester joins):**
    - Before any tester is onboarded, the tester notice MUST state plainly: *"In the watcher's
      access records, we record security metadata: UTC timestamp, account/role class, a
      monthly-rotating keyed hash of your account ID, session open/close events, model-request
      counts, source IP address (kept in full in watcher records for about 30 days — stripped by
      daily retention after 30 days — then reduced to an IPv4 /24 or IPv6 /48 prefix and a
      monthly-rotating keyed hash for days 31–90, then deleted), derived country code, and access
      outcome. Gatehouse's own operational log keeps an installation-scoped stand-in device ID (no
      raw addresses). No chat content, prompts, character cards, passwords, or tokens are ever
      logged."* (S11, GH-R21. Note: AMDServer's size-capped system journal also records admin/SSH
      addresses separately; testers never have SSH access.)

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
  - Runs `gatehouse.watcher_collector.WatcherCollector` unmodified (imported via explicit
    `sys.path.insert(0, "/usr/local/lib/gatehouse/src")` under `python3 -IB`; watcher chat MUST NOT
    edit `gatehouse/src/`) under `gs-watch`.
  - **AMDServer handoff (owner decision, 2026-12-29 — revisit later if needed):** Add `gsmon` to
    the read-only `gh-watcher` group so `gsmon-dump`'s `gh-tail` reads
    `/var/lib/gatehouse/watcher/output.jsonl` (`gh-watcher:gh-watcher 0640` inside `0750` folder;
    `state.json` stays `0600`, unreadable to `gsmon`) directly, without a separate sync daemon.
    *Noted exception:* this bends the "no extra groups for `gsmon`" pattern for simplicity; if
    stricter separation is ever wanted, replace with a root `systemd.path` append-sync into
    `/var/lib/gsmon/gh-output.jsonl`.
  - **Schedule, liveness, and error handling (Note 1, R3-S4):**
    - Runs in a persistent daemon (`gs-watch-gh.service`, `StartLimitBurst=5`,
      `StartLimitIntervalSec=300` so a damaged mirror doesn't spam `copy_tampered` in an infinite
      restart loop), sleeping 60 s between cycles so `WatcherCollector`'s monotonic `_last_heard`
      clock stays alive.
    - Each 60 s cycle calls `pull_once()` followed by `check_liveness()`, catches transient sink /
      queue-persistence failures and retries on the next 60 s cycle (only `CollectorError` / damaged
      mirror exits the daemon). Only when a cycle completes **without** a caught sink/queue failure
      does it atomically update `/var/lib/gs-watch/data/gatehouse/last_cycle_at`
      (`gs-watch:gs-watch 0600`), so a persistently failing queue triggers `gh_collector_stale` after
      10 minutes (R3-S4, Note 4).
    - Once daily, calls `check_prefix()` paginating from `gh-tail 0`. The pager MUST raise its own
      `TransportError(Exception)` — **NOT a subclass of `OSError`** (because
      `WatcherCollector._guarded()` catches `OSError` as local mirror corruption) — on any
      SSH/network/timeout failure; the daemon catches `TransportError` and retries later.
  - **Transport (`pull(from_seq)`):** Calls `ssh gsmon@<amdserver> "gh-tail <from_seq>"` with the
    W-R6 line/byte/time caps (`1000` lines, `1048576` bytes, 15 s timeout). Enforces the same
    `1048576` byte cap on aiserver before passing lines to `WatcherCollector.pull_once()`.
  - **Storage:** Append-only mirror at `/var/lib/gs-watch/data/gatehouse/mirror.jsonl` and state at
    `/var/lib/gs-watch/data/gatehouse/collector_state.json` (`gs-watch:gs-watch 0600`, dir `0700`).
  - **ntfy sink, separate queue, durability, and flood cap (R2-S5, R3-S3):** `WatcherCollector`
    already delivers `single` before `summed`. The sink formats fixed-word messages only (with a
    non-raising fallback to fixed `event` name so formatting never blocks `check_liveness`),
    **durably appends the message to its own queue `/var/lib/gs-watch/data/alert_queue_gh.json`
    (raising ONLY if queue persistence fails, which the daemon catches and retries on the next 60 s
    cycle without losing the alert)**, and then delivers via `/run/gs-ntfy/ntfy.sock` within the
    same 5-second total delivery budget per cycle (R4 Note 3).
    - `single` channel → high-priority ntfy message prefixed `GH-SINGLE:`; capped at **20 messages
      per 5 minutes**. For critical events (`copy_tampered`, `watcher_stopped`, `log_tampered`,
      `passkey_approved`, `key_new_device`), the **first** occurrence of each event name in a
      5-minute window is always sent immediately regardless of the cap, while subsequent repeats of
      that same event within the 5-minute window roll into the fixed-word per-event count summary
      (`GH-SINGLE: overflow counts=<event>:<n>,...`) so a 2 s `log_tampered` loop cannot exhaust
      ntfy limits.
    - `summed` channel (`burst_summary`) → normal-priority ntfy message prefixed `GH-SUMMED:`.
    Gatehouse's `delivered` byte-offset cursor is independent of H2's alert de-duplication table so
    neither can suppress the other.

## 5. Checks

| ID | Proves | What must be observed |
|---|---|---|
| W-C1 | W-R8, W-R9 | Each threshold (unit down, `gpu_count_mismatch`, disk/mem, time offset, tailscale offline, kernel error from `_TRANSPORT=kernel` only, `cpu_high_60s_at` closing after 1 h, `heat_guard_stale`, `status_stale`, `hashes_stale`) fires on a synthetic test value and reaches the owner's phone via ntfy with fixed words only. |
| W-C2 | W-R8, W-R10, W-R13, W-R15 | Stopping a `required_units` unit (two fresh pulls → `"restart"`, including a second `llm-chat@*` enabled profile that has failed, while a unit not in `required_units` gets no `"restart"`; S4, F1), `front_closed == true` suppressing `stfront` restart (S7), raising a drop counter (`drop_service`, `drop_other`, `forward`, `spm` subuid `200000-265535` → `drop_service`, `st` multicast join → `kernel_mcast` with `drop_other == 0`, >6 pkt/min still drops in `egress.nft`), flushing `table inet egress` (`egress_rules_active == false` → `live_rules_mismatch` within ~20 min / one status+pull cycle), changing a hashed file in P, U (during and outside an update window), and S (`s_st_perms` stops only `sillytavern`; `s_stfront` emits `front_door = "close"` with `front_door_reason = "stfront_s_mismatch"` and NEVER `unit_actions["stfront"] = "stop"`; `spm-postgres` never appears in `unit_actions`; S7), and changing a live egress rule each produce the exact expected alert and latched state-file word; a subsequent clean pull does NOT unlatch `front_door = "close"` or emit `"restart"` for `stfront`; `steward_update_overdue` neither blocks `update_gate` nor flaps, fires on `run_finished_at == null` after `steward_armed_at + 8 days` with 7 clear days, does not reset `gate_clear_since` on a `< 2 h` block, does not falsely resolve on a gate block once open, and future `steward_armed_at > now + 60 s` alerts `config_invalid_steward_armed_at` (S1, S7, F2); `update_failed` fires on `failed_*`/`refused_egress_inactive`, does not block `update_gate`, and clears only on `ok_*` (F4); `containment_stfront_still_up` (for `active`/`activating`/`reloading`/`deactivating`), `containment_unit_still_up` (including after a reboot while latched), and `containment_mark_missing` evaluate on every fresh pull with `status.generated_at > first_emit + 60s` and close only when cleared or false (S2, S7, F3); `state_file_perm_bad` / `state_file_schema_invalid` / `state_file_write_failed` unlink the temp file and keep `latest_status.json` from showing a latch as cleared (S6, N-b, N-c, R3 Note 4); a planted leftover temp file for `state.json` or `latches.json` does not block subsequent writes (R2-1, R3-1); if saving `latches.json` fails once during a `drop_other` rise, the latch is still present after the next clean pull, and if all disk writes fail, the alert still reaches the phone from memory (R4-2); an Interface 4 hold suppresses all latches without hiding `change_window` alerts; a generated lowercase `latch_id` passes `unlatch.json` validation and clears exactly that one latch. |
| W-C3 | W-R8, W-R9, W-R15 | Stopping the pull (or freezing `status.json` `generated_at`) for 60 minutes raises `pull_missed` and **reaches the phone** while the pull timer is disabled (via the 10-minute liveness timer delivering the H2 queue itself; R4-1); a pull that hangs after SSH login times out in-process at 20 s and still writes a failed-pull `state.json`; when `/run/gs-ntfy/ntfy.sock` accepts connections and never replies, `state.json` is still written first, delivery stops within the 5 s budget, and alerts stay queued; the daily heartbeat never sends `all_green` when `last_pull_age_min > 60` or any alert is open, and includes `unreviewed_days=D` while `update.unreviewed == true` (R2-1, N4, R3-2, R3-3). |
| W-C4 | W-R6, W-R8 | An oversize (>16 KB) or malformed `status.json` (or missing hash category after W4) is refused with a fixed-code alert (no raw exception text) and latches `front_door = "close"`; an unreadable, symlinked, oversized, or malformed `spm-postgres` cgroup2 `cgroup.events` (or down `user@<uid>.service`) clamps cleanly to `spm-postgres` `failed`/`unknown` without poisoning `status.json`. |
| W-C5 | W-R2, W-R6 | `sshd -T -C user=gsmon,addr=<aiserver>` and `user=amdserveradmin,addr=<aiserver>` both show expected settings; `gsmon` from any other address is refused; `ssh gsmon@ 'id'`, shell, TCP/streamlocal forward, and unknown commands return 0 bytes and non-zero exit; `gsmon` has no `sudo`, no `systemd-journal`, and zero outbound/loopback access. |
| W-C6 | W-R12 | With a lowered test limit, `gs-heat-guard` writes `/var/lib/gsmon/heat-trip` first, then stops `llm-chat@*.service`; the unit stays stopped after a reboot (`AssertPathExists=!`); `llm-switch.sh` refuses at the top and reports the trip until the owner removes the trip file; `state.json` does NOT emit `"restart"` for `llm-chat` while tripped; an unreadable sensor sample does not reset the 60 s counter; a hung guard triggers `heat_guard_stale`. |
| W-C7 | W-R8 | A reboot with non-zero drops immediately after raises an alert; a counter decreasing with the same `boot_id` raises `counter_reset_same_boot` (and latches `front_door = "close"` when armed); a `drop_other` rise overlapping an active or finished `gs-update` run alerts `drop_other_during_update` without latching; a brief `egress_rules_active == false` during `update_active` skips counter comparisons and resumes against the last good snapshot without false `counter_reset_same_boot` or post-recovery rise (R4-S2); an update mark 30 s ahead of `status.generated_at` counts as active (R5-S1), while a mark `>= 10800` s old or `> 60` s ahead raises `update_stuck` and stops suppressing latches. |
| W-C8 | W-R9 | ntfy refuses reads and publishes without valid tokens (`401`/`403`); web UI disabled; `ss -tlnp` shows listening TCP socket ONLY on `<tailnet_ip>:2586` (no loopback listener, 0 SELinux AVCs); `gs-watch` publishes via `/run/gs-ntfy/ntfy.sock` (`2750` `tmpfiles.d`) while `osmon` gets `EACCES`; flooding bad tokens as `osmon` does NOT block alerts reaching the phone; non-200 publish queues and retries. |
| W-C9 | W-R1, W-R3, W-R15 | As `osmon`: reading `gs-watch`'s key, ntfy token/socket, logs, mirror, or state fails; writing `/var/lib/gs-cells/watcher-state/state.json` or `/var/lib/gs-cells/export/` fails; reading `/var/lib/gs-cells/export/latest_status.json` succeeds. As `gs-watch`: writing `/usr/local/lib/gs-watch/`, `/etc/gs-watch/`, `/var/lib/gs-watch/baselines/`, `/var/lib/gs-watch/control/`, or renaming `baselines/` fails. As `gs-steward`: reading a freshly atomically-replaced `state.json` via the **steward's strict validator** (`uid == gs-watch`, `gid == gs-steward`, `(mode & 0o7777) == 0o640`, `st_nlink == 1`, `O_CLOEXEC`) succeeds, and a `0644` file fails the check (S6, S7). |
| W-C10 | W-R7, W-R8 | A week of status snapshots stays under a few MB; journald caps and `su`-scoped logrotate configs pass `logrotate --debug` without errors. |
| W-C11 | W-R10, W-R11 | Owner's baseline refresh acquires `/run/gs-update.lock` (refusing if already held; Note 2), triggers `systemctl restart gsmon-hash.service && systemctl restart gsmon-status.service`, verifies `hashes.generated_at >= T_refresh` and `sha256(detail) == snapshot digest` (tested after an egress rule change `p_egress_live` AND after an interrupted install with `installing` only), writes accepted baselines before removing marks, refuses `NFT_CHECK_FAILED` / Bucket-S failure markers / a `ST_PERMS_FAIL` or missing `s_st_perms` rule (R4-S1) while allowing P/U partial acceptance; neither `gs-watch` nor `gs-steward` can run it; `detail` handles `%`-encoded paths (e.g. `bin/𝜋thon`) and rejects malformed lines or raw/decoded `..` paths; an oversized or killed Bucket-S child writes `S_HASH_FAILED:<cat>` and stops only that service without delaying P/U. |
| W-C12 | W-R16 | Modifying a watched aiserver path (incl. `~/.local/bin`, `~/.bashrc.d`, `~/.ssh/config`, `/usr/local/lib/gatehouse/`) raises `aiserver_selfwatch_mismatch`; a planted FIFO in `~osmon` does not hang self-watch; `gs-watch` cannot read `/etc/ntfy/server.yml` or `/etc/sudoers`. |
| W-C13 | W-R18 | `gh-tail` rejects non-digits, enforces line/byte/time caps, and signals truncation/overlong lines; tampering or truncation raises `GH-SINGLE: event=copy_tampered`; a network error during `check_prefix` raises non-`OSError` `TransportError` and retries without false `copy_tampered`; stopping Gatehouse watcher for >180 s raises `GH-SINGLE: event=watcher_stopped`; stopping `gs-watch-gh.service` for >10 min raises `gh_collector_stale` and blocks `HEARTBEAT: all_green`; transient sink failures retry without killing the daemon; `single` alerts are not delayed by `summed` bursts, first-in-5m critical events bypass the cap, and repeats roll into per-event overflow counts. |
| W-C14 | W-R17 | (If W9 ever built) Unknown report names, symlinks, hardlinks (`st_nlink > 1`), oversize requests, and rate-limit excess are refused; `detail <category>` is unreachable via diagnostics. |
| W-C15 | W-R19 | W8a `gs-aiserver-status` writes valid `status.json` (`root:root 0644`, `<= 16384` B) and keeps `state/` `0700` unreadable to `osmon`; polkit lets `osmon` run `systemctl start gs-aiserver-status.service` only (refuses `stop`/`restart`); hostile journal/audit fixtures (overlong lines, quotes, ANSI escape codes, fake `"graceful powerdown timed out"` or `"unit configures an IP firewall"` inside `comm=` or a forged user-session entry with `SYSLOG_IDENTIFIER=systemd`, symlinked `fence.invocation`) never crash, never echo raw text, and never spoof counts; `proving_ground.last_stop` distinguishes `graceful`/`forced`/`unknown` and `fence` distinguishes `verified` (with newline-terminated `fence.invocation`), `unverified`, and `stopped`; `selinux` splits AVCs into `proving_ground`/`system_other`/`user_session`/`other` both since-last and since-boot; `w8a_install.sh` passes `apply`/`check`/`rollback`. |
| W-C16 | W-R20 | **WA.1:** WA numbers tier in `status.json` contains zero raw IPs, usernames, emails, or chat text; tampering with one byte (including in `pii` via `pii_commit` or in a day 31–90 anonymized record), prematurely clearing `pii` under 30 days, deleting a record, rewinding `seq`, or appending a forged early `retention_cut` (< 30 d / < 90 d) triggers `wa_chain_tampered`; a genuine 30-day and 90-day retention cycle raises **no** alert with either host purging first and on a re-walk the next day; stalling `wa-tail` behind `access.chain.seq` triggers `wa_detail_stalled` without delaying `status` or `state.json`; stopping `access.chain.seq` advancement for >60 min by aiserver's clock while `uptime_s` advances triggers `wa_logger_silent` (even with a future-dated `last_record_at`); stale `pii` > 32 days triggers `wa_retention_stale`; 30-day `pii`-strip sets `"pii": null` on both hosts without breaking any `record_hash` link or allowing `/24` preimage recovery; 90-day purge removes expired records and unlinks the retired monthly HMAC key; synthetic SSH burst (`>= 10` refused) triggers `wa_refused_burst`; owner-only detail files are unreadable by `osmon` and excluded from `/var/lib/gs-cells/export/`. **WA.2 / WA.3:** Gatehouse `source` is re-HMAC'd with WA's monthly key; zero-session activity (WA.2) and offline MMDB zero-network lookup + `wa_new_country` (WA.3) trigger their exact W3 alerts. |

## 6. Interfaces

- **Watcher → Steward:** `/var/lib/gs-cells/watcher-state/state.json` (`nobility/CONTRACT_state_file.md`, Interface 1).
- **Steward S1 (`gs-update`) & S2 (`gs-stop-front`) → Watcher:** `/run/gs-update.lock` (`0600`, in-place), `/run/gs-update.running`, `/var/lib/gs-update/{installing,unreviewed,last-run.json}`, and `/var/lib/gs-front/closed` (`nobility/CONTRACT_state_file.md`, Interface 2).
- **Owner → Watcher & Steward:** Owner's baseline refresh (`nobility/CONTRACT_state_file.md`, Interface 3).
- **Owner → Watcher:** Change-window hold & unlatch (`/var/lib/gs-watch/control/{hold,unlatch}.json`, `nobility/CONTRACT_state_file.md`, Interface 4).
- **Watcher → Royalty / Agents:** `/var/lib/gs-cells/export/latest_status.json` (read-only numbers, fixed alert codes, active latch IDs).
- **Gatehouse (`gh-watcher`) → Watcher:** `/var/lib/gatehouse/watcher/output.jsonl` (`0640`, `gh-watcher` group) → `gh-tail` → `WatcherCollector`.

## 7. Increments (each needs D6 review and owner's go)

| # | Increment | Where | Deployed by | Depends on |
|---|---|---|---|---|
| W1 | Status writer (`gsmon-status.timer`, 5-min `p_egress_live` + `_TRANSPORT=kernel`), `gsmon-dump`, `20-gsmon.conf` (`Match all`), root-owned `authorized_keys`, journald caps, `su`-scoped logrotate (optional `w2_install.sh prep-key` first) | AMDServer | Royal chat (Titan window) | — |
| W2 | `gs-watch` account, `root:gs-watch 0750` parent, key made inside it, 15-minute pull job, 16 KB cap, freshness & strict schema check, 30-day history, missed-pull alert (logged until W3) | aiserver | Owner (root route) | W1 |
| W3 | Self-hosted `ntfy` (`<tailnet_ip>:2586` + `/run/gs-ntfy/ntfy.sock` via `2750` `tmpfiles.d`), fixed-word alerts, delivery retry queue, de-dup/repeat rules, daily heartbeat | aiserver | Owner (port & grant approved) | W2 |
| W4 | Daily hash timer (`gsmon-hash.timer`, P/U first, per-UID capped S with `setgroups([])`, `DIR`/`OTHER`, symlink-safe + `%`-encoded), buckets P/U/S (incl. `gsstew` paths, `s_st_perms`, secrets excluded from `p_gstories`), baselines, update-drift rule, owner-only `detail` pull, owner's baseline refresh | Both | Both | W3, Steward S1 |
| W5 | `gs-heat-guard.service` (`Restart=always`, `last_sample_at`), `AssertPathExists=!` trip file on `llm-chat@.service`, `llm-switch.sh` top-of-script check | AMDServer | Royal chat | W1 |
| W6 | Named drop counters (`drop_service` / `drop_other`, `spm` subuid `200000-265535` rule, `kernel_mcast`, standalone rate-limited log rule, destination classes, `kernel_ts_rs`, `gsmon`/`gsstew` → `drop_other`), 7-day arming week (with required operational + multicast tests) | AMDServer (`egress.nft`, bucket P) | Royal chat (coordinate `gsstew` UID with S2) | W3 |
| W7 | State file writer (`2750` setgid dir, `fchmod 0640` + `fstat` check, latches + precedence + Interface 4 hold/unlatch, validated against v1.0 golden `state.json` examples; N9) for steward; Royalty read-only export folder | aiserver | Owner | W3, frozen `CONTRACT_state_file.md` |
| W8 | aiserver self-watch root timer (`Persistent=true`, `RandomizedDelaySec=1h`, forked `setgroups([])` + `setresuid` for `~osmon`) + digest comparison | aiserver | Owner | W3 |
| W8a | aiserver log status (`gs-aiserver-status.service`/`.timer`, polkit `start`-only rule for `osmon`, numbers-only `/var/lib/gs-aiserver-status/status.json`, root-only `state/` cursors, Proving Ground stop/fence + SELinux AVC split + unit journal warnings + auth failures) | aiserver | Owner (root route) | — (no dependency on W1–W3) |
| W9 | *(Deferred, owner 2026-12-29)* Read-only named diagnostics | Both | Both | W7 |
| WG | Gatehouse collector: `gsmon` in `gh-watcher` read-only group + `gh-tail` in `gsmon-dump`, persistent 60 s `WatcherCollector` daemon (`StartLimitBurst=5`), daily `check_prefix()` with non-`OSError` `TransportError`, durable-queue + first-in-5m critical-event ntfy Unix-socket sink | Both | Royal chat + Owner | W3, Gatehouse G1 |
| WA.1 | Access & activity monitoring slice 1: `sshd` journal counts (`accepted`/`refused` by account class) + `wa_refused_burst` for SSH, count-only `zero_session_activity`, per-record SHA-256 hash-chained owner-only detail log (`pii` envelope + `pii_commit`) + 15-min `heartbeat` + `access.chain` head in `status.json`, recurring 15-min `wa-tail <after_seq>` pull (W-R6) + aiserver chain verifier (`wa_chain_tampered`, `wa_detail_stalled`, `wa_logger_silent`), automated 30-day `pii`-strip + 90-day purge on both hosts + monthly HMAC key rotation/destruction | Both | Royal chat + Owner | W1, W2, W3 (alerts) |
| WA.2 | Access & activity monitoring slice 2: Gatehouse sign-in counts, open sessions per role, re-HMAC of Gatehouse `source` with WA monthly key + `wa_refused_burst` for Gatehouse, `wa_zero_session_activity` alerting enabled, tester privacy notice published before first tester | Both | Royal chat + Owner | WA.1, G1, WG |
| WA.3 | Access & activity monitoring slice 3 (required before internet exposure): firewall source-class counters, forebuilding per-instance hashed `model_requests`, offline DB-IP Country Lite MMDB lookup + `country.jsonl` sidecar & 90-day purge on aiserver, `wa_new_country` alert (web-tester coverage depends on Gatehouse chat's IP/country decision) | Both | Royal chat + Owner | WA.2, W6, F5 |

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
   time (with `RandomizedDelaySec=1h`), including `/usr/local/lib/gs-{watch,steward}/`,
   `/usr/local/lib/gatehouse/`, `/etc/systemd/system/gs-*.{service,timer}`,
   `/etc/pam.d/{su,sddm,sudo}`, `~osmon/.local/bin/`, `~/.bashrc.d/`, `~/.ssh/config`, and
   `~osmonadmin/.ssh/`.
7. **Gatehouse drop bucket (WG / G1, 2026-12-30):** `gh-home` and `gh-front` count in
   `drop_service`; `gh-watcher` counts in `drop_other`.
8. **`llm-chat@*` restart rule (N1, owner 2026-12-30):** Approved — `gs-restart llm-chat` restarts
   the single enabled `llm-chat@*` profile and refuses if there isn't exactly one (`nobility/watcher/ANSWERS.md`).

**Still open:**
1. **Contract v1.0 owner freeze:** After one `hermes-goldfish` check of the v1.0 freeze pass
   (`CONTRACT_state_file.md` v1.0, `CONTRACT_state_file_examples.json`, `SPEC.md` v0.11), owner
   checks hashes and freezes v1.0 before W7 or S4 code is built.
2. **Next watcher code increment notes (from v0.8 & v0.9 reviews):**
   - Reject unknown keys in `gsmon-status`'s `last-run.json` parser (W1.1 gap).
   - Align `gsmon-status`'s `llm-chat@*` discovery with Contract §1.3 / F1 / N2 (active-like first,
     else single enabled instance, else `"not-found"`).
   - Replace `os.path.lexists` with `os.lstat` (treating only `FileNotFoundError` as absent) for
     `front_closed`, `unreviewed`, and `installing` so disk errors fail closed to `true` (N-e).
3. **WA owner decisions before WA.1 build (W-R20):**
   - Confirm proposed W3 alert thresholds (`wa_refused_burst >= 10 / 15 min`, `wa_new_country`
     allowlist default `["LOCAL", "US"]`, `wa_zero_session_activity > 15 min`,
     `wa_logger_silent > 60 min`, and whether optional `wa_odd_hour_tester` is enabled and its
     quiet hours).
   - Confirm offline country database choice (recommended: DB-IP Country Lite MMDB, CC BY 4.0,
     ~7 MB, zero credentials, run on aiserver at pull time).
   - Confirm tester privacy notice wording before any external tester joins.

## 9. Found on the live box (DNA discovery log)

Record dated environmental findings here during pre-wipe discovery (W1–W8) so 9a regrows the watcher
from this repo alone (including `p_egress_live` digest before/after an `nftables` upgrade, whether
`timeout 120` covers W4 hashing of `/opt` trees per N2, and any churn in
`.claude/settings.local.json` or `~/.local/bin/`):

- **2026-12-31 (W1 + S1 window on AMDServer):** `status.json` size was `2746` bytes; `openssh-server`
  was `10.6p1` (`sshd -T` emits CamelCase keywords); `time_sync` synced at `2` ms; `tailscale` online;
  `check` 30/30, 0 AVCs. W1 was rolled back because `systemctl --user show spm-postgres.service` from a
  system service hit a user-manager SELinux `status` denial (`init_t` vs `user_tmp_t` on Quadlet's
  `/run/user/<uid>/systemd/generator/spm-postgres.service`) — fixed in W1.4 by reading `populated` from
  `/sys/fs/cgroup/user.slice/user-<uid>.slice/user@<uid>.service/app.slice/spm-postgres.service/cgroup.events`
  (`restarts` reported as `0` since cgroup2 does not expose `NRestarts`). GPU and CPU sensor labels were
  not recorded before rollback and will be captured in the next W1 window.
- **2027-01-01 (W1 window on AMDServer, W1 live):** `status.json` `2746` bytes (schema 1); `check` ALL
  PASS with 32 `[PASS]` lines (reconciled: `12` `sshd -T` + `5` `gsmon` account/egress + `8` file
  modes/SELinux + `3` `gsmon-dump` & conditional `spm`-linger gate + `4` journald/logrotate/timer &
  conditional `ausearch` = `32` on AMDServer; `31` when either `spm`-linger or `ausearch` is absent);
  0 AVCs after `gsmon-status` and after `logrotate`. **Sensor labels** (hwmon): `amdgpu` x2 `edge,junction,mem`
  (slots `0c`, `0f`); `k10temp` `Tctl,Tccd1,Tccd2`; `nvme` `Composite,Sensor 2`; `asus_wmi_sensors` (8 board
  labels incl. CPU, VRM, chipset, water in/out); `ucsi_source_psy_*` and `asus` without temp labels.
  `llm-chat@` discovery: one instance, `llm-chat@hauhau`. `nft -j list sets inet`: `tailscaled_cg` and
  `update_cg` typed `cgroupsv2`, `nonpublic4` `ipv4_addr`, `nonpublic6` `ipv6_addr`. Kernel: 2 lines at
  priority err this boot (uptime ~64 h), 159 `amdgpu` lines; `kernel_errors` categories (aer, gpu_reset,
  gpu_ring_timeout, mce) all 0. Drops since boot: `st` 4 (its DNS attempts at start, as since H1a), all
  others 0. `time_sync` 2 ms (chrony tracking 0.7 ms at step A).
- **2027-01-01 (W2 first try on aiserver, rolled back):** 10/10 file hashes matched in `/root/run/w2/`;
  `apply` completed and generated the `gs-watch` key; `check` failed on 1 line (`reason=spawn_error`,
  SELinux AVC denying `init_t` `{ execute }` on `ssh_exec_t`). Root cause: `/usr/local/lib/gs-watch/*`
  is labelled `lib_t` (`/usr/local/libexec/` is `usr_t`), so systemd did not transition either W2 unit
  to `unconfined_service_t` (both ran in `init_t`); `/usr/local/sbin` and `/usr/local/bin` are `bin_t`,
  and on Fedora 45 aiserver `/usr/local/sbin` is a symlink to `bin` (`readlink -f /usr/local/sbin` →
  `/usr/local/bin`), so both executables physically live in `/usr/local/bin` (`bin_t`) and resolve
  both sides before mapping to `/usr/local/lib/gs-watch`.
  Rolled back cleanly (0 AMDServer changes, both timers inactive); fixed in W2.1 by moving both
  executables to `/usr/local/sbin/` (`bin_t`), keeping `schema.py` in `/usr/local/lib/gs-watch/`, and
  adding `bin_t`, post-exec `unconfined_service_t` (not `init_t` via `/proc/self/attr/current`),
  and `auditd` + `ausearch` 0-AVC checks to `w2_install.sh check`.
- **2027-01-01 (W2.1 retry, W2 live):** `apply` reused the kept key; `check` all OK (`bin_t`,
  `unconfined_service_t` for both units, 0 AVCs). AMDServer `authorized_keys/gsmon` 1 line, 130 B, `etc_t`;
  W1 `check` 32 `[PASS]`; `gsmon` from 127.0.0.1 refused (1 line). First pull `pull_ok` `2746` bytes, status
  age `58` s, `history_pruned=0`; the first try's `pull_missed` (age 466 min) resolved on that pull. 0 AVCs on
  both machines.

## 10. Changelog

- `0.16` (2027-01-01, W2.1 SELinux executable layout): Updated `W-R1` to place aiserver watcher
  executables in `/usr/local/sbin/` (`bin_t`) while keeping shared modules (`schema.py`) in
  `/usr/local/lib/gs-watch/` (`0644`, imported from that fixed path); recorded the 2027-01-01 W2
  first-try SELinux rollback in §9.

- `0.15` (2027-01-01, WA access & activity monitoring spec): Added `W-R20` / `W-C16`, `access` in
  `W-R5`, `wa-tail <after_seq>` in `W-R6`, and staged `WA.1`–`WA.3` rows in §7: two-tier monitoring
  (agent-safe numbers in `status.json` `access` + owner-only E-D4 detail via `wa-tail`), per-record
  SHA-256 hash chain with out-of-band `pii` envelope + `pii_commit`, off-box verification,
  `wa_detail_stalled`/`wa_logger_silent`/`wa_retention_stale` alerts, automated 30-day `pii`-strip
  and 90-day purge on both hosts with single-writer `retention_cut` + aiserver pre-purge anchors
  (CIS Controls v8 Control 8), OWASP Logging Cheat Sheet & NIST SP 800-53 AU-3 record format,
  offline DB-IP Country Lite MMDB sidecar on aiserver, Gatehouse `GH-R21` re-HMAC boundary,
  proposed W3 alert thresholds, and tester privacy notice.

- `0.14` (2026-12-31, W1.4 / W1.4.1 cgroup2 `spm-postgres` + `adjtimex` docs): Replaced the
  `systemctl --user` `spm-postgres` query in W-R4 and W-C4 with the kernel cgroup2 `cgroup.events`
  rule (`app.slice/spm-postgres.service`, `restarts` always `0`), documented its availability-only
  and crash-loop limits (no alert on `spm-postgres.restarts`; delegated subtree trust boundary),
  and recorded W1 live-box findings in §9.

- `0.13` (2026-12-30, W8a aiserver log status + Contract v1.1 alignment): Added `W-R19` (W8a
  `gs-aiserver-status.service`/`.timer`, polkit `50-gs-aiserver-status.rules`, numbers-only
  `/var/lib/gs-aiserver-status/status.json`, root-only `state/` cursors, Proving Ground `last_stop`
  and `fence`, SELinux AVC split, unit journal warnings + IP-filter-unsupported count, failed units
  and `sudo`/`su` auth failures), `W-C15`, and W8a increment row in §7; aligned Contract v1.1
  non-blocking `fb_cred_mismatch` and `fb_counters_invalid` in W-R8.

- `0.12` (2026-12-30, Contract v1.1 draft): Aligned with `CONTRACT_state_file.md` v1.1 draft and
  `castle/forebuilding/SPEC.md` §1.6: added `forebuilding` to `units`, `drops.per_account`
  (routing to `drop_service` in W6), `unit_actions` (both `"stop"` and `"restart"`), `p_egress_files`
  (`/etc/nftables/egress.forebuilding.nft`), `p_units` (`forebuilding.service`, drop-in, wants,
  `/etc/tmpfiles.d/forebuilding.conf`), and Bucket S (`s_forebuilding`); added
  `forebuilding.cred_mismatch_total` in `status.json` and `ALERT: fb_cred_mismatch` (S12-R15).
  Rollout follows §4.2 (aiserver validator updated before AMDServer emits the new fields).

- `0.11` (2026-12-30, v1.0 freeze pass): Aligned with `CONTRACT_state_file.md` v1.0 and golden
  examples fixture `nobility/CONTRACT_state_file_examples.json` (N9); added liveness-timer
  in-memory delivery fallback on flock timeout / queue save failure (Round 5 Note 1); marked owner
  N1 decision (`llm-chat@*` single enabled profile) and Steward fit confirmation (`3a4cbb27`) as
  decided.

- `0.10` (2026-12-30, Round 5): Aligned with `CONTRACT_state_file.md` v0.9 Round 4 (royal D6 review
  S1–S7 / N1–N10, Round 1 F1–F4 / N-a–N-g, Round 2 R2-1–R2-2 / N1–N8, Round 3 R3-1–R3-3 / Notes
  1–5, and Round 4 R4-1–R4-2 / Notes 1, 3–5, `docs/audits/contract_state_file_0.9_r{1,2,3,4}_claude.md`):
  made the 10-minute liveness timer deliver the H2 queue itself within the 5 s budget (R4-1); added
  non-aborting failure handling across the five pull-cycle steps, in-memory alert fallback, and
  holding counter/unlatch baselines until `latches.json` saves (R4-2); raised `TimeoutStartSec=60s`,
  extended 5 s delivery budget to `gs-watch-gh`, and added fail-closed `latches.json` read rule (R4
  Notes 1, 3–5); generalized random-suffix / pre-unlink atomic writes across all writers + `latches_write_failed` / `state_file_write_failed`
  (R3-1, R3 Note 4); ordered pull-cycle writes (`latches.json` → `state.json` → export → queue →
  5 s bounded ntfy delivery; R3-2); serialized H2 alert queue with `flock` and scoped 10-minute
  liveness timer away from `latches.json`/`state.json` (R3-3, R3 Note 3); added `llm-chat@*`
  multi-running tie-break, `update_failed` changed-reason alert, and `unreviewed_first_seen_at` /
  accepted-pull `last_pull_age_min` definitions (R3 Notes 1–3); made `steward_update_overdue` and
  `update_failed` non-blocking, single-send + daily-heartbeat (N3), defined `steward_update_overdue`
  via `steward_armed_at` (set by owner at S4 deploy/check; alerting if `> now + 60 s`; N6) +
  `gate_clear_since` (reset only after `> 2 h` blocked, never falsely resolved by gate changes) +
  `null` using `steward_armed_at` alone (S1, F2, F4); added `containment_unit_still_up` and
  `containment_mark_missing` and widened `containment_stfront_still_up` to `{active, activating,
  reloading, deactivating}` evaluated on every fresh pull with `status.generated_at > first_emit +
  60 s` until false or cleared (S2, F3); unified re-apply rule (`gs-stop-front` and `gs-stop` on
  every new `generated_at` while latched; R2-2); added 20 s in-process SSH timeout, kill-surviving
  `pull_missed` check, strict `HEARTBEAT: all_green` rules and `unreviewed_days=D` (R2-1, N4);
  aligned front-door reopen order including hand-close skip and `state.json`-before-export rename
  order (S3, N-a, N-b); restricted `"restart"` to `required_units` and noted `gs-stop-front`
  hand-close side effect (S4, N-g); aligned `llm-chat@*` per-purpose rule with `"not-found"`
  fallback and owner confirmation tracked in §8 (S5, F1, N1, N2); added pre-rename strict
  validation + `fchmod 0640` + `fstat` `st_gid` check + temp unlink on failure (S6, N-c); expanded
  W-C2, W-C3, and W-C9 checks (S7, F1–F4, R2-1, R3-1–R3-3); updated `front_closed` W-R5 wording,
  kept `gsmon-hash && gsmon-status` chained in `s_st_perms` add-user flow, added W4 `timeout 120`
  discovery item, noted `s_spm` runbook for `spm-postgres`, golden `state.json` examples for W7,
  and W1.1 unknown-key / `lstat` / `llm-chat@*` follow-ups (N2, N3, N7, N9, N10, N-d, N-e, N-f,
  N5). Also records two `0.9`/W1.1 items omitted from the `0.9` entry: 5→10-minute `20-gsmon.conf`
  dead-man (W-R2) and always-present `gatehouse-*` `not-found` keys (W-R5).

- `0.9` (2026-12-30): Aligned with `CONTRACT_state_file.md` v0.8 (Steward review M1–M8) and E8 rev
  0.13: removed `spm-postgres` from `unit_actions` and restricted `stfront` in `unit_actions` to
  `"restart"` only (`s_stfront` latches `front_door = "close"`, `stfront_s_mismatch`; M1); explicit
  `chmod 0640` before rename on `state.json` (M2); added `front_closed` to `status.json` schema and
  suppressed `stfront` restart while `front_closed == true` (M3); added `20-gsmon.conf` and
  `25-gsstew.conf` to `p_admin_auth` (E8 rev 0.13); added `steward_update_overdue` and
  `containment_stfront_still_up` alerts (M7); recorded Gatehouse drop bucket decision.
- `0.8` (2026-12-30): Folded in Claude D6 Round 5 finding R5-S1 and Notes 1–2
  (`docs/audits/watcher_spec_review_claude_r5.md`): fixed `-60 <= status.generated_at - mark <
  10800` bound + 30 s test in W-C7 (R5-S1); required `egress_rules_active == true` on hold-release
  pull (Note 1); fixed expected `s_st_perms` rule list owned by refresh tool (Note 2).
- `0.7` (2026-12-30): Folded in Claude D6 Round 4 findings
  (`docs/audits/watcher_spec_review_claude_r4.md`, R4-S1, R4-S2, Notes 1–6): explicit
  `SHA256("ST_PERMS_PASS:<rule>")` / `SHA256("ST_PERMS_FAIL:<rule>")` digests + missing-rule check
  (R4-S1); skip counter comparisons when `egress_rules_active == false` and resume from last good
  snapshot (R4-S2); future-dated `> 60 s` update marks trigger `update_stuck` + W-C7/W-C11 tests;
  `last_cycle_at` updated only on clean cycles without sink failure; `/live/nft/<type>/<name>/<n>`
  pseudo-paths; wording alignment in contract §1.3, W-R9, W-R15, §7.
- `0.6` (2026-12-30): Folded in all Claude D6 Round 3 findings
  (`docs/audits/watcher_spec_review_claude_r3.md`, R3-B1, R3-S1–S5, Notes 1–6): unified `<64-hex>
  /<path>` `detail` line format with fixed pseudo-paths (`/live/nft/...`, `/live/firewalld/...`,
  `/check/st_perms/...`) and interrupted-install refresh handling (R3-B1); 3-hour cap on
  `update_active` (`update_stuck`) + `flock -n /run/gs-update.lock` in refresh (R3-S1); aligned
  contract §1.3 with `update_active` and `kernel_mcast` exemptions (R3-S2); separate H2/GH alert
  queues + first-in-5m critical exemption rolling repeats into per-event overflow (R3-S3);
  daemon catches sink failures + `last_cycle_at` / `gh_collector_stale` check (R3-S4); hold
  release requires exported `status.generated_at` later than change/refresh + new-user `gsmon-hash`
  restart (R3-S5); `unlatch.json` 4096B cap + `issued_at <= now + 60`, removed `p_perms` overlap,
  `/etc/cron.allow` discovery note, `Type=oneshot` + `restart` on both hash & status, independent
  `forward` evaluation (Notes 1–6).
- `0.5` (2026-12-30): Folded in all Claude D6 Round 2 findings
  (`docs/audits/watcher_spec_review_claude_r2.md`, R2-B1–B5, R2-S1–S7, Notes 1–9): `/run/gs-update.running`
  + `active_run_started_at`/`installing_since` in `status.json` + narrow `/etc/ld.so.conf.d/llama-cpp.conf`
  to P (R2-B1); refresh always restarts `gsmon-hash` at `T_refresh` + handles interrupted
  `installing` (R2-B2); compact lowercase per-(reason,category) latch IDs + unlatch merge (R2-B3,
  Note 6); `tmpfiles.d` `2750` `/run/gs-ntfy` + tailnet-only ntfy HTTP listener dropping
  `systemd-socket-proxyd` (R2-B4, R2-S2); `kernel_mcast` IGMP/MLD drop counter + explicit `p_perms`
  list excluding `/var/lib/{st,spm,llm,stfront}` (R2-B5); consistent hold rules + `issued_at <=
  now + 60` + wait for 1 fresh pull before removing hold (R2-S1); 10 s `nft` retry + `After=egress-rules`
  + `egress_last_bad_at` + alert-only during `update_active` (R2-S3, Note 3); Bucket-S failure
  marker on any non-clean child exit + partial P/U acceptance (R2-S4); Gatehouse durable-queue
  sink, exempt critical events, per-event overflow counts, non-`OSError` `TransportError` (R2-S5,
  Note 1); directory-result-only `s_st_perms` + new-user hold flow (R2-S6); exclude secrets folders
  from `p_gstories` (R2-S7); `setgroups([])`, alert closing rules, `/etc/subuid`/`/etc/subgid`,
  `~/.config/containers/*.conf` (Notes 2, 4, 7, 8).
- `0.4` (2026-12-30): Folded in all Claude D6 Round 1 findings (`docs/audits/watcher_spec_review_claude_r1.md`,
  B1–B6, S1–S11, N1–N9).
- `0.3` (2026-12-29): Recorded owner decisions on §8 items 1–6.
- `0.2` (2026-12-29): Folded in initial Carbon pre-review findings (F1–F12, N1–N4).
- `0.1` (2026-12-29): Initial draft of `cells/watcher/SPEC.md` and `cells/CONTRACT_state_file.md`.
