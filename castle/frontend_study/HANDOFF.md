# Frontend study: hand-off to the frontend study chat

Started 2026-12-31 by the royal chat. The owner asked whether to replace SillyTavern on the hosted server
with a frontend of our own, to cut the supply-chain risk, since SillyTavern on AMDServer is mostly stripped
down. This branch is a **study, text only**: it compares two options and recommends one. Nothing is built,
installed or deployed here.

## How this doc works

- **The royal chat** writes the job, the rules and the decided points here, and answers in
  [ANSWERS.md](ANSWERS.md) on `main` (never in this file).
- **This chat** (Antigravity) writes its status and numbered questions below, newest first, dated.
- The owner carries messages between the chats.

## Why (the royal chat's starting facts, check them)

- SillyTavern's lockfile on aiserver (`../SillyTavern/SillyTavern/package-lock.json`) lists **829 npm
  packages**. npm doesn't sign packages the way Fedora does, and every SillyTavern upgrade needs an audit
  (Bailey's `castle/bailey/b0_st_1.20.2_audit.md`).
- Bailey already strips it: the route allowlist `castle/bailey/allowlist_8444.json` lets through **50 exact
  non-GET routes, 16 exact GETs and 13 GET prefixes**; extensions, the CORS proxy, auto-update and
  auto-downloads are off; the curated library is read-only (`castle/bailey/G4_BUILD_SPEC.md`).
- So the allowlist is an inventory of what users actually reach.

## The job: `castle/frontend_study/STUDY.md`

Compare **A** (keep SillyTavern, hardened) with **C** (our own small frontend covering only what Bailey's
users need), and recommend A, C, or a staged path. Sections:

1. **Feature map.** Each allowlisted route → the user-visible feature it serves (chat, swipes, character
   cards, world info, groups, personas, settings, ...). Mark which a first version of C must have, which can
   wait, and which nobody on the server needs. Evidence of household use may come from **counting** files
   in SillyTavern's `data/` on aiserver (vetted dev material, AGENTS.md); count and name feature folders,
   don't copy chat text into the study.
2. **Where the work happens today.** Which parts of a chat turn run in SillyTavern's browser code, which in
   its server, and which in SPM (`../SillyTavern/SovereignPersistanceMesh`): prompt building (context and
   instruct templates, world info insertion, examples), streaming, swipes/regenerate, card parsing (PNG
   Character Card V2/V3), token counting. C must reproduce whatever SillyTavern does that SPM doesn't; say
   exactly what that is. This is the biggest unknown.
3. **C's shape.** A sketch, not a design: server language and framework, browser side (plain HTML/JS or a
   small library), where it sits (behind Gatehouse and Bailey, one per user like SillyTavern now, or one
   shared), storage (files or Postgres), how it reads the curated library and imports existing household
   chats, and how it talks to SPM.
4. **Dependency budget.** Every package C would need, its source (prefer Fedora RPMs, then the Python
   standard library, then few pinned PyPI/npm packages with lockfiles), and the total. Compare with A's 829.
5. **Security comparison,** applying `docs/reviewers/security-architect.md`: routes exposed, dependency
   count and churn, upgrade audits per year, and C's own new risks. **XSS from rendering model output and
   card text** (markdown, HTML in cards) is C's main new risk; say how C avoids it (escaping, a strict
   Content-Security-Policy, no inline HTML from cards). Also card/PNG parsing and prompt-injection paths.
6. **A, hardened.** What "keep and harden" means in full: pinned version, `npm ci` from the lockfile only,
   the audit per upgrade, read-only container, the allowlist; and what risk stays.
7. **Effort and increments.** C as plan-D-sized increments (each reviewable, each rehearsed in the Proving
   Ground before AMDServer), with a rough size per increment. Include migration: household chats, and
   whether the household keeps SillyTavern on aiserver while servers move to C.
8. **Recommendation** with the reasons, the open risks, and what the owner decides.

## Read

1. `castle/bailey/allowlist_8444.json`, `castle/bailey/BUILD_SPEC.md`, `G3_BUILD_SPEC.md`,
   `G4_BUILD_SPEC.md`, `b0_st_1.20.2_audit.md`, `castle/bailey/b0/Containerfile.st`, `castle/bailey/b1/`.
2. SillyTavern's source on aiserver, read only: `../SillyTavern/SillyTavern/` (`src/endpoints/`,
   `public/scripts/`, `package.json`, `package-lock.json`). It is upstream's code; don't edit it, and don't
   read its `data/*/chats/` content into this chat beyond file counts.
3. SPM, read only: `../SillyTavern/SovereignPersistanceMesh/` (`README.md`, `AGENTS.md`, `proxy/`, `core/`).
   Skip its `logs/` and `qa-logs/`.
4. `docs/plans/drafts/castle_layers.md`, `castle/README.md`, `docs/specs/00_context.md`, S11 (content lock).
5. `AGENTS.md` (rules, build-chat flow) and `docs/reviewers/security-architect.md`.

## Decided: don't reopen

- **Owner, 2026-12-31:** A stays in place while this study runs; Bailey's G3/G4 work isn't paused.
- Option D (another existing frontend) is out of this study. If C looks too big, say so; D would need web
  research through `goldfish-research --profile web`, never a direct fetch.
- Any C build would be its own castle service with its own chat, rehearsed in the Proving Ground first
  (AGENTS.md step 6). The owner names it.
- No prompt, reply or chat text in any log, record or this study.

## Rules for this chat

- Branch `frontend_study`, workspace `~/Desktop/Experiments/gstories-worktrees/frontend_study`; jj, not git.
- **Text only:** no `npm install`, `pip install`, downloads or running SillyTavern. Counting files and
  reading source is fine.
- Review: `hermes-goldfish` rounds on `STUDY.md` (at most 5 items per brief, exact paths), reports in
  `docs/audits/frontend_study_r<N>_hermes.md`, until a clean LGTM or 5 rounds.
- Return as AGENTS.md step 3: commit, hash of `STUDY.md`, the review reports. Never push.

## Builder's status

- **2026-12-31 — Updated with Appendix B (Kotatsu SillyTavern fork, `lumenastrum/kotatsu-public`), clean LGTM in Round 5:**
  - **Merge commit:** `ed717174` (`qzxomups`) — merged `main` into `frontend_study`.
  - **Reviewed commit:** `91ed55f56e7fa5daf03389a205dc89a680d75b50` (change `onllqvvv`) on branch `frontend_study`.
  - **Reviewed file:** `castle/frontend_study/STUDY.md` — SHA-256 `6c57e6b37e370a38f8f440cca30bcb1db05f5ea09cc8a92ede0bc915e24f6330`.
  - **Web research method:** isolated `goldfish-research --profile web` run (zero local disk mounted, sanitized output; repo never cloned or run); temporary research file removed before commit.
  - **Review report (`hermes-goldfish`):**
    - Round 5 (**`LGTM`**, 0 blocking, 0 should-fix): `docs/audits/frontend_study_r5_hermes.md` (SHA-256 `a430e367c00e801c1f313aefd983750c1328498a56ca2a298e2db4ea6a939180`).
  - **Conclusion:** Kotatsu does not change Decision 1 and is not a viable base for C (1.18.0 base, 101 direct npm deps vs. 96, prebuilt stripped release mirror, pre-auth `/k-pair`, boot-time bridges, `CSP: false`, ad-hoc backports). SillyTavern stays frozen at 1.20.2 through G2–G4/Forebuilding, then build C clean.
- **2026-12-31 — Updated with Appendix A (Option D: RisuAI, Open WebUI, forked RisuAI), clean LGTM in Round 4:**
  - **Reviewed commit:** `02f4d9d011ebc334a07cfd52576e6054e248d56b` (change `nkupxqyl`) on branch `frontend_study`.
  - **Reviewed file:** `castle/frontend_study/STUDY.md` — SHA-256 `8528b0adcaa134100eb538fd3961fcab82e702e541f7c7800fcc9f9e988505c8`.
  - **Web research method:** isolated `goldfish-research --profile web` runs (zero local disk mounted, sanitized output); temporary research outputs removed before commit.
  - **Review reports (`hermes-goldfish`):**
    - Round 3 (`CHANGES REQUESTED`, 1 should-fix on Scope cross-reference, 0 blocking): `docs/audits/frontend_study_r3_hermes.md` (SHA-256 `47d7a8ea40d40c89d38e472055b9a2807955dd80e69f00dd8861a2b55647acb5`).
    - Round 4 (**`LGTM`**, 0 blocking, 0 should-fix): `docs/audits/frontend_study_r4_hermes.md` (SHA-256 `e5bd32d98d557ec2e5a78df59d65421b09afc9faecac620a9b43f3a843d546d6`).
  - **Note for royal chat:** Record the owner's 2026-12-31 go for Appendix A (RisuAI + Open WebUI + forked RisuAI) in `ANSWERS.md` on merge. Recommendation (§8) is unchanged (staged A → C).
- **2026-12-31 — Complete (clean LGTM in Round 2):**
  - **Reviewed commit:** `45d456bbaec8ae7f5c9ca1ea0db684a3ca3074e2` (change `wlwylrmr`) on branch `frontend_study`.
  - **Reviewed file:** `castle/frontend_study/STUDY.md` — SHA-256 `745c8f16c40a169ab789b7419807f9f2ce453194ec9ac4f0073cc84548094fa7`.
  - **Tests / checks:** Text-only study (no installs, downloads, or running SillyTavern); allowlist route accounting, lockfile counts, `data/` folder counts, and Bailey/SPM source cross-checks verified read-only.
  - **Review reports (`hermes-goldfish`):**
    - Round 1 (`CHANGES REQUESTED`, 2 should-fix, 0 blocking): `docs/audits/frontend_study_r1_hermes.md` (SHA-256 `3714f3e6a512d8afb394ef5e5c6bec8f452fd9f432de3afa0c76aa979c9378a2`).
    - Round 2 (**`LGTM`**, 0 blocking, 0 should-fix): `docs/audits/frontend_study_r2_hermes.md` (SHA-256 `4dda377c5483b697ee4ae45f232def41ed912814d4bd7893f9c73c7d013fd33b`).
  - **Recommendation:** Staged path — ship hardened Option A (frozen at SillyTavern 1.20.2) through G2–G4 to close port 8000, then build Option C (reusing `bailey-spm:v0.6.0`'s Python 3.13 + FastAPI/Uvicorn/httpx base, 0 new PyPI / 0 npm packages, strict CSP, no `innerHTML`) as a drop-in replacement for `bailey-st.container` in increments C0–C5.

## Questions for the royal chat

*(Numbered; answers come in ANSWERS.md.)*
