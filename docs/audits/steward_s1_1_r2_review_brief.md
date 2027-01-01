# S1.1 Code Review Brief (Round 2 — Final Claude Opus D6 Security Review)

You are performing the final, read-only D6 security and design review of Steward increment **S1.1**
(runs as **root** on AMDServer; small delta on top of already-reviewed and deployed S1 `72187d3e`).
Apply the security review criteria in `docs/reviewers/security-architect.md`.

**Read-only review.** Do NOT edit files, do NOT run shell commands, and do NOT read `.env`,
`logs/`, `qa-logs/`, credentials, or SillyTavern `data/`.

## Files to review (exact paths)
1. `amdserver/e8/h1/gs-update` (`STATIC_STACK_UNITS`, `DEFAULT_WANTS_DIR`, `Config.wants_dir`,
   `select_llm_chat_unit`)
2. `nobility/steward/PLAN.md` (v0.10, S1 section: rollback path `/root/run/w1s1/s1_gs_update_deploy.sh`,
   `forebuilding` + `.wants/` scan, interim clearing warning)
3. `nobility/steward/tests/test_s1.py` (27 offline tests)
4. Reference: `nobility/watcher/w1/gsmon-status` (`_discover_llm_chat_unit`, lines 496–563),
   `nobility/CONTRACT_state_file.md` (frozen v1.1 §1.3, §2.3), and `nobility/steward/ANSWERS.md`
   (top two entries)
5. Prior early round: `docs/audits/steward_s1_1_r1_hermes.md` (Hermes Round 1 `LGTM with minor notes`)
6. Criteria: `docs/reviewers/security-architect.md`

## What to verify
1. **`.wants/` fallback parity with W1.2 (`select_llm_chat_unit`):** Returns `None` immediately on
   `systemctl list-units` non-zero exit or exception (no fall-through); scans
   `/etc/systemd/system/multi-user.target.wants/` via `os.scandir` for concrete `llm-chat@*.service`
   symlinks (`entry.is_symlink()` + `LLM_CHAT_UNIT_RE`); returns single enabled instance iff
   `len == 1`; never invokes `systemctl list-unit-files` and never guesses `hauhau`.
2. **`forebuilding.service` in `STATIC_STACK_UNITS`:** Matches frozen Contract v1.1 §2.3 and
   respects N3 cgroup/byte/time caps.
3. **`PLAN.md` v0.10 S1 updates:** Rollback path updated to `/root/run/w1s1/s1_gs_update_deploy.sh`,
   S1 stack scan and interim clearing warning accurate, no regressions.
4. **Tests & root security (`security-architect.md`):** Regression tests cover `forebuilding.service`
   and all `.wants/` edge cases (including `list-units` exception); no symlink/root-privilege
   regressions.
5. **Verdict:** Clear verdict (`LGTM`, `LGTM with minor notes`, or `Not ready`).
