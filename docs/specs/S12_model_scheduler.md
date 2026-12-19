# S12: Model scheduler gate

Version 0.1 (draft), 2026-12-18. Status: scoping; to be refined (see open decisions).

## 1. Purpose and boundary

The host can run only one model backend (perhaps two, if a smaller model is used), but serves up to
about 10 SPM instances. The model scheduler gate is the single door between all instances and the
backends. It queues every model call, shares the backends fairly by demand, counts each key's use,
and keeps the backends from being held or flooded.

It is the only identity that may reach the model backends (S2).

**Not its job:** checking user keys (S3), starting instances (S10), the roleplay (S1).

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

Records
- **S12-R12** The gate MUST keep per-key token counters for fairness and for S3's usage display and
  safety ceiling, with no content (S11).
- **S12-R14** The gate MUST NOT log prompts or replies; its logs hold only enumerated values
  (instance id, token counts, status, timings). An adopted gateway product must have body logging
  off.
- **S12-R13** If its configuration or channels fail to load, it MUST refuse all calls (fail closed).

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

## 6. Interfaces

- **Offers to S1:** one OpenAI-compatible endpoint per instance (chat and embeddings), on that
  instance's channel, with that instance's credential.
- **Offers to S3:** per-key usage counts; "busy", "wait, retry at T" and "limit" results. S12 is the only piece that decides fairness.
- **Expects from S2:** backends that accept only the gate's identity and key.
- **Expects from S10:** a channel and credential per instance, created and destroyed with it.

## 7. Open decisions (scoping)

- One backend or two (a smaller second model); how memory splits between them on each
  environment.
- Token weighting (input versus output) and the fairness window.
- Whether embeddings share the same queue or have their own lighter one.
- Whether SPM's background work gets a lower priority than user turns.
- Build or adopt: whether an existing LLM gateway can meet these requirements (identity by channel
  is the unusual one) or the gate is written for gstories.

## 8. Changelog

- 0.1 (2026-12-18): first draft, from the D6 review of the spec set (must-fix 1) and the owner's
  scoping note (one or two backends, SPMs managed dynamically).
