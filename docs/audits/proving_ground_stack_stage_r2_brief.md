# Security & Correctness Review Brief: Proving Ground Job 4 Staging & Guest Stack Scripts (Round 2 — Claude Goldfish)

You are performing a read-only follow-up review of the Proving Ground Job 4 scripts after Round 1 (`docs/audits/proving_ground_stack_stage_r1_claude.md`).

## Rules & Scope

- Read-only review. Do NOT read `logs/`, `qa-logs/`, `.env`, credentials, or SillyTavern data.
- Apply `docs/reviewers/security-architect.md`.
- Read `docs/audits/proving_ground_stack_stage_r1_claude.md` and review these exact 3 files:
  1. `nobility/proving_ground/stage_stack.sh`
  2. `nobility/proving_ground/stack_stubs/llm_stub.py`
  3. `nobility/proving_ground/stack_stubs/install_stack_guest.sh`

## Changes Applied Since Round 1

- **B1 (`install_stack_guest.sh`)**: Every readiness loop (`8081`, `8082`, `8001`, `8000`) now fails on timeout; `curl` is no longer swallowed inside `echo "$(...)"`; summary checks every system unit individually with `systemctl is-active --quiet` AND verifies `spm-postgres.service` is active via `spm`'s user manager.
- **N1 (`install_stack_guest.sh`)**: Replaced `enable --now` with `enable` + `reload-or-restart`, then verifies `nft list table inet egress` contains drops for all 5 accounts (`stfront`, `st`, `spm`, `llm`, `gsmon`) plus `chain forward` with `policy drop`.
- **N2 (`install_stack_guest.sh`)**: Split `sshd -t && systemctl reload sshd` into two separate lines.
- **N3 (`install_stack_guest.sh`)**: Added `openssl` to `dnf install`, switched secret check to `-s`, and wrote keys atomically via `mktemp` + `mv`.
- **N4 (`install_stack_guest.sh`)**: Corrected comment above `st-lock-content.sh`.
- **N5 (`install_stack_guest.sh`)**: Added `systemd-detect-virt --quiet --vm` alongside hostname check.
- **N6–N10 (`stage_stack.sh`)**: Added `npm_config_userconfig=/dev/null` + temp npm cache; required `AISERVER_SPM` unless `SKIP_AISERVER_SPM_COMPARE=1` and wrote `spm_commit_compare.txt` (in `SHA256SUMS`); enforced Node `v26.*`; required absolute `STAGE_DIR`, deleted stale `SHA256SUMS` at start, wrote new manifest via temp file + `mv`; moved S8-R6 symlink check after copying `SPM-Chat-ID`.
- **N11–N13 (`llm_stub.py`)**: Set `self.close_connection = True` and `Connection: close` on `code >= 400`, rejected `Transfer-Encoding`; logged only `mode` and numeric status; compared Bearer tokens as UTF-8 bytes, rejected non-dict JSON payloads (`400`), rejected embedding batch > 64 (`400`).

## Output Format

- Lead with a clear verdict (**LGTM** or **Changes required**), distinguishing Blocking vs Non-blocking findings.
- Confirm B1 and N1–N13 are resolved cleanly without regressions.

