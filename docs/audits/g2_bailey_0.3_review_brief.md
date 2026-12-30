# Review brief: plan E7b G2 (the bailey), draft 0.3 (round 2)

Independent reviewer, read-only. Same rules and sources as round 1
(`docs/audits/g2_bailey_0.2_review_brief.md`). Round 1's findings:
`docs/audits/g2_bailey_0.2_review_gemini.md` (Not ready, 1–6). The plan now at 0.3,
`docs/plans/drafts/13_plan_E7b_G2_bailey.md`, maps each finding in its section 9.

## Check
1. For each round-1 finding: resolved, partly, or not? One line each.
2. **The new design pieces**, checked closely:
   - the `bailey_uids` nft set (type uid, per-element counters, `nft add element` without a reload,
     and the include file so a reload keeps it). Is it sound with H1's table (`amdserver/e8/h1/egress.nft`)
     and its "no reload" rule?
   - the `user@<uid>` fail-closed drop-in;
   - SillyTavern and the proxy in one pod, with the engine and Postgres outside it with `Network=none`,
     sharing socket folders;
   - `pasta` forwarding only 8081 and 8082.
3. Anything new that is wrong, or anything still blocking.

## Output
A verdict line first: **LGTM**, **LGTM with changes**, or **Not ready**. Then the finding-by-finding
table, then any new findings (section, what, source, fix, blocking or not). Under 700 words.
