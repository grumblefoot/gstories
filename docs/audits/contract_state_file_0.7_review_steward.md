# Steward Review: `nobility/CONTRACT_state_file.md` v0.7

## Verdict: **fits with changes**

The shared security model and overall contract structure fit Steward's design cleanly (neutral
`setgid 2750` directory outside `/var/lib/gs-watch/`, `O_NOFOLLOW | O_NONBLOCK`, `installing` +
`unreviewed` dual marks, Option A `detail update_packages`, lock-held `last-run.json`,
`/run/gs-update.running`, and baseline-before-mark removal in Interface 3). Steward has already
aligned `nobility/steward/SPEC.md` (v0.9) and `nobility/steward/PLAN.md` (v0.8) to adopt Contract
v0.7's canonical paths, field names, `"llm-chat"` slug, JSON `unreviewed` schema, `last-run.json`,
`/run/gs-update.running`, and uppercase single-word `gs-update` stdout.

**Eight mismatches** remain in Contract v0.7 that conflict with Steward requirements (`SPEC.md`
v0.9), owner decisions (`nobility/steward/ANSWERS.md`, 2026-12-30), or Fedora 45 platform behavior
verified during Steward's D6 review. All eight are small, targeted text fixes for Contract v0.8
before the owner freezes v1.0.

## Reviewed artifact

- **Branch / commit:** `watcher_spec_and_contract` (`5328d9508d2183d77296ad0040b51fa4ec1f0c3a`)
- **File:** `nobility/CONTRACT_state_file.md` (v0.7)
- **SHA-256 (verified directly):** `91247ae0ac3ff330fa5d5ea9a34f62747a14f3795d203ea370bd377d8b221d51`
- **Compared against:** `nobility/steward/SPEC.md` v0.9, `nobility/steward/PLAN.md` v0.8,
  `nobility/steward/ANSWERS.md` (2026-12-30), and E8 rev 0.13.

---

## Mismatches (Contract v0.7 vs. Steward requirements)

| # | Severity | Contract section | Conflicts with | Summary |
|---|---|---|---|---|
| M1 | Blocking | §1.3 (`unit_actions`, Open Item #1) | `ST-R6`, `ST-R7`, `ANSWERS.md` Decision 1 | Contract includes `"spm-postgres"` (excluded by owner) and allows `"stfront": "stop"` (must be `front_door == "close"` only). |
| M2 | Blocking | §1.1 (Path & permissions) | `ST-R13`, `ST-C10` | Contract omits explicit `chmod 0640` before atomic rename; default umask produces `0644`, causing Steward's `(st_mode & 0o027) == 0` check to fail closed permanently. |
| M3 | Blocking | §1.3 ("Reboot while latched"), §2.1, §4.3 | `ST-R7`, `ST-R14`, `ST-C11` | Contract omits Steward's persistent `/var/lib/gs-front/closed` mark + `AssertPathExists=!` drop-in on `stfront.service` (Claude D6 B1). Without `front_closed` in Interface 2, Watcher may ask to restart `stfront` while `closed` exists (triggering `refused_front_closed`), and §4.3 omits clearing `/var/lib/gs-front/closed`. |
| M4 | Blocking | §2.3 (`last-run.json` `needs_reboot` / `services_waiting_count`) | `ST-R10`, `ST-C7` | Contract specifies bare `dnf needs-restarting -r` and `-s`. On Fedora 45 `dnf5`, bare `needs-restarting` refreshes repos over the network (triggering `root` `drop_other` → **false host-level trigger**), `-r` is a DNF4 no-op, and `-s` ignores hand-written stack units in `/etc/systemd/system/`. |
| M5 | Should fix | §2.2, §2.5 (`gs-update` exit codes) | `ST-R9`, `ST-R10`, `ST-R12`, `ST-C13` | Contract uses generic exit `1` for `REFUSED_EGRESS_INACTIVE` and leaves exit codes undefined for `FAILED_DOWNLOAD`, `FAILED_CG_NOT_EMPTY`, `FAILED_INSTALL`, `REFUSED_ARGS`, and `DOWNLOAD_ONLY_OK`. Steward checks stdout + exit code together and fails closed on mismatch. |
| M6 | Should fix | §2.2, §3.2 (`/run/gs-update.lock`) | `ST-R9`, Interface 3, `ST-C7` | Contract does not require opening `/run/gs-update.lock` **in place** (never replacing the inode) or tightening it to `chmod 0600` before `flock -n`. Without `0600`, an unprivileged local account can hold the lock; replacing the inode bypasses an active update's lock. |
| M7 | Should fix | Header, §1.3, Interface 2 / alerts | `ST-R15`, `ANSWERS.md` Decision 2, E8 rev 0.13 | (a) Header still cites `E8 rev 0.12` instead of **`E8 rev 0.13`** (`25-gsstew.conf` + `20-gsmon.conf` in bucket P; `gs-update` stdout polling + `RuntimeMaxSec=3000`). (b) §1.3 does not state that Steward stops a unit at its 24 h restart limit (stopping `Restart=on-failure` crash loops). (c) No Watcher alerts for silent steward failures: no `last-run.json` update for > 8 days while `update_gate == "clear"`, and `stfront` still active one pull after `front_door == "close"` was latched. |
| M8 | Should fix | §1.3 (`source_status_at`), §2.2 (post-install `gsmon` refresh & `running`), §3.2 | `ST-R9`, `ST-R15`, `ST-C7`, `ST-C12` | (a) Chaining `systemctl restart gsmon-hash.service && systemctl restart gsmon-status.service` under `set -e` skips `gsmon-status` when `gsmon-hash` is missing (W1 before W4) or fails, can hang holding `/run/gs-update.lock`, and leaves `/run/gs-update.running` set during refresh. (b) Interface 3 must also clear a stale `/run/gs-update.running` after acquiring the lock. (c) `source_status_at` must be defined as the AMDServer status snapshot/pull timestamp (not `state.json` write time) because `ST-R15`'s `180 s` fresh-status guard depends on it. |

---

## Detailed mismatch notes & requested Contract v0.8 changes

### M1. `unit_actions` allowlist (§1.3, Open Item #1)
- **Conflict:** `ST-R6`, `ST-R7`, `ANSWERS.md` Decision 1 (owner, 2026-12-30).
- **Detail:** Contract §1.3 lists `"spm-postgres"` and permits `"stfront"` with `"stop"`. The owner
  decided to leave `spm-postgres` out of steward automation (controlling a rootless user Quadlet
  requires crossing from root into `spm`'s untrusted user D-Bus `/run/user/986/bus`), and `stfront`
  is closed exclusively via `front_door == "close"` → `gs-stop-front`. **Containment impact:**
  because `ST-R13` rejects the entire `state.json` on any unknown key or disallowed action word, if
  the watcher ever emitted `"spm-postgres"` or `"stfront": "stop"` alongside `front_door: "close"`,
  Steward would fail closed and leave the front door open.
- **Change:** Remove `"spm-postgres"` from allowed `unit_actions` keys, and state that `"stfront"`
  is valid in `unit_actions` ONLY with value `"restart"` (never `"stop"`). Steward has already
  adopted Contract's `"llm-chat"` slug.

### M2. Explicit `chmod 0640` on `state.json` (§1.1)
- **Conflict:** `ST-R13`, `ST-C10`.
- **Detail:** `ST-R13` rejects any state file with `(st_mode & 0o027) != 0` (rejecting world-readable
  `0644` as well as group/world-writable files). A temp file written under a standard `0022` umask
  is created `0644` even inside a `2750` `setgid` directory.
- **Change:** Add to §1.1 (or "Atomic writes") that `gs-watch` MUST explicitly `chmod 0640` the
  temp file before atomic `rename` into `/var/lib/gs-cells/watcher-state/state.json`.

### M3. Persistent `/var/lib/gs-front/closed` mark (§1.3, §2.1, §4.3)
- **Conflict:** `ST-R7`, `ST-R14`, `ST-C11`.
- **Detail:** Under Steward's Claude D6 B1 fix, `gs-stop-front` atomically writes
  `/var/lib/gs-front/closed` (`root:root 0644`, failing open to still stop `stfront` if the disk is
  full) and `stfront.service` has `/etc/systemd/system/stfront.service.d/20-gs-front-closed.conf`
  (`AssertPathExists=!/var/lib/gs-front/closed`, bucket P). A reboot cannot reopen a closed front
  door, and `gs-svc restart stfront` refuses (`78`, `refused_front_closed`) while `closed` exists.
- **Change:**
  - Add `/var/lib/gs-front/closed` (`root:root 0644`) to Interface 2 (`status.json` surfaces
    `front_closed: bool`).
  - Suppress `unit_actions["stfront"] = "restart"` whenever `front_closed == true`.
  - Note in §4.3 that reopening `stfront` requires the owner to clear `/var/lib/gs-front/closed` on
    AMDServer in addition to unlatching `fd:*`.

### M4. Offline `dnf5 needs-restarting` and hand-written stack unit scan (§2.3)
- **Conflict:** `ST-R10`, `ST-C7`.
- **Detail:** Verified on Fedora 45 (`dnf5-5.4.10.0`):
  1. Bare `dnf needs-restarting` refreshes repository metadata over the network. Because it runs as
     `root` after `gs-update-dl.service` exits (`update_cg` empty), it hits `table inet egress` →
     `drop_other` → **false host-level cell-death trigger**.
  2. `-r` is a documented DNF4 no-op in `dnf5`.
  3. `-s` only checks services whose unit files belong to an RPM package, missing this project's
     hand-written units in `/etc/systemd/system/`.
- **Change:** Update §2.3's `needs_reboot` and `services_waiting_count` definitions to specify
  offline `dnf -C --repo=fedora --repo=updates needs-restarting` (reboot check) +
  `dnf -C --repo=fedora --repo=updates needs-restarting -s` (RPM services, counting non-empty lines
  and treating non-zero `rc` with empty output as `>= 1`) PLUS scanning `/proc/<pid>/maps` across
  active stack unit cgroups (`stfront`, `sillytavern`, `spm-proxy`, `spm-engine`,
  `llm-chat@hauhau`, `llm-embed`) for `(deleted)` files under `/usr/`.

### M5. Complete unique exit-code table for `gs-update` (§2.2, §2.5)
- **Conflict:** `ST-R9`, `ST-R10`, `ST-R12`, `ST-C13`.
- **Detail:** `ST-R12` requires Steward to verify BOTH the stdout word AND the exact matching exit
  code, failing closed (setting `/var/lib/gs-steward/unreviewed`) on any mismatch. Using exit `1`
  for `REFUSED_EGRESS_INACTIVE` collides with generic shell/SSH errors.
- **Change:** Freeze the complete unique exit-code table in §2.5:
  - `OK_INSTALLED` → `0`
  - `OK_NONE` → `0`
  - `DOWNLOAD_ONLY_OK` → `0` (manual test mode; unexpected for `gsstew`)
  - `REFUSED_ARGS` → `64`
  - `REFUSED_LOCKED` → `75`
  - `REFUSED_UNREVIEWED` → `76`
  - `REFUSED_EGRESS_INACTIVE` → `77`
  - `FAILED_DOWNLOAD` → `78`
  - `FAILED_CG_NOT_EMPTY` → `79`
  - `FAILED_INSTALL` → `80`

### M6. `/run/gs-update.lock` opened in place with mode `0600` (§2.2, §3.2)
- **Conflict:** `ST-R9`, Interface 3, `ST-C7`.
- **Detail:** Without `0600`, an unprivileged local account can open `/run/gs-update.lock` and hold
  `flock` (blocking updates and baseline refreshes). Replacing the file with `install` or `rm`
  creates a new inode and bypasses an active update's lock.
- **Change:** Require both `gs-update` (§2.2) and Interface 3 (§3.2) to open `/run/gs-update.lock`
  **in place** (`umask 077; exec 9>>/run/gs-update.lock`), run `chmod 0600 /run/gs-update.lock`,
  and acquire `flock -n 9` (refusing if held).

### M7. E8 rev 0.13 header, at-limit stop note, and silent-steward failure alerts
- **Conflict:** `ST-R15`, `ANSWERS.md`, E8 rev 0.13.
- **Changes:**
  - Bump governing header from `E8 rev 0.12` to **`E8 rev 0.13`**.
  - Confirm Open Item #2: `/var/lib/gs-steward/unreviewed` is Steward's aiserver-side mark.
  - Note in §1.3 that when a unit hits Steward's 24 h restart limit, Steward invokes `gs-stop` so a
    broken unit with `Restart=on-failure` stays stopped until the owner intervenes.
  - Note in Interface 2 / Watcher alerts: (a) alert if no `last-run.json` update for > 8 days while
    `update_gate == "clear"` (catches a dead `gs-steward-update.timer`), and (b) alert if `stfront`
    is still active one pull after `front_door == "close"` was latched (catches failed containment).

### M8. Independent bounded `gsmon` refresh, stale `running` cleanup, and `source_status_at` semantics (§1.3, §2.2, §3.2)
- **Conflict:** `ST-R9`, `ST-R15`, `ST-C7`, `ST-C12`.
- **Detail:**
  1. In §2.2, chaining `systemctl restart gsmon-hash.service && systemctl restart gsmon-status.service`
     causes a missing or failing `gsmon-hash` (e.g. W1 before W4) to skip `gsmon-status`, risks
     aborting under `set -e` before `gs-update` prints its stdout status word, risks hanging on the
     lock, and runs `gsmon-status` while `/run/gs-update.running` is still on disk.
  2. `ST-R15`'s `180 s` fresh-status guard (`source_status_at > restarts[unit] + 180`) requires
     `source_status_at` to reflect AMDServer's actual status snapshot timestamp (never `state.json`'s
     write time on aiserver).
- **Change:**
  - In §2.2: remove `/run/gs-update.running` immediately after writing `last-run.json` and removing
    `installing`; then restart `gsmon-hash.service` and `gsmon-status.service` **independently**
    when each unit exists, bounded with `timeout 120 systemctl restart <unit> || log "..."`.
  - In §2.2 & §3.2: clear any stale `/run/gs-update.running` right after acquiring
    `/run/gs-update.lock`.
  - In §1.3: confirm `source_status_at` is always AMDServer's `status.json` `generated_at` (or
    `null` on failed/stale pulls), never aiserver's rewrite timestamp.

---

## Already aligned (adopted by Steward in `SPEC.md` v0.9 / `PLAN.md` v0.8)

No changes needed in Contract v0.7 for any of these:
- `/var/lib/gs-cells/watcher-state/state.json`, `2400 s` freshness, `60 s` future skew, UTC
  ISO-8601 `generated_at` (Steward uses `generated_at` as its pull key for 5-min fallback
  deduplication).
- `update_gate`, `unreviewed_on_castle`, `front_door`, `front_door_reason`, `unit_actions`, and
  the `"llm-chat"` slug.
- `/run/gs-update.running`, `/var/lib/gs-update/last-run.json`, `/var/lib/gs-update/unreviewed`
  JSON schema, leaving leftover `installing` on disk for Interface 3, and single uppercase status
  words on `gs-update` SSH stdout.
- Interface 4 (`hold.json` and `unlatch.json`) and Interface 3's baseline-before-mark-removal
  ordering.
