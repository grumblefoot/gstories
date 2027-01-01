# S1.1 Code Review Brief (Hermes Early Round)

You are performing a focused, read-only security and design review of Steward increment **S1.1**
(runs as **root** on AMDServer; small delta on top of already-reviewed S1 `72187d3e`). Apply the
security review criteria in `docs/reviewers/security-architect.md`.

**Read-only review.** Do NOT edit files, do NOT run shell commands, and do NOT read `.env`,
`logs/`, `qa-logs/`, credentials, or SillyTavern `data/`.

## Files to review (exact paths)
1. `amdserver/e8/h1/gs-update` (`STATIC_STACK_UNITS`, `DEFAULT_WANTS_DIR`, `Config.wants_dir`,
   `select_llm_chat_unit`)
2. `nobility/steward/PLAN.md` (S1 section: rollback path `/root/run/w1s1/s1_gs_update_deploy.sh`,
   `forebuilding` + `.wants/` scan, interim clearing warning)
3. `nobility/steward/tests/test_s1.py` (27 offline tests)
4. Reference: `nobility/watcher/w1/gsmon-status` (`_discover_llm_chat_unit`, lines 496–563) and
   `nobility/steward/ANSWERS.md` (top two entries)
5. Criteria: `docs/reviewers/security-architect.md`

## Four items to verify
1. **`.wants/` fallback parity with W1.2:** Verify `select_llm_chat_unit()` in
   `amdserver/e8/h1/gs-update` returns `None` immediately if `systemctl list-units` fails (non-zero
   or exception), scans `/etc/systemd/system/multi-user.target.wants/` via `os.scandir` for
   concrete `llm-chat@*.service` symlinks (`entry.is_symlink()` + `LLM_CHAT_UNIT_RE`), returns the
   single enabled instance iff `len == 1`, never invokes `systemctl list-unit-files`, and never
   guesses `hauhau`.
2. **`forebuilding.service` in `STATIC_STACK_UNITS`:** Verify `forebuilding.service` is included in
   `STATIC_STACK_UNITS` per frozen Contract v1.1 §2.3 and scanned via `cgroup.procs` with N3 caps.
3. **`PLAN.md` S1 rollback path & clearing warning:** Verify `PLAN.md` updates S1's rollback
   command to `/root/run/w1s1/s1_gs_update_deploy.sh rollback`, reflects `forebuilding` + `.wants/`
   scan, and includes the interim clearing warning (confirm no `dnf`/`rpm` running; inspect
   `installing` with or without `unreviewed`).
4. **Tests & regressions:** Verify `test_s1.py` covers `forebuilding.service` deleted-`/usr/` scan,
   all `.wants/` fallback edge cases (0, 1 concrete symlink `llm-chat@hauhau.service`, 2 symlinks,
   non-symlink, template `llm-chat@.service`, `list-units` failure, missing dir, never calling
   `list-unit-files`), and give a clear verdict (`LGTM`, `LGTM with minor notes`, or `Not ready`).
