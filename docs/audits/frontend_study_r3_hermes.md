Review complete. I read the four specified sources in full plus ANSWERS.md for provenance, ran hygiene scans on STUDY.md, and confirmed what is/isn't re-verifiable in this mount. Report follows.

---

# Review Report: Frontend Study Round 3 — Appendix A (Option D)

Reviewer: fresh read-only hermes-goldfish cell, 2026-12-31.
Reviewed: `castle/frontend_study/STUDY.md` (456 lines, incl. Appendix A at L406–455) against `HANDOFF.md`, `castle/bailey/BUILD_SPEC.md`, `docs/reviewers/security-architect.md`. No `logs/`, `qa-logs/`, `.env`, credentials, or chat content read.

## 1. Consistency with Sections 1–8 — PASS

- Supply-chain: A.1 "96 direct / 839 lockfile" matches §1.1/§4/§6; C's "0 new PyPI / 0 npm (reuses `bailey-spm` base)" matches §3/§4.
- `:ro` library: A.1's "20 `:ro` bind mounts + `_uploads:ro`" matches §3, §6, and BUILD_SPEC Unit 6 ("20 top-level curated library `:ro` mounts"); C's "5 `:ro` bind mounts" matches §3's five named subdirs (`characters/`, `worlds/`, `User Avatars/`, `groups/`, `backgrounds/`).
- CSP/XSS: "Strict CSP, no `innerHTML`, zero plugin execution" matches §5.1/§5.2; A's "CSP: false; DOMPurify only" matches §5.1 (`server-main.js:104-105`).
- Headers: "All 8" `X-SPM-*` matches §2's 8 macros and §3's header list.
- Effort/recommendation: A.3's "9–14 sessions" matches §7; A.3's conclusion restates §8's staged path (freeze 1.20.2 → close port 8000 via G2–G4 → build C) accurately, including the `aiserver`-freezes-`npm ci` mitigation.

## 2. Security-architect rigor — PASS with a Note

A.1/A.2 cover every required dimension: attack surface (plugin systems, unsandboxed `exec()`, arbitrary-URL `/proxy` relays, baked-in CDNs), supply chain (dual-stack pkg counts, 615-release churn), CSP/XSS (missing CSP + `unsafe-eval`/WASM need; stored-XSS→RCE chain), code execution (Lua WASM/Pyodide/JS plugins, frontmatter `pip install`), the `:ro` library boundary (monolithic writable save blob breaks kernel `EROFS`; DB-stored cards likewise), and maintenance burden (churn, Hono migration, license change). The "no server-side master toggle" observation correctly applies the reviewer doc's "assume any single control fails — where is the second layer?" lens, and the CVE-history argument is exactly the "controls have failed in practice" evidence that doc wants.

- **Note 2a:** The reviewer doc also asks "how a failure would be noticed"; the appendix doesn't discuss detection for either candidate. Non-material — both are rejected on other grounds.
- **Note 2b:** Per "separate what you verified from what you believe": the external facts (CVE-2025-46719/-46571/-64496/-65958 and the 2026 IDOR cluster, "615 releases", lockfile sizes, "may be deprecated" Hono note, Svelte 5/Vite 8) come from the `goldfish-research --profile web` runs whose raw output is not in this worktree, and the SillyTavern/SPM trees are not mounted here, so neither I nor a later reader can re-verify them locally (this also covers A.3's "518-line extension" — consistent with §5's `index.js:465` citation, but unverifiable here). A one-line "external facts: from web-research runs, not locally re-verified" tag inside Appendix A would satisfy the doc's standard cleanly.

## 3. Forked RisuAI vs ST vs C (§A.3) — PASS

Clear two-step answer to the owner's exact question ("No", then why): (1) A's advantage is *unmodified upstream + zero fork-maintenance* plus kernel-enforced `:ro` — correctly scoped to fork burden, not a claim that A is maintenance-free (that would contradict §6's per-upgrade audits and deprecated `registerMacro` risk); (2) if custom code is being written anyway, C dominates on every axis the study already established. Hedged appropriately ("approaches 9–14 sessions"), fair to RisuAI (A.2 explicitly credits it for `basic` users over 8445 and "High" roleplay parity), and the rejection of Open WebUI rests on security posture, not taste. No overclaiming found.

- **Note 3a:** The supply-chain row is mildly apples-to-oranges: Open WebUI's "~110 Python + ~120 npm" is a direct-package count versus ST's "96 direct / 839 lockfile"; "larger than ST" is plausible on dual-stack + churn grounds but no transitive total equivalent to 839 is cited, and lockfile KB size (176 KB vs 565 KB) is a weak proxy. Doesn't change any conclusion.

## 4. Scope & hygiene — PASS with 1 Should-fix, 1 Note

- Clean: no chat text, no secrets, no personal handles (regex scan for emails/API keys/tokens: 0 hits). Only public repo names and public CDN/vendor domains appear; no project hostnames or domains — consistent with the reviewer doc's web-hygiene rule and E-D4.
- The addition is documented in-place (L408–410: owner request, isolated `goldfish-research --profile web`, sanitized output), which matches HANDOFF's own pre-sanctioned path for ever considering D ("D would need web research through `goldfish-research --profile web`"). So the appendix follows the sanctioned mechanism rather than violating the rule.
- **Should-fix 1:** STUDY.md's own Scope paragraph (L7–8) still states flatly "Option D (another existing frontend) is out of scope per `HANDOFF.md`", which now contradicts the body of the same document. One clause is needed, e.g. "…out of scope per HANDOFF.md **for §1–8; Appendix A adds an owner-requested Option D assessment post-Round-2**."
- **Note 4a:** ANSWERS.md contains no `**owner**` entry recording the decision to add Appendix A, and HANDOFF's "Decided: don't reopen" list is unamended — the owner's authorization is attested only inside the appendix itself (and this brief). Per the repo's own convention ("Owner decisions are marked **owner**" in ANSWERS.md), the royal chat should record it there on the next merge; HANDOFF's Builder-status section also still ends at Round 2 and will need its Round 3 entry (commit/file hashes) at commit time.

## 5. Overall readiness

§1–8 are untouched in substance and remain internally consistent (Round 2's LGTM claims still check out against the numbers quoted above); every cross-reference introduced by Appendix A matches the sections it cites. The only defect introduced anywhere in STUDY.md is the now-stale Scope sentence (Should-fix 1) — a one-line edit.

## Verdict: CHANGES REQUESTED

Single Should-fix (scope-paragraph cross-reference), otherwise LGTM-grade; Notes 2a/2b/3a/4a are cosmetic/record-keeping and none affect the appendix's conclusion, which is well-supported: neither stock nor forked RisuAI, nor Open WebUI, changes §8's staged A→C recommendation. A one-sentence patch to L7–8 plus the ANSWERS.md owner entry would clear this for a clean LGTM in Round 4.
