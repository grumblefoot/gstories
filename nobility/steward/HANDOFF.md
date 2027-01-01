# Steward cell hand-off, 2026-12-29

For the chat that builds the steward (`gs-steward`). Read [../README.md](../README.md) first: the shared
rules, which document governs, and the state file. **Nothing is built. The owner's go is needed for the
spec review and for each build increment.**

## The job

Run AMDServer's routine jobs under the owner's standing approvals, with no model and no judgement beyond
fixed rules:
- **the weekly update** (`gs-update`), on the steward's own timer, never on the watcher's word;
- **close the front door** (`gs-stop-front`: stop `stfront` and report its state) on a host-level trigger;
- **stop or restart a listed unit**, read from the watcher's state file. One restart, then a cooldown,
  counted by the steward itself; it doesn't trust the watcher's counts.

No shell, no ntfy token. Results show in the watcher's next status pull.

## Where things stand

### S1.1 build complete (2027-01-01, Steward chat — Antigravity/Gemini)

- **Status:** Increment **S1.1** built on `steward_spec_and_handoff` per `ANSWERS.md` (2027-01-01)
  and frozen `CONTRACT_state_file.md` v1.1 (`116a9dfa…e146`) — **Claude Opus D6 `LGTM with minor
  notes` (Round 3: 0 blockers, 0 regressions, no further review round needed, ready for Proving
  Ground rehearsal)**. **Nothing has touched AMDServer.**
- **Reviewed commit:** `mvtnpwnn` / `f0acc119` (`steward_spec_and_handoff`; tip differs only by
  adding `docs/audits/steward_s1_1_r3_claude.md` and recording the final verdict here).
- **Changes in S1.1:**
  1. `amdserver/e8/h1/gs-update`: switched `llm-chat@*` fallback in `select_llm_chat_unit()` from
     `systemctl list-unit-files` to scanning `/etc/systemd/system/multi-user.target.wants/` for
     concrete `llm-chat@*.service` symlinks (matching W1.2 `_discover_llm_chat_unit`, failing closed
     on `list-units` error); added `forebuilding.service` to `STATIC_STACK_UNITS` (Contract v1.1
     §2.3).
  2. `nobility/steward/PLAN.md` (**v0.10**): updated S1 rollback path to
     `/root/run/w1s1/s1_gs_update_deploy.sh`, added S1.1→S1 staging/rollback procedure (Claude R2
     Note 1: stage S1.1 in `/root/run/s1_1/` keeping `/root/run/w1s1/h1/gs-update` at S1
     `72187d3e`, so reverting S1.1→S1 runs `/root/run/w1s1/s1_gs_update_deploy.sh apply` without
     dropping S1's guards), updated S1 stack scan + interim clearing warning, and updated contract
     coordination status to frozen v1.1.
  3. `nobility/steward/tests/test_s1.py`: added `forebuilding.service` deleted-`/usr/` scan and
     full `.wants/` fallback edge-case coverage (0, 1 `llm-chat@hauhau.service`, 2 symlinks,
     non-symlink, bare template, running-wins-over-symlink, loaded-inactive fallback, `list-units`
     rc=1 and exception, missing dir, never calling `list-unit-files`).
- **Installable & reviewed file SHA-256s:**
  - [`amdserver/e8/h1/gs-update`](../../amdserver/e8/h1/gs-update) — `sha256: f0eabecbb2ecf8d835e8b824d29b2a8f7b729a17a53f7167a649b6b8a7feb647`
  - [`amdserver/e8/s1_gs_update_deploy.sh`](../../amdserver/e8/s1_gs_update_deploy.sh) (unchanged from S1) — `sha256: e195befb427ed143b38c4ac1ca8c8932a03cd24d97edbea4d96cb7dab1a989de`
  - [`nobility/steward/PLAN.md`](PLAN.md) **v0.10** — `sha256: 2610d7f097dcd5a29aa56a0e00ef18698cf5ed8a034250e2b40c611d524a9b7c`
  - [`nobility/steward/tests/test_s1.py`](tests/test_s1.py) — `sha256: e379cc988abb5fec8926fa3fe20555f3960abc932f17fd04b700eccd3cb72881`
- **Tests:**
  - Command: `bash -n amdserver/e8/s1_gs_update_deploy.sh && /usr/bin/python3 -B -m unittest -v nobility/steward/tests/test_s1.py`
  - Result: **27 tests PASS** (`0.146s`).
- **Review trail (`docs/audits/`):**
  - Round 1 (Hermes Goldfish): [`docs/audits/steward_s1_1_r1_hermes.md`](../../docs/audits/steward_s1_1_r1_hermes.md) — `LGTM with minor notes` (0 blockers; PLAN v0.10 stamp + `list-units` exception test applied).
  - Round 2 (Claude Opus D6): [`docs/audits/steward_s1_1_r2_claude.md`](../../docs/audits/steward_s1_1_r2_claude.md) — `LGTM with minor notes` (0 blockers; Note 1 S1.1→S1 staging/rollback rule, Note 4 PLAN/HANDOFF updates, and Note 5 test assertions applied).
  - Round 3 (Claude Opus D6): [`docs/audits/steward_s1_1_r3_claude.md`](../../docs/audits/steward_s1_1_r3_claude.md) — **`LGTM with minor notes`** (0 blockers, 0 regressions, no further review round needed).
- **Window / deploy note (Claude R3 Note A):** Stage BOTH `s1_gs_update_deploy.sh` and `h1/gs-update`
  in `/root/run/s1_1/` (leaving `/root/run/w1s1/` at S1 `72187d3e`), run `apply` and `check` from
  `/root/run/s1_1/`, and confirm the installed SHA-256 is `f0eabecbb2ecf8d835e8b824d29b2a8f7b729a17a53f7167a649b6b8a7feb647`.
- **Tracked for S2 (Claude R2 Note 2, R3 Note B):** Update `SPEC.md` (`ST-R7` `gs-svc restart
  llm-chat` to use `.wants/` scan instead of `list-unit-files`, and `ST-R10` to list
  `forebuilding.service`) and `PLAN.md` (S3/S4 key counts 13→15 and v1.1 fixture refs) before
  building S2 so `SPEC.md` v0.10's owner-checked hash stays untouched for S1.1.

### Contract v1.1 fit check (2026-12-31, Steward chat — Antigravity/Gemini)

- **Verdict: FITS (ready for owner v1.1 freeze).** Checked `nobility/CONTRACT_state_file.md` v1.1
  (`sha256: 11ee9d21bd80399f3a7db530bded69023dc09a87d716647fab3fcb540dc41374`) and
  `nobility/CONTRACT_state_file_examples.json` (32 vectors: 25 `state_json_cases` + 7
  `file_predicate_cases`, `sha256: 3fb46b523add32bfacb08a02e1eb9d1917efa46a92705b91113b56b15a00ae00`)
  against Steward `SPEC.md` v0.10, `PLAN.md` v0.9, and S1. `SPEC.md` and `PLAN.md` were not modified
  (preserving their owner-checked hashes until v1.1 is frozen).
  1. **`gs-svc` & `sudoers.d/gsstew` mapping `forebuilding` → `forebuilding.service` under the 24 h
     cooldown without other changes:** **Yes** — `"forebuilding"` is a plain `[a-z0-9-]` slug with
     no special guards, so `gs-svc` and `/etc/sudoers.d/gsstew` map it directly under the existing
     1-restart-per-24 h cooldown (bookkeeping ripples only: +2 per-job SSH keys/tokens in S2–S4
     [13→15], `gs-steward-act.service` `TimeoutStartSec` bumped `600→660 s` in S4, and
     `forebuilding.service` added to `gs-update`'s `STATIC_STACK_UNITS` in S1.1).
  2. **Strict validator accepts all 32 golden cases (25 + 7) as labelled:** **Yes** — adding
     `"forebuilding"` to ST-R13's allowed `unit_actions` key set in S4 makes our strict validator
     match all 11 valid + 14 invalid `state_json_cases` (including R3 Note 5
     `valid_close_with_restart_ignored_by_steward`) and all 7 `file_predicate_cases` verbatim.
  3. **Switch `llm-chat@*` enabled discovery to Watcher W1.2's `.wants/` scan, and in which
     increment:** **Yes** — both `gs-svc` and `amdserver/e8/h1/gs-update` will switch from
     `systemctl list-unit-files` to scanning `/etc/systemd/system/multi-user.target.wants/` for
     concrete `llm-chat@*.service` symlinks (matching W1.2 `_discover_llm_chat_unit`): directly in
     **S2** for `gs-svc`, and in a small **S1.1** patch for `amdserver/e8/h1/gs-update` (bundled
     with adding `forebuilding.service` to `STATIC_STACK_UNITS`).

### S1 build complete (2026-12-30, Steward chat — Antigravity/Gemini)

- **Status:** Increment **S1** built on `steward_spec_and_handoff` per `SPEC.md` v0.10, `PLAN.md`
  v0.9, and frozen `CONTRACT_state_file.md` v1.0 — **Claude Opus D6 clean `LGTM` (Round 5)**.
  **Nothing has touched AMDServer** (royal chat deploys S1 with W1 in an owner Titan window after
  inspection and deploy go).
- **Reviewed commit:** `xukvswrv` / `92578d4b` (`steward_spec_and_handoff`; tip differs only by
  adding `docs/audits/steward_s1_r5_claude.md` and recording the final verdict here).
- **Installable & reviewed files (SHA-256s):**
  - [`amdserver/e8/h1/gs-update`](../../amdserver/e8/h1/gs-update) — `sha256: 72187d3e1571259bf205c5f63b9c9b34db6f8d252e9e81d0f4e0397b209df7f2`
  - [`amdserver/e8/s1_gs_update_deploy.sh`](../../amdserver/e8/s1_gs_update_deploy.sh) — `sha256: e195befb427ed143b38c4ac1ca8c8932a03cd24d97edbea4d96cb7dab1a989de`
  - [`nobility/steward/tests/test_s1.py`](tests/test_s1.py) — `sha256: c4dd2b578521f6cdf434da7132df8935c224b70dc138616bdf1adf989b32a0c3`
- **Tests:**
  - Command: `bash -n amdserver/e8/s1_gs_update_deploy.sh && /usr/bin/python3 -B -m unittest -v nobility/steward/tests/test_s1.py`
  - Result: **26 tests PASS** (`0.141s`), including direct wire-compatibility check against Watcher
    W1's `gsmon-status.collect_update()`.
- **Review trail (`docs/audits/`):**
  - Round 1 (Hermes Goldfish): [`docs/audits/steward_s1_r1_hermes.md`](../../docs/audits/steward_s1_r1_hermes.md) — `LGTM with minor notes` (0 blockers).
  - Round 2 (Claude Opus D6): [`docs/audits/steward_s1_r2_claude.md`](../../docs/audits/steward_s1_r2_claude.md) — `LGTM with minor notes` (0 blockers; Notes 1–3, 5–10 applied).
  - Round 3 (Claude Opus D6): [`docs/audits/steward_s1_r3_claude.md`](../../docs/audits/steward_s1_r3_claude.md) — `LGTM with minor notes` (Notes A, B, C, E applied).
  - Round 4 (Claude Opus D6): [`docs/audits/steward_s1_r4_claude.md`](../../docs/audits/steward_s1_r4_claude.md) — `LGTM with minor notes` (all code notes resolved; docstring, signal tests, and interim clearing warning below added for Round 5).
  - Round 5 (Claude Opus D6): [`docs/audits/steward_s1_r5_claude.md`](../../docs/audits/steward_s1_r5_claude.md) — **clean `LGTM`**.
- **Interim owner-only mark-clearing warning (Claude R3 Note D / R4 Note 1; applies until W4 Interface 3 lands):**
  > Before clearing, confirm no `dnf` or `rpm` process is running. If `/var/lib/gs-update/installing`
  > exists, with or without `/var/lib/gs-update/unreviewed`, check `dnf history info last` and
  > `journalctl -t gs-update`, and finish or undo the transaction first.
- **Notes for Royalty / Owner / Watcher:**
  1. **Contract §2.2 stricter interrupted-install rule (confirm with owner/Royalty):** On an
     interrupted offline install (1800 s timeout, signal kill `install_rc < 0`, or failed second
     `rpm -qa`), S1 writes `unreviewed` and `last-run.json` (`failed_install`) AND **leaves
     `/var/lib/gs-update/installing` in place** so Interface 3 warns the owner to finish/undo the
     transaction (Contract §3.2 already checks `installing` regardless of `unreviewed`).
  2. **Watcher chat heads-up (from Claude R2):** W1's `gsmon-status:520` still falls back to
     `llm-chat@hauhau.service`, whereas Contract v1.0 §1.3 forbids guessing `hauhau`.
  3. **S3 note (from Claude R4 Note 4):** Worst-case download (3000 s) + install (1800 s) + grace
     (300 s) totals 5100 s vs `SPEC.md`'s 3900 s SSH timeout (fails closed to aiserver `unreviewed`);
     revisit when building S3.

### SPEC v0.10 & PLAN v0.9 alignment update (2026-12-30, Steward chat — Antigravity/Gemini)

- **Status:** All four Contract v0.9 alignment items folded into `SPEC.md` **v0.10** and `PLAN.md`
  **v0.9** (per `ANSWERS.md`, 2026-12-30), reviewed by **Hermes Goldfish Round 1** under the
  build-chat flow (`docs/reviewers/security-architect.md`). **No code has been built or deployed.**
- **Reviewed commit:** `urqzlxkr` / `9ff1fd7a` (`steward_spec_and_handoff`; tip differs only by
  adding the review report and this hand-off entry).
- **Reviewed file SHA-256s:**
  - [`nobility/steward/SPEC.md`](SPEC.md) **v0.10** — `sha256: 4f700486ece0aad35c6f66fd427707ece03d0c84c4346c27cf0e114fa07cfbf1`
  - [`nobility/steward/PLAN.md`](PLAN.md) **v0.9** — `sha256: 587248487bd07381591f9ec6562f7289198fdfd10a94ffcbfb2dc716a096039e`
- **Tests:** N/A (spec/plan text update only; stale-token grep confirmed zero leftover `llm-chat@hauhau` rules, `0o027`, `.claude/agents/security-architect.md`, or pending-E8 claims).
- **Review report:** [`docs/audits/steward_spec_0.10_r1_hermes.md`](../../docs/audits/steward_spec_0.10_r1_hermes.md)
  (brief: [`docs/audits/steward_spec_0.10_review_brief.md`](../../docs/audits/steward_spec_0.10_review_brief.md)) —
  verdict: **`LGTM with minor notes`** (all 5 items **PASS**, 0 blocking findings).
  - *Minor note 1 (cosmetic, deferred to preserve reviewed hashes):* `SPEC.md:63` (§2 item 5) still
    says "pending v0.8 reconciliation and owner freeze as v1.0" rather than "pending owner freeze as
    v1.0".
  - *Minor note 2 (operational observation, no change requested):* `gs-svc restart llm-chat` exit
    `83` on `!= 1` enabled profiles consumes the 24 h budget per Decision 2 (only `77`/`78`/`79`
    refund), which avoids looping on a misconfigured host until the owner fixes the profile state.
- **Remaining gates before S1:** Owner freezes `nobility/CONTRACT_state_file.md` as **v1.0** (with
  golden `state.json` examples), verifies the `SPEC.md` v0.10 / `PLAN.md` v0.9 hashes above, and
  gives the **go** for increment S1.

### Contract v0.9 fit confirmation (2026-12-30, Steward chat — Antigravity/Gemini)

- **Verdict: FITS (ready for owner v1.0 freeze).** Reviewed `nobility/CONTRACT_state_file.md` v0.9 on
  `watcher_spec_and_contract` (`50014d7f` / `totmpplm`,
  `sha256: c46b61fc6fe39100fb0b5944b75ee43fcb92f0c1a8f05c4fa140b9c0c7ace66e`) against Steward
  [`SPEC.md`](SPEC.md) v0.9, [`PLAN.md`](PLAN.md) v0.8, E8 rev 0.14, and [`ANSWERS.md`](ANSWERS.md).
  All four interfaces (paths, permissions, schemas, exit codes, stdout words, lock/mark ordering,
  and post-install `gsmon` refresh) fit with zero mismatches.
- **Owner N1 (approved in `ANSWERS.md`):** Confirmed. `gs-svc stop llm-chat` stops every loaded
  `llm-chat@*.service`; `gs-svc restart llm-chat` restarts the single enabled `llm-chat@*.service`
  instance (refusing if not exactly one enabled, never guessing `hauhau`); `gs-update`'s `(deleted)`
  scan uses the same §1.3 active/enabled rule.
- **Confirmation of "Pending before v1.0" item 3 (a)–(e):**
  - **(a) R2-2 (invoke `gs-stop` / `gs-stop-front` on every new `generated_at` while latched without
    checking unit state first):** **Confirmed** — already required in `SPEC.md` ST-R14 and ST-R15;
    both wrappers are idempotent on already-stopped units.
  - **(b) N-f / N5 (suppress `spm-proxy` restarts while `spm-engine` is stopped at its 24 h limit or
    latched `"stop"`):** **Confirmed** — Steward will proactively skip `spm-proxy` restarts without
    SSH whenever `unit_actions["spm-engine"] == "stop"` or `spm-engine` is at its 24 h limit in
    `restarts.json`.
  - **(c) N7 (act within 60 s of a new `state.json`):** **Confirmed** — already satisfied by
    `gs-steward-act.path` (`PathChanged=/var/lib/gs-cells/watcher-state/state.json`), priority order
    (`close` → `stop` → `restart`), and re-reads before each action and before exit (`SPEC.md`
    ST-R16).
  - **(d) N6 (set `steward_armed_at` in `/etc/gs-watch/config.json` as part of S4 deploy/check):**
    **Confirmed** — S4's root-route script (`aiserver/steward/gs_steward_s4.sh`) will set
    `steward_armed_at` to current UTC on `apply`/`check` and reset it to `null` on
    `disarm`/`rollback`.
  - **(e) R3 Note 5 (honour `front_door == "close"` and ignore `"restart"` on combined inputs in the
    v1.0 golden examples):** **Confirmed** — already matches `SPEC.md` ST-R14 / ST-R16 and `PLAN.md`
    S4 check 3 (`ST-C11`). For v1.0 golden examples, a `state.json` with valid structural/cross-field
    fields combining `front_door == "close"` with a `"restart"` entry is treated as valid for
    containment (honour `close` and any `"stop"` entries; ignore `"restart"` entries), while
    `source_status_at == null` cross-field violations (N4) and `"stfront": "stop"` (M1) remain strict
    rejections.
- **Steward-side SPEC/PLAN alignment items to fold in with S1–S4 (no contract edits needed):**
  1. `llm-chat@*` discovery per Owner N1 (`SPEC.md` ST-R6, ST-R7, ST-R10; `PLAN.md` S1, S2).
  2. Exact `gid == gs-steward` and `(st_mode & 0o7777) == 0o640` predicate (S6) plus `source_status_at`
     cross-field checks (N4) in `SPEC.md` ST-R13 / `ST-C10`.
  3. Proactive `spm-proxy` restart suppression when `spm-engine` is latched `"stop"` or at its 24 h
     limit (N-f/N5) in `SPEC.md` ST-R15 / `ST-C12`.
  4. `steward_armed_at` management in `PLAN.md` S4 (`apply`/`check`/`disarm`/`rollback`; N6).
- **Remaining gates before starting S1:**
  1. **Closed:** E8 rev 0.14 (`installing` mark in update-drift relaxation) is in (`ANSWERS.md`).
  2. **Owner:** Freeze `nobility/CONTRACT_state_file.md` as **v1.0** (with golden `state.json`
     examples), verify the `SPEC.md` / `PLAN.md` hashes below, and give the **go** for increment S1.

### Progress update (2026-12-30, Steward chat — Antigravity/Gemini)

- **Spec and build plan complete — Claude Opus D6 clean `LGTM` on v0.9/v0.8 (aligned with `ANSWERS.md`, E8 rev 0.13, and Watcher Contract v0.7).** No code has been built or deployed.
  - [`nobility/steward/SPEC.md`](SPEC.md) **v0.9** (`sha256: 66e4ae11c9fd6efd88b6fb8b1cedc8b5914c6231b277f31c723c81e4ff75e17c`)
  - [`nobility/steward/PLAN.md`](PLAN.md) **v0.8** (`sha256: 322965387997b8183fbdc1831f1712df08e7a9468891ab6e7526d186b57ec2f6`)
  - [`docs/audits/contract_state_file_0.7_review_steward.md`](../../docs/audits/contract_state_file_0.7_review_steward.md) (`sha256: 3354f0985185c517ba36cf7a4889f2009ecb28aa1472dbd6782a1f976c12ad99`) — single authoritative Steward review of Watcher's `nobility/CONTRACT_state_file.md` v0.7 (`fits with changes`, 8 mismatches M1–M8).
- **Approved decisions & E8 sign-off ([`ANSWERS.md`](ANSWERS.md), 2026-12-30):**
  - All 5 owner decisions in `SPEC.md §8` approved as written (`spm-postgres` excluded, 1 restart/24 h with refusal refunds + fresh-status-guarded stop-at-limit, Sunday 04:00 weekly update, no auto-reboot/restart, Option A package-list delivery).
  - Royal sign-off on both E8 edits accepted in **E8 rev 0.13** (`gs-update` stdout polling + `RuntimeMaxSec=3000`; `25-gsstew.conf` and `20-gsmon.conf` in bucket P). One additional small E8 H2 edit proposed for the royal chat before W4/S4: relaxing bucket-U update drift for `installing` as well as `unreviewed`.
- **Audit trail (all in `docs/audits/`):**
  - Gemini Carbon (High) internal pre-review → folded into v0.2.
  - Hermes (`gufo-flash`): `LGTM with minor notes` (`docs/audits/steward_spec_0.2_review_hermes.md`).
  - Claude Opus D6 (initial 5 rounds on v0.2–v0.6): `steward_spec_0.{2,3,4,5,6}_review_claude.md` → **clean `LGTM`** on v0.6/v0.5 (`steward_spec_0.6_review_claude.md`).
  - Claude Opus D6 (post-alignment rechecks on v0.7–v0.9): `steward_spec_0.7_review_claude.md` (`Not ready`), `steward_spec_0.8_review_claude.md` (`LGTM with minor notes`), **`steward_spec_0.9_review_claude.md` (clean `LGTM`)**. *(Note: `claude-goldfish` runs in `--safe-mode` without a shell, so the owner verifies the `sha256sum` values above directly per Plan E rev 0.5 §8 gap 2.)*
- **Remaining gates before starting S1 (follow-ups noted in `steward_spec_0.9_review_claude.md` §3):**
  1. **Watcher chat:** resolve M1–M8 from [`docs/audits/contract_state_file_0.7_review_steward.md`](../../docs/audits/contract_state_file_0.7_review_steward.md) in `nobility/CONTRACT_state_file.md` (v0.8), including defining `source_status_at` as AMDServer's `status.json` `generated_at` (sending `null` + alert if >60 s ahead of aiserver's clock), then owner freezes as **v1.0**.
  2. **Royal chat:** add "or `installing`" to E8 H2 update-drift relaxation (before W4 and S4).
  3. **Owner:** verify the `SPEC.md` / `PLAN.md` / contract-review hashes above and give the **go** for increment S1 (deployed by the royal chat in an owner Titan window).

### Baseline castle & aiserver state (unchanged)

- **`gs-update` exists** on AMDServer (`/usr/local/sbin/gs-update`, repo `amdserver/e8/h1/gs-update`).
  What it does today:
  - holds a `flock` and refuses unless `egress-rules` is active;
  - downloads in the transient unit `gs-update-dl` (cgroup in `update_cg`), then installs offline;
  - runs with `install_weak_deps=False`; a dnf-wide exclude keeps `cockpit-packagekit` out;
  - leaves kernel, ROCm and Tailscale versionlocked.

  It has **none** of the castle-side guards yet:
  - no "unreviewed" mark, and no refusal while one is set;
  - no result recorded for the status file.

  It also sends raw `dnf` output back over SSH (`... | logger -s | tail -40`). That doesn't fit a
  numbers-only channel. The open-alert check isn't `gs-update`'s job: the steward makes it on aiserver
  from the state file (Settle #7).
- The owner or the royal chat runs updates by hand today, in a Titan window. That stays the route until
  the steward is deployed.
- No `gsstew` account on AMDServer, no wrappers, no `sudoers.d` entry; no `gs-steward` account on
  aiserver.
- **The steward starts on today's AMDServer, before the wipe** (README, "When"). Internal testers use the
  box, so a front-door close or a stop really takes their service away. Test the actions in a quiet
  window the owner picks, and arm them only after the watcher's idle-counter week. Record what you
  discover in the spec as DNA:
  - how long `gs-update` really runs;
  - what an install leaves waiting;
  - how each listed unit behaves on a stop or restart.

## Read

1. `docs/plans/drafts/11_plan_E_rev_admin_seat.md`, sections 3 and **5.8** (`gsstew`), 5.2 (walls) and 5.3.
2. `docs/plans/drafts/nobility_seed.md`:
   - section 4, the weekly update's rules and limited self-healing;
   - section 2d, the host-level triggers vs contained in place;
   - section 2f step 1(b), the steward's keys.
3. `docs/plans/drafts/09_plan_E8_controls_v0.1.md`:
   - H1, "The update download" and the standing approval;
   - H2, "Update drift vs a trigger", "Accounts on aiserver" and "After closing the front door";
   - H3.
4. `amdserver/e8/h1/gs-update` and `amdserver/AGENT.md` (units, accounts, update history).
5. `nobility/watcher/HANDOFF.md`: the other cell. It writes the state file, reads S1's marks, and
   specifies the owner's baseline refresh.

## Decided: don't reopen

- **Standing approval for the weekly update** (owner, 2026-12-28 and 2026-12-29). It lives in fixed code,
  so editing a document doesn't widen it.
  - The steward starts `gs-update` only when no alert or trigger is open and no earlier run is
    unreviewed.
  - After the install, the castle marks the run unreviewed, and the steward records the same on aiserver.
    Either mark stops the next run.
  - Only the owner clears the mark, by refreshing the baseline. The steward's wrappers can never clear
    `/var/lib/gs-update/unreviewed` or refresh H2's baselines.
  - Anything outside E8 H1's allowance needs the owner's go: kernel, ROCm, Tailscale, the engine, another
    repository.
- **Fail closed:** a missing, stale or malformed state file means no update and no action.
- **On a host-level trigger** the front door closes at once (owner, 2026-12-28; narrowed 2026-12-29).
  Faults contained in place stop one listed service. The list is in seed 2d.
- **`gsstew` on AMDServer** (revision 5.8, E8 H3):
  - `authorized_keys` is root-owned: `/etc/ssh/authorized_keys/gsstew`, `0640`;
  - one key per job, each with `restrict` and a forced command;
  - each forced command calls `sudo -n` on one exact root-owned wrapper with fixed arguments, matched by
    one exact `NOPASSWD` line in `/etc/sudoers.d/` and nothing wider;
  - `from=` is aiserver's address (tailnet after 9b), and `AllowUsers` gains `gsstew`;
  - no outbound or loopback access (H1 rule 2);
  - its keys file, `sudoers.d` file and wrappers sit in H2's bucket P.
- **The steward's keys are made inside `gs-steward`**; only the public halves leave. `osmon` can't read
  them.
- **A taken-over watcher** can at most close the front door, stop or restart a listed unit, or hold back
  the update. That is accepted.
- **Closing the front door is best effort.** Until the watcher's outside check of port 8000 exists (after
  B1 step 2 and the owner's grant), the steward confirms the stop over SSH only.

## Settle in the spec (bring to the owner where marked)

1. **The unit lists** for `gs-stop` and `gs-restart`: **owner**. A starting point: the stack units in
   `amdserver/AGENT.md`'s services table. Never `egress-rules`, `tailscaled`, `sshd` or the heat guard.
2. **Cooldown and counts:** how long after one restart, and what happens at the limit (the unit stays
   stopped and the watcher reports it).
3. **The weekly timer:** day and time, and a randomised delay. **Owner** (it briefly loads the box).
4. **After an install:** the recommendation is that the steward never reboots and never restarts services
   for updates. It records "restart or reboot waiting" for the status file, and the owner decides. Confirm
   with the **owner**.
5. **How the run's package list reaches the owner** without giving the steward an ntfy token. E8 H1 says
   it "goes to the owner afterwards (ntfy)". Options:
   - the status file carries counts and a fixed result word, and the owner reads the list through the
     owner-only `detail` pull;
   - the watcher relays fixed fields.

   Package names come from Fedora's signed repositories, but treat them as text all the same.
6. **The `gs-update` changes** (the unreviewed mark, refusal while it is set, the result for the status
   file) are an AMDServer change to a bucket-P file. Write them as a reviewed diff to
   `amdserver/e8/h1/gs-update`, deployed by the royal chat. On the steward's SSH channel it returns
   fixed words and an exit code only. The full `dnf` output stays in AMDServer's journal. The marks
   and results are interface 2 in the README; settle the format with the watcher chat.
7. **How the steward learns that alerts are open:** from the state file only. An absent or stale "clear"
   means "open". Agree the words with the watcher chat in the contract review.
8. **The interim install path** for the steward's code until the export exists. How its keys are made
   before `gs-run` exists (the root route, run by the owner).

## Proposed increments (the spec may reorder; each gets one review and the owner's go)

| # | Increment | Where | Deployed by |
|---|---|---|---|
| S1 | `gs-update`: unreviewed mark, refusal while set, result recorded for the status file | AMDServer | royal chat, in a window |
| S2 | `gsstew`: account, root-owned `authorized_keys`, `Match User gsstew`, exact wrappers, `sudoers.d`, H1 rule-2 entry (jumping to `drop_other` once watcher W6 lands); tested with a key the owner adds | AMDServer | royal chat |
| S3 | `gs-steward` account, keys made inside it, the weekly timer for `gs-update` (installed but off until S4), the aiserver-side unreviewed record | aiserver | owner, root route |
| S4 | State-file reader (after the contract is frozen and the watcher's W7 is in): wires the "alerts open" gate into the weekly update and turns the timer on; front door, stop, restart, own counts and cooldown | aiserver | owner |

Depends on the watcher: W1 and W2 so results are visible, and W7 for the state file. S1 to S3 can go ahead
of them. Until S4 the timer stays off, and the owner or the royal chat runs updates by hand.

## Checks (at least)

- **Forced commands:**
  - a command with extra arguments, a shell or a forward gets nothing;
  - `sudo -l -U gsstew` lists only the exact wrappers;
  - each wrapper refuses a unit not on its list.
- **The update gate:**
  - an unreviewed mark blocks the next run;
  - a missing, stale or malformed state file blocks both the update and every action;
  - the timer can't start a second run while `gs-update`'s lock is held;
  - no wrapper can clear the mark.
- **Restarts:** one restart, then a cooldown; at the limit the unit stays stopped.
- **Access:**
  - `gsstew` from any other address is refused;
  - `osmon` can't read `gs-steward`'s keys or write anything under its folders.
- **The front door:** it closes on the trigger word and the stop is confirmed over SSH; nothing else
  stops with it.
