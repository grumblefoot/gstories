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

### 2026-12-30: `SPEC.md` and `PLAN.md` (v0.3) ready for Royalty inspection and owner decisions

- **Reviewed commit:** `oqpqtrtt` (`e0646a298ca2725f1a1e331b68233963cc85c137`) on branch `forebuilding_spec`.
- **Tests:** Spec and plan text only (no code built on this branch).
- **Review reports (Hermes Goldfish, `docs/reviewers/security-architect.md`):**
  - Round 1 (`docs/audits/forebuilding_spec_r1_hermes.md`): **Not ready — must fix** (1 blocking `B1`, 5 should-fix `S1–S5`, 5 notes `N1–N5`). All resolved in v0.2.
  - Round 2 (`docs/audits/forebuilding_spec_r2_hermes.md`): **LGTM with minor notes** (all Round 1 items verified resolved; 3 minor notes). All resolved in v0.3.
  - Round 3 (`docs/audits/forebuilding_spec_r3_hermes.md`): **LGTM with minor notes** (all 3 Round 2 notes verified resolved; caught one stale `0640`→`0600` mode typo in `SPEC.md §4.1`, fixed before committing `e0646a29`).
- **SHA-256 of reviewed files (at `e0646a29`):**
  - `castle/forebuilding/SPEC.md`: `a0cad2de1c312c9bbd93a0885bf62b8d380763988ae0fa3f2e7adc98cb465bec`
  - `castle/forebuilding/PLAN.md`: `6e31fb7a106c01dd0706ee17ddfc12ba21fb890a53d3394e67182f7e576c87c1`
  - `docs/audits/forebuilding_spec_r1_hermes.md`: `e770289a92a4db74cbf1735352b2a419803f3bb506aad7cd914f185037dd5dcc`
  - `docs/audits/forebuilding_spec_r2_hermes.md`: `f4afdab88047bdcca5082848f4c64546a1c01987a2d805e7ade1149df96ed380`
  - `docs/audits/forebuilding_spec_r3_hermes.md`: `9f00b8cf9b640717191187edf67d0b33d2681e10bbc4b22b97512b877243ac23`

## Questions for the royal chat

1. **Build or adopt (owner decision; `SPEC.md §1.1`):** Recommendation is to **build** a small,
   stdlib-only Python 3.14 gate (`/usr/local/lib/forebuilding/`, ~700–900 LOC, zero third-party
   wheels), rather than adopting LiteLLM Proxy or Envoy/nginx. Please confirm with the owner.
2. **Channel kind, S12-R17 (owner decision; `SPEC.md §1.2`):** Recommendation is **Option (b):
   per-UID IPv4 loopback port** (`20000` household, `20001–20099` Bailey chat, `20100–20199` embed
   in F4) bound in the kernel by nftables set `forebuilding_channels { type uid . inet_service; }`.
   Bailey's rootless `pasta` pods reach it with zero new privileges, zero SELinux policy changes,
   and zero extra relays, whereas Option (a) (host UDS + `SO_PEERCRED`) hits container subuid
   mapping (`10001` → subuid), SELinux `container_t` relabeling, and SPM's HTTP-only `httpx` client.
   Please confirm with the owner.
3. **Limits & increment order (`SPEC.md §1.4`, `PLAN.md §1`):** Confirm the proposed limits
   (`call_timeout_s=120`, `queue_wait_timeout_s=90`, `max_queue_per_key=4`, `max_queue_total=16`,
   `max_buffered_body_bytes_total=128 MiB`, `max_bg_calls_per_turn=6`,
   `max_bg_completion_tokens_per_turn=4096`, `swap_drain_timeout_s=30`) and the reordered increments
   `F1 (gate + household) → F2 (Bailey inst + migrate) → F3 (inner gatehouse :8081) → F4 (embeddings
   :8082) → F5 (records/nobility)` (plus out-of-repo `F2b` for SPM's `X-SPM-Call-Class` header).
4. **Contract v1.1 routing (`SPEC.md §1.6`):** Please route the proposed Contract v1.1 additions
   (`"forebuilding"` in `unit_actions`, `services_waiting_count`, watcher `units`/`drops.per_account`/
   `cred_mismatch_total` + bucket P/S, and steward `gs-svc` allowlist) to the watcher and steward
   chats for review.
