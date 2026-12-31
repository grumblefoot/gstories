Read-only Round 4 review complete. Sources read: `castle/frontend_study/STUDY.md` (459 L), `castle/frontend_study/HANDOFF.md`, `castle/frontend_study/ANSWERS.md`, `docs/audits/frontend_study_r3_hermes.md`. Nothing under logs/, qa-logs/, .env, credentials, or SillyTavern data was touched. Report follows (ready for the build chat to save as `docs/audits/frontend_study_r4_hermes.md`).

---

# Review Report: Frontend Study Round 4 (Final Check)

Reviewer: fresh read-only hermes-goldfish cell, 2026-12-31.

## Item 1 — Round 3 Should-fix 1 (Scope paragraph): RESOLVED

`STUDY.md:5-9` now reads: Option D "was out of scope per `castle/frontend_study/HANDOFF.md` for §§1–8; **Appendix A** adds an owner-requested Option D assessment (RisuAI, Open WebUI, and forked RisuAI) post-Round-2" — exactly the fix R3 proposed. It reconciles cleanly in both directions:

- Against `HANDOFF.md:72-73`: HANDOFF marks D out of the study's job (§s 1–8 are precisely the job HANDOFF defines) and pre-sanctions the `goldfish-research --profile web` path, which the appendix header (`STUDY.md:409-410`) states it used. No contradiction.
- Against the body: grep for "Option D" shows hits only at the Scope paragraph and the Appendix A title; §s 1–8 and §8's conclusion (`:456-457`, restates the staged A→C path) are untouched and consistent.

## Item 2 — Round 3 Notes 2b & 3a: RESOLVED (two cosmetic residuals)

**Note 2b (external-facts tag):** The verification note at `STUDY.md:411-413` ("external facts … come from the sanitized web-research runs and were not locally checked out or re-verified on disk") is exactly the one-line tag R3 asked for, and its umbrella "external facts" phrasing covers the Hono "may be deprecated" and Svelte 5/Vite 8 claims even though the parenthetical examples don't enumerate them.
- **Note 4-i (cosmetic):** the tag scopes itself to "external facts for RisuAI and Open WebUI"; A.3's "518-line extension" (`:450`) is a project-local claim that remains unverifiable in this mount (R3 flagged this in a parenthetical). Harmless.

**Note 3a (fair dependency comparison):** A.1's supply-chain row (`STUDY.md:419`) now compares direct-to-direct with both sides explicitly labeled: "~110 direct Python + ~120 direct npm pkgs … larger **direct dual-stack footprint** than ST's **96 direct** npm deps." ~230 direct across two stacks vs 96 direct npm — fair, no unsupported transitive claim.
- **Note 4-ii (cosmetic):** A.2 (`:435`) still says "combined Python + npm dependency **tree** is larger than SillyTavern's" — "tree" could read as a transitive claim; contextually it refers to the direct counts in A.1, so a word-swap to "direct footprint" would make it airtight, but no conclusion depends on it.

## Item 3 — Final readiness / regressions: CLEAN

- **Arithmetic re-verified end-to-end:** non-GET table rows sum to 50; GET-exact 4+1+3+1+7=16; prefixes 3+2+1+7=13; 50+16+13=79; the feature-map split 39+13+27=79 checks per-table (25+7+7 unnecessary = 39); tokenizers 6×2+1=13; lockfiles 667+162=829 and 679+160=839 with +10 as stated.
- **Cross-references intact:** A.1's "96 direct / 839 lockfile" ↔ §1.1/§4/§6; "0 new PyPI / 0 npm" and "5 `:ro` bind mounts" ↔ §3/§4; "All 8" `X-SPM-*` ↔ §2/§3; "20 `:ro` mounts + `_uploads:ro`" ↔ §3/§6; "9–14 sessions" ↔ §7; A.3 conclusion matches §8 including the frozen-1.20.2 `npm ci` mitigation.
- **Hygiene:** regex scan for API keys/tokens/passwords/emails/private-key blocks → 0 real hits (only descriptive route names like `/api/secrets/read`); no chat text, handles, hostnames, or secrets.
- **Diff footprint:** 456→459 lines, consistent with only the two intended insertions (scope clause + verification note); §s 1–8 unchanged in substance.
- **Outstanding record-keeping (by design, not a defect of this round):** `ANSWERS.md` still has no `**owner**` entry for the Appendix A decision, and HANDOFF's Builder-status still ends at Round 2 — both are R3 Note 4a items owned by the royal chat / the post-pass HANDOFF update per this brief.

## Findings summary

- Blocking: none.
- Should-fix: none.
- Note: 4-i (518-line claim outside the tag's literal scope), 4-ii ("dependency tree" wording in A.2). Both cosmetic; neither changes any conclusion.

## Verdict: LGTM

Round 3's single Should-fix and Notes 2b/3a are all cleanly resolved with no regressions. `STUDY.md` is ready for the HANDOFF Round-3/4 status update and the ANSWERS.md owner entry on the next royal-chat merge.
