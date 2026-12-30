# Review brief: plan E7b G1 deploy, draft 0.4 (round 3, confirming)

Independent reviewer (Gemini), read-only. Plan D, D6: the plan was written by Claude, so the reviewer
is not Claude. Don't read `.env` files, `logs/`, `qa-logs/`, SillyTavern `data/`, or anything outside
the files named here.

## Files
- The plan: `docs/plans/drafts/12_plan_E7b_G1_deploy.md` (0.4, SHA-256
  `36b2970e6f672190ed0eb7bbb7ef27ccb7ac7f88641a0ec19b5ffbfe8733c4ab`).
- Round 2 (your family's review of 0.2): `docs/audits/g1_deploy_0.2_review_gemini.md`
  (LGTM with changes). Round 1: `docs/audits/g1_deploy_0.1_review_gemini.md`.
- The 0.4 change alone: `diff_0.3_to_0.4.diff` in the extra read-only folder.
- Background as needed: `gatehouse/deploy/gatehouse-install.sh`, `gatehouse/deploy/check-egress.sh`,
  `gatehouse/CONTRACT.md` (1.1), `docs/audits/gatehouse_system_review_security.md`,
  `docs/plans/drafts/08_plan_E7b_home_gate_v1.0.md` section 3.6, and
  `docs/plans/drafts/09_plan_E8_controls_v0.1.md` (H1, the egress rules).

## Check
1. Round 2's changes: was each applied correctly in 0.3/0.4 (section 6 maps them)? One line each.
2. The 0.4 change: the installer copied to `/root/run/` as root `0700`, hashed there, and run from
   there. Is the copy-then-hash order right (no window where a non-root user can swap what runs)? Does
   the hash compared come from somewhere the build chat or `osmon` cannot have altered?
3. Anything new that blocks a tailnet-only, owner-only deployment that runs as root and reloads
   AMDServer's firewall rules: ordering, rollback (section 4), the dead-man's switch, port changes
   needing the owner's OK.

## Output
A verdict line first: **LGTM**, **LGTM with changes**, or **Not ready**. Then the round-2 table, then any
new findings (section, what, failure scenario, fix, blocking or not). Under 700 words.
