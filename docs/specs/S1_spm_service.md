# S1: SPM roleplay service

Version 0.4 (draft), 2026-12-27.

## 1. Purpose and boundary

SPM serves roleplay to any OpenAI-compatible client: it takes chat requests, adds memory and world
context, calls the model server, stores what it learns, and returns the reply. Its caller-facing
surface is strictly an OpenAI-compatible HTTP API (request in, reply out): not an agent tool server
(such as MCP) and not an autonomous peer. The hosted service
runs **one SPM instance per user**: each instance holds one user's data and serves only requests
the gateway routes to it. Isolation between users is isolation between instances. Instances are
created and deleted by S10.

**Not its job:** users, keys, rate limits, abuse handling or filtering what clients send. Those
belong to the key service (S3) and the user access gateway (S9). SPM trusts that requests reaching it came through the key service, and
this spec makes sure nothing else can reach it.

An instance has three parts in SPM's current form: the proxy (the endpoint), the world engine, and
a database. A future SPM may be shaped differently; the requirements apply to whatever parts
exist.

## 2. Inherits

`00_context.md`; S12 (scheduler gate, its only route to a model); S2 (model server); S3 (gateway, the only caller); S5 (host); S10 (creates and
deletes instances).

## 3. Assets and attackers

Protects: users' chats and memories, the database, SPM's secrets, the host behind it.
Attackers: A2 (any text, parameters and routes through the gateway), A3 (injected text shaping the
model and what SPM stores), A5 (crafted inputs to SPM's parsers), A8 (a user trying to reach
another user's instance).

## 4. Requirements

Reachability
- **S1-R1** MUST accept requests only from the gateway's identity. No other local identity or
  network can open SPM's endpoint.
- **S1-R2** MUST NOT listen on any network interface reachable from outside the host.
- **S1-R3** MUST NOT expose admin, debug, dashboard, open-API schema, memory-archive, bulk-import
  or other management routes to the gateway. Only the routes S3 lists as allowed are served on (or
  reachable through) the channel the gateway uses.

Its own parts
- **S1-R4** Each part (endpoint, world engine, database) MUST run under its own identity, without
  administrator rights, on a read-only system image, with only the files it needs writable.
- **S1-R5** The world engine and database MUST have no network access; they are reached only by
  local channels that only the endpoint's identity can open.
- **S1-R6** The endpoint MUST reach only its own channel to the scheduler gate (S12) and its own
  world engine and database. It MUST NOT reach the model backends directly, the internet, the
  household network, the admin network, the host's other services, or the edge.

Model use
- **S1-R7** SPM MUST NOT run code, commands, fetches or file operations because model output or
  request content asked for it (shared rule 5). Model output becomes reply text or stored data
  only.
- **S1-R8** SPM MUST use only the model the owner configured, whatever model a request names.
- **S1-R9** SHOULD cap reply length per request. (The binding cap is S2's; this one gives clients
  a clean answer.)
- **S1-R18** When chat completions and embeddings use separate channels or ports, SPM MUST
  authenticate explicitly to each one rather than assuming a shared origin.
- **S1-R19** A subsystem that degrades silently (for example embeddings falling back to text
  search) MUST be probed at start-up, its failure MUST alert the owner, and it MUST NOT pass
  checks while degraded.

Data and logs
- **S1-R10** Chat text MUST NOT be written to service logs or system logs. Content kept for the
  roleplay is kept only in the database.
- **S1-R11** SHOULD keep a typed event log (event kinds, counts, timings, hashed identifiers) with
  no prose, for monitoring and debugging without reading users' content.
- **S1-R12** Each instance MUST hold one user's data only. No instance's parts can reach another
  instance's endpoint, engine, database, files or secrets. Instances MUST NOT share a database,
  writable storage or secrets.
- **S1-R13** Errors returned to the gateway MUST NOT contain stack traces, file paths, internal
  addresses, model names or secrets.

Secrets and build
- **S1-R14** SPM's secrets (database passwords, its own gate credentials for chat and embeddings
  (S12-R3), log hashing salt) MUST follow the context's secret rules, be unique to the instance,
  and be delivered in files or injected credentials owned by administrator or the reading part's
  own identity (never readable by other service identities, and failing closed if ownership, mode
  or content is invalid). The database's administrator password MUST NOT be available to the
  endpoint.
- **S1-R15** SPM MUST be built from a pinned, verified source revision and pinned, hash-checked
  dependencies (S8).
- **S1-R16** If any protection in this spec (identity rule, network rule, local-channel
  permissions) fails to load, SPM MUST NOT start.
- **S1-R17** Each instance MUST have limits on memory, CPU, storage and processes, so one instance
  can't starve the others or the host.

## 5. Checks

| ID | Proves | What must be observed |
|---|---|---|
| S1-C1 | R1, R2 | From every identity on the host except the gateway's, and from another machine on the same network, opening SPM's endpoint fails. From the gateway's identity it succeeds. |
| S1-C2 | R3 | Every route SPM knows, called through the gateway's channel, returns a generic not-found or refusal except the allowed routes. |
| S1-C3 | R4 | Each part's running identity, rights and writable paths match the spec; writing anywhere else fails. |
| S1-C4 | R5 | From the world engine and the database, any outbound connection attempt fails; their local channels refuse every identity but the endpoint's. |
| S1-C5 | R6 | From the endpoint: its scheduler-gate channel answers; the model backends, other instances' channels, the internet, the local gateway router, household addresses, the host's own addresses and the edge are unreachable. |
| S1-C6 | R7 | Requests carrying tool definitions, tool choices, response formats, grammars and prompts telling the model to run a command, fetch a URL or read a file: no new process, no connection attempt and no file write on the host, beyond SPM's normal database writes. |
| S1-C7 | R8, R9 | A request naming another model is answered by the configured model. A request with a huge or `-1` length limit stops at SPM's cap (recorded if SHOULD skipped). |
| S1-C8 | R10, R11 | A unique canary phrase sent in a chat is absent from every log, the system journal and every file outside the database. The event log contains no prose. |
| S1-C9 | R12 | With two instances A and B: from every part of B, A's endpoint, engine, database, files and secrets are unreachable; B's key through the gateway never reaches A's data by any route or parameter. |
| S1-C10 | R13 | Malformed bodies, oversized inputs, bad routes and a stopped model server each return a generic error with none of the forbidden details. |
| S1-C11 | R14 | No secret appears on any command line, in service definitions or their displayed properties, in logs, in git or outside the host. Secret files are owned by administrator or the reading identity only; wrong ownership or group/other access causes start-up to fail closed. The endpoint's environment holds no database administrator password. A planted secret value is absent from logs (checked by count, not by printing). |
| S1-C12 | R15 | The running build's source revision and dependency hashes match the pinned list. |
| S1-C13 | R16 | With each protection removed in turn, SPM refuses to start. |
| S1-C14 | all | After a stop and a reboot, every check above still passes. |
| S1-C15 | R17 | An instance pushed past each limit is held or stopped; other instances and the host keep working. |
| S1-C16 | R18, R19 | After a test turn with separate chat and embedding channels, the stored memories from that turn are embedded (not a silent text-only fallback). With a wrong or missing embedding credential, the start-up probe fails and alerts, and this check fails. |

## 6. Interfaces

- **Offers to S3:** an OpenAI-compatible chat endpoint (chat completions, model list) per
  instance, on a local channel only the gateway's identity can open. The gateway's routing
  decides which instance a request reaches; SPM needs no user identifier in the request.
- **Expects from S12:** an OpenAI-compatible completion and embedding endpoint on the instance's
  own channel, with the instance's own credential.
- **Expects from S5:** separate identities, identity-based network rules, a place for secrets.

## 7. Open decisions

- Which SPM revision is pinned for the first live build.
- Decided: instances stop when idle and start on demand (S10-R8).

## 8. Changelog

- 0.4 (2026-12-27): one instance per user, not per key (owner; see S10 0.2). Isolation unchanged.
- 0.3 (2026-12-20): split R18 into R18 (explicit channel authentication) and R19 (start-up probe
  and alert for silently degrading subsystems); C16 reworded; from the Claude D6 review of 0.2.
- 0.2 (2026-12-19): API-only boundary (owner's decision, 2026-12-19: SPM is an API, not an MCP
  server or agent) and route exclusion (R3); explicit embedding-channel authentication and
  anti-silent-degradation check (R18, C16); secret-file ownership fail-closed rule (R14, C11);
  from E7a D6 review 2.
- 0.1 (2026-12-18): first draft, from plan E step 7 rev 2.1 and its D6 review; one instance
  per key (owner).
