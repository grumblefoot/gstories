# Security & Correctness Review Brief: stage_stack.sh Diff from R3 (Round 4 — Claude Goldfish)

You are performing a focused read-only review of the change to `nobility/proving_ground/stage_stack.sh` since Round 3's clean LGTM (`docs/audits/proving_ground_stack_stage_r3_claude.md`).

## Rules & Scope

- Read-only review. Do NOT read `logs/`, `qa-logs/`, `.env`, credentials, or SillyTavern data.
- Apply `docs/reviewers/security-architect.md`.
- Read the newest entry in `nobility/proving_ground/ANSWERS.md` ("Question 1 answered: take SPM from the local repos (owner)"), `docs/audits/proving_ground_stack_stage_r3_claude.md`, and `nobility/proving_ground/stage_stack.sh`.

## Changes Applied Since Round 3 (only `stage_stack.sh` changed)

1. Added `export GIT_ASKPASS=/bin/false` and `export SSH_ASKPASS=/bin/false` alongside `GIT_TERMINAL_PROMPT=0` so unauthenticated HTTPS fetches fail immediately without spawning a GUI askpass dialog.
2. Replaced the GitHub HTTPS clone of `SovereignPersonaMesh.git` with read-only `git archive` / `git show` by pinned commit ID (`6586fa94735f3649463eb731d346b53d6728919e`) from local origin repo `/home/osmon/Desktop/Experiments/SillyTavern/SovereignPersistanceMesh`, verifying `refs/tags/v0.6.0^{commit}` matches `6586fa94…` first (never reads working tree, logs, backups, or secrets; never mutates repo).
3. Replaced the GitHub HTTPS clone of `SillyTavern-SPM.git` with read-only `git archive` at pinned commit `882c3dc083fe634b88b317d5d5b65c1fbc5943ac` from `/home/osmon/Desktop/Experiments/SillyTavern/SillyTavern-SPM` for the hash comparison only (never installed).
4. SillyTavern 1.20.2 (`ee4bd4fd…`, public GitHub HTTPS), the 24 exact Python 3.14 wheels, and the digest-pinned `pgvector` OCI archive are unchanged.

## Output Format

- Lead with a clear verdict (**LGTM** or **Changes required**), distinguishing Blocking vs Non-blocking findings.
- Verify the diff meets the owner's instruction in `ANSWERS.md` with no regressions.

