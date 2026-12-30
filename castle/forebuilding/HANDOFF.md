# Forebuilding: hand-off to the forebuilding chat

Started 2026-12-30 by the royal chat. The forebuilding is the castle layer that shares the model fairly
between users' SPMs (security spec **S12**, `docs/specs/S12_model_scheduler.md` 0.2). The inner
gatehouse (only the forebuilding reaches the models) is a firewall rule decided with it.

## How this doc works

- **The royal chat** writes the job, the rules and the decided points here, and answers in
  [ANSWERS.md](ANSWERS.md) on `main` (never in this file).
- **This chat** (Antigravity) writes its status and numbered questions below, newest first, dated.
- The owner carries messages between the chats.

## The job (this branch: spec and plan only, no code)

Turn S12 0.2 into a **build spec** and a **build plan** for the forebuilding, in this folder:
- `castle/forebuilding/SPEC.md`: the gate as it will be built: process model, channel kind (S12-R17),
  queue and fairness rule, limits, the swap command (S12-R18), config and record formats, units and
  hardening, the firewall additions (inner gatehouse, S12-R16), how the household's v0.1 stack moves
  behind it, and how it fits the watcher and steward (S12-R20). Every S12 requirement and check maps
  to a section.
- `castle/forebuilding/PLAN.md`: small increments, each with its checks, rollback and who deploys it
  (the royal chat, in the owner's window, as for G1/W1).

**Not in scope:** user keys (S3/Gatehouse), instance lifecycle (Bailey's `inst`, except the hook that
makes and removes an instance's channel and credential), roleplay (SPM), embeddings behind the gate
(a later increment; chat first).

## Read

1. `docs/specs/S12_model_scheduler.md` 0.2, and what it inherits: `docs/specs/00_context.md`, S1, S2,
   S3, S10, S11, and `docs/specs/findings/F1_architecture_patterns.md` (fair scheduling).
2. `docs/plans/drafts/castle_layers.md` (the layers; owner's answers in section 5).
3. Bailey, the callers: `castle/bailey/BUILD_SPEC.md`, `castle/bailey/b1/` (`inst`, `uds-relay.py`,
   `user-bailey.conf.tmpl`, the egress files), and `docs/plans/drafts/13_plan_E7b_G2_bailey.md`.
4. The host: `docs/plans/drafts/09_plan_E8_controls_v0.1.md` (rev 0.14: buckets, egress rules, units),
   `amdserver/e8/h1/egress.nft`, and the model server recipe `amdserver/e7/p2_model_server.sh` with its
   record `amdserver/e7/expression_record.md`.
5. The cells: `nobility/CONTRACT_state_file.md` (v1.0, frozen), `nobility/watcher/SPEC.md`,
   `nobility/steward/SPEC.md`.
6. `AGENTS.md` (rules, build-chat flow) and `docs/reviewers/security-architect.md`.

## Decided: don't reopen

- **Owner, 2026-12-28:** the inner gatehouse is a firewall rule (only the gate's account reaches the
  model ports and reads their keys); embeddings move behind the gate later, chat first; a model swap is a
  fixed command through the gate, which drains first, never decided by an LLM on AMDServer.
- Every user, basic or privileged, has their own SPM; the gate identifies an instance by its channel,
  never by anything in the request (S12-R2).
- No prompt or reply in any log or record (S11, S12-R14).
- Runtime on AMDServer stays deterministic: no LLM agent there; changes come as reviewed diffs.

## Settle in the spec (bring to the owner where marked)

S12 section 7 lists the open decisions with the royal chat's proposed defaults. Settle each in `SPEC.md`:
1. **Build or adopt** (proposed: build a small gate). Compare honestly with one or two existing gateways
   against S12-R2/R14/R17. **Owner decides.**
2. **Channel kind** (S12-R17): Unix socket + `SO_PEERCRED` through a pod relay, or per-uid loopback port.
   Show which one Bailey's pods can reach without new privileges. **Owner decides** on your
   recommendation.
3. **Fairness:** turn-taking by key, user turns before background work, and how "background" is told
   apart (by what SPM sends, or a second channel per instance). Show S12-C3 can pass.
4. **Limits:** per-call time, per-key and total queue bounds, the per-turn background bound (S12-R9), the
   drain limit for swaps. Use numbers that fit one slot, a 262 144-token context, and
   `SPM_MAX_TOKENS_CAP=1024`.
5. **The household's v0.1 stack:** how `spm` moves behind the gate, and in which increment (it loses
   direct access once the inner gatehouse rule lands). Must not take the household offline.
6. **Contract and cells:** the gate's unit in the watcher's list and the steward's allowlist needs a
   contract v1.x change. Write the proposed change; the royal chat routes it to both cells.

## Proposed increments (the plan may reorder)

| # | Increment | Where |
|---|---|---|
| F1 | The gate itself, in front of the backends, with the household's stack as its first caller; firewall still allows direct access | AMDServer |
| F2 | Inner gatehouse: firewall rule and key files limited to the gate's account | AMDServer |
| F3 | Per-instance channels and credentials, made and removed by Bailey's `inst` | AMDServer |
| F4 | Embeddings behind the gate | AMDServer |

## Checks (at least)

S12-C1 to C13, as tests where they can run on aiserver with stubs, and as deploy-window checks on
AMDServer where they can't.

## Rules

- Branch `forebuilding_spec`, jj workspace `~/Desktop/Experiments/gstories-worktrees/forebuilding_spec`.
  Use `jj`, not `git`. Commit explicit paths, then `jj bookmark set forebuilding_spec -r @-`. Merge `main`
  with `jj new forebuilding_spec main`, `jj commit -m "Merge main into forebuilding_spec"`, then move the
  bookmark.
- Never `ssh amdserver` or anything under `~/.ssh/cm/`; never `.env` or secrets; no push (the owner
  pushes); no ports, tunnels or Cloudflare changes.
- Build-chat flow (`AGENTS.md`): Hermes rounds for the spec and plan text; at most 5 rounds; reports in
  `docs/audits/forebuilding_spec_r<N>_hermes.md`. Then return to the royal chat with the reviewed commit,
  the SHA-256 of every file, and the reports.

## Builder's status

*(Antigravity: newest first, dated.)*

## Questions for the royal chat

*(Numbered; answers come in ANSWERS.md.)*
