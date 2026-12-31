# Contract: Watcher–Steward State File, Update Marks, Baseline Refresh, and Control

Version 1.1 (**frozen by the owner, 2026-12-31**; extends v1.0 for `forebuilding` per
`castle/forebuilding/SPEC.md` §1.6). Drafted by the watcher chat (`nobility/watcher/SPEC.md` v0.12–v0.13).
Paired with the golden `state.json` examples fixture `nobility/CONTRACT_state_file_examples.json` (v1.1,
`3fb46b52…0e00`, 25 + 7 cases). v1.0 (`22fc372d…0950`) is superseded; any change after this freeze
requires a new version reviewed by both chats and approved by the owner.

Governing documents: Plan E revision 0.5 (`docs/plans/drafts/11_plan_E_rev_admin_seat.md`), E8 rev
0.13 (`docs/plans/drafts/09_plan_E8_controls_v0.1.md`), Seed 0.8
(`docs/plans/drafts/nobility_seed.md`), `nobility/README.md`.

## Shared format and safety rules

- **Strict JSON:** UTF-8, single JSON object, no duplicate keys, no unknown keys, no trailing bytes,
  no `NaN`/`Infinity`. Integers MUST NOT be booleans.
- **Timestamps:** UTC ISO-8601 `YYYY-MM-DDThh:mm:ssZ`.
- **Numbers and fixed words only (E-D4):** No free text, no shell arguments, no file paths, no
  journal lines, no chat or card content. Parser errors MUST be fixed error codes only, never raw
  exception text or offending input tokens.
- **Atomic writes (R3-1):** Every writer in both cells creates a temporary file in the same
  directory with `O_CREAT | O_EXCL | O_NOFOLLOW`, using a **unique random suffix** (preferred,
  matching W1.1 `gsmon-status`) OR, where there is strictly one writer, unlinking any stale
  fixed-name temp file before creating it. It writes full bytes, `fsync`s the file, atomically
  `rename`s it into place, and `fsync`s the parent directory; on any error before `rename`, it
  unlinks the temporary file. This guarantees a process killed with `SIGKILL` can never leave a
  temp file that breaks `O_EXCL` on later cycles (for `state.json`, `latches.json`,
  `/var/lib/gs-front/closed`, or any other contract file).
- **Safe reads (S6):** Every reader opens with `O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC`,
  verifies `S_ISREG` via `fstat`, verifies the exact file ownership, permissions, and link count
  required by each interface (for Interface 1 `state.json`: `uid == gs-watch`, `gid == gs-steward`,
  `(st_mode & 0o7777) == 0o640`, and `st_nlink == 1`), and enforces the hard byte cap before
  parsing.
- **Fail closed:** Any missing, unreadable, symlinked, oversize, malformed, or stale file causes the
  consumer to take **no update and no action**.

---

## Interface 1: Watcher → Steward state file (on aiserver)

The watcher writes this file after every pull cycle (including failed SSH pulls); the steward reads
it before any scheduled update or action.

### 1.1 Path and permissions

| Path | Owner:Group | Mode | Purpose |
|---|---|---|---|
| `/var/lib/gs-cells/` | `root:root` | `0755` | Shared parent directory for cell interfaces |
| `/var/lib/gs-cells/watcher-state/` | `gs-watch:gs-steward` | `2750` | Setgid state directory (`gs-watch` writes; newly created `state.json` inherits group `gs-steward`; `gs-steward` reads; `osmon` has no access) |
| `/var/lib/gs-cells/watcher-state/state.json` | `gs-watch:gs-steward` | `0640` | The state file |

`gs-watch` MUST NOT be in group `gs-steward` (the setgid `2750` directory supplies the shared
group on `state.json`). Following the shared atomic-write rule (R3-1: random temp suffix, or
unlinking any stale fixed-name `.state.json.tmp` before `O_CREAT | O_EXCL | O_NOFOLLOW`), before
atomic `rename` into `/var/lib/gs-cells/watcher-state/state.json`, `gs-watch` MUST validate the
serialized bytes against the strict contract validator (raising fixed alert
`state_file_schema_invalid` and aborting on failure; N-c), call `fchmod(fd, 0o640)` on the open
temporary file descriptor (M2: default `0022` umask would produce `0644`, which the steward
rejects), and then call `fstat(fd)` to verify `st_gid == gs-steward` (S6: setgid inheritance fails
silently if someone `chmod`s the directory). On any validation, `fchmod`, `fstat`, or write
failure, `gs-watch` MUST unlink the temporary file, MUST NOT rename it, and MUST raise the
corresponding fixed alert (`state_file_schema_invalid`, `state_file_perm_bad`, or
`state_file_write_failed`; R3 Note 4). Likewise, if saving `/var/lib/gs-watch/data/latches.json`
fails, `gs-watch` MUST raise `latches_write_failed` and keep `update_gate = "blocked"` (R3-1).
`gs-watch` MUST rename `state.json` **before** updating `/var/lib/gs-cells/export/latest_status.json`,
and the export MUST show a latch as cleared ONLY if that `state.json` rename succeeded (N-b). The
steward's reader MUST enforce the exact predicate: open with `O_RDONLY | O_NOFOLLOW | O_NONBLOCK |
O_CLOEXEC`, `S_ISREG`, `uid == gs-watch`, `gid == gs-steward`, `(st_mode & 0o7777) == 0o640`, and
`st_nlink == 1` (S6). `osmon` MUST NOT be in group `gs-watch` or `gs-steward`, and MUST NOT be able
to read or write anything inside `/var/lib/gs-cells/watcher-state/`.

### 1.2 Size cap and freshness

- **Maximum size:** `4096` bytes.
- **Maximum age:** `2400` seconds (40 minutes, 2.5× the 15-minute pull interval) measured as
  `now_utc - generated_at`.
- **Maximum future skew:** `60` seconds (`generated_at - now_utc <= 60`).
- If the file is missing, fails any safe-read check, fails schema validation, is older than 2400 s,
  or is more than 60 s in the future, the steward MUST fail closed: treat as
  `update_gate = "blocked"`, `front_door = "normal"`, `unit_actions = {}`.

### 1.3 Schema (`version: 1`)

All top-level fields are required; no extra fields are permitted.

| Field | Type | Allowed values / format | Meaning |
|---|---|---|---|
| `version` | int | `1` | Contract schema version |
| `generated_at` | string | UTC `YYYY-MM-DDThh:mm:ssZ` | Time on aiserver when the watcher wrote this file |
| `source_status_at` | string \| null | UTC or `null` | AMDServer's `status.json` `generated_at` snapshot timestamp (never aiserver's `state.json` write time; M8), or `null` if the last pull failed or was stale/invalid. Cross-field invariants (N4, steward MUST reject violations): non-null iff `boot_id` is non-null; when non-null, `source_status_at <= generated_at + 60`; when `null`, `update_gate == "blocked"`, `unreviewed_on_castle == true`, and `unit_actions` contains zero `"restart"` entries |
| `boot_id` | string \| null | `^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$` or `null` | AMDServer's current `boot_id` from `status.json`, or `null` if no valid pull (non-null iff `source_status_at` is non-null; N4) |
| `update_gate` | string | `"clear"` \| `"blocked"` | `"clear"` ONLY when the last pull succeeded and is fresh, no hold is active, zero blocking alerts/triggers/latches are open (non-blocking alerts that do NOT block `update_gate`: contained `drop_service` summaries, `kernel_mcast`, `steward_update_overdue`, `update_failed`, and v1.1 `fb_cred_mismatch` / `fb_counters_invalid` — `fb_cred_mismatch` closes on the next pull with zero delta, `fb_counters_invalid` closes when `counters.json` is valid again; S1, F4, v1.1), and `unreviewed_on_castle` is `false`. Otherwise `"blocked"` |
| `unreviewed_on_castle` | bool | `true` \| `false` | Mirrors whether `/var/lib/gs-update/unreviewed` OR `/var/lib/gs-update/installing` exists on AMDServer (`true` if pull failed or unknown) |
| `front_door` | string | `"normal"` \| `"close"` | `"close"` when any armed host-level trigger (seed 2d) or an `s_stfront` mismatch (N5) is active **outside a valid hold and outside the `update_active` exemptions (W-R8)** OR already latched; `"normal"` otherwise |
| `front_door_reason` | string \| null | Fixed enum below when `front_door == "close"`; `null` when `"normal"` | Audit/logging code for why `front_door` is `"close"`; steward acts solely on `front_door == "close"` |
| `unit_actions` | object | Map of `<unit_key>` → `"stop"` \| `"restart"` (may be `{}`) | Contained-in-place unit actions requested by the watcher |

#### Allowed `front_door_reason` values

- `"bucket_p_mismatch"` — hash or root/admin permission (`perm_checks_ok == false`) mismatch in bucket P.
- `"bucket_u_mismatch_outside_update"` — hash mismatch in bucket U outside an unreviewed update window.
- `"live_rules_mismatch"` — normalized live `table inet egress` (`p_egress_live`) changed without a baseline refresh, OR `egress_rules_active == false` (unit inactive or table/hooks missing); alert-only during `update_active` (W-R8).
- `"drop_other_nonzero"` — armed `drop_other` counter rose (or non-zero after boot) outside an update run overlap.
- `"forward_drop_nonzero"` — armed `forward` chain counter rose (or non-zero after boot).
- `"counter_reset_same_boot"` — armed `drop_other` or `forward` counter decreased within the same `boot_id` outside a valid change-window hold (snapshots with `egress_rules_active == false` skip counter comparisons so the next good snapshot compares against the last good one; W-R8).
- `"status_schema_invalid"` — pulled `status.json` failed strict schema validation (or missing expected hash category after W4).
- `"status_oversize"` — pulled `status.json` exceeded the 16 KB hard cap.
- `"stfront_s_mismatch"` — Bucket-S mismatch in `s_stfront` (`stfront` is closed exclusively via `front_door == "close"`, never via `unit_actions["stfront"] = "stop"`; M1).

#### Latching and precedence rules

- **Host-level trigger latch:** Once any armed host-level trigger fires outside a valid
  change-window hold (Interface 4) — and outside the `update_active` alert-only exemptions for
  `drop_other` and `live_rules_mismatch` (W-R8, capped at 3 hours) — the watcher MUST latch
  `front_door = "close"` (with one latch entry per `(reason, category)`, each with a unique
  lowercase `latch_id`, and `update_gate = "blocked"`) in persistent local state across all
  subsequent pull cycles until cleared via Interface 4's owner-only unlatch mechanism. A subsequent
  clean `status.json` MUST NOT clear `front_door = "close"`.
- **Persistent front-door mark & reboot while latched (M3, R2-2):** On `front_door == "close"`, the
  steward's `gs-stop-front` atomically writes `/var/lib/gs-front/closed` (`root:root 0644`, failing
  open to still stop `stfront` if the disk is full), and `stfront.service` carries
  `/etc/systemd/system/stfront.service.d/20-gs-front-closed.conf`
  (`AssertPathExists=!/var/lib/gs-front/closed`, bucket P) so a reboot cannot reopen a closed front
  door. While `front_door == "close"` is latched, the steward invokes `gs-stop-front` on **every**
  new `generated_at` without checking `stfront`'s state first (the wrapper is idempotent if
  `stfront` is already stopped, and retries writing a missing `/var/lib/gs-front/closed` mark;
  R2-2). The watcher MUST NOT emit `unit_actions["stfront"] = "restart"` whenever `front_closed ==
  true` (as reported by `status.json`; Interface 2).
- **Bucket-S stop latch (F3, R2-2):** A Bucket-S mismatch (including `s_st_perms` or a Bucket-S
  child cap/failure marker) latches `unit_actions[u] = "stop"` for the affected listed service
  unit(s) (except `s_stfront`, which latches `front_door = "close"` with `front_door_reason =
  "stfront_s_mismatch"`; M1) until cleared by the owner's baseline refresh (Interface 3) or
  Interface 4 unlatch. While `unit_actions[u] == "stop"` is latched, the steward invokes `gs-stop
  <u>` on **every** new `generated_at` without checking unit state first (the wrapper is idempotent
  if the unit is already stopped, and re-stops any enabled unit that restarted after a reboot;
  R2-2).
- **`unit_actions` precedence:**
  1. While `front_door == "close"`, OR `egress_rules_active == false`, OR a change-window hold
     (Interface 4) is active, OR the pull failed/was stale, the watcher MUST emit **zero
     `"restart"` actions** for any unit (latched `"stop"` actions remain). *(Steward defense in
     depth, confirmed at `3a4cbb27`: when `source_status_at` is non-null, a `state.json` combining
     `front_door == "close"` with a `"restart"` entry is **valid** — the steward honours
     `front_door == "close"` and any `"stop"` actions while ignoring `"restart"`. Violations of
     the N4 cross-field rules, including any `"restart"` when `source_status_at` is `null`, and
     `"stfront": "stop"` remain **invalid**; see `nobility/CONTRACT_state_file_examples.json`.)*
  2. `"stop"` strictly overrides `"restart"` for the same unit.
  3. While `heat_guard.tripped == true`, the watcher MUST NEVER emit `"restart"` for `"llm-chat"`.
     While `front_closed == true`, the watcher MUST NEVER emit `"restart"` for `"stfront"` (M3).
  4. On a transient SSH transport failure or `status_stale` pull, the watcher MUST still write a
     fresh `state.json` (`generated_at = now`, `source_status_at = null`, `update_gate = "blocked"`,
     `unreviewed_on_castle = true`, preserving any latched `front_door` and `"stop"` actions, and
     emitting zero `"restart"` actions).
  5. Otherwise, `"restart"` is emitted ONLY for listed stack units that are **also in
     `required_units`** (`/etc/gs-watch/config.json`; S4) and report `active` equal to `"failed"`
     or `"inactive"` on **two consecutive fresh, valid pulls** (never on `"activating"`,
     `"reloading"`, or a single transient pull). Once `front_door` is unlatched via Interface 4
     **and** the owner has cleared `/var/lib/gs-front/closed` on AMDServer (M3, S3), this rule
     allows the steward to restart `stfront` if it is in `required_units` and remains `"inactive"`
     across two fresh pulls (or the owner restarts it directly).
     - **Owner hand-stop procedure (S4, N-g):** To close the front door intentionally by hand without
       automation reopening it, the owner runs `/usr/local/sbin/gs-stop-front` as root on
       AMDServer; it writes `/var/lib/gs-front/closed` so `front_closed == true` suppresses
       `stfront` restarts persistently. *(Note: while `stfront` remains in `required_units`,
       closing it by hand still raises the required-unit alert and blocks `update_gate` until
       reopened or removed from `required_units`; N-g.)* To keep any other unit stopped by hand,
       place an Interface 4 hold (up to 4 h) or remove that unit from `required_units`.

#### Allowed `unit_actions` keys and values (M1, M7, v1.1 forebuilding)

- **Keys** (fixed symbolic unit names; v1.0 list confirmed by owner 2026-12-30 in
  `nobility/steward/ANSWERS.md` Decision 1; `"forebuilding"` added in v1.1 per
  `castle/forebuilding/SPEC.md` §1.6):
  `"stfront"`, `"sillytavern"`, `"spm-proxy"`, `"spm-engine"`, `"llm-chat"`, `"llm-embed"`,
  `"forebuilding"`.
  - **`"forebuilding"` (v1.1):** Both `"stop"` and `"restart"` are valid. Steward maps
    `"forebuilding"` → `forebuilding.service` in `gs-svc` (`gs-stop` / `gs-restart`) and
    `/etc/sudoers.d/gsstew`, subject to the existing 1-restart-per-24h cooldown and stop-at-limit
    rule. Per §4.2 schema rollout order, aiserver/steward validators MUST accept `"forebuilding"`
    before AMDServer's `gsmon-status` or the watcher emits it.
  - **Excluded / never allowed:** `"spm-postgres"` (stays manual; rootless user Quadlet under `spm`
    D-Bus — accepted that an `s_spm` mismatch leaves Postgres running until the owner stops it by
    hand per the `s_spm` runbook; N10), `"egress-rules"`, `"tailscaled"`, `"sshd"`, `"gpu-tune"`,
    `"gs-heat-guard"`, `"gsmon-status"`, `"gsmon-hash"`.
  - **`"stfront"` action restriction (M1):** `"stfront"` is valid in `unit_actions` ONLY with value
    `"restart"`, NEVER `"stop"`. Closing `stfront` goes exclusively through `front_door == "close"`
    → `gs-stop-front`.
  - Note (S5, F1, N2; **owner decision N1, 2026-12-30**): symbolic names carry no `@` parameters
    or paths. For `"llm-chat"`, the watcher (`gsmon-status`), `gs-update` (§2.3), and the
    steward's `gs-svc` wrapper (ST-R6) use one consistent rule per purpose (never guessing
    `hauhau`):
    - **Stop (`gs-stop llm-chat`):** stop **every loaded** `llm-chat@*.service` (matching
      `gs-heat-guard`, SPEC W-R12).
    - **Restart (`gs-restart llm-chat`):** restart the single **enabled** `llm-chat@*.service`
      instance (maintained by `llm-switch.sh`); if there is not **exactly one** enabled instance,
      refuse (never guess `hauhau`) (**owner-approved 2026-12-30**, `nobility/watcher/ANSWERS.md`).
    - **Status and `(deleted)` scan:** inspect the instance in
      `{"active", "activating", "reloading", "deactivating"}` (if more than one is in those four
      states, rank `active` first, then lexicographically by instance name; R3 Note 1); otherwise
      the single enabled instance. If none is in those four states and there is not **exactly one**
      enabled instance, `gsmon-status` reports `active: "not-found"` (raising the required-unit alert
      without emitting `"restart"`; N2).
- **Values:**
  - `"stop"` — contained-in-place fault (e.g., bucket S hash or permission mismatch) for any listed
    key other than `"stfront"`. Steward invokes its `gs-stop` wrapper for that unit on **every**
    new `generated_at` while latched, without checking unit state first (idempotent if already
    stopped; R2-2, confirmed by steward `3a4cbb27`).
  - `"restart"` — listed unit (in `required_units`; S4) is `"failed"` or `"inactive"` on two
    consecutive fresh pulls (and not suppressed by the precedence rules above). Steward invokes its
    `gs-restart` wrapper subject to its own local restart count and 24-hour cooldown (1 restart per
    24 h; steward never trusts watcher counts). When a unit hits the 24-hour restart limit, the
    steward invokes `gs-stop` so a broken unit with `Restart=on-failure` stays stopped until the
    owner intervenes (M7) — **except `stfront`: at the limit, no action** (`gs-svc` refuses
    `stop stfront` with exit `64`; the required-unit alert covers it; S5). Because
    `spm-proxy.service` declares `Requires=spm-engine.service`, the steward suppresses `spm-proxy`
    restarts while `spm-engine` is stopped at its 24-hour limit **or** while `spm-engine` has a
    latched `"stop"` (N-f, N5, confirmed by steward `3a4cbb27`).

### 1.4 Example

```json
{
  "version": 1,
  "generated_at": "2026-12-29T12:15:02Z",
  "source_status_at": "2026-12-29T12:15:00Z",
  "boot_id": "550e8400-e29b-41d4-a716-446655440000",
  "update_gate": "clear",
  "unreviewed_on_castle": false,
  "front_door": "normal",
  "front_door_reason": null,
  "unit_actions": {}
}
```

### 1.5 Blast-radius statement

The most a compromised watcher can do through this file is set `update_gate = "blocked"`, set
`front_door = "close"`, or request `"stop"` / `"restart"` on a listed unit. It cannot pass shell
arguments, cannot start `gs-update`, cannot clear any unreviewed mark, and cannot bypass the
steward's own restart cooldown (Seed 2f; stated and accepted).

---

## Interface 2: `gs-update` marks and results on AMDServer (Steward S1 → Watcher W1/W4)

Written by `/usr/local/sbin/gs-update` (root, steward S1) on AMDServer; read by the root status
writer timer (watcher W1/W4) to populate `status.json` and the owner-only `detail update_packages`
file.

### 2.1 Paths and permissions

| Path | Owner:Group | Mode | Purpose |
|---|---|---|---|
| `/run/gs-update.lock` | `root:root` | `0600` | Opened **in place** (`umask 077; exec 9>>/run/gs-update.lock`, `chmod 0600`) before `flock -n 9`; never replaced or unlinked (M6) |
| `/run/gs-update.running` | `root:root` | `0644` | Ephemeral active-run marker (`{"version":1,"run_id":"<UTC>","started_at":"<UTC>"}`); written after startup checks, removed before post-install `gsmon` refresh (cleared by reboot) |
| `/var/lib/gs-update/` | `root:root` | `0755` | Update state directory |
| `/var/lib/gs-update/installing` | `root:root` | `0644` | Pre-install guard mark; written BEFORE offline `dnf upgrade` begins |
| `/var/lib/gs-update/unreviewed` | `root:root` | `0644` | Unreviewed mark; presence blocks the next `gs-update` run |
| `/var/lib/gs-update/last-run.json` | `root:root` | `0644` | Result of the most recent executed (lock-held, non-download-only) `gs-update` run |
| `/var/lib/gs-front/closed` | `root:root` | `0644` | Persistent front-door closed mark written by `gs-stop-front` (`AssertPathExists=!` on `stfront.service`; surfaced as `front_closed: bool` in `status.json`; M3) |

Neither `gsmon` nor `gsstew` has write access to `/var/lib/gs-update/` or `/run/gs-update.running`.
No `gsstew` wrapper may delete `/var/lib/gs-update/unreviewed`, `/var/lib/gs-update/installing`,
or `/var/lib/gs-front/closed`.

### 2.2 Active-run marker (`running`), pre-install guard (`installing`), and unreviewed mark (`unreviewed`)

- **Startup check order (M5, M6, M8):**
  1. Open `/run/gs-update.lock` **in place** (`umask 077; exec 9>>/run/gs-update.lock`), run
     `chmod 0600 /run/gs-update.lock`, and acquire `flock -n 9`. If held, do NOT touch
     `last-run.json`, `running`, `installing`, or `unreviewed`; log to journal, print
     `REFUSED_LOCKED`, and exit `75`. Once the lock is acquired, remove any stale
     `/run/gs-update.running` immediately (M8).
  2. Check with `lstat` whether `/var/lib/gs-update/unreviewed` OR `/var/lib/gs-update/installing`
     exists (including as a symlink) **before** checking `egress-rules`. If either exists, leave
     `last-run.json` untouched (preserving the prior run's `packages_count` and `needs_reboot`),
     log to journal, print `REFUSED_UNREVIEWED`, and exit `76`.
  3. Check `egress-rules.service` active (and table present); if not, record
     `refused_egress_inactive` in `last-run.json`, print `REFUSED_EGRESS_INACTIVE`, and exit `77`
     (M5).
  4. Atomically write `/run/gs-update.running` (`version`, `run_id`, `started_at`) and register its
     removal in the `EXIT` trap (makes an in-progress run visible to `status.json` as
     `active_run_started_at`).
- **Pre-install mark (`installing`):** Immediately after download succeeds and `update_cg` is
  verified empty, and **before** offline `dnf upgrade` begins (not for `gs-update download`),
  `gs-update` MUST atomically write `/var/lib/gs-update/installing` (`{"version": 1, "run_id":
  "<UTC>", "started_at": "<UTC>"}`, surfaced in `status.json` as `installing_since` and setting
  `update.unreviewed = true`).
- **Post-install transition (`unreviewed`):**
  - Run offline `dnf upgrade` without letting `set -e` / `pipefail` abort before mark handling
    (capture exit code explicitly).
  - If 1 or more packages changed (`ok_installed`) OR offline `dnf` exited non-zero
    (`failed_install`), atomically write `/var/lib/gs-update/unreviewed` and `last-run.json`, and
    ONLY THEN remove `/var/lib/gs-update/installing`.
  - If 0 packages changed and offline `dnf` exited `0` (`ok_none`), write `last-run.json` and
    remove `/var/lib/gs-update/installing` without creating `unreviewed`.
  - `gs-update` may ONLY remove `installing` (never `unreviewed`), and only after `unreviewed` is
    on disk or `ok_none` is confirmed.
- **Post-install hash sync (M8, N1):** For `ok_installed` and `failed_install` (matching steward
  ST-R9; running it after `ok_none` is also harmless), immediately after writing `last-run.json`
  and removing `installing`, remove `/run/gs-update.running` first, then restart
  `gsmon-hash.service` and `gsmon-status.service` **independently** (never chained under `set -e`)
  whenever each unit exists, each bounded with `timeout 120 systemctl restart <unit> || log "..."`
  so a missing or failing `gsmon-hash` (e.g. W1 before W4) never skips `gsmon-status` or aborts
  `gs-update` before it prints its stdout status word.
- **Schema for `/var/lib/gs-update/unreviewed` (`version: 1`, max `65536` bytes):**

| Field | Type | Format / Rule |
|---|---|---|
| `version` | int | `1` |
| `run_id` | string | UTC timestamp when `gs-update` started |
| `installed_at` | string | UTC timestamp when offline install finished |
| `packages_count` | int | Non-negative integer (total packages changed) |
| `packages_truncated` | bool | `true` if `packages_count > 500`, else `false` |
| `packages` | array of strings | Sorted NEVRA strings, each matching `^[A-Za-z0-9._+:~^-]{1,128}$`, at most `500` entries |

### 2.3 Last run result: `/var/lib/gs-update/last-run.json`

- **When written:** Atomically updated by `gs-update` ONLY while holding `/run/gs-update.lock`, at
  the end of an executed non-download-only run (never on `REFUSED_LOCKED` or `REFUSED_UNREVIEWED`).
  *Accepted operational note (N6):* `refused_egress_inactive` and `failed_*` rewrite
  `last-run.json` with `needs_reboot = false`, which may overwrite an unhandled `needs_reboot =
  true` from an earlier run; accepted as operational rather than security-relevant.
- **Fail-closed read & owner recovery:** If `last-run.json` exists on disk and is malformed or
  unreadable, `gsmon-status` MUST set `update.unreviewed = true` and `update.last_result = null` so
  updates stay paused. The owner clears a malformed `last-run.json` by removing it during an
  owner-only root session (Interface 3 / Titan window) after inspecting the journal.
- **Schema (`version: 1`, max `4096` bytes):**

| Field | Type | Format / Rule |
|---|---|---|
| `version` | int | `1` |
| `run_id` | string | UTC timestamp when the run started (`run_started_at`) |
| `finished_at` | string | UTC timestamp when the run finished (`run_finished_at`) |
| `installed_at` | string \| null | UTC timestamp when offline install finished (matches `unreviewed.installed_at`), or `null` if no install ran |
| `result` | string | Fixed enum: `"ok_installed"`, `"ok_none"`, `"refused_egress_inactive"`, `"failed_download"`, `"failed_cg_not_empty"`, `"failed_install"` |
| `packages_count` | int | Non-negative integer (`0` if nothing installed) |
| `reboot_or_restart_waiting` | bool | `true` if `needs_reboot` is `true` OR `services_waiting_count > 0` |
| `needs_reboot` | bool | `true` if offline `dnf -C --repo=fedora --repo=updates needs-restarting` exits non-zero (M4: NEVER bare `dnf needs-restarting`, which refreshes repos over the network and trips `drop_other`; `-r` is a DNF4 no-op on dnf5) |
| `services_waiting_count` | int | Non-negative integer: non-empty line count from offline `dnf -C --repo=fedora --repo=updates needs-restarting -s` (treating non-zero `rc` with empty output as `>= 1`) PLUS count of active hand-written stack unit cgroups (`stfront`, `sillytavern`, `spm-proxy`, `spm-engine`, the `llm-chat@*` instance in `{"active", "activating", "reloading", "deactivating"}` or else the single enabled instance per §1.3, `llm-embed`, and `forebuilding` (v1.1); S5, F1) whose `/proc/<pid>/maps` reference `(deleted)` files under `/usr/` (M4). Scan limits (N3, N-d): take PIDs strictly from each unit's `cgroup.procs` (never process names), count only lines whose path starts with `/usr/` and ends with ` (deleted)`, and enforce per-file byte and total wall-clock time caps |

### 2.4 How the package list reaches the owner and silent-steward alerts (M7)

- `status.json` carries **only** the fixed words, timestamps, booleans, and counts from
  `last-run.json`, `/run/gs-update.running`, `/var/lib/gs-update/installing`, and
  `/var/lib/gs-front/closed` (`front_closed: bool`) plus `unreviewed: true|false` (never package
  names).
- When `last_result == "ok_installed"`, the watcher sends a fixed-word ntfy alert including
  `packages_count` and `reboot_or_restart_waiting`.
- **Silent-steward, update-failure, and containment alerts (M7, S1, S2, F2, F3, F4):**
  - `steward_update_overdue` (**non-blocking**: listed with `drop_service`/`kernel_mcast`/
    `update_failed` so it never blocks `update_gate` or flaps; S1, F2): armed by a root-owned
    `steward_armed_at` (UTC timestamp, set by the owner in `/etc/gs-watch/config.json` as part of
    S4 deploy and check, or `null` before S4 is active; N6; if `steward_armed_at > now_utc + 60` s,
    treat as a config error and raise `config_invalid_steward_armed_at`). Fires when
    `steward_armed_at` is non-null, the reference timestamp (`steward_armed_at` alone when
    `update.run_finished_at` is `null`, otherwise `max(update.run_finished_at, steward_armed_at)`)
    is more than 8 days (`> 691200` s) before `status.generated_at`, AND `update_gate` has been
    `"clear"` for at least 7 days (`>= 604800` s, tracked via `gate_clear_since` in
    `/var/lib/gs-watch/data/`). `gate_clear_since` resets ONLY after `update_gate` has been
    `"blocked"` for **more than 2 hours in a row** (`> 7200` s), so a single brief pull blip cannot
    reset the 7-day clock. Once open, `steward_update_overdue` closes ONLY when
    `update.run_finished_at` is `<= 8 days` old OR `steward_armed_at` becomes `null` (gate changes
    MUST NOT close it). Sent **once** on transition to open and included in the daily heartbeat
    until cleared (no 4-hour repeat; N3). *Runbook note:* this alert is also the only way the owner
    learns of a stuck aiserver-side `/var/lib/gs-steward/unreviewed` mark, which `gs-watch` cannot
    see.
  - `update_failed result=<enum>` (**non-blocking**, listed with `drop_service`/`kernel_mcast`/
    `steward_update_overdue`; F4): fires whenever `update.last_result` is any `failed_*`
    (`failed_download`, `failed_cg_not_empty`, `failed_install`) or `refused_egress_inactive`,
    stays open until a later `ok_*` (`ok_installed` or `ok_none`) result, and is sent **once** on
    transition to open (and again if `result` changes to a different failure enum, e.g.
    `failed_download` → `failed_install`; R3 Note 2) then listed in the daily heartbeat until
    cleared (no 4-hour repeat; N3). (`failed_install` still blocks `update_gate` via
    `unreviewed_on_castle == true`.)
  - `containment_stfront_still_up` (S2, F3): evaluated on **every** fresh pull whose
    `status.generated_at` is `> 60` s after the **first** emission of the `front_door == "close"`
    latch, for as long as it remains latched; fires if
    `units["stfront"].active ∈ {"active", "activating", "reloading", "deactivating"}` and closes
    when the condition is false on a fresh pull or the latch is cleared.
  - `containment_unit_still_up unit=<key>` (S2, F3): evaluated on **every** fresh pull whose
    `status.generated_at` is `> 60` s after the **first** emission of the `unit_actions[key] ==
    "stop"` latch, for as long as it remains latched; fires if
    `units[key].active ∈ {"active", "activating", "reloading", "deactivating"}` (including if an
    enabled unit restarts after a reboot) and closes when the condition is false on a fresh pull or
    the latch is cleared.
  - `containment_mark_missing` (S2, F3): evaluated on **every** fresh pull whose
    `status.generated_at` is `> 60` s after the **first** emission of the `front_door == "close"`
    latch, for as long as it remains latched; fires if `front_closed == false` and closes when
    `front_closed == true` on a fresh pull or the latch is cleared.
- The root status writer copies the validated NEVRA lines from `/var/lib/gs-update/unreviewed` to
  `/var/lib/gsmon/detail/update_packages.txt` (`root:gsmon 0640`, max 64 KB).
- The owner reads the package list through the owner-only `detail update_packages` pull (or inside
  the owner's baseline refresh script, Interface 3). It is never pulled automatically and never
  handed to an agent.

### 2.5 `gs-update` stdout and exact exit codes on the steward's SSH channel (M5)

On the steward's forced-command SSH channel, `gs-update` prints **only** a single fixed status word
in upper case and exits with the exact matching code below (the steward verifies BOTH stdout word
and exit code, failing closed on any mismatch). Full `dnf` output stays in AMDServer's local
journal (`logger -t gs-update`).

| Stdout word | Exit code | Meaning |
|---|---|---|
| `OK_INSTALLED` | `0` | Download and offline install succeeded; >= 1 package changed (`unreviewed` written) |
| `OK_NONE` | `0` | Download succeeded; 0 packages to upgrade (`unreviewed` not written) |
| `DOWNLOAD_ONLY_OK` | `0` | Manual `gs-update download` test mode (unexpected for `gsstew`) |
| `REFUSED_ARGS` | `64` | Invalid invocation arguments |
| `REFUSED_LOCKED` | `75` | `/run/gs-update.lock` already held (`last-run.json` untouched) |
| `REFUSED_UNREVIEWED` | `76` | `unreviewed` or `installing` mark exists (`last-run.json` untouched) |
| `REFUSED_EGRESS_INACTIVE` | `77` | `egress-rules.service` inactive or table missing |
| `FAILED_DOWNLOAD` | `78` | Download unit failed; nothing installed |
| `FAILED_CG_NOT_EMPTY` | `79` | `update_cg` did not empty after download; nothing installed |
| `FAILED_INSTALL` | `80` | Offline `dnf upgrade` exited non-zero (`unreviewed` written defensively) |

*Note (N8):* Exit codes `77`/`78`/`79` have different meanings for `gs-update` and `gs-svc`; the
steward's restart-counter refund rule applies to `gs-svc` only.

---

## Interface 3: The owner's baseline refresh (owner-only path)

The single owner-only procedure that refreshes H2's baselines (after a weekly update, an
interrupted install, or a planned deployment) and clears update marks. Neither `gs-watch` nor
`gs-steward` nor any `gsstew` wrapper can invoke it.

### 3.1 Execution path

- **Before `gs-run` (interim):** run by the owner through the root route on aiserver (`/root/run/`)
  together with an owner-opened Titan SSH window to AMDServer.
- **After `gs-run` (B1 steps 4–5):** run by the owner at the `osmonadmin` console via
  `sudo gs-run refresh-baseline` (for aiserver-side baselines, steward mark, and unlatch) and
  `gs-run refresh-castle-mark` (for AMDServer's hash trigger, update mark removal, and — when
  explicitly reopening a closed front door per §4.3 — `/var/lib/gs-front/closed` removal over
  Titan SSH, or via a dedicated `gs-run reopen-front`; S3).

### 3.2 Exact order of steps (R2-B2, R2-S4, R3-B1, R3-S1, Note 5)

1. **Lock, trigger fresh hashes, and snapshot (owner-only, never shown to an agent):**
   - On AMDServer, open `/run/gs-update.lock` **in place** (`umask 077; exec 9>>/run/gs-update.lock`,
     `chmod 0600 /run/gs-update.lock`; M6), acquire `flock -n 9`, and hold it until step 4 completes
     (R3-S1). If the lock is already held, refuse (a real `gs-update` run is active). Once the lock
     is acquired, any `/run/gs-update.running` file is stale — remove it immediately (M8).
   - Check if `/var/lib/gs-update/installing` exists on AMDServer (interrupted install). If so,
     instruct the owner to finish or undo the interrupted package transaction first, and wait for
     confirmation before proceeding.
   - Record AMDServer's current UTC time (`T_refresh`), then run
     `systemctl restart gsmon-hash.service && systemctl restart gsmon-status.service` on AMDServer
     (N2: these MUST stay chained here so the refresh stops if hashing fails — unlike §2.2's
     independent post-install restarts).
   - Pull and save **one** `status.json` snapshot in memory (`S`), and verify
     `S.hashes.generated_at >= T_refresh` (where `hashes.generated_at` is recorded *before* the
     first hashed file is read). This guarantees fresh post-change digests for updates, interrupted
     installs, and planned deployments alike.
   - If `/var/lib/gs-update/unreviewed` exists, pull `detail update_packages` and display the run
     timestamp and package list to the owner. If `unreviewed` is absent and only `installing` is
     present (interrupted install), display `"no package list (interrupted install)"` and continue
     (R3-B1).
   - For every category whose digest in `S.hashes.categories` differs from
     `/var/lib/gs-watch/baselines/amdserver.json`:
     - **Reject failure markers and failed/missing `s_st_perms` rules (R2-S4, R3-B1, R4-S1, R5 Note 2):**
       `SHA256("NFT_CHECK_FAILED")` or any Bucket-S failure marker
       (`SHA256("S_HASH_FAILED:<cat>")`) can NEVER be accepted as a baseline. For `s_st_perms`,
       each line hash MUST be `SHA256("ST_PERMS_PASS:<rule>")` or `SHA256("ST_PERMS_FAIL:<rule>")`;
       the refresh tool carries its own fixed list of expected `s_st_perms` rules (NEVER derived
       from the pulled `detail` file) and accepts `s_st_perms` ONLY if every expected rule is
       present with its `ST_PERMS_PASS` digest. For a failing S category, display it as
       unacceptable and offer **partial acceptance** (accepting P and U while leaving that S
       category unaccepted and its `"stop"` latch intact). For `NFT_CHECK_FAILED`, abort until
       `egress-rules` is healthy.
     - Otherwise pull `detail <category>`, verify `sha256(raw_detail_bytes) ==
       S.hashes.categories[cat]` (every category, including `p_egress_live`, `u_firewall`, and
       `s_st_perms`, uses the unified `<64-hex>  /<path>` line format with fixed pseudo-paths
       `/live/nft/<type>/<name>/<n>`, `/live/firewalld/<zone>`, `/check/st_perms/<rule>`),
       validate every line against `^[0-9a-f]{64}  /(?:[A-Za-z0-9._/+:@~-]|%[0-9A-F]{2})+$`
       (rejecting `..` path segments both raw and `%`-decoded), and show the diff of
       added/removed/changed paths to the owner.
2. **Confirm:** Prompt the owner (`y/N`) to accept the reviewed categories as the new baseline,
   clear the unreviewed marks (if all P and U changes are accepted), and write an Interface 4
   unlatch request ONLY for the latch IDs matching accepted categories. If declined, exit without
   changing anything.
3. **Update aiserver baseline FIRST:** Atomically write the accepted category digests (preserving
   old baselines for any unaccepted S category) to `/var/lib/gs-watch/baselines/amdserver.json`
   (`root:gs-watch 0640`).
4. **Clear castle-side marks:** Remove `/var/lib/gs-update/unreviewed` (and `installing` if
   resolved in step 1) on AMDServer, and remove `/var/lib/gsmon/detail/update_packages.txt`.
5. **Clear aiserver-side steward mark:** Remove `/var/lib/gs-steward/unreviewed` (confirmed by
   steward spec v0.9; M7).
6. **Optional unlatch:** If the owner accepted clearing hash-trigger latches in step 2, write ONLY
   the matching latch IDs to `/var/lib/gs-watch/control/unlatch.json` (Interface 4, merging with
   any unprocessed `unlatch.json`).
7. **Optional front-door reopen (S3):** Only when the owner is explicitly reopening a closed front
   door, follow the exact order in §4.3: after `unlatch.json` has been processed and
   `/var/lib/gs-cells/export/latest_status.json` shows no `fd:*` latch, remove
   `/var/lib/gs-front/closed` on AMDServer (via `gs-run refresh-castle-mark` / `gs-run
   reopen-front` once B1 steps 4–5 exist, or via the owner's root route / Titan SSH window until
   then) and start `stfront` (or wait two fresh pulls).
8. **Record:** Append a numbers-only audit entry (timestamp, baseline SHA-256, `packages_count`,
   and whether `front_closed` was cleared) to the owner's run log (`/var/log/gs-run/` once
   `gs-run` exists; `/root/run/refresh-baseline.log` until then).

### 3.3 Ordering and failure invariants

- **Snapshot consistency:** Always triggering a fresh hash run at `T_refresh` and verifying
  `S.hashes.generated_at >= T_refresh` and `sha256(detail) == S.hashes.categories[cat]` guarantees
  the owner reviews the exact post-change files whose digests will be saved.
- **Baseline before mark removal:** Updating `/var/lib/gs-watch/baselines/amdserver.json` before
  removing `/var/lib/gs-update/unreviewed` ensures no 15-minute watcher pull can observe an old
  baseline with `unreviewed == false` and fire a false bucket-U host-level trigger.
- **Fail closed on partial failure:** If step 4 or step 5 fails, at least one unreviewed mark
  remains in place, keeping the weekly update paused until the owner resolves it.

---

## Interface 4: Owner change-window hold and unlatch (owner-only)

Allows planned deployments (W5, W6, WG, S2, `llm-switch.sh`, adding a SillyTavern user) without
tripping host-level or Bucket-S latches, and provides a race-free, root-owned control channel so
root NEVER writes inside `gs-watch`'s own `data/` directory.

### 4.1 Directory and permissions

| Path | Owner:Group | Mode | Purpose |
|---|---|---|---|
| `/var/lib/gs-watch/control/` | `root:gs-watch` | `0750` | Owner-only control directory (`root` writes; `gs-watch` reads only; `osmon` has no access) |
| `/var/lib/gs-watch/control/hold.json` | `root:gs-watch` | `0640` | Time-bounded change-window hold |
| `/var/lib/gs-watch/control/unlatch.json` | `root:gs-watch` | `0640` | Explicit latch-ID clear request |

### 4.2 Change-window hold (`hold.json`, max `1024` bytes)

- **Schema (`version: 1`):**
  - `version`: `1`
  - `issued_at`: UTC timestamp; MUST satisfy `issued_at <= now_utc + 60` (R2-S1: prevents a
    future-dated mistyped hold from staying active past 4 hours).
  - `expires_at`: UTC timestamp; MUST satisfy `now_utc < expires_at` and
    `expires_at - issued_at <= 14400` (4 hours max). Expired or malformed `hold.json` is ignored
    (fail closed: normal latching resumes).
  - `reason`: fixed enum: `"deploy"`, `"model_switch"`, `"maintenance"`, `"add_user"`.
- **Effect while valid (R2-S1):**
  - **Every host-level trigger and Bucket-S stop** (hash, counter, `egress_rules_active == false`,
    `perm_checks_ok == false`, schema, oversize) sends a `change_window` alert **without latching**
    `front_door = "close"` or Bucket-S `"stop"`.
  - `update_gate` stays `"blocked"` and zero `"restart"` actions are emitted.
  - The on-host heat guard (`gs-heat-guard`) and Gatehouse alerts (`WatcherCollector`) are
    **unaffected**.
- **Removal (R2-S1, R3-S5, R5 Note 1):** After completing the change (and Interface 3 baseline
  refresh if files changed), the owner MUST wait until `/var/lib/gs-cells/export/latest_status.json`
  shows an accepted pull with `drops.egress_rules_active == true` whose own `status.generated_at`
  (AMDServer's status timestamp) is strictly later than the end of the change and of any refresh
  before removing `hold.json`, so counter changes from an `egress-rules` restart are absorbed
  inside the hold window. Otherwise `hold.json` expires automatically after at most 4 hours.
- **Schema evolution rule (F-1):** Every additive schema change MUST deploy the consumer's
  validator **before** the producer emits the new key or field, on both edges:
  1. `watcher ← status.json`: deploy aiserver's `gs-watch` validator accepting new `status.json`
     keys (e.g. `units["forebuilding"]`, `drops.per_account["forebuilding"]`, `forebuilding`)
     before AMDServer's `gsmon-status` emits them (otherwise `gs-watch` rejects `status.json` as
     `status_schema_invalid` and latches `front_door = "close"`).
  2. `steward ← state.json`: deploy the steward's `state.json` validator accepting new
     `unit_actions` keys (e.g. `"forebuilding"`) before `gs-watch` emits them.

### 4.3 Unlatching (`unlatch.json`, max `4096` bytes, R2-B3, Notes 1–2, 6)

- Every latch stored in `/var/lib/gs-watch/data/latches.json` carries a unique, compact lowercase
  `latch_id` matching `^[a-z0-9:_-]{8,96}$`, with **one latch per `(reason, category)`**:
  - host-level: `fd:<epoch_seconds>:<reason>:<category_or_none>` (e.g.
    `fd:1798546502:bucket_p_mismatch:p_egress_files`, `fd:1798546502:drop_other_nonzero:none`);
  - Bucket-S stop: `stop:<unit>:<epoch_seconds>:<category>` (e.g.
    `stop:sillytavern:1798546502:s_st_perms`).
  Active latch IDs are surfaced in ntfy alerts and `/var/lib/gs-cells/export/latest_status.json`.
- **Schema (`version: 1`, max `4096` bytes):**
  - `version`: `1`
  - `issued_at`: UTC timestamp; MUST satisfy `issued_at <= now_utc + 60` (reject future-dated
    requests so a mistyped timestamp cannot block later unlatches).
  - `clear_ids`: non-empty array of latch ID strings (each matching `^[a-z0-9:_-]{8,96}$`, max 32).
- **Safe writes (Note 6):** If `unlatch.json` already exists with an `issued_at` not yet processed
  by `gs-watch`, the owner's tool MUST merge the new `clear_ids` with the existing ones (or refuse
  if > 32) rather than silently overwriting an unprocessed request.
- **Processing by `gs-watch`:** On each pull cycle, if `unlatch.json` is present and valid and its
  `issued_at` is newer than the last processed `issued_at` in `data/latches.json`, `gs-watch`
  removes ONLY the matching `latch_id` entries from `data/latches.json`, records `issued_at`, and
  re-evaluates `state.json`. Unlatching all `fd:*` latches returns `front_door` to `"normal"` (if
  no trigger is still active).
- **Exact order to reopen the front door (M3, S3, N-a, N-b):** Because `stfront.service` has
  `AssertPathExists=!/var/lib/gs-front/closed` and the steward re-invokes `gs-stop-front` on every
  new `generated_at` while `front_door == "close"`, removing the mark before the unlatch propagates
  causes the steward to stop `stfront` and rewrite the mark. Follow this exact order:
  1. Write `unlatch.json` clearing all `fd:*` latch IDs. *(If no `fd:*` latch exists — e.g. after
     an owner hand-close via `gs-stop-front` — skip to step 3; N-a.)*
  2. Wait until `/var/lib/gs-cells/export/latest_status.json` shows no `fd:*` latch (`gs-watch`
     renames `state.json` first and updates the export to show a cleared latch ONLY if that rename
     succeeded, guaranteeing `state.json` now reports `front_door == "normal"`; N-b).
  3. Remove `/var/lib/gs-front/closed` as root on AMDServer (Interface 3 step 7: `gs-run
     refresh-castle-mark` / `gs-run reopen-front`, or the root route / Titan SSH window before B1
     steps 4–5; numbers-only logging).
  4. Start `stfront` (`systemctl start stfront.service`), or wait for two fresh pulls (if `stfront`
     is in `required_units`).

---

## Freeze records (v1.0, v1.1)

- **v1.0 frozen (`22fc372d…0950`, 2026-12-30):** Reviews passed (`contract_state_file_0.7_review_steward.md`, `contract_state_file_0.8_review_claude.md`, `contract_state_file_0.9_r{1..4}_claude.md`, `r5_hermes.md`, `contract_state_file_1.0_r1_hermes.md`), Steward fit confirmed (`3a4cbb27`), owner `N1` approved, and frozen by owner with golden examples `nobility/CONTRACT_state_file_examples.json`.
- **v1.1 frozen (2026-12-31):** Hermes reviews passed (`contract_state_file_1.1_r1_hermes.md`, `r2_hermes.md`, the royal check `contract_state_file_1.1_royal_hermes.md`, and the `fb_*` fix in `watcher_w8a_spec_r1_hermes.md`), Steward fit confirmed 3/3 (`nobility/steward/HANDOFF.md`, 2026-12-31, `187a2575`), and frozen by the owner with the golden examples above. Delta from v1.0:
  1. Interface 1 (§1.3): added `"forebuilding"` to allowed `unit_actions` keys (both `"stop"` and `"restart"` valid; mapped by steward `gs-svc` and `/etc/sudoers.d/gsstew` to `forebuilding.service` under existing 1-restart-per-24h cooldown).
  2. Interface 2 (§2.3): added `forebuilding.service` to the hand-written stack unit cgroup `(deleted)` scan list for `services_waiting_count`.
  3. Golden examples (`nobility/CONTRACT_state_file_examples.json`): added `valid_forebuilding_stop`, `valid_forebuilding_restart`, `valid_forebuilding_stop_with_close_and_other_stop`, `invalid_forebuilding_bad_action`, and `invalid_unknown_unit_key` cases (32 total vectors; N-1 + royal check).
  4. Watcher alignment (`nobility/watcher/SPEC.md` v0.13): `units["forebuilding"]`, `drops.per_account["forebuilding"]` (routing to `drop_service` in W6), `forebuilding.cred_mismatch_total` (`ALERT: fb_cred_mismatch` / `fb_counters_invalid`, both non-blocking on `update_gate`), Bucket P (`egress.forebuilding.nft`, `forebuilding.service` + drop-in/wants/tmpfiles), and Bucket S (`s_forebuilding`).
- **Change control:** Any change after freeze requires a new version reviewed by both chats and approved by the owner.
