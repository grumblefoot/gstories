# Review Brief: Forebuilding Build Spec & Plan (Round 2)

Apply `docs/reviewers/security-architect.md` as a read-only reviewer. Do NOT read `logs/`,
`qa-logs/`, `.env`, credentials, or SillyTavern data.

## Files to read (exact paths)

1. `docs/audits/forebuilding_spec_r1_hermes.md` (Round 1 findings: B1, S1–S5, N1–N5)
2. `castle/forebuilding/SPEC.md` (v0.2 — updated)
3. `castle/forebuilding/PLAN.md` (v0.2 — updated)
4. `docs/specs/S12_model_scheduler.md` (v0.2)
5. Reference as needed: `amdserver/e8/h1/egress.nft`, `castle/bailey/b1/egress.nft.patch`,
   `nobility/CONTRACT_state_file.md`

## Review checklist (5 items max)

1. **Verify B1 (`egress.nft` placement & `check-egress.sh`):** Confirm `SPEC.md §6.1–6.2` specifies
   one unambiguous placement (immediately above `meta skuid "spm"`), states the rebase anchor, adds
   IPv6 `::1` port drop, and makes `check-egress.sh` assert rule order relative to `spm`,
   `@bailey_uids`, and `lo`.
2. **Verify S1 (drain persistence & startup health gate):** Confirm `/run/forebuilding/drain`
   persists across restarts until `reopen` passes `/health`, and normal startup gates admission on
   `/health`.
3. **Verify S2 & S3 (tmpfiles.d `gsmon` group & `Type=notify` `sd_notify`):** Confirm
   `/etc/tmpfiles.d/forebuilding.conf` replaces `StateDirectory=`/`RuntimeDirectory=` (setgid `2750
   forebuilding:gsmon` for `/var/lib/forebuilding`, `0640` `counters.json`, `0600` `events.jsonl`)
   and `sd_notify("READY=1")` + `TimeoutStartSec=30` are covered in both `SPEC.md` and `PLAN.md`.
4. **Verify S4 & S5 (`inst migrate` & F2b SPM header):** Confirm `inst migrate` gives a clean
   migration path for pre-F2 Bailey instances and `PLAN.md` F2b + `SPEC.md §8` honestly track
   production activation of `S12-R9`.
5. **Verify N1–N5 and check for any newly introduced regressions:** Confirm disconnect cancellation
   for queued+dispatched calls, partial-usage abort accounting, journal `401` warning, Interface
   3/4 deploy discipline on F1–F4, immediate-close connection cap, and no new inconsistencies.

## Output format

Lead with a clear verdict (`LGTM`, `LGTM with minor notes`, or `Not ready — must fix`). State the
disposition of every Round 1 finding (B1, S1–S5, N1–N5) and report any new findings by severity.

