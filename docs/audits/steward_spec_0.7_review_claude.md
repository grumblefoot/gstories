# D6 review: Steward SPEC v0.7 and PLAN v0.6

## 1. Verdict: **Not ready**

The v0.7 design is sound, and the fixes are text edits. The rename pass is unfinished, though: PLAN's S1 checks still require behaviour that SPEC now forbids. Fix B1 and B2 and settle S1–S4, then recheck only those edits.

All five owner decisions are correctly recorded in SPEC section 8. Both E8 rev 0.13 edits are correctly reflected in ST-R8 and ST-R9.

## 2. Findings

### Blocking

**B1. PLAN's S1 checks test the old `gs-update` (`PLAN.md:89-105`)**
- **Weakness:** Check 6 expects a leftover `installing` to be promoted to `unreviewed` and removed. ST-R9 (`SPEC.md:251-255`) and PLAN's own build text (`PLAN.md:34-37`) require it to stay untouched.
- **Failure mode:** Correct code fails the check, or the builder restores auto-promotion to pass it. Nothing in S1 tests `running`, `last-run.json` or the `gsmon` restarts.
- **Exact fix:**

| Check | Change to |
|---|---|
| 3 | `DOWNLOAD_ONLY_OK`, `<= 64 B`, `last-run.json` untouched |
| 4 | `REFUSED_LOCKED`, `last-run.json` untouched |
| 5 | `REFUSED_UNREVIEWED`, `last-run.json` untouched |
| 6 | "Leftover `installing` (file and symlink), with and without `unreviewed`: exit `76`, `REFUSED_UNREVIEWED`; both marks and `last-run.json` unchanged" |
| 7 | `REFUSED_EGRESS_INACTIVE`, exit `77`, `last-run.json` records `refused_egress_inactive` |
| 9 | `services_waiting_count` rises and `reboot_or_restart_waiting=true` |
| 10 | `OK_NONE` or `OK_INSTALLED`; `last-run.json` written; `installing` and `running` gone; drop `rpm-before.txt` |
| New | The `gsmon` cases from S2 below |

**B2. Stale names remain in requirements and checks**
- **Failure mode:**
  - ST-R16 is a MUST that re-reads `steward_state.json`. Taken literally, the re-read fails closed and blocks every action, including closing the front door.
  - PLAN's `2700 s` accepts files that SPEC rejects.
  - PLAN's S3 check tests writes to a path that no longer exists, so it proves nothing about the real folder.
- **Exact fix:**

| Location | Replace | With |
|---|---|---|
| `SPEC.md:446` | `steward_state.json` | `state.json` (full path) |
| `SPEC.md:358` | reported `result=` word | reported stdout word |
| `SPEC.md:228`, `:550` | `rpm-before.txt`, `last-result.json` | remove; `last-run.json` |
| `SPEC.md:499`, `:503` | `front_door_action` | `front_door` |
| `SPEC.md:499-500` | `pull_id` | `generated_at` |
| `SPEC.md:27`, `:550-553` | "Open Decision" | "Decision (approved)" |
| `PLAN.md:156` | E8 rev 0.12 proposal | "Done, E8 rev 0.13" |
| `PLAN.md:161`, `:228`, `:253`, `:308` | "Open Decision" | "Decision (approved)" |
| `PLAN.md:191`, `:267`, `:337` | `refused_unreviewed` | `REFUSED_UNREVIEWED` |
| `PLAN.md:260` | `/var/lib/gstories/cell-state/` | `/var/lib/gs-cells/watcher-state/` |
| `PLAN.md:283` | `timestamp_epoch`, `2700 s` | `generated_at`, `2400 s` |
| `PLAN.md:296`, `:325-327` | `pull_id` | `generated_at` |
| `PLAN.md:310`, `:319`, `:325`, `:329` | `steward_state.json` | `state.json` |
| `PLAN.md:319` | `front_door_action` | `front_door` |
| `PLAN.md:334` | `alerts: "clear"` | see S4 below |

### Should fix

**S1. A successful restart can be followed by an at-limit stop (`SPEC.md:409-431`)**
- **Weakness:** `generated_at` identifies a file write, not new evidence about the unit. The at-limit rule doesn't say that the "strictly newer" test applies to it.
- **Failure modes:**
  - After a restart on pull N, the next 5-minute tick sees the same request with the unit now at its limit. ST-R16 evaluates at-limit stops before restarts, so the healthy unit could be stopped.
  - If the watcher rewrites the file without a new status pull, the same thing happens.
  - If the clock steps back, a future timestamp counts as "at limit", so a restart request becomes a stop.
- **Exact fix:** Add to ST-R15: "An at-limit stop requires `generated_at > last_restarted_pull[unit]` AND `source_status_at` more than 60 s after the stored restart time. Otherwise take no action and log `awaiting_fresh_status`. Write `acted.json` before `restarts.json`." In ST-C12, assert **0 stop calls** in all three cases.

**S2. The `gsmon` restart chain and `running` cleanup have gaps (`SPEC.md:258-260`, `:290-293`)**
- **Failure modes:**
  - **Skipped refresh:** with `A && B`, a missing or failed `gsmon-hash` skips `gsmon-status`. That will happen if W1 is live before `gsmon-hash` exists.
  - **Lost result:** under `set -e`, a `gsmon-status` failure exits before the status word is printed. The steward fails closed, but the real result is lost.
  - **Hang:** a stuck hash job holds the update lock until the steward times out.
  - **Wrong status:** `running` is removed only at exit, so the refreshed status still reports an update in progress.
  - **Stale marker:** after a `SIGKILL`, `running` survives until reboot. Later runs refuse with `76` before rewriting it, and Interface 3 doesn't clear it.
- **Exact fix:**
  - Remove any stale `running` right after taking the lock.
  - After writing `last-run.json` and removing `installing`, remove `running`. Then, for each unit separately: if it exists, run `timeout 120 systemctl restart <unit> || log "<unit> refresh failed"`.
  - Add `/run/gs-update.running` to Interface 3's cleanup and the interim clearing command.
  - Test with neither unit present, only `gsmon-status` present, and `gsmon-hash` failing.

**S3. `installing` is now a lasting review mark, but isn't fully treated as one**
- **What works:** refusing with `76` is safe with or without `unreviewed`. If writing `unreviewed` fails, `installing` still blocks the next run.
- **Gaps:**
  - An interrupted install leaves the owner no package list. The snapshot has no stated location, and the interim procedure says to inspect only `unreviewed` (`PLAN.md:73-77`).
  - ST-R7, ST-C8 and S1's rollback don't protect an existing `installing`.
  - E8 (`:314`) relaxes update drift only for `unreviewed`. By E8's text, an interrupted install could close the front door.
- **Exact fix:**
  - Tell the owner to use `dnf history info last` and the `gs-update` journal when only `installing` exists.
  - State that `gs-update` may remove only the `installing` mark its own run created. Add that to ST-C8, and preserve the mark on rollback.
  - Ask the royal chat to add "or `installing`" to E8 H2.

**S4. PLAN's live gate check can't pass reliably (`PLAN.md:333-339`)**
- **Failure mode:** Step 4 re-enables W7. Step 5 then sets a synthetic castle mark, which a live pull should report as `unreviewed_on_castle: true`. The gate would skip the run and never return `76`.
- **Exact fix:** Keep W7 paused through step 5. Write a full, valid state file with `update_gate: "clear"`, `unreviewed_on_castle: false` and `front_door: "normal"`. Re-enable W7 after both marks are cleared.

### Notes

- **N1. `generated_at` comparison:** Close and stop actions use "different" plus transitions, so same-second writes and backward clock steps don't block them. Restarts fail closed until the clock catches up. Require the exact zero-padded format, then compare as integer epoch seconds, because Python's `strptime` also accepts unpadded values.
- **N2. M1 affects containment:** The steward rejects the whole file on an unknown key or word. If the watcher sent `"spm-postgres"` or `"stfront": "stop"` alongside `front_door: "close"`, the front door would stay open. Add that reason to M1 and keep it blocking for v1.0.
- **N3. "5 updates" vs "seven mismatches":** The two contract reviews cover the same content, grouped differently. Name one as authoritative.
- **N4. Freeze timing:** `PLAN.md:218-221` says the contract isn't frozen until S4, but `PLAN.md:82-83` requires the freeze before S1. Keep the S3 stub, but correct its reason.
- **N5. S3 rollback:** It leaves `watcher-state` owned by a deleted group. Remove the folder if empty, or reset its group to `root`.

### Sync summary

| Area | Result |
|---|---|
| `unit_actions` in SPEC | Aligned: `llm-chat` used, `spm-postgres` and `stfront: stop` excluded |
| `gs-update` words and exit codes | SPEC and the contract review agree |
| ST-C1–C6, C9, C10, C13, C14 | No SPEC check text needs changing |
| ST-C7, C8, C11, C12, C15 | Need the edits above |
| Rollbacks | S1 and S3 need small edits; S2 and S4 are in sync |

## 3. Verified vs. inferred

**Verified by reading:** SPEC, PLAN, `ANSWERS.md`, both contract reviews, the round 5 review, E8 H1–H3, and the current `gs-update`.

**Not verified:**
- **The contract itself:** `nobility/CONTRACT_state_file.md` isn't in this worktree, so SPEC's links to it are broken here. I checked alignment only through Steward's two reviews of it.
- **Hashes:** I have no shell, so I couldn't run `sha256sum`. This review **does not supply the reviewer hashes the owner needs**, and I didn't confirm those in `HANDOFF.md:23-25`. They will change with these edits anyway.
- **Live behaviour:** SSH-drop detection through `sudo`, `dnf5` exit codes, `sshd` directive merging and `gsmon-hash` runtime still need proving during the build.

**Inferred:**
- That the watcher may rewrite the state file between pulls (S1).
- That a live pull reports the synthetic mark (S4).
- The `set -e`, `strptime` and `systemctl` behaviour, which comes from general knowledge, not a test.
