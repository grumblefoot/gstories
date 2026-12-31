# Security & Correctness Review Brief: Proving Ground 0.3 (Round 4 — Final Claude Goldfish)

You are performing a read-only security and correctness review of `nobility/proving_ground/proving-ground` (and confirming the full 5-file Proving Ground 0.3 set), following up on Round 3 (`docs/audits/proving_ground_r3_claude.md`).

## Rules & Scope

- Read-only review. Do NOT read `logs/`, `qa-logs/`, `.env`, credentials, or SillyTavern data.
- Apply the criteria, threat model, and reporting style in `docs/reviewers/security-architect.md`.
- Read `nobility/proving_ground/HANDOFF.md`, `nobility/proving_ground/ANSWERS.md`, and `docs/audits/proving_ground_r3_claude.md`.
- Review `nobility/proving_ground/proving-ground` (changed since Round 3) and confirm the other 4 files are unchanged and consistent:
  1. `nobility/proving_ground/pg_host_setup.sh`
  2. `nobility/proving_ground/proving-ground.service`
  3. `nobility/proving_ground/proving-ground-run`
  4. `nobility/proving_ground/50-proving-ground.rules`
  5. `nobility/proving_ground/proving-ground`

## Changes Applied Since Round 3 (all in `proving-ground`)

- **B1 (remaining part)**:
  - Added `$FENCE_MARK` (`$BASE/fence.invocation`, outside `vm/`, so `gs-proving` cannot write it) recording the unit's `InvocationID` after `fence_check` passes.
  - `cmd_start` returns early when `active` only if `$READY_MARK` exists and `fence_verified` matches the live `InvocationID`; otherwise it stops the unit and exits non-zero.
  - `cmd_ssh` refuses to connect unless `$READY_MARK` exists and `fence_verified` matches.
  - Extended `cleanup()` exit trap (`STOP_ON_EXIT=1`) to cover plain `start` as well as `create` until `fence_check` passes and `$FENCE_MARK` is written; `cmd_stop` clears `$FENCE_MARK`.
- **R3-1**: `fence_check` tracks `host_reached` and logs an honest summary noting when tailnet/LAN/link-local probes were inconclusive alone.
- **R3-2**: `cmd_create` times `cmd_stop` and refuses to take the `clean` snapshot if shutdown took `>= 80` seconds.
- **R3-3**: Added `$READY_MARK` (`$BASE/created.ok`, outside `vm/`, written only after `clean` snapshot succeeds); `cmd_start` and `cmd_reset` check `$READY_MARK` instead of opening the service-writable qcow2 via `qemu-img snapshot -l` in `start`.
- **R3-4**: `cmd_fetch` writes `$IMG_DIR/$img.sha256` in its early-return branch too so `fetch` + `create` cannot deadlock.
- **N13**: Accepted residual for 0.3; `console.log` will be marked untrusted in the job 2 rehearsal runbooks.

## Output Format

- Lead with a clear verdict (**LGTM** or **Changes required**), distinguishing Blocking vs Non-blocking findings.
- Verify B1 and R3-1..R3-4 are cleanly resolved without regressions.

