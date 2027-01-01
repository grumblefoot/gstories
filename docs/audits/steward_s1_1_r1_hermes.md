Review complete. Report below, following the `security-architect` reporting style (verdict first, verified vs. believed separated).

# S1.1 review (Hermes early round) — verdict: LGTM with minor notes

All four brief items verified directly against the files at HEAD of this worktree. No blockers; three cosmetic/process notes.

## Item 1 — `.wants/` fallback parity with W1.2: VERIFIED

`select_llm_chat_unit()` (`amdserver/e8/h1/gs-update:464-523`):
- `except Exception: return None` (`:493-494`) and `if res.returncode != 0: return None` (`:495-496`) — immediate fail-fast before any fallback, matching W1.2 `_discover_llm_chat_unit` (`nobility/watcher/w1/gsmon-status:526-529`).
- Fallback uses `os.scandir(cfg.wants_dir)`, gated on `entry.is_symlink()` + `LLM_CHAT_UNIT_RE` (`gs-update:512-519`), structurally identical to `gsmon-status:552-559`. `OSError` (missing dir) → `None` (`:520-521`).
- Returns the single instance iff `len(enabled) == 1` (`:518-519`), else falls through to `None` (`:523`) — never guesses.
- `DEFAULT_WANTS_DIR = /etc/systemd/system/multi-user.target.wants` (`:70`) and `Config.wants_dir` (`:100`) match W1.2's `DEFAULT_WANTS_DIR` (`gsmon-status:51`).
- `list-unit-files` and `hauhau` appear only in docstrings (grep: 2 hits, both comments, `:465` and `:471`) — never invoked/used.
- Regex `\Allm-chat@[A-Za-z0-9._-]+\.service\Z` (`:57`) rejects the template `llm-chat@.service` (instance must be ≥1 char) and has no `$`-newline hole (uses `\A..\Z`). ACTIVE_STATES set equals W1.2's `LLM_CHAT_RUNNING_STATES` (`gsmon-status:81`).
- Ranking parity: `active` first, then lexicographic (`:505-509`), same as W1.2 (`gsmon-status:540-550`).

Belief, not verified here: the choice of `systemctl list-units` (15 s timeout) over W1.2's `systemctl show -p Id -p ActiveState` (5 s) is acceptable divergence — the brief itself specifies `list-units`, and the failure/fallback semantics that matter are identical.

## Item 2 — `forebuilding.service` in `STATIC_STACK_UNITS`: VERIFIED

Present in the tuple (`gs-update:68`, alongside stfront/sillytavern/spm-proxy/spm-engine/llm-embed). `scan_stack_deleted_usr` (`:560-612`) iterates `STATIC_STACK_UNITS` + the discovered `llm-chat@*`, resolves the cgroup via `systemctl show -p ControlGroup`, validates the path (absolute, no `..` parts, `:588`), takes PIDs strictly from `cgroup.procs` (`:591-598`), enforces N3 caps: 4 MiB/file (`MAPS_PER_FILE_MAX_BYTES`, `:52`; enforced by bounded reads in `_maps_has_deleted_usr`, `:534-539`, with `O_NOFOLLOW|O_CLOEXEC`, `:528`) and a 10 s wall-clock deadline checked per-unit (`:571`) and per-PID (`:599`).

Minor note (non-blocking): `cgroup.procs` is read via `read_text` without `O_NOFOLLOW` (`:593`), unlike `maps`. The path is constrained under `cfg.cgroup_root` with `..` rejected, and `cgroup.procs` is a regular file on cgroup v2, so residual risk is negligible — noting for symmetry only.

## Item 3 — PLAN.md rollback path & clearing warning: VERIFIED

- Rollback is `sudo bash /root/run/w1s1/s1_gs_update_deploy.sh rollback` (`nobility/steward/PLAN.md:130`); zero remaining references to the old `/root/s1_gs_update_deploy.sh` path (grep: 0 hits).
- S1 file list reflects the deleted-`/usr/` scan over `forebuilding` and the `.wants/` single-enabled-symlink fallback, citing Contract v1.1 §1.3/§2.3 and W1.2 (`PLAN.md:61-68`).
- Interim clearing warning present (`PLAN.md:80-88`): confirm no `dnf`/`rpm` running first; if `installing` exists **with or without** `unreviewed`, inspect `dnf history info last` + `journalctl -t gs-update` and finish/undo the interrupted transaction before clearing; clears under `flock -n` on the lock opened in place, exit 75 with nothing removed when locked.
- Consistency spot-check: the repo deploy script has `apply|check|rollback` with the gsstew-sudoers refusal and backup restore (`amdserver/e8/s1_gs_update_deploy.sh:128-172`), matching PLAN §Rollback.

## Item 4 — Tests: VERIFIED (27 methods; coverage matches the brief)

`nobility/steward/tests/test_s1.py` contains 27 test methods (26 in `TestGsUpdateS1`, 1 in `TestS1DeployScript`), all offline (tmpdir + injected fake `run_cmd`/`popen_cmd`). Required cases present:
- `forebuilding.service` deleted-`/usr/` scan: `test_deleted_usr_scan_and_llm_chat_selection:596-615` asserts forebuilding's deleted mapping is counted (total `svc_waiting == 4`).
- `.wants/` fallback, `test_llm_chat_wants_fallback_matches_w1_2:617-666`: 0 symlinks → None (`:621`); non-symlink + template `llm-chat@.service` ignored → None (`:624-626`); single concrete `llm-chat@hauhau.service` → selected (`:629-636`); `list-units` rc=1 → None immediately even with exactly one symlink on disk (proves no fall-through, `:638-640`); 2 symlinks → None (`:643-648`); `list-unit-files` never invoked, asserted over the recorded command log (`:650-656`); missing `wants_dir` → None (`:658-666`).

## Minor notes (no action required to proceed; fold at next edit if convenient)

1. `PLAN.md:3` still stamps "Version 0.9 (draft), 2026-12-30" although S1.1 content landed. Per the 2026-12-30 ANSWERS rule ("any further change to either needs a new review and hash check"), the owner's hash check will bind a new hash to a v0.9 stamp — bump the version/date alongside this round.
2. Test gap: `select_llm_chat_unit`'s exception path around `list-units` (`gs-update:493-494`) is untested — the harness only injects a non-zero rc (`test_s1.py:172-175`), never an exception (it has that mechanism for `needs-restarting`, `:208-209`). The code is correct; only coverage is missing.
3. Cosmetic cross-tool drift: `list-units` at 15 s vs W1.2's `show` at 5 s — intentional per the brief; no change wanted.

Per instructions I did not run the tests (read-only brief); this review is static verification only. The claimed "27 offline tests" matches the method count, and I saw no network access in the harness.
