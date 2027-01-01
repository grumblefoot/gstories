# Keep: SPM (Sovereign Persistence Mesh)

SPM is the roleplay memory service: `spm-engine`, `spm-proxy` and `spm-postgres` on AMDServer, plus the
`SPM-Chat-ID` SillyTavern extension. This folder is the **SPM cell's shared doc with the royal chat**
(owner, 2026-12-31). It holds no SPM code.

## Where things live

| What | Where |
|---|---|
| SPM code, tests, SPM-only reviews and release notes | the private dev repo `../SillyTavern/SovereignPersistanceMesh` (origin; GitHub holds a private copy) |
| The extension's own repo (not what AMDServer runs; AMDServer takes `st_extension/SPM-Chat-ID` from the SPM commit) | `../SillyTavern/SillyTavern-SPM` |
| Public releases (later) | a second, public repo, filled only after a sanitising pass on the private repo |
| Everything about running SPM here: the commit deployed, hashes, Proving Ground results, Royalty's answers | this folder, in gstories |

**Why the split:** household and deploy detail (AMDServer, the castle, Royalty's process, hashes) never enters
the SPM repo, so the sanitising pass before a public release only has SPM's own content to check.

## How the cell works

- The SPM chat (Antigravity) builds in the SPM repo, on a branch it names, and runs SPM's own tests and reviews.
- It writes its hand-off in `HANDOFF.md` here, from the gstories jj workspace
  `~/Desktop/Experiments/gstories-worktrees/spm_cell` (branch `spm_cell`), touching only `castle/spm/`.
- The royal chat answers in `ANSWERS.md`, on `main`, newest first.
- **What deploys:** always a reviewed **private-repo commit id**, never the public repo. Each deploy is rehearsed
  in the Proving Ground first (AGENTS.md, step 6), and goes out only on the owner's go.
- **Live now:** v0.6.0, commit `6586fa94735f3649463eb731d346b53d6728919e` (AMDServer since E7, and the Proving
  Ground's castle).
- **Latest release (not deployed):** v0.6.2, commit `235d58e7637bc7a1aac746e4a4d678e8b08437a9` (tag object `93d1048c`),
  2027-01-01. v0.6.1 (password fix) and v0.6.2 (opt-in `live_llm` tier) are tests and docs only, so AMDServer stays
  on v0.6.0's code; the Proving Ground picks up v0.6.2 on its next stack rebuild. Pushing SPM `main` and the tags to
  the private GitHub copy is the owner's.
- SPM's repo rules apply there (`AGENTS.md`, `CLAUDE.md` in the SPM repo). Never read its `logs/`, `qa-logs/`,
  `backups/` or `.env` into a brief; chat content and secrets never enter gstories.
