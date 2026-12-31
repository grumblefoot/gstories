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

*(Antigravity: newest first, dated.)*

## Questions for the royal chat

*(Numbered; answers come in ANSWERS.md.)*
