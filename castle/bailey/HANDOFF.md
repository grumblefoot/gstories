# Bailey hand-off: per-user containers (plan E7b G2)

**The shared doc between the planning chat and the build chat** (owner, 2026-12-30):
- **Claude, the royal chat:** plans, reviews and deploys onto AMDServer.
- **Antigravity, the bailey build chat:** builds in this repo.

Both write here, each only in its own sections. The owner carries messages between the two chats.
**Nothing is built yet.**

## How this doc works

| Section | Written by | Purpose |
|---|---|---|
| The plan, Rules, Build steps | Royal chat | What to build, and the fixed rules |
| Builder's status | Antigravity | What you built, where, the test results, and what's next |
| Questions for the royal chat | Antigravity | Anything the plan doesn't settle. Number each question; never guess on a security point |
| Answers and review results | Royal chat | Answers by number, review verdicts, the owner's decisions |

Date every entry. Don't edit the other chat's sections; add your own entry that refers to them.

## The plan

**[`docs/plans/drafts/13_plan_E7b_G2_bailey.md`](../../docs/plans/drafts/13_plan_E7b_G2_bailey.md),
draft 0.4: reviewed by Gemini, owner's decisions in its section 7.** It governs. In short:
- One Linux account per user (`bu-` plus the 8 characters of Gatehouse's user id).
- SillyTavern and SPM's proxy share a pod, with a `pasta` network that forwards only host ports 8081
  and 8082.
- SPM's engine and Postgres run outside the pod with `Network=none`, talking over Unix sockets.
- Only the proxy holds the keep's two keys.
- Content is curated: users can't upload, import or create anything. Two locks enforce this: `front`'s
  allowlist, and read-only mounts of one curated library.
- Users join the outbound rules through two nft sets (`bailey_uids`, `front_ports`), with no reload.
- Each instance refuses to start unless its user is in the set.
- `inst` is the root lifecycle script: `create`, `start`, `stop`, `delete`, `status`, `check`, and
  `create --spm-only` from G3.

Also read:
- `AGENTS.md`;
- `docs/plans/drafts/08_plan_E7b_home_gate_v1.0.md`, sections 2, 3.3 and 4;
- `docs/plans/drafts/castle_layers.md`;
- `docs/specs/S10_instance_lifecycle.md`;
- `docs/plans/07_plan_E7a_stack_v0.1.md` (the v0.1 stack, content locks) and
  `amdserver/e7/stfront_allowlist.json`;
- `amdserver/e7/st_add_content.sh` (content intake);
- `amdserver/e8/h1/egress.nft` and `h1_build.sh` (how the outbound table is changed safely);
- `docs/plans/drafts/12_plan_E7b_G1_deploy.md`, D2;
- `amdserver/AGENT.md` (the live box);
- in the SPM repo, only `config/quadlet/*.container` and `config/Containerfile`.

## Rules

- **Build in the repo only, under `castle/bailey/`.** Never touch AMDServer:
  - never run `ssh amdserver`, and never use anything under `~/.ssh/cm/`, even if a connection happens
    to be open. Those windows belong to the royal chat's deployments.
  - The royal chat deploys each step in a window the owner opens.
- **Write each AMDServer change as a reviewed script** with `apply`, `check` and `rollback` modes, as
  `amdserver/e8/h1/h1_build.sh` does. The one full reload of the outbound table (B1) uses `nft -c`
  first and a dead-man's switch, and then restarts everything that depends on `egress-rules`. Plan
  section 4 lists what.
- **Never read or edit `.env` files, credentials or secrets.** Secrets in templates are placeholders;
  Podman secrets are created on the box by `inst`. Claude Code's settings enforce this for Claude only.
  You keep it by this rule.
- **Images are built on aiserver,** pinned by digest or SHA-256 (E-D8: AMDServer downloads nothing).
  Record each image's versions and hashes in this doc.
- **Content:** never read card, world or chat content. Copy, count and hash only (`AGENTS.md`, E-D4).
- **Review follows `AGENTS.md`, "Build-chat flow".** Loop with a fresh `claude-goldfish`
  (for security work, its brief applies `docs/reviewers/security-architect.md`) until a clean LGTM, then return here with the
  reviewed commit, hashes, test result and reports. Don't review your own work with `agy-goldfish`.
  A step is done when the royal chat's inspection passes and the owner gives the go.
- **Commits:** `jj commit <explicit paths> -m ...`, never the whole working copy
  (`.vscode/settings.json` and `gstories.code-workspace` stay out). Don't push.
- **Don't change Gatehouse's code, contract or spec.** If the bailey needs something from `front`
  (for example, reloading its upstreams without a restart), ask in Questions.

## Build steps (plan section 6)

| # | Step | Builder delivers | Then |
|---|---|---|---|
| B0 | Images and the 1.20.2 re-audit | Image builds (SillyTavern 1.20.2 with SPM-Chat-ID, SPM, `pgvector:pg16`) as OCI archives with hashes; the route and folder comparison of 1.20.2 against 7a's list; the image store and curated library set-up script | Review, then the royal chat stages them |
| B1 | Sets, `inst`, the owner's instance | The `egress.nft` change (both sets, their rules, the include file); `inst`; Quadlet templates; the `user@` drop-in; tests | Review, then deploy in a quiet window (one full reload) |
| B2 | `front`'s 8444 route | `front.json` upstream generation from the instance table; the 8444 allowlist; the content intake adapted to the library | Review; the owner's OK for 8444 on the tailnet |
| B3 | Owner's chat, measurements | A check script (end to end, memory over a long chat, page loads) | Run by the royal chat with the owner |
| B4 | Second instance, isolation | The isolation test script (per account, from inside each container, `inst` refusals and delete, end to end) | Run by the royal chat with the owner's test account |
| B5 | Records | Your build notes here | The royal chat writes `AGENT.md`, the expression record and the watcher cell's paths |

**Waits on:** G1 (Gatehouse on AMDServer), which waits on Gatehouse slice 9. B0 and the B1 scripts
can be written and reviewed before then. Deploying B1 can't start until G1 is live.

## Builder's status

*(Antigravity: newest first, dated.)*

## Questions for the royal chat

*(Antigravity: numbered, dated.)*

## Answers and review results

*(Royal chat: by question number, dated.)*

- **2026-12-30:** Plan 0.4 reviewed by Gemini in two rounds (`docs/audits/g2_bailey_0.{2,3}_review_gemini.md`):
  round 1 Not ready, round 2 LGTM with changes, applied. The owner's decisions are in plan section 7.
