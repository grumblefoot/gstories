# Review Brief: Forebuilding Build Spec & Plan (Round 1)

Apply `docs/reviewers/security-architect.md` as a read-only reviewer. Do NOT read `logs/`,
`qa-logs/`, `.env`, credentials, or SillyTavern data.

## Files to read (exact paths)

1. `docs/specs/S12_model_scheduler.md` (v0.2)
2. `castle/forebuilding/HANDOFF.md`
3. `castle/forebuilding/SPEC.md` (v0.1 — under review)
4. `castle/forebuilding/PLAN.md` (v0.1 — under review)
5. Reference context as needed: `amdserver/e8/h1/egress.nft`, `castle/bailey/b1/egress.nft.patch`,
   `castle/bailey/BUILD_SPEC.md`, `nobility/CONTRACT_state_file.md`

## Review checklist (5 items max)

1. **S12 coverage & traceability:** Check that every requirement `S12-R1` through `S12-R20` and
   every check `S12-C1` through `S12-C13` is accurately addressed without gaps, contradictions, or
   weakened guarantees (especially `S12-R15` cred mismatch alert, `S12-R16` inner gatehouse,
   `S12-R17` channel binding, `S12-R18` swap drain, `S12-R19` concurrency).
2. **Firewall & Bailey pod interaction (`egress.nft` + `pasta`):** Check the `egress.nft` rule
   ordering in `SPEC.md §6.2` against `amdserver/e8/h1/egress.nft` and
   `castle/bailey/b1/egress.nft.patch`. Are there any rule-order bugs, bypasses (IPv4/IPv6,
   loopback, `spm` or `bu-*` reaching another instance's port or `:8081`), or `pasta` / systemd
   unit hardening conflicts (e.g., `RestrictAddressFamilies`, `LoadCredential`, `RuntimeDirectory`,
   `Type=notify`, `forebuilding-swap` vs `egress.nft`)?
3. **Fairness, limits, and DoS / A3 resistance:** Check `SPEC.md §1.3–1.4` and `§3` (framing,
   `X-SPM-Call-Class`, per-turn background cutoff, token capping, streaming cancellation, queue
   bounds, `S12-C3`/`C5`/`C6`). Can a hostile user (A2/A8) or prompt injection (A3) starve other
   users, hold the 1-slot backend past limits, or bypass token accounting?
4. **Household migration, swap safety, and increment ordering (`PLAN.md`):** Check F1–F5 ordering,
   rollback paths, key rotation, and `forebuilding-swap` failure/recovery modes (including
   `heat-trip`, `llm-switch.sh` failure, and `reopen` health timeout).
5. **Contract v1.1 & host fit:** Check `SPEC.md §1.6` and `§5` against
   `nobility/CONTRACT_state_file.md` (v1.0) and E8 bucket P/S rules. Are any paths, permissions,
   or schema rollout steps missing or inconsistent?

## Output format

Lead with a clear verdict (`LGTM`, `LGTM with minor notes`, or `Not ready — must fix`). List
findings by severity (`Blocking`, `Should-fix`, `Note`) with exact section/line references, concrete
attack or failure paths, and recommended fixes. State briefly what is already solid.
