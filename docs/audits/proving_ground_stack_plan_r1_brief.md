# Plan Review Brief: Proving Ground Job 4 — Stack v0.1 (Synthetic) (Round 1, Hermes)

You are performing a read-only review of the Job 4 plan in `nobility/proving_ground/HANDOFF.md` ("Job 4 Plan: Stack v0.1 (synthetic) inside the Proving Ground").

## Rules & Scope

- Read-only review. Do NOT read `logs/`, `qa-logs/`, `.env`, credentials, or SillyTavern data.
- Apply `docs/reviewers/security-architect.md` and check compliance with the two newest entries in `nobility/proving_ground/ANSWERS.md` ("stack cell sources: the GitHub repos (owner)" and "the window, W1.4, and a new cell: the v0.1 stack with synthetic data (owner)").
- Read these exact files:
  1. `nobility/proving_ground/HANDOFF.md` (focus on "Job 4 Plan")
  2. `nobility/proving_ground/ANSWERS.md` (top 100 lines)
  3. `amdserver/e7/p3_spm.sh`
  4. `amdserver/e7/p4_sillytavern_stfront.sh`
  5. `amdserver/e8/apps/st_stage.sh`

## Focus Areas (5 items)

1. **Source provenance & pinning**: Does the plan fetch SPM, `SPM-Chat-ID`, SillyTavern 1.20.2, and `pgvector` from the exact pinned GitHub/OCI sources required by `ANSWERS.md`, with zero copies from aiserver's dev copies or household `SillyTavern/`, plus the required commit/hash comparisons?
2. **AMDServer parity & Quadlet user unit**: Does the planned guest layout faithfully reproduce `spm` lingering + `spm-postgres.service` Quadlet user unit (so W1.4 can actually test the `spm-postgres` SELinux issue), accounts, ports, and `egress-rules.service`?
3. **Script reuse & deltas**: Are the identified deltas for `p1_host_prep.sh`, `p4_sillytavern_stfront.sh`, and `h1_build.sh`/`egress.nft` accurate, and is the `castle` egress vs `proving-ground` `fence_check` interaction handled soundly?
4. **LLM stubs & checks**: Are the `llm-chat@hauhau` / `llm-embed` stubs realistic enough for SPM, `stfront`, and `probe_stfront_live.py --check-stream`, and are the limits (what stubs don't prove) stated plainly?
5. **Security & review gates**: Are synthetic-only boundaries, offline guest install, and the `claude-goldfish` review gate on `stage_stack.sh` before execution properly specified?

## Output Format

- Lead with a clear verdict (**LGTM** or **Changes required**), distinguishing Blocking vs Non-blocking findings.
- Keep findings concise and actionable (exact section/file, weakness, minimal fix).

