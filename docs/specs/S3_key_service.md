# S3: Key service (host gateway)

Version 0.6 (draft), 2026-12-27.

## 1. Purpose and boundary

In the owner's flow (`findings/F1_architecture_patterns.md`):

```
edge (S7) ─▶ user access gateway (S9, at the edge) ─▶ key service (S3, on the host) ─▶ that key's SPM (S1) ─▶ scheduler gate (S12) ─▶ backend (S2)
```

The key service is the first piece on the host. For every API request it checks the edge
credential and the key, enforces one request in flight per key, applies the user-facing limits,
allows only listed routes, wakes the key's instance if it is stopped, routes the request to that
instance, and returns generic errors.

The host is the authority on which key belongs to which instance (S10 records it); the edge's
key check (S9's wall layer) is a first filter, never trusted alone.

**Not its job:** issuing keys or signing users in (S9), creating or deleting instances (S10),
scheduling model calls (S12), the roleplay (S1).

## 2. Inherits

`00_context.md`; S1; S7; S9; S10; S12; S5; S11. Inheritance is transitive.

## 3. Assets and attackers

Protects: every instance and its data, the host, fair access for all users.
Attackers: A1 (anything, at volume, if the wall fails), A2 (valid key, any request), A8 (one user
aiming at another's instance), A9 (stolen key).

## 4. Requirements

Two credentials
- **S3-R1** Every request MUST carry (a) the edge credential added by the wall layer (S9-R19) and
  (b) the user's key in the Authorization header. A request missing either, or with a key that is
  invalid, expired, revoked or in a URL, gets the same generic refusal, with no hint why.
- **S3-R2** The host MUST hold keys only as hashes; a copy of its records doesn't let anyone use a
  key.
- **S3-R3** A key MUST reach exactly one instance: its user's, as S10 recorded for its hash.
  Nothing in a request can choose another instance, and a recorded hash is never moved to another
  user's instance (S10-R4).
- **S3-R4** Revocation and expiry MUST take effect at the host within a stated bound (default one
  minute), including ending a request in progress, whatever the edge's copy says.
- **S3-R5** Key checks MUST take the same time whether a key exists or not.

One request in flight (owner, 2026-12-18)
- **S3-R6** A key MUST have at most one user request in flight. The slot is taken when a chat
  request is accepted and released when the reply ends, the client disconnects, or the reply-time
  limit passes. Model-list calls don't take the slot. SPM's background work is S12's concern, not
  the slot's. Moving between devices is fine; a second request while one is in flight gets a
  clear "busy" error and the first is not disturbed.
- **S3-R7** Each refused concurrent request MUST be recorded as a flag against the key: time, count,
  and "different client: yes or no", worked out in memory and not stored as any fingerprint or
  address (S11-R1). Repeated flags alert the owner (S13). No automatic penalty unless the owner
  adds one.

User-facing limits (from S12's counts)
- **S3-R8** Fair sharing is decided by S12 alone (S12-R5): a key alone is never held back while
  the model is idle. When S12 answers "wait, retry at T" or "busy", S3 passes that to the user as
  a clear error with the retry time; the request doesn't enter the queue.
- **S3-R9** Each key MUST have a high safety ceiling per period (tokens and requests, from S12's
  counters); past it, a clear "limit reached" error until the period resets.
- **S3-R10** MUST limit request size, and record failed key attempts. Behind the tunnel every
  connection comes from the tunnel client, so any request carrying a valid edge credential but a
  bad key means the wall's check failed: it MUST alert the owner.
- **S3-R11** With every user active at once (design worst case), each key MUST be served within a
  recorded wait bound per turn.

Waking instances
- **S3-R12** A valid request for a stopped instance MUST send S10 a wake signal and hold the request
  until the instance is ready (within S10's start bound) or answer "starting, retry". The number
  of instances starting at once is capped (S10-R8).

Routes, replies, logs
- **S3-R13** MUST pass on only an allowlist of routes and methods (chat completions, model list,
  and anything the owner adds), matched exactly against the raw request path. A request whose path
  contains percent-escapes, backslashes, dot-segments, repeated or trailing slashes, or differs in
  case from the allowlisted form MUST get the generic not-found. The path forwarded MUST be the one
  matched.
- **S3-R19** MUST forward streamed replies incrementally, without buffering them whole.
- **S3-R20** MUST pass on exactly one unambiguously framed request per connection. A request MUST
  get the generic refusal if it carries any `Transfer-Encoding`, more than one `Content-Length`,
  `Content-Type` or `Host`, a `Content-Length` that isn't plain digits or is over the size limit,
  a body on GET or HEAD, an `Expect` header, folded or malformed header lines, control characters
  in the request line or header values, or bytes beyond its declared body.
  Exactly the declared body is forwarded, never more. Head and body reads have time limits, and
  concurrent connections are capped.
- **S3-R14** MUST strip headers and fields that could address internal services or identities.
- **S3-R15** MUST return generic errors: no stack traces, versions, internal names, paths or
  addresses, no server banners.
- **S3-R16** Logs MUST hold only enumerated values: key id (not the key), allowlisted route id,
  status code, sizes, timings, flag counts. Never raw paths, headers, user agents, model names or
  bodies (they are attacker-written).

Reach
- **S3-R17** MUST accept connections only from the tunnel client's local channel (S7), and reach
  only the instances' channels, S10's wake and record interface, and S12's counters. No other
  outbound access.
- **S3-R18** MUST run under its own identity with least privilege; if its records or limits fail to
  load, it refuses all requests.

## 5. Checks

| ID | Proves | What must be observed |
|---|---|---|
| S3-C1 | R1, R5 | Requests without the edge credential, without a key, with the key in a URL, or with malformed, wrong, expired or revoked keys get the identical refusal, in time not distinguishable by a simple timing test. |
| S3-C2 | R2 | Stored records contain no usable key. |
| S3-C3 | R3 | With keys for A and B, no change to a B request reaches A; a record pointing a new hash at A without A's own proof for that command is refused by the host (S10-R4). |
| S3-C4 | R4 | After revocation, with the edge's copy deliberately stale, the host refuses new requests and ends a running stream within the bound. |
| S3-C5 | R6 | During a request, a second from another client gets "busy" and the first completes; after a client disconnects mid-reply the slot frees; the next request works from any device; model-list calls during a request succeed. |
| S3-C6 | R7 | Concurrent requests are recorded as flags with only time, count and yes/no; no address or fingerprint is stored; past the threshold the owner is alerted. |
| S3-C7 | R8, R9 | A key alone is never delayed while the model is idle; with others waiting it waits its turn and gets the retry time; past the ceiling it is refused until reset. |
| S3-C8 | R10 | Oversized bodies are refused; a bad key sent with a valid edge credential is refused and alerts the owner. |
| S3-C9 | R11 | A load test with the planned maximum of keys active: every wait per turn is within the bound. |
| S3-C10 | R12 | A request to a stopped instance wakes it and is answered within the start bound; many simultaneous wakes are capped. |
| S3-C11 | R13, R14, R15, R19 | Every route outside the allowlist — including mixed-case, percent-encoded, dot-segment and trailing-slash variants — returns the generic not-found; streaming replies arrive incrementally without buffering stalls; internal-addressing headers don't reach the instance; errors carry none of the forbidden details. |
| S3-C12 | R16 | Logs contain only the enumerated fields; a canary key, path and header are absent. |
| S3-C14 | R20 | A chunked request with a second request hidden after its last chunk, duplicate `Content-Length`/`Content-Type`/`Host`, `Content-Length` values like `+5`, `5_0` or `5 0`, an oversized `Content-Length`, an `Expect` header, folded or malformed header lines, a GET with a body, and a POST with bytes after its body are each refused, and the service behind receives no bytes; a valid POST reaches it as exactly one request with exactly the declared body; idle connections past the cap are refused, and slow heads and stalled bodies time out. |
| S3-C13 | R17, R18 | Connections from anywhere but the tunnel client fail; the key service can reach only its listed destinations; with records missing, all requests are refused. |

## 6. Interfaces

- **From S7/S9:** requests carrying the edge credential and the user's key.
- **With S10:** reads key-hash records (instance, expiry, revoked; S10-R13 is the authority); sends wake signals.
- **With S12:** reads per-key counts and "busy" results.
- **To S1:** the request, on the instance's channel.

## 7. Open decisions

- Default safety ceilings, reply-time limit, worst-case wait bound (set from measured speed).
- The flag threshold (measure how often normal frontends send parallel side requests first).

## 8. Changelog

- 0.6 (2026-12-27): R3 and C3 follow S10 0.2: the instance belongs to the user, not the key.
- 0.5 (2026-12-20): R20 and C14, request framing (one unambiguous request per connection), from
  the elephant's review of the step 7a front filter, where chunked smuggling got past R13.
- 0.4 (2026-12-20): R13 matches the raw path exactly, refuses any non-canonical form and forwards
  the path it matched (canonicalize-then-forward-raw is a bypass); streaming moved to its own
  R19; from the Claude D6 review of 0.3.
- 0.3 (2026-12-19): path canonicalization before route allowlist matching and unbuffered streaming
  pass-through (R13, C11) from E7a D6 review 2.
- 0.2 (2026-12-18): renamed "key service" to match the owner's flow; two credentials; host is the
  key authority; slot definition; wake path; enumerated logs (D6 review of the spec set).
- 0.1 (2026-12-18): first draft.
