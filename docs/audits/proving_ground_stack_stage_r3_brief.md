# Security & Correctness Review Brief: Proving Ground Job 4 Staging & Guest Stack Scripts (Round 3 — Final Claude Goldfish)

You are performing a read-only follow-up review of the Proving Ground Job 4 scripts after Round 2 (`docs/audits/proving_ground_stack_stage_r2_claude.md`).

## Rules & Scope

- Read-only review. Do NOT read `logs/`, `qa-logs/`, `.env`, credentials, or SillyTavern data.
- Apply `docs/reviewers/security-architect.md`.
- Read `docs/audits/proving_ground_stack_stage_r2_claude.md` and review these exact 3 files:
  1. `nobility/proving_ground/stage_stack.sh`
  2. `nobility/proving_ground/stack_stubs/llm_stub.py`
  3. `nobility/proving_ground/stack_stubs/install_stack_guest.sh`

## Changes Applied Since Round 2

- **R2-B1 (`install_stack_guest.sh`)**: Egress check now looks up numeric `uid="$(id -u "${acct}")"` and matches `^[[:space:]]*meta skuid ("${acct}"|${uid}) counter packets [0-9]+ bytes [0-9]+ drop` (matching `w1_build.sh` and `check-egress.sh`).
- **R2-N1 (`llm_stub.py`)**: `log_message` now logs `code` only if `code.isascii() and code.isdigit()`, otherwise `"-"`.
- **R2-N2 (`install_stack_guest.sh`)**: Replaced `enable --now` with `enable` + `restart` for `llm-chat@hauhau`, `llm-embed`, `sillytavern`, and `stfront`.
- **R2-N3 (`stage_stack.sh`)**: Writes manifest to `${STAGE_DIR}/.SHA256SUMS.tmp` then `mv -f` (same filesystem, atomic).

## Output Format

- Lead with a clear verdict (**LGTM** or **Changes required**), distinguishing Blocking vs Non-blocking findings.
- Confirm R2-B1 and R2-N1..R2-N3 are resolved without regressions.

