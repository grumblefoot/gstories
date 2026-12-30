# Steward Review of `nobility/CONTRACT_state_file.md` v0.7

Date: 2026-12-30. Reviewer: Steward chat (`steward_spec_and_handoff`, `SPEC.md` v0.7 / `PLAN.md` v0.6).
Reviewed: `watcher_spec_and_contract@5328d95:nobility/CONTRACT_state_file.md` (v0.7).

## Adopted directly by Steward (no change needed in Contract)

Steward updated `SPEC.md` v0.7 and `PLAN.md` v0.6 to adopt the following directly from Contract v0.7:
- **Interface 1:** path `/var/lib/gs-cells/watcher-state/state.json` (`2750` `setgid` dir, `0640`
  file), `2400 s` max age, `60 s` future skew, UTC ISO-8601 `generated_at` (used as pull ID),
  `update_gate` (`"clear"|"blocked"`), `unreviewed_on_castle`, `front_door` (`"normal"|"close"`),
  `front_door_reason`, `unit_actions`, and the model-agnostic `"llm-chat"` slug.
- **Interface 2:** `/run/gs-update.running`, `/var/lib/gs-update/last-run.json`, JSON schema for
  `/var/lib/gs-update/unreviewed`, post-install `systemctl restart gsmon-hash.service && systemctl
  restart gsmon-status.service`, leaving leftover `installing` on disk for Interface 3's
  `"interrupted install"` prompt, and single uppercase status words on `gs-update` SSH stdout.
- **Open Item #2:** Confirmed `/var/lib/gs-steward/unreviewed` as Steward's aiserver-side mark.

## 5 targeted updates requested for Contract v0.8 before owner freeze as v1.0

1. **`unit_actions` keys (§1.3, Open Item #1 — reflects `ANSWERS.md` 2026-12-30):**
   - Remove `"spm-postgres"` (owner decided to leave Postgres out of steward automation).
   - Exclude `"stfront": "stop"` from `unit_actions` (`stfront` closes only via `front_door == "close"` → `gs-stop-front`).
   - Note in §1.3 that Steward sends `gs-stop` when a unit hits its 24 h restart limit (stopping
     endless `Restart=on-failure` crash loops per Seed 2d).
2. **Explicit `chmod 0640` on `state.json` (§1.1):**
   - Specify that `gs-watch` explicitly calls `chmod 0640` on the temp file before atomic `rename`
     (default umask produces `0644`, which fails Steward's `(st_mode & 0o027) == 0` check).
3. **Persistent `/var/lib/gs-front/closed` mark (Interface 2 & §4.3 — Claude D6 B1):**
   - `gs-stop-front` writes persistent `/var/lib/gs-front/closed` (`root:root 0644`), enforced across
     reboots by `stfront.service.d/20-gs-front-closed.conf` (`AssertPathExists=!/var/lib/gs-front/closed`,
     bucket P), and `gs-svc restart stfront` refuses (`78`) while set.
   - Add `/var/lib/gs-front/closed` to Interface 2 (`status.json` reports `front_closed: bool`) so
     Watcher does not request `stfront` restarts while `closed` exists; note in §4.3 that reopening
     `stfront` requires the owner to clear `/var/lib/gs-front/closed` on AMDServer in addition to
     unlatching `fd:*`.
4. **Interface 2 & 3 fixes (`dnf5` offline check, unique exit codes, `0600` in-place lock — §2.2, §2.3, §2.5, §3.2):**
   - **§2.3 `dnf5 needs-restarting`:** On Fedora 45 `dnf5`, bare `dnf needs-restarting -r` refreshes
     repos over the network (causing `root` `drop_other` → false host-level trigger), `-r` is a
     DNF4 no-op, and `-s` checks only RPM-owned units (missing hand-written stack units). Change
     §2.3 to offline `dnf -C --repo=fedora --repo=updates needs-restarting` (reboot) + `... -s` +
     direct `/proc/<pid>/maps` deleted-`/usr/` scan across active stack units.
   - **§2.2 / §2.5 unique exit codes:** Replace generic exit `1` on `REFUSED_EGRESS_INACTIVE` with
     the complete unique table: `OK_INSTALLED`/`OK_NONE`/`DOWNLOAD_ONLY_OK` → `0`, `REFUSED_ARGS` →
     `64`, `REFUSED_LOCKED` → `75`, `REFUSED_UNREVIEWED` → `76`, `REFUSED_EGRESS_INACTIVE` → `77`,
     `FAILED_DOWNLOAD` → `78`, `FAILED_CG_NOT_EMPTY` → `79`, `FAILED_INSTALL` → `80`.
   - **§2.2 & §3.2 lock mode:** Open `/run/gs-update.lock` **in place** (never replacing the inode),
     tighten to `chmod 0600 /run/gs-update.lock` before `flock -n` (prevents unprivileged local
     lock-holding and avoids bypassing an active update's lock).
5. **Silent steward failure alerts & E8 rev 0.13 header:**
   - Add two Watcher alert conditions: (a) no `last-run.json` update for > 8 days while
     `update_gate == "clear"` (dead weekly timer), and (b) `stfront` still active one pull after
     `front_door == "close"` was latched (failed containment).
   - Update governing header from `E8 rev 0.12` to **`E8 rev 0.13`** (includes `25-gsstew.conf` +
     `20-gsmon.conf` in bucket P and `gs-update` stdout polling + `RuntimeMaxSec=3000`).
