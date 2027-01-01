# Security & Correctness Review Brief: Proving Ground Job 4 Staging & Guest Stack Scripts (Round 1 — Claude Goldfish)

You are performing a read-only security and correctness review of the Proving Ground Job 4 scripts before `stage_stack.sh` runs on aiserver (it fetches from the internet) and before `install_stack_guest.sh` + `llm_stub.py` run inside the Proving Ground VM.

## Rules & Scope

- Read-only review. Do NOT read `logs/`, `qa-logs/`, `.env`, credentials, or SillyTavern data.
- Apply the criteria, threat model, and reporting style in `docs/reviewers/security-architect.md`.
- Read the two newest entries in `nobility/proving_ground/ANSWERS.md` ("stack cell sources: the GitHub repos (owner)" and "the window, W1.4, and a new cell: the v0.1 stack with synthetic data (owner)") and the updated "Job 4 Plan" in `nobility/proving_ground/HANDOFF.md`.
- Review these exact files:
  1. `nobility/proving_ground/stage_stack.sh` (runs as `osmon` on aiserver; fetches pinned GitHub/Docker/PyPI sources)
  2. `nobility/proving_ground/stack_stubs/llm_stub.py` (runs as `llm` inside the guest on `127.0.0.1:8081` & `8082`)
  3. `nobility/proving_ground/stack_stubs/install_stack_guest.sh` (runs as root inside the fenced `amdserver-rehearsal` guest)
  4. `nobility/proving_ground/HANDOFF.md` ("Job 4 Plan" section — updated after Hermes review `docs/audits/proving_ground_stack_plan_r1_hermes.md`)

## Focus Areas

1. **Supply-chain & fetch safety (`stage_stack.sh`)**: git HTTPS safety (no credentials, hooks disabled), commit/tag verification (`v0.6.0` / `6586fa94…`, ST `1.20.2` / `ee4bd4f…`, tarball SHA-256 + `diff -r`), exact 24-wheel pinning from `amdserver/e7/staged_hashes.txt` with `--require-hashes` + SHA-256 verification, Podman digest + image ID pin, `npm ci --omit=dev` + S8-R6 symlink check, `SillyTavern-SPM.git` compared only (never installed), no copies from aiserver's `../SillyTavern/SillyTavern/` or logs.
2. **Host safety (`stage_stack.sh`)**: temp dir cleanup, umask, quoting, symlink/overwrite hazards, non-root check, `npm ci` execution risk on aiserver.
3. **Guest stub & installer (`llm_stub.py`, `install_stack_guest.sh`)**: hostname guard (`amdserver-rehearsal`), SHA256SUMS verification, Bearer token enforcement via `LoadCredential=` + constant-time compare, systemd unit hardening, per-account egress rules (`stfront`/`st`/`spm`/`llm`/`gsmon` + `forward` drop + fail-closed `user@<spm_uid>.service.d/egress.conf`), `p3_spm.sh` & `p4_setup_accounts.sh` unchanged invocation, Layer-2 `st-lock-content.sh` parity, synthetic-only discipline.
4. **Correctness & edge cases**: quoting, exit codes, idempotency, SELinux relabeling, and compliance with Hermes R1 findings B1–B3 and N1–N7.

## Output Format

- Lead with a clear verdict (**LGTM** or **Changes required**), distinguishing Blocking vs Non-blocking findings.
- For each finding: exact file and line(s), weakness, concrete attack or failure path, minimal recommended fix.
- Separate what you verified from files from what you infer from experience.

