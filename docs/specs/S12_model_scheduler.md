# S12: Model scheduler gate (the forebuilding)

Version 0.2 (draft), 2026-12-30. Status: basic spec from the royal chat; refined into a build spec by
the forebuilding chat (`castle/forebuilding/HANDOFF.md`). In the castle model
(`docs/plans/drafts/castle_layers.md`) this is the **forebuilding**, and the firewall rule in S12-R16
is the **inner gatehouse**.

## 1. Purpose and boundary

The host can run only one model backend (perhaps two, if a smaller model is used), but serves up to
about 10 SPM instances. The model scheduler gate is the single door between all instances and the
backends. It queues every model call, shares the backends fairly by demand, counts each key's use,
and keeps the backends from being held or flooded.

It is the only identity that may reach the model backends (S2).

**Not its job:** checking user keys (S3), starting instances (S10), the roleplay (S1).

**Today (2026-12-30), what it replaces:** one chat backend, `llm-chat@<profile>` on both GPUs at
`127.0.0.1:8081` (llama.cpp, `--parallel 1`: one slot, 262 144-token context, alias `gstories-chat`,
`--api-key-file`), and one embedding backend, `llm-embed` on CPU at `127.0.0.1:8082`. Callers reach them
directly: the household's shared `spm` account, and each Bailey pod through `pasta -T 8081,-T 8082`
(B1). First come, first served. Bailey starts with `MAX_INSTANCES=4` and `SPM_MAX_TOKENS_CAP=1024`.

## 2. Inherits

`00_context.md`; S1 (its callers); S2 (the backends behind it); S3 (user-facing limits and the
"busy" and "wait" replies); S5 (host); S11 (no content in its records). Background:
`findings/F1_architecture_patterns.md` (fair scheduling).

## 3. Assets and attackers

Protects: the backends' availability and fairness between users; the backends' keys.
Attackers: A2 and A8 through their own instance (flooding, long requests, trying to impersonate
another instance or jump the queue); A3 (injected text making SPM's background work loop).

## 4. Requirements

Identity and reach
- **S12-R1** Every model call from every instance (user turns and SPM's background work: memory,
  world updates, embeddings) MUST go through the gate. Instances MUST NOT be able to reach the
  backends directly.
- **S12-R2** The gate MUST identify which instance a call comes from by the local channel the call
  arrives on (one channel per instance), never by anything in the request.
- **S12-R3** Each instance MUST have its own credential for the gate, made at instance creation and
  destroyed with it. The gate holds the backends' keys; instances never see them.
- **S12-R15** A call whose credential doesn't match its channel MUST be refused and alert the owner.
- **S12-R4** The gate MUST reach only the backends. No other outbound access.
- **S12-R16** (inner gatehouse; owner, 2026-12-28) Only the gate's own system account may connect to the
  backends' ports, enforced by the host firewall (`meta skuid`), not by the gate. Only the gate's account
  can read the backends' key files. This includes the household's v0.1 stack: once the gate is live, the
  shared `spm` account reaches the model through the gate like any instance.
- **S12-R17** The channel MUST be bound to the instance's system account, by one of: (a) a Unix socket per
  instance, the peer checked with `SO_PEERCRED`, reached from the pod through a relay like
  `bailey-relay`; or (b) a loopback port per instance that the firewall lets only that instance's uid
  reach (`meta skuid`, as `front_ports`/`bailey_uids` do). The build spec picks one.

Fair sharing (S3-R8, R9, R11)
- **S12-R5** The gate MUST share backend capacity by demand: a key alone may use all of it; with
  several keys waiting, each is served in turn by the least-served-first rule over a recent
  window, counted in tokens (input and output, weighted as the open decision sets).
  For fewer than 10 users with one request per key, simple turn-taking by key, with background
  work at lower priority, is an acceptable way to meet this if S12-C3 passes; a token-counting
  scheduler (VTC, F1) is not required.
- **S12-R6** All of an instance's calls count against its key: user turns and background work.
- **S12-R7** The queue MUST be bounded per key and in total; past the bound, calls are refused with
  a clear "busy" result that S3 turns into the user's reply.
- **S12-R8** Each call MUST have a time limit and a token limit; a call that hits either is ended.
- **S12-R9** A run of background calls from one instance (for example a loop caused by injected
  text) MUST be bounded per user turn, so background work can't take more than a set share.

Backends
- **S12-R10** The gate MUST manage one or more backends (default one) and route each call to a
  backend serving the configured model. Which models run, and on which backends, is set by the
  owner's configuration, never by a request.
- **S12-R11** If a backend fails, calls fail with a generic error; the gate doesn't retry endlessly
  or route to an unconfigured model.
- **S12-R18** (owner, 2026-12-28) A model swap is a fixed command run by the owner, or by an agent on the
  owner's go, through the gate: the gate stops admitting new calls, drains or ends the running ones
  within a time limit, the swap runs (today `llm-switch.sh`), and the gate reopens. It is never decided
  by an LLM on AMDServer. While draining, new calls get "wait, retry at T".
- **S12-R19** The gate's concurrency per backend MUST come from configuration matching the backend's
  slots (today 1), so it never sends more parallel calls than the backend serves.

Records
- **S12-R12** The gate MUST keep per-key token counters for fairness and for S3's usage display and
  safety ceiling, with no content (S11).
- **S12-R14** The gate MUST NOT log prompts or replies; its logs hold only enumerated values
  (instance id, token counts, status, timings). An adopted gateway product must have body logging
  off.
- **S12-R13** If its configuration or channels fail to load, it MUST refuse all calls (fail closed).

Fits the host (E8, nobility)
- **S12-R20** The gate runs as its own unprivileged account under systemd with the hardening the stack's
  other units use, no `sudo`, and its config, code and units in E8 bucket P. Its unit joins the
  watcher's unit list and the steward's restart allowlist (a contract v1.x change, agreed by both cells).

## 5. Checks

| ID | Proves | What must be observed |
|---|---|---|
| S12-C1 | R1, R4 | From every instance and every other identity except the gate, connecting to a backend fails. The gate can reach nothing but the backends. |
| S12-C2 | R2, R3 | A call sent on instance A's channel with B's credential, or with any request field claiming to be B, is refused or counted as A. Instance credentials differ and are destroyed with the instance. |
| S12-C3 | R5 | One key alone saturates the backend with no added delay. With several keys busy, served tokens per key over the window stay within the set fairness bound. |
| S12-C4 | R6, R12 | Background calls appear in the key's token count; counts match the backend's own token totals. |
| S12-C5 | R7, R8 | Floods past the queue bound get "busy"; a call past its time or token limit ends. |
| S12-C6 | R9 | A test instance forced into a background-call loop is cut off at the per-turn bound, and other keys keep being served. |
| S12-C7 | R10, R11 | A request naming another model is served by the configured one; with a backend stopped, calls fail generically and promptly. |
| S12-C8 | R13 | With its configuration missing, the gate refuses every call. |
| S12-C9 | R14 | A canary phrase sent through the gate is absent from its logs and storage. |
| S12-C10 | R16 | As `spm`, a bu-* account, and any other account but the gate's, connecting to 8081/8082 fails and is counted by the firewall; the key files are unreadable to them. |
| S12-C11 | R17 | Instance A's account can't use B's channel (socket refused or port dropped); a call arriving on A's channel is counted to A whatever its body says. |
| S12-C12 | R18 | During a swap, a running call ends within the limit, new calls get "wait", and calls resume on the new model afterwards; no call reaches a half-loaded backend. |
| S12-C13 | R19 | With N configured slots, the backend never sees more than N parallel calls under a flood. |

## 6. Interfaces

- **Offers to S1:** one OpenAI-compatible endpoint per instance (chat and embeddings), on that
  instance's channel, with that instance's credential.
- **Offers to S3:** per-key usage counts; "busy", "wait, retry at T" and "limit" results. S12 is the only piece that decides fairness.
- **Expects from S2:** backends that accept only the gate's identity and key.
- **Expects from S10:** a channel and credential per instance, created and destroyed with it.

## 7. Decisions

Decided (owner, 2026-12-28): inner gatehouse is a firewall rule (R16); embeddings go through the gate in a
later increment, chat first; model swaps by fixed command through the gate (R18).

Open, with the royal chat's proposed defaults (the build spec confirms them or brings them to the owner):
- **Backends:** one (the chat model on both GPUs). A second, smaller model is a later change.
- **Fairness:** simple turn-taking by key (allowed by R5 under 10 users), user turns ahead of background
  work. Token weighting and the window only matter if C3 fails.
- **Embeddings:** their own lighter queue when they move behind the gate; they run on CPU, a separate
  resource.
- **Background work:** lower priority than user turns, and bounded per turn (R9).
- **Build or adopt:** **build a small gate for gstories** (proposed): identity by channel (R2, R17) is
  unusual, an adopted gateway brings a large surface whose body logging must be proven off (R14), and the
  old LiteLLM setup is where two credentials leaked. The build spec weighs this and the owner decides.
- **Channel kind (R17):** (a) Unix socket + `SO_PEERCRED` or (b) per-uid loopback port.
- **Limits:** per-call time limit, per-key and total queue bounds, the per-turn background bound, the
  drain time limit (R18).

## 8. Changelog

- 0.2 (2026-12-30): named the forebuilding; today's backends and callers; owner decisions of 2026-12-28
  folded in (inner gatehouse R16, swaps R18, embeddings later); R17 channel binding, R19 concurrency,
  R20 host fit; checks C10–C13; proposed defaults for the open decisions.
- 0.1 (2026-12-18): first draft, from the D6 review of the spec set (must-fix 1) and the owner's
  scoping note (one or two backends, SPMs managed dynamically).
