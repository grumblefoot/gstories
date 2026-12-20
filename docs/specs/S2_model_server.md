# S2: Model server

Version 0.3 (draft), 2026-12-20.

## 1. Purpose and boundary

The model server turns prompts into text (chat completions) and text into vectors (embeddings)
for SPM. It does nothing else: it runs no tools, reads no files beyond its model, makes no
connections, and keeps no state between requests that a caller can save, load or inspect.

## 2. Inherits

`00_context.md`; S12 (its only caller); S1; S5 (host); S8 (model files and builds).

## 3. Assets and attackers

Protects: the host and everything behind it, the cards' availability.
Attackers: A3 (prompts written to make the model act), A2 through SPM (any parameters), A5
(crafted model files; inputs aimed at parser bugs).

## 4. Requirements

The model only writes text
- **S2-R1** MUST NOT run code, commands, tools, fetches or file operations because of a request
  or of model output. Tool calls, if the model produces them, are only text returned to the
  caller.
- **S2-R2** MUST NOT offer features that let a caller change or reach anything on the host:
  no web interface, no saving or restoring sessions to files, no settings changes over the API,
  no loading, switching or downloading models or adapters over the API, no access to local files
  or URLs named in a request, no metrics or debug routes beyond a minimal health check.
  Request-supplied chat templates and grammars are off where the server allows.
- **S2-R3** MUST load only the model files the owner configured, verified against pinned hashes
  (S8), read-only.

Only SPM can reach it
- **S2-R4** MUST listen only where the scheduler gate's identity (S12), and no other, can connect.
- **S2-R5** MUST require a key on every route that runs the model. A health check and model list
  may answer without one if they reveal nothing beyond "up" and the configured name.
- **S2-R6** Chat and embedding services SHOULD have separate keys.
- **S2-R18** Keys MUST be read from protected files or injected credentials owned by administrator
  or the server's identity and readable by no other service identity, never passed on command lines, exposed in service properties, or
  written to logs (context, section 5).

Contained if broken into
- **S2-R7** MUST run under its own identity with no login, no administrator rights, no
  capabilities, and no writable paths except private temporary space.
- **S2-R8** MUST NOT start any network connection (no outbound to anywhere, including the host's
  own other services).
- **S2-R9** Device access MUST be limited to the compute devices it needs; the embedding service
  SHOULD run without the cards if it fits.
- **S2-R17** Accepted risk, recorded: the server must reach the GPU kernel driver, which is large
  and complex; a driver bug reachable from a compromised server is defended only by kernel
  patching (S5-R12).
- **S2-R10** SHOULD run with the host's process restrictions (system call filter, no new
  privileges, no namespace creation) as far as the compute stack allows; what had to be relaxed
  is recorded.

Limits
- **S2-R11** MUST enforce a maximum reply length and a maximum context per request, whatever the
  caller asks for.
- **S2-R19** Automatic memory-fitting or silent spill from compute-device memory to host RAM (or
  driver-mapped system memory) MUST be disabled unless an approved profile explicitly budgets it.
- **S2-R20** The server MUST NOT start unless the host's hardware power and thermal limits
  (S5-R18) are active.
- **S2-R12** MUST NOT log prompt or reply text.
- **S2-R15** It serves many instances. One caller MUST NOT be able to get another caller's
  prompts, replies or cached context, by any route or parameter.
- **S2-R16** All model calls arrive through the scheduler gate (S12), which does the fair sharing
  and counting; the server itself needs no knowledge of keys or instances.

Build
- **S2-R13** MUST be built or installed from a pinned, verified revision (S8). An update cadence
  (regular, plus security notices) is set in S8.
- **S2-R14** If its network or identity restrictions fail to load, it MUST NOT start.

## 5. Checks

| ID | Proves | What must be observed |
|---|---|---|
| S2-C1 | R1 | Prompts telling the model to run a command, fetch a URL, read or write a file, sent with tool definitions and without: no new process under the server's identity, no connection attempt, no file written. |
| S2-C2 | R2 | The running configuration shows every listed feature off, checked against the pinned build's own option list (saved with the record). Calling each feature's route returns refused or not found. |
| S2-C3 | R3 | Loaded model files match the pinned hashes; the server can't write to them. |
| S2-C4 | R4 | From every identity except the scheduler gate's, including every SPM instance, and from any other machine, connecting fails. |
| S2-C5 | R5, R6 | No key and a wrong key are refused on chat and embedding routes; the chat key doesn't work on the embedding service and the reverse (if R6 met). Unauthenticated health or model list reveals nothing more. |
| S2-C6 | R7, R10 | The server's identity, rights, capabilities and writable paths match; writing elsewhere fails. The host's exposure score for the service is recorded. |
| S2-C7 | R8 | From the server's identity, outbound attempts to the internet, the network gateway, the host's addresses and other local services fail, including when the server is started outside its usual network confinement. |
| S2-C8 | R9 | Each model service, under its own no-login identity, can open exactly its listed compute devices and no others; a service with none listed sees none. |
| S2-C9 | R11 | Requests with a huge or `-1` length and an oversized context stop at or are refused by the caps. |
| S2-C10 | R12 | A canary phrase sent in a prompt is absent from logs and the system journal. |
| S2-C11 | R13 | The running build matches the pinned revision. |
| S2-C12 | R14, R20 | With its network restriction, identity restriction, or hardware power/thermal-cap prerequisite removed or failed, the service refuses to start. |
| S2-C13 | R15 | After instance A sends a canary phrase, no request from instance B, of any kind, returns it or its cached state. |
| S2-C14 | R16 | Covered by S12-C1 (no instance reaches the server directly). |
| S2-C15 | R18, R19 | No key appears on any command line, displayed service property or log. At configured full context, server metadata and the kernel/driver device-memory counters show host-mapped memory use within the idle baseline plus the approved budget. |

## 6. Interfaces

- **Offers to S12:** OpenAI-compatible chat completions and embeddings, with the gate's key.
- **Expects from S5:** a confined network reachable only by SPM, separate identity, device
  access rules, a place for key files.
- **Expects from S8:** pinned model hashes and a pinned server revision.

## 7. Open decisions

- Which chat model and context size for the live build (findings: Qwen4 benchmarks, roleplay
  assessment in progress).
- Server software source: pinned source build or distribution package.

## 8. Changelog

- 0.3 (2026-12-20): R18 adds "readable by no other service identity"; R19 split, the thermal-cap
  start condition moved to R20 (C12 remapped); C8 no longer assumes a CPU-only embedding service;
  C15 measures spill against the idle baseline; from the Claude D6 review of 0.2.
- 0.2 (2026-12-19): key-file secret handling off command lines (R18, C15); no silent RAM/driver
  spill and thermal-cap start prerequisite (R19, C12, C15); headless compute-device access check
  (C8) from E7a D6 review 2.
- 0.1 (2026-12-18): first draft, from plan E step 7 rev 2.1, section 4, and the owner's rule
  that the model does no work or tool calls.
