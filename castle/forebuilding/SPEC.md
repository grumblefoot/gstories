# Forebuilding Build Specification (S12: Model Scheduler Gate & Inner Gatehouse)

Version 0.3 (draft), 2026-12-30 (incorporates Hermes Round 1 `forebuilding_spec_r1_hermes.md` and Round 2 `forebuilding_spec_r2_hermes.md` Notes 1–2). Translates `docs/specs/S12_model_scheduler.md` (v0.2), the owner's
decisions in `docs/plans/drafts/castle_layers.md` (§5), and `castle/forebuilding/HANDOFF.md` into a
buildable specification for AMDServer.

**Scope:** The forebuilding daemon (`forebuilding.service`), its per-instance local channels, fair
queue and limits, the root-only model-swap wrapper (`forebuilding-swap`), the inner gatehouse
firewall and key-file rules (`egress.nft` + `egress.forebuilding.nft`), moving the household's v0.1
`spm` stack behind the gate, the `inst` integration hook for Bailey instances, and the proposed
Contract v1.1 changes for the watcher and steward cells.

**Out of scope:** User keys and edge auth (S3/S9/Gatehouse), container lifecycle outside the
channel/credential hook (S10/Bailey), roleplay logic (S1/SPM). Embeddings behind the gate are
designed here for increment F4; chat (`127.0.0.1:8081`) moves first (owner, 2026-12-28).

---

## 1. Decisions Settled (Recommendations for Owner Marked)

### 1.1 Build or Adopt — **Owner Decides (Recommendation: Build)**

**Recommendation:** Build a small, stdlib-only Python 3.14 gate (`/usr/local/lib/forebuilding/`,
`#!/usr/bin/python3 -IB`, zero third-party wheels), matching `stfront.py`, `uds-relay.py`, `inst`,
and the nobility cells.

| Criterion | Build small stdlib Python gate (Recommended) | Adopt LiteLLM Proxy | Adopt Envoy / nginx |
|---|---|---|---|
| **S12-R2 / R17 (identity by local channel, never by request)** | Native: one listener per instance bound to UID by `egress.nft` (`meta skuid . tcp dport`); channel identity is architectural, never parsed from headers/body. | Poor fit: identifies callers by virtual API key in `Authorization` header; no native per-UID channel binding or channel-to-credential mismatch alert (S12-R15). | Possible via per-instance listeners, but still needs custom control plane to manage listeners and channel-key pairs dynamically. |
| **S12-R14 (zero prompt/reply logging)** | Guaranteed by construction: request/response body bytes are never passed to any logger; only enumerated JSONL fields are written. | High risk: large Python/FastAPI/Prisma dependency tree with callback/telemetry hooks; proving body logging stays off across upgrades is fragile; the project's prior LiteLLM setup leaked two credentials (S12 §7). | Body logging is off by default, so strong on S12-R14. |
| **S12-R5 / R6 / R8 / R9 / R12 / R18 / R19 (fair 1-slot queue, token accounting, bg cutoff, swap drain)** | Native (~700–900 LOC): exact 1-slot semaphore, 2-tier round-robin queue, SSE `usage` parsing for per-key token counters, per-turn background cutoff, root-only `drain`/`reopen` admin socket. | No 1-slot turn-taking scheduler, no per-turn background cutoff, no `llm-switch.sh` drain gate; heavyweight Postgres/Redis expectations. | Does not parse OpenAI SSE `usage` chunks, enforce per-call token caps, run fair per-key turn-taking, or coordinate `llm-switch.sh` drain without custom Lua/Wasm/ext_proc code—defeating "adopt". |
| **E-D8 / S8 (offline staging, auditability)** | Zero external dependencies; single reviewed tree in git; full unit/stub test suite on aiserver. | Dozens of transitive wheels/containers to stage, hash, and patch offline. | Large C++ binary; still requires custom sidecar/plugin code for scheduling and accounting. |

### 1.2 Channel Kind (S12-R17) — **Owner Decides (Recommendation: Option (b), Per-UID Loopback Port)**

**Recommendation:** **(b) Per-UID IPv4 loopback port**, bound in the kernel by an nftables
concatenation set `forebuilding_channels { type uid . inet_service; }` in `table inet egress`.

**Why Bailey's rootless pods can reach (b) without new privileges, while (a) cannot:**

- **How Bailey pods run today (`castle/bailey/BUILD_SPEC.md` §3–4):** Each user `u_<8>` runs rootless
  Podman as `bu-<8>` (host UID `uid_N`, subuid `1000000000 + (N-1)*65536 : 65536`). Inside
  `bailey.pod`, `bailey-proxy` runs as container UID `10001` (mapped on host to subuid
  `1000000000 + (N-1)*65536 + 10000`, **not** `uid_N`) under SELinux `container_t`. The pod's
  `pasta` process runs as host UID `uid_N` and forwards listed host loopback ports (`-T <port>`)
  into pod `127.0.0.1`. SPM `v0.6.0`'s `httpx.AsyncClient` speaks `http://127.0.0.1:<port>/v1`
  only (not `http+unix://`).
- **Option (a) — Unix socket + `SO_PEERCRED` through a pod relay:**
  1. *UID mismatch:* A container process connecting to a bind-mounted host Unix socket presents its
     mapped subuid (`1000000000 + ... + 10000`), not `bu-<8>`'s host UID, unless a separate
     host-side relay daemon runs per user outside Podman (adding a new host daemon per user plus a
     second TCP→UDS relay inside the pod for SPM's `httpx`).
  2. *SELinux:* Host sockets owned by `forebuilding` cannot be `:z`/`:Z` relabeled by `bu-<8>`;
     letting `container_t` `connectto` a `forebuilding`-owned socket requires custom SELinux policy
     modules or loosening confinement.
  3. *Directory traversal:* Mapped container UID `10001` is not in host group `bu-<8>`, requiring
     ACLs or world-accessible socket directories.
- **Option (b) — Per-UID loopback port (`meta skuid . tcp dport @forebuilding_channels`):**
  1. *Zero new privileges, zero SELinux changes, zero extra relays, zero SPM modifications:* `pasta`
     already runs as host UID `uid_N`, so every outbound TCP connection from `bailey.pod` to host
     `127.0.0.1:<port>` carries `meta skuid == uid_N` in `table inet egress`.
  2. *Kernel-enforced isolation:* `egress.nft` accepts `(uid_N . p_fb_N)` and drops every other
     account's connection to `127.0.0.1:20000-20199` (ahead of `oifname "lo" accept`). Instance A
     cannot reach instance B's port; `forebuilding` identifies the caller strictly by which bound
     listening socket accepted the TCP connection (S12-R2).
  3. *No `egress-rules` reload on user add/delete:* Uses the exact dynamic `nft add element` /
     `nft delete element` + persisted include file pattern Bailey already uses (`egress.bailey.nft`).
  4. *Pod-internal boundary (same accepted alpha model as Bailey §4):* `bailey-st` shares
     `bailey.pod`'s loopback with `bailey-proxy`, so `bailey-st` can open TCP to its own user's
     `p_fb_N`, **but holds no gate credential** (only `bailey-proxy` mounts the `0400` Podman
     secret). Any call from `bailey-st` is refused `401` and triggers a `channel_cred_mismatch`
     alert (S12-R15).

**Port allocation table (host `127.0.0.1` only):**

| Caller | Slot | Chat channel port (`p_fb_chat`) | Embed channel port (`p_fb_embed`, F4) |
|---|---|---|---|
| Household v0.1 `spm` (UID 986) | `0` (`household`) | `20000` | `20100` |
| Bailey user `bu-<8>` slot `N` (`1..99`) | `N` (`u_<8>`) | `20000 + N` (`20001–20099`) | `20100 + N` (`20101–20199`) |

Inside `bailey.pod`, `pasta` forwards `-T,<p_fb_chat>` (and `-T,<p_fb_embed>` in F4) instead of
`-T,8081`, and `bailey-proxy` sets `BACKEND_LLM_URL=http://127.0.0.1:<p_fb_chat>/v1`.

### 1.3 Fairness and Background-Call Classification (S12-R5, R6, R9)

- **Scheduling policy:** Two-tier strict priority (`interactive` > `background`) with **per-key
  round-robin (turn-taking by key)** inside each tier:
  - When the backend has a free slot (concurrency = 1 for chat), the scheduler pops the next key in
    the `interactive` ring that has a waiting request, dispatches its oldest `interactive` request,
    and rotates that key to the tail of the ring.
  - Only when zero `interactive` requests are waiting does the scheduler pop the next key in the
    `background` ring and dispatch its oldest `background` request, rotating that key to the tail.
  - **Single-key saturation (S12-C3):** A single active key never waits behind an artificial rate
    limiter; it dispatches immediately when the slot is free.
  - **Multi-key fairness (S12-C3):** With `K` busy keys (`K <= 10`) sending interactive requests of
    bounded token length (`<= max_tokens_cap`), round-robin guarantees every key gets 1 turn per
    `K` turns; over any window of `>= 2K` turns, served turns per key differ by at most 1, and with
    equal-sized requests served tokens per key stay within ±15% (configurable fairness test bound in
    S12-C3). Full per-key token counters (`prompt_tokens`, `completion_tokens`, weighted total) are
    recorded for every call (S12-R6, S12-R12) so VTC tie-breaking can be enabled later if skewed
    prompt lengths ever cause S12-C3 to fail.
- **How `background` is told apart from `interactive`:**
  - Verified against SPM `v0.6.0` (`proxy/core/llm_scheduler.py`): SPM already classifies every
    outbound LLM call by `job_kind` (`"chat"`, `"events"`, `"intake"` vs `"gm"`, `"lore"`,
    `"utility"`, `"mind"`, `"sleep"`, `"batch"`), but `v0.6.0` strips `job_kind` before calling
    `LemonadeLLMClient.generate_stream()`.
  - **Wire signal (single channel per instance):** Optional HTTP header
    `X-SPM-Call-Class: interactive | background` (strictly enum-validated, case-sensitive lowercase).
    - Missing header: defaults to `interactive` (preserves full drop-in compatibility with
      unmodified SPM `v0.6.0` in F1).
    - Any non-empty value other than `interactive` or `background`: treated as `background` (never
      logged verbatim; fail-safe against malformed values).
  - **Why not a second channel per instance:** A second channel (`p_fb_bg`) would double `pasta -T`
    forwards, nftables entries, and secrets while originating from the exact same `bailey-proxy`
    process (`uid 10001`). Against attacker A3 (prompt injection in chat text), `bailey-proxy`'s
    read-only Python code tags background workers as `background`; against attacker A2/A8 (a
    compromised SPM omitting the header), all calls still count against the key's token counter
    (S12-R6), obey the per-key queue cap (S12-R7) and per-call limits (S12-R8), and take turns in
    the round-robin ring (S12-R5), so omitting the header cannot starve other users.
  - **Follow-up in the SPM repo (out of scope for this repo):** A ~10-line reviewed change in SPM's
    `ScheduledLLMClient.generate_stream()` to pass `X-SPM-Call-Class: background` for
    `job_kind in {"gm", "lore", "utility", "mind", "sleep", "batch"}` and `interactive` otherwise.
    Until SPM emits it, the gate's `background` tier and per-turn cutoff (S12-R9) are fully
    implemented and verified in F1 tests using explicit `X-SPM-Call-Class: background` requests.
- **Per-turn background bound (S12-R9):**
  - Each channel tracks `bg_calls_since_turn` and `bg_completion_tokens_since_turn`.
  - Completing an `interactive` call resets both counters to `0`. An idle period of `300` s with no
    calls on that channel also resets them (prevents a permanent lock-out if a user stops chatting
    after a background burst).
  - If a `background` request arrives when `bg_calls_since_turn >= max_bg_calls_per_turn` (`6`) OR
    `bg_completion_tokens_since_turn >= max_bg_completion_tokens_per_turn` (`4096`), the gate
    refuses it immediately with HTTP `429` (`{"error": {"code": "bg_turn_limit", "message":
    "busy"}}`, `Retry-After: 30`), without consuming a backend slot. *(Note: the 300 s idle reset
    permits at most 6 background calls per 5-minute idle window only when the interactive tier is
    empty; a per-key daily background token ceiling can be added from `counters.json` if ever
    needed.)*

### 1.4 Concrete Limits (Sized for 1 Slot, 262 144 Context, `SPM_MAX_TOKENS_CAP=1024`)

Grounded in AMDServer's measured performance (`amdserver/e7/expression_record.md` P6: HauhauCS
Gemma 4 26B-A4B Q4_K_M on dual RX 6800 XT, `--parallel 1`, `n_ctx=262144`, mean turn 4.66 s; SPM
`LemonadeClient` timeout `120.0` s; `MAX_INSTANCES=4` + 1 household `spm`):

| Parameter | Default | Scope | Rationale |
|---|---|---|---|
| `max_concurrency` (chat) | `1` | Per backend (`chat`) | Matches `llama-server --parallel 1` (S12-R19). |
| `max_concurrency` (embed, F4) | `1` | Per backend (`embed`) | Serializes CPU embedding bursts; configurable up to 2 after measurement. |
| `call_timeout_s` | `120` s | Per dispatched call | Matches SPM's `httpx` timeout (`120.0` s); ample for 262K prefill + 1024/4096 decode. On expiry, gate aborts backend socket immediately (freeing the slot) and closes/errors the client (S12-R8). |
| `queue_wait_timeout_s` | `90` s | Per queued call | Prevents stale requests piling up; expires with HTTP `503` + `Retry-After: 15` (`"busy"`). |
| `head_timeout_s` / `body_timeout_s` | `10` s / `30` s | Per HTTP connection | Slow-loris defense (matches `stfront.py`). |
| `max_body_bytes` / `max_buffered_body_bytes_total` | `33554432` (32 MiB) / `134217728` (128 MiB) | Per request / global | Fits a full 262 144-token JSON prompt (~1–2 MiB) with headroom (matches `stfront.py`). Queue bounds and the global 128 MiB in-flight body buffer cap are checked against `Content-Length` *before* reading the body (excess refused `429 busy` / `503`), preventing concurrent large bodies from exhausting `MemoryMax=512M`. |
| `max_tokens_cap` | `1024` (Bailey), `4096` (household `spm`) | Per channel | Matches owner's `SPM_MAX_TOKENS_CAP=1024` for trial users and v0.1's `4096` for household. Gate clamps `max_tokens` and `max_completion_tokens` in the forwarded JSON (defaulting to the cap if missing/invalid) and aborts the stream if completion chunks exceed `max_tokens_cap + 64` (S12-R8). |
| `max_queue_per_key` | `4` (1 running + 3 waiting) | Per instance channel | Allows 1 user turn + small SPM helper burst; refuses floods with HTTP `429` + `Retry-After` (`"busy"`, S12-R7). |
| `max_queue_total` | `16` | Global per backend | Caps worst-case backlog across <= 10 instances; excess gets HTTP `429` `"busy"` (S12-R7). |
| `max_conns_per_channel` / `max_conns_total` | `8` / `64` | TCP listener caps | Bounds FDs and memory inside `MemoryMax=512M`; connections past either cap are closed immediately on accept (matching `uds-relay.py`). |
| `max_bg_calls_per_turn` | `6` | Per channel | Covers normal SPM post-turn helpers (`gm` + `lore` + `mind` + retries) while cutting off A3 loops (S12-R9). |
| `max_bg_completion_tokens_per_turn` | `4096` | Per channel | Token ceiling complementing call count (S12-R9). |
| `swap_drain_timeout_s` | `30` s | Model swap (`S12-R18`) | Lets a typical 5–25 s turn finish cleanly; aborts a long call at 30 s so swaps complete deterministically. |
| `swap_health_timeout_s` | `180` s | Model swap (`S12-R18`) | Matches `llm-chat@.service`'s `TimeoutStartSec=180`. |

### 1.5 Moving the Household's v0.1 Stack Behind the Gate (Zero Outage)

- **In F1 (gate live, direct `:8081` still open for instant rollback):**
  1. Deploy `forebuilding.service` with channel `household` (`uid=986`, port `20000`,
     `max_tokens_cap=4096`, fresh credential `/etc/gstories/secrets/fb_household.key` `root:root
     0600`, only its SHA-256 hash in `/etc/gstories/forebuilding/channels.json`).
  2. Add `forebuilding` and `forebuilding_channels` to `egress.nft` in a quiet window, while keeping
     `8081` and `8082` in `spm`'s rule during F1.
  3. Update `/etc/gstories/spm.env` (`BACKEND_LLM_URL=http://127.0.0.1:20000/v1`) and
     `spm-proxy.service` (`LoadCredential=llm_chat_key:/etc/gstories/secrets/fb_household.key`,
     `After=forebuilding.service`), then `systemctl daemon-reload && systemctl restart
     spm-proxy.service` (~2 s restart; Postgres and `llm-chat` remain running).
  4. Verify household SillyTavern streams end-to-end. Rollback is a 2-second revert of `spm.env` +
     `spm-proxy.service`.
- **In F3 (inner gatehouse lockdown for chat `:8081`):** After both household `spm` (F1) and any
  active Bailey instances (F2) use `forebuilding` for chat, remove `8081` from `spm` and
  `bailey_uids` in `egress.nft`, add the global `:8081` `meta skuid != "forebuilding" counter drop`
  rule, and rotate `/etc/gstories/secrets/llm_chat.key` so no other account holds a valid chat key.
  Embeddings (`:8082` + `llm_embed.key`) stay untouched until F4.

### 1.6 Nobility Contract v1.1 Proposal (Watcher & Steward Cells, S12-R20)

`nobility/CONTRACT_state_file.md` is frozen at v1.0. Adding `forebuilding` requires a **Contract
v1.1** update reviewed by both the watcher and steward chats and approved by the owner (routed by
the royal chat):

1. **Contract Interface 1 (§1.3 Allowed `unit_actions` keys):** Add `"forebuilding"` to the allowed
   symbolic keys (`"stfront"`, `"sillytavern"`, `"spm-proxy"`, `"spm-engine"`, `"llm-chat"`,
   `"llm-embed"`, `"forebuilding"`). Both `"stop"` and `"restart"` are valid.
2. **Contract Interface 2 (§2.3 `services_waiting_count`):** Add `forebuilding.service` to the
   hand-written stack unit cgroup `(deleted)` scan list.
3. **Watcher (`nobility/watcher/SPEC.md`):**
   - `status.json` `units`: add `"forebuilding"` (emitted `"not-found"` until F1; added to
     `required_units` at F1 deploy).
   - `status.json` `drops.per_account`: add `"forebuilding": <int>` (in W6 split counters,
     `forebuilding` drops route to `drop_service`, matching `llm` and `spm`).
   - `status.json` `forebuilding` (optional small object or counter): `cred_mismatch_total: <int>`
     read from `/var/lib/forebuilding/counters.json` (`forebuilding:gsmon 0640`), so any increase
     triggers a fixed-word ntfy alert `ALERT: fb_cred_mismatch` (satisfies S12-R15 alerting).
   - Bucket P (`W-R10`): add `/etc/nftables/egress.forebuilding.nft` to `p_egress_files`; add
     `forebuilding.service` (and `forebuilding.service.d/`, `*.wants/forebuilding.service`, and
     `/etc/tmpfiles.d/forebuilding.conf`) to `p_units`. `/etc/gstories/forebuilding/`,
     `/usr/local/lib/forebuilding/`, `/usr/local/sbin/forebuilding-swap`,
     `/usr/local/libexec/forebuilding/check-egress.sh`, and `/etc/gstories/secrets/fb_*.key`
     (metadata-only) are already covered by `p_gstories`, `p_usr_local`, and `p_perms`.
   - Bucket S (`W-R10`): add `s_forebuilding` (standard service-account start/user-unit paths if
     applicable, or verify `/var/lib/forebuilding` has no user units; mismatch latches
     `unit_actions["forebuilding"] = "stop"`).
   - Schema rollout order (Contract §4.2): deploy aiserver's validator accepting `"forebuilding"`
     BEFORE AMDServer's `gsmon-status` emits it.
4. **Steward (`nobility/steward/`):** Add `"forebuilding"` → `forebuilding.service` to `gs-svc`
   (`gs-stop` / `gs-restart`) and `/etc/sudoers.d/gsstew`, under the existing 1-restart-per-24h
   cooldown.

---

## 2. Architecture & Process Model

```
  household spm (uid 986) ──127.0.0.1:20000──┐
  bu-<A> pasta (uid_A)    ──127.0.0.1:20001──┼──▶ [forebuilding.service (uid: forebuilding)]
  bu-<B> pasta (uid_B)    ──127.0.0.1:20002──┘      │  • strict HTTP/1.1 framing + route allowlist
                                                    │  • channel-bound SHA-256 credential check
  root: forebuilding-swap ──/run/forebuilding/      │  • 2-tier fair queue (interactive > bg)
  root: inst (reload)     ──  admin.sock (uid==0)──▶│  • per-key token counters (no content)
                                                    │  • 1-slot semaphore + call/token limits
                                                    │
                                   egress.nft inner gatehouse (only skuid "forebuilding")
                                                    │
                                                    ▼
                                      127.0.0.1:8081 (llm-chat@<profile>)
                                      127.0.0.1:8082 (llm-embed, F4)
```

- **Runtime:** Single-process Python 3.14 `asyncio` server (`#!/usr/bin/python3 -IB`), stdlib only
  (`asyncio`, `ssl` not needed on loopback, `json`, `hashlib`, `hmac`, `socket`, `struct`, `time`).
  Running single-process `asyncio` gives lock-free deterministic scheduling, exact slot counting,
  and immediate cancellation of backend TCP transports on client disconnect or timeout.
- **Dedicated account:** System user `forebuilding` (`--system --user-group --shell
  /usr/sbin/nologin --home-dir /var/lib/forebuilding`), no `sudo`, no supplemental groups, not in
  `wheel`.
- **Fail-closed startup, backend health gate, and `sd_notify` (S12-R13, R18):** On startup, the
  daemon loads and strictly validates `/etc/gstories/forebuilding/config.json`,
  `/etc/gstories/forebuilding/channels.json`, and its injected backend credentials (`%d/llm_chat_key`,
  and `%d/llm_embed_key` when embed is enabled). If any file is missing, unreadable, malformed, has
  duplicate ports/instance IDs, or fails bind on any configured channel port, the daemon logs a
  fixed error code and exits non-zero (never serving partially loaded channels). Once listeners and
  `/run/forebuilding/admin.sock` are bound, the daemon sends `READY=1` to `$NOTIFY_SOCKET`
  (`AF_UNIX`, `SOCK_DGRAM`, stdlib-only).
  - If `/run/forebuilding/drain` exists on startup (e.g. crash/restart mid-swap), the daemon starts
    in `draining` state and refuses all calls with `503 draining` until an explicit `reopen`
    succeeds.
  - Otherwise, before admitting the first call to a backend, the daemon checks `GET /health` on
    that backend (`200 {"status":"ok"}`); while unhealthy on startup, admission returns `503`
    (`backend_error`) and a 2 s background probe opens admission as soon as `/health` passes, so no
    call ever reaches a half-loaded backend after boot.

---

## 3. HTTP Protocol, Framing, and Backend Routing

### 3.1 Strict Request Framing (Derived from S3-R20 / `stfront.py`)

Every channel listener accepts HTTP/1.1 with `Connection: close` (one unambiguous request per
connection):
- Rejects with `400 Bad Request` (zero bytes sent to backend): any `Transfer-Encoding` header,
  duplicate `Content-Length` / `Host` / `Authorization`, non-digit or negative `Content-Length`,
  `Content-Length > max_body_bytes` (`413`), body on `GET`, `Expect` header, folded/malformed
  header lines, NUL/control characters in request line or header values, or bytes beyond
  `Content-Length`.
- Enforces `head_timeout_s` (`10` s), `body_timeout_s` (`30` s), connection caps
  (`max_conns_per_channel = 8`, `max_conns_total = 64`; excess connections closed immediately on
  accept), and a global body-buffer budget (`max_buffered_body_bytes_total = 128 MiB`) checked
  against `Content-Length` alongside queue capacity *before* allocating or reading the request
  body (returning `429 busy` if either would be exceeded, keeping memory well below `MemoryMax=512M`).

### 3.2 Allowlisted Routes & Authentication (S12-R2, R3, R10, R15)

Exact raw path match only (no percent-decoding, dot-segments, trailing slashes, or case folding):
- **Chat channels (`20000–20099`):**
  - `POST /v1/chat/completions` — queued and forwarded to `chat` backend.
  - `GET /v1/models` — answered directly by the gate with the configured model alias
    (`{"object":"list","data":[{"id":"gstories-chat","object":"model"}]}`), without consuming a
    backend slot.
  - `GET /props` — answered directly by the gate with safe configured metadata
    (`{"default_generation_settings":{"n_ctx":262144},"total_slots":1}`) so SPM's
    `backend_profile.py` succeeds without hitting `llama-server`.
- **Embed channels (`20100–20199`, F4):**
  - `POST /v1/embeddings` — queued and forwarded to `embed` backend.
  - `GET /v1/models` — answered directly with `Qwen3-Embedding-0.6B`.
- Any other method or path returns generic `404` (`{"error":{"code":"not_found","message":"not found"}}`).

**Authentication on every route:**
- Requires `Authorization: Bearer <token>` (ASCII, 16–128 chars).
- Constant-time comparison of `SHA256(token)` against the channel's configured `token_sha256`
  (`hmac.compare_digest`).
- On missing, malformed, or non-matching credential: return HTTP `401`
  (`{"error":{"code":"unauthorized","message":"unauthorized"}}`), emit `channel_cred_mismatch`
  (with `instance_id` only; **never** the presented token) to both `events.jsonl` and a fixed-word
  journal warning (`channel_cred_mismatch instance_id=<id> port=<port>`), and increment
  `cred_mismatch_total` in `counters.json` (S12-R15; automated ntfy alerting activates with watcher
  wiring in F5).

### 3.3 Request Sanitization, Model Override, and Streaming Pass-Through (S12-R8, R10, R11)

Before forwarding `POST /v1/chat/completions` to `127.0.0.1:8081`:
1. Parse JSON body (reject non-object JSON with `400`).
2. **Model override (S12-R10):** Overwrite `"model"` with the backend's configured `model_alias`
   (e.g., `"gstories-chat"`), ignoring whatever model the request named.
3. **Token cap (S12-R8):** Clamp `"max_tokens"` (and `"max_completion_tokens"` if present) to an
   integer in `[1, channel.max_tokens_cap]`; if absent or invalid, set `"max_tokens":
   channel.max_tokens_cap`.
4. **Usage reporting (S12-R12):** When `"stream": true`, ensure
   `"stream_options": {"include_usage": true}` is set so `llama-server` emits final token counts in
   the SSE stream.
5. **Header hygiene:** Forward only `Content-Type: application/json`, `Content-Length`,
   `Authorization: Bearer <backend_key>`, and `Connection: close`. Strip all caller headers
   (including `X-SPM-Call-Class` and caller `Authorization`).
6. **Incremental streaming, cancellation, and abort accounting:** Forward SSE `data:` chunks
   incrementally without buffering the whole reply. Inspect each SSE `data:` JSON line in memory
   solely to (a) count completion chunks against `max_tokens_cap + 64` and (b) extract the numeric
   `usage` (`prompt_tokens`, `completion_tokens`) object when present; never log any text field.
   If the client disconnects while **queued**, remove the request from the queue immediately; if
   the client disconnects while **dispatched** or `call_timeout_s` expires, abort the backend TCP
   transport immediately so `llama-server` stops decoding and frees the slot. For completed calls,
   `counters.json` records the exact backend `usage` totals (S12-C4). For calls aborted before a
   final `usage` chunk arrives, `counters.json` increments `partial_usage_calls` and adds the
   counted streamed completion chunks to `completion_tokens` (with `prompt_tokens` unchanged,
   keeping exact backend totals distinct from partial streams).
7. **Backend failure (S12-R11):** On connect refusal, timeout, or 5xx/malformed backend response,
   do not retry and never route to another backend; return generic HTTP `502`
   (`{"error":{"code":"backend_error","message":"backend unavailable"}}`).

### 3.4 Standardized Error Responses (S3 / S12 Interface)

| Condition | HTTP Status | Headers | JSON Body |
|---|---|---|---|
| Bad/missing credential on channel | `401` | — | `{"error":{"code":"unauthorized","message":"unauthorized"}}` |
| Queue full (per-key or total) | `429` | `Retry-After: 10` | `{"error":{"code":"busy","message":"busy"}}` |
| Per-turn background limit hit (S12-R9) | `429` | `Retry-After: 30` | `{"error":{"code":"bg_turn_limit","message":"busy"}}` |
| Queue wait timeout expired | `503` | `Retry-After: 15` | `{"error":{"code":"busy","message":"busy"}}` |
| Draining / model swap in progress (S12-R18) | `503` | `Retry-After: <secs>` | `{"error":{"code":"draining","message":"wait, retry at <UTC>"}}` |
| Call timeout or backend unavailable | `502` / `504` | — | `{"error":{"code":"backend_error","message":"backend unavailable"}}` |

No stack traces, internal ports, file paths, or model filenames appear in any response.

---

## 4. Model Swap Protocol (S12-R18)

`forebuilding` runs unprivileged with **no `sudo`**. Model swaps are executed by root via
`/usr/local/sbin/forebuilding-swap <profile>` (run by the owner, or by the royal chat on the
owner's go, never by an LLM on AMDServer).

### 4.1 Admin Control Socket (`/run/forebuilding/admin.sock`)

- Directory `/run/forebuilding/` (`forebuilding:root 0750`, managed via
  `/etc/tmpfiles.d/forebuilding.conf`, NOT `RuntimeDirectory=`); socket mode `0660`
  (`forebuilding:root`).
- On every accepted admin connection, the gate calls `getsockopt(SOL_SOCKET, SO_PEERCRED)` and
  immediately closes any connection where `peer_uid != 0`.
- Accepts single-line JSON commands (max 1024 bytes, 5 s read timeout):
  - `{"cmd": "drain", "timeout_s": 30, "retry_after_s": 45}` — atomically writes the boot-scoped
    drain marker `/run/forebuilding/drain` (`forebuilding:forebuilding 0600`), switches backend
    `chat` to `draining`, rejects queued (non-running) calls with `503 draining` (`"wait, retry at
    <UTC>"`), waits up to `timeout_s` for any in-flight call to complete, aborts it at `timeout_s`,
    and replies `{"ok": true, "state": "drained", "aborted": <0|1>}`. Because `/run/forebuilding/drain`
    persists across daemon restarts, a crash during `llm-switch.sh` never reopens admission to a
    half-loaded backend (S12-C12).
  - `{"cmd": "reopen", "wait_health_s": 180}` — **the gate itself** (as `forebuilding`, the only
    account allowed to connect to `127.0.0.1:8081` under S12-R16) polls
    `GET http://127.0.0.1:8081/health` every 1 s until HTTP `200` `{"status":"ok"}` (or timeout).
    Only after `/health` passes does it unlink `/run/forebuilding/drain`, reopen admission, and
    reply `{"ok": true, "state": "open"}`. If `/health` fails or times out, `/run/forebuilding/drain`
    and `draining` state stay in place and it replies `{"ok": false, "code": "backend_unhealthy"}`.
  - `{"cmd": "reload_channels"}` — atomically re-reads and validates
    `/etc/gstories/forebuilding/channels.json`, binds added channel ports, closes removed channel
    ports (cancelling any in-flight/queued calls on removed channels), and replies
    `{"ok": true, "channels": <count>}` or `{"ok": false, "code": "<fixed_error>"}` (leaving prior
    channels untouched on error).
  - `{"cmd": "status"}` — returns numbers-only runtime state (`state`, `in_flight`, `queued`,
    `channels_count`, `cred_mismatch_total`).

### 4.2 `forebuilding-swap <profile>` Flow

1. Require `euid == 0`; validate `<profile>` against `^[a-z0-9_-]{1,32}$` and verify
   `/etc/gstories/llm-profiles/<profile>.env` exists.
2. Check `/var/lib/gsmon/heat-trip` is absent (fail early before draining if tripped).
3. Acquire exclusive lock `/run/forebuilding-swap.lock` (`flock -n`).
4. Send `drain` (`timeout_s: 30`, `retry_after_s: 45`) to `/run/forebuilding/admin.sock`; abort if
   not `drained`.
5. Run `/usr/local/sbin/llm-switch.sh <profile>`.
6. Send `reopen` (`wait_health_s: 180`) to `/run/forebuilding/admin.sock`. If `llm-switch.sh` or
   `reopen` fails, leave the gate in `draining` (so no call ever reaches a half-loaded backend,
   S12-C12) and exit non-zero; owner resolves and runs `forebuilding-swap --reopen` or swaps back.
7. Log fixed-word audit event to `/var/lib/forebuilding/events.jsonl` / journal (never secrets).

---

## 5. Configuration, Records, and Privacy (S11, S12-R12, R13, R14)

### 5.1 Host Paths & Ownership

| Path | Owner:Group | Mode | Bucket | Purpose |
|---|---|---|---|---|
| `/usr/local/lib/forebuilding/` | `root:root` | `0755` (`0644`/`0755`) | P (`p_usr_local`) | Gate daemon code (`#!/usr/bin/python3 -IB`) |
| `/usr/local/sbin/forebuilding-swap` | `root:root` | `0755` | P (`p_usr_local`) | Root model-swap wrapper (S12-R18) |
| `/usr/local/libexec/forebuilding/check-egress.sh` | `root:root` | `0755` | P (`p_usr_local`) | Fail-closed `ExecStartPre=+` egress check |
| `/etc/gstories/forebuilding/config.json` | `root:forebuilding` | `0640` | P (`p_gstories`) | Backends, concurrency, limits (no secrets) |
| `/etc/gstories/forebuilding/channels.json` | `root:forebuilding` | `0640` | P (`p_gstories`) | Per-instance channel ports, UIDs, `token_sha256`, `max_tokens_cap` |
| `/etc/nftables/egress.forebuilding.nft` | `root:root` | `0644` | P (`p_egress_files`) | Persisted `forebuilding_channels` nft elements |
| `/etc/gstories/secrets/llm_chat.key` | `root:root` | `0600` | P (`p_perms`) | Chat backend key (`LoadCredential=` to `llm-chat@` and `forebuilding` only) |
| `/etc/gstories/secrets/llm_embed.key` | `root:root` | `0600` | P (`p_perms`) | Embed backend key (`LoadCredential=` to `llm-embed`, plus `forebuilding` in F4) |
| `/etc/gstories/secrets/fb_household.key` | `root:root` | `0600` | P (`p_perms`) | Household `spm` gate credential (`LoadCredential=` to `spm-proxy`) |
| `/etc/tmpfiles.d/forebuilding.conf` | `root:root` | `0644` | P (`p_units`) | Creates `/var/lib/forebuilding` (`2750 forebuilding:gsmon`) and `/run/forebuilding` (`0750 forebuilding:root`) |
| `/var/lib/forebuilding/` | `forebuilding:gsmon` | `2750` | — | Setgid runtime state dir (`counters.json` inherits `gsmon` group) |
| `/var/lib/forebuilding/counters.json` | `forebuilding:gsmon` | `0640` | — | Atomic per-key token counters + `cred_mismatch_total` (`fchmod 0640`) |
| `/var/lib/forebuilding/events.jsonl` | `forebuilding:gsmon` | `0600` | — | Enumerated call & security event log (inherits `gsmon` group from setgid dir; `fchmod 0600` keeps it unreadable to `gsmon`; rotated, 30-day retention per S11) |
| `/run/forebuilding/admin.sock` | `forebuilding:root` | `0660` | — | Root-only control socket (`SO_PEERCRED uid == 0`) |
| `/run/forebuilding/drain` | `forebuilding:forebuilding` | `0600` | — | Boot-scoped drain marker (written on `drain`; persists across restarts until a successful `reopen` `/health` pass) |

### 5.2 Configuration Schemas

**`/etc/gstories/forebuilding/config.json`:**
```json
{
  "version": 1,
  "backends": {
    "chat": {
      "host": "127.0.0.1",
      "port": 8081,
      "model_alias": "gstories-chat",
      "context_window": 262144,
      "max_concurrency": 1,
      "credential_name": "llm_chat_key",
      "call_timeout_s": 120,
      "queue_wait_timeout_s": 90,
      "max_queue_per_key": 4,
      "max_queue_total": 16,
      "max_bg_calls_per_turn": 6,
      "max_bg_completion_tokens_per_turn": 4096,
      "bg_idle_reset_s": 300
    }
  },
  "http": {
    "head_timeout_s": 10,
    "body_timeout_s": 30,
    "max_body_bytes": 33554432,
    "max_buffered_body_bytes_total": 134217728,
    "max_conns_per_channel": 8,
    "max_conns_total": 64
  },
  "retention": {
    "counter_days": 7,
    "event_log_days": 30
  }
}
```
*(In F4, `"embed"` is added to `"backends"` with `port: 8082`, `model_alias: "Qwen3-Embedding-0.6B"`,
`max_concurrency: 1`, `credential_name: "llm_embed_key"`.)*

**`/etc/gstories/forebuilding/channels.json`:**
```json
{
  "version": 1,
  "channels": [
    {
      "instance_id": "household",
      "backend": "chat",
      "uid": 986,
      "port": 20000,
      "max_tokens_cap": 4096,
      "token_sha256": "<64-lowercase-hex>"
    }
  ]
}
```
*(Every `instance_id` matches `^(household|u_[a-z0-9]{8})$`. Plaintext credentials never appear in
`channels.json`.)*

### 5.3 Records & No-Content Guarantee (S11, S12-R12, R14)

- **`/var/lib/forebuilding/counters.json`** (atomically written on each completed call and every
  60 s; retention: current period + 7 days per S11 §3):
  - Per `instance_id`, per UTC date (`YYYY-MM-DD`): `interactive_calls`, `background_calls`,
    `prompt_tokens`, `completion_tokens`, `partial_usage_calls`, `busy_refusals`,
    `bg_limit_refusals`, `timeouts`, `backend_errors`.
  - Global: `cred_mismatch_total` (monotonic integer for watcher S12-R15 alerting).
  - Readable by `gsmon` (`0640`) and future S3 (`gatehouse-front` via group or read-only copy).
- **`/var/lib/forebuilding/events.jsonl`** (strictly enumerated fields only; **never** prompts,
  replies, headers, raw paths, tokens, or model error text):
  - `{"ts":"<UTC>","event":"call_done","instance_id":"u_a1b2c3d4","backend":"chat","call_class":"interactive","status":200,"queue_ms":12,"backend_ms":4320,"prompt_tokens":1840,"completion_tokens":312}`
  - `{"ts":"<UTC>","event":"channel_cred_mismatch","instance_id":"u_a1b2c3d4","port":20001}`
  - `{"ts":"<UTC>","event":"swap_drain","aborted":0,"elapsed_ms":1420}`
  - Rotated via `/etc/logrotate.d/gs-forebuilding` (`su forebuilding forebuilding`, 30 days max,
    in bucket P).

---

## 6. Systemd Unit, Hardening, and Inner Gatehouse Firewall (S12-R4, R16, R17, R20)

### 6.1 `forebuilding.service`

```ini
[Unit]
Description=Forebuilding model scheduler gate (S12)
Requires=egress-rules.service
After=egress-rules.service llm-chat@hauhau.service

[Service]
Type=notify
User=forebuilding
Group=forebuilding
ExecStartPre=+/usr/local/libexec/forebuilding/check-egress.sh
LoadCredential=llm_chat_key:/etc/gstories/secrets/llm_chat.key
ExecStart=/usr/bin/python3 -IB /usr/local/lib/forebuilding/server.py \
  --config /etc/gstories/forebuilding/config.json \
  --channels /etc/gstories/forebuilding/channels.json
Restart=on-failure
RestartSec=3
TimeoutStartSec=30
TimeoutStopSec=35

PrivateDevices=yes
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ReadWritePaths=/var/lib/forebuilding /run/forebuilding
ProtectHome=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictNamespaces=yes
LockPersonality=yes
RestrictSUIDSGID=yes
RestrictAddressFamilies=AF_INET AF_UNIX
CapabilityBoundingSet=
AmbientCapabilities=
MemoryMax=512M
TasksMax=64
UMask=0027

[Install]
WantedBy=multi-user.target
```
*(Directories `/var/lib/forebuilding` (`2750 forebuilding:gsmon`, setgid so `counters.json`
inherits group `gsmon`) and `/run/forebuilding` (`0750 forebuilding:root`) are managed by
`/etc/tmpfiles.d/forebuilding.conf` — NOT `StateDirectory=`/`RuntimeDirectory=`, which would reset
group ownership to `forebuilding:forebuilding`, matching `nobility/watcher/SPEC.md` W-R9. In F4,
add `LoadCredential=llm_embed_key:/etc/gstories/secrets/llm_embed.key` and `After=...
llm-embed.service`. `check-egress.sh` verifies `egress-rules.service` is active and that in live
`nft -nn list chain inet egress output`: (1) `meta skuid "forebuilding" counter ... drop` appears
before `oifname "lo" accept`; (2) the `@forebuilding_channels` accept and `20000-20199` drop rules
appear strictly **before** `meta skuid "spm"` (and before `meta skuid @bailey_uids` if present) and
before `oifname "lo" accept`; and (3) once F3 is active, the `:8081` inner gatehouse drop appears
before `oifname "lo" accept` — fail closed.)*

### 6.2 `egress.nft` Additions & Inner Gatehouse (S12-R4, R16, R17)

**Rebase anchor:** F1's `egress.nft.patch` targets `/etc/nftables/egress.nft` after G1 (and after
B1 if Bailey is already deployed). Its rules are inserted in `chain output`, section 2, at **one
exact position: immediately above `meta skuid "spm"`'s accept rule** (which sits above both the
`spm` block and Bailey's `@bailey_uids` block, and ahead of `oifname "lo" accept`).

1. **Inside `table inet egress` (added in F1):**
   ```nft
   # Filled dynamically by root/inst and persisted in /etc/nftables/egress.forebuilding.nft.
   set forebuilding_channels { type uid . inet_service; }
   ```
2. **In `chain output`, section 2 — immediately above `meta skuid "spm"`:**
   - **F1 (gate live, direct `:8081` still open for rollback):**
     ```nft
     # Forebuilding gate: may reach only the chat backend (:8081; :8082 added in F4).
     meta skuid "forebuilding" ip daddr 127.0.0.1 tcp dport 8081 accept
     meta skuid "forebuilding" counter drop

     # Per-instance forebuilding channels (UID-bound loopback ports 20000-20199).
     # Placed strictly above both `spm` and `@bailey_uids` so each account reaches only its own channel.
     ip daddr 127.0.0.1 meta skuid . tcp dport @forebuilding_channels accept
     ip daddr 127.0.0.1 tcp dport 20000-20199 counter drop
     ip6 daddr ::1 tcp dport 20000-20199 counter drop
     ```
     *(Because this block precedes both `spm` and `@bailey_uids`, `spm` (uid 986) reaches `:20000`,
     each `bu-<8>` reaches only its own `20000+N`, and no account—including `spm`, other `bu-*`,
     `st`, `stfront`, `gh-*`, or `root`—can reach any other instance's channel port.)*
   - **F3 (inner gatehouse lockdown for chat `:8081`):**
     - Remove `8081` from `spm`'s accept rule and from `@bailey_uids`'s accept rule.
     - Add directly after `meta skuid "forebuilding" counter drop` (and before `oifname "lo" accept`):
       ```nft
       # Inner gatehouse (S12-R16): only forebuilding may connect to chat backend :8081.
       ip daddr 127.0.0.1 tcp dport 8081 meta skuid != "forebuilding" counter drop
       ip6 daddr ::1 tcp dport 8081 meta skuid != "forebuilding" counter drop
       ```
       *(Blocks `spm`, every `bu-*`, `st`, `stfront`, `gh-*`, `amdserveradmin`, and `root` from
       reaching `:8081` directly, matching S12-C10.)*
   - **F4 (embeddings behind gate):**
     - Expand `forebuilding`'s accept rule to `tcp dport { 8081, 8082 }`.
     - Remove `8082` from `spm` and `@bailey_uids`.
     - Expand inner gatehouse drop to `tcp dport { 8081, 8082 } meta skuid != "forebuilding"`.
3. **At the bottom of `egress.nft` (after closing `}` of `table inet egress`):**
   ```nft
   include "/etc/nftables/egress.forebuilding.nft"
   ```
   *(Persisted `add element inet egress forebuilding_channels { <uid> . <port> }` lines; valid when
   empty; rewritten via the exact same pre/post `nft -c -f` + `.prev` backup pattern as
   `egress.bailey.nft`.)*

---

## 7. Bailey `inst` Integration Hook (F2, S12-R3, R17)

When F2 integrates Bailey's `/usr/local/sbin/inst` with the forebuilding:
- **`inst create <u_id>`:**
  1. Allocates `p_fb_chat = 20000 + slot` (and `p_fb_embed = 20100 + slot` in F4).
  2. Generates a fresh 32-byte random hex token; pipes plaintext ONLY into `bu-<8>`'s Podman secret
     `backend_key` (never `/etc/gstories/secrets/llm_chat.key`!).
  3. Writes `{instance_id: u_id, backend: "chat", uid: uid, port: p_fb_chat, max_tokens_cap: 1024,
     token_sha256: sha256(token)}` into `/etc/gstories/forebuilding/channels.json` atomically.
  4. Adds `uid . p_fb_chat` to `forebuilding_channels` (live `nft add element` + safe rewrite of
     `/etc/nftables/egress.forebuilding.nft`).
  5. Calls `{"cmd": "reload_channels"}` on `/run/forebuilding/admin.sock` (fails `create` and rolls
     back on error).
  6. Renders `bailey.pod` with `-T,<p_fb_chat>` (replacing `-T,8081`) and `bailey-proxy.container`
     with `BACKEND_LLM_URL=http://127.0.0.1:<p_fb_chat>/v1`.
- **`inst delete <u_id>`:**
  1. Removes `u_id` from `/etc/gstories/forebuilding/channels.json` and calls `reload_channels`
     (immediately revoking the credential and closing the channel listener; S12-R3).
  2. Removes `uid . p_fb_chat` from `forebuilding_channels` (live `nft delete element` + safe
     rewrite of `egress.forebuilding.nft`).
  3. Destroys `bu-<8>`'s Podman secrets and home as today.
- **`inst migrate <u_id>` / `inst migrate --all` (for pre-F2 Bailey instances):**
  1. Allocates `p_fb_chat = 20000 + slot` for each existing pre-F2 `bu-<8>` instance.
  2. Generates a fresh 32-byte random hex token, writes `token_sha256` into `channels.json`, adds
     `uid . p_fb_chat` to `forebuilding_channels` + `egress.forebuilding.nft`, and calls
     `reload_channels`.
  3. Stops `bailey-proxy.service` and `bailey.pod`, replaces `bu-<8>`'s Podman secret `backend_key`
     with the new gate token, re-renders `bailey.pod` (`-T,<p_fb_chat>`) and `bailey-proxy.container`
     (`BACKEND_LLM_URL=http://127.0.0.1:<p_fb_chat>/v1`), reloads user systemd, restarts the pod,
     and verifies chat health (per-instance rollback restores `-T,8081` + `llm_chat.key` while F3
     has not yet locked `:8081`).
- **`inst check`:** Verifies `channels.json`, `egress.forebuilding.nft`, and live
  `forebuilding_channels` nft set match `/etc/bailey/instances.json`.

---

## 8. Requirement & Check Traceability Matrix (S12 0.2)

| Req | Spec Section | Check | Verification Mode |
|---|---|---|---|
| S12-R1 | §1.2, §6.2 | S12-C1 | Deploy check (F3/F4): connect from `spm`, `bu-*`, `root` to `8081`/`8082` fails; `forebuilding` outbound to anything else fails. |
| S12-R2 | §1.2, §3.2 | S12-C2 | Stub test (F1) + deploy check (F2): channel A with B's cred refused `401`; body claiming B counted to A. |
| S12-R3 | §5.1, §7 | S12-C2 | Stub test (F1) + deploy check (F2): distinct per-instance creds, destroyed on `inst delete`, backend keys unreadable to instances. |
| S12-R4 | §6.1, §6.2 | S12-C1 | Deploy check (F1/F3): `forebuilding` reaches only `8081` (and `8082` in F4); internet/LAN/other loopback dropped. |
| S12-R5 | §1.3 | S12-C3 | Stub test (F1): 1 key saturates with 0 added delay; 4 busy keys stay within fairness bound; interactive preempts queued background. |
| S12-R6 | §1.3, §5.3 | S12-C4 | Stub test (F1): background + interactive tokens sum accurately and match stub backend totals. |
| S12-R7 | §1.4, §3.4 | S12-C5 | Stub test (F1): >4 per-key or >16 total gets `429 busy` + `Retry-After`. |
| S12-R8 | §1.4, §3.3 | S12-C5 | Stub test (F1): slow call aborted at `call_timeout_s`; oversized `max_tokens` clamped and stream cut at cap. |
| S12-R9 | §1.3, §1.4 | S12-C6 | Stub test (F1) + PLAN F2b: enforced and verified in F1 tests via `X-SPM-Call-Class: background` (cut off at 6 calls / 4096 tokens while other keys keep being served); production effect for SPM background workers activates when SPM emits the header (PLAN F2b). |
| S12-R10 | §3.3 | S12-C7 | Stub test (F1): request naming wrong model forwarded as configured `gstories-chat`. |
| S12-R11 | §3.3, §3.4 | S12-C7 | Stub test (F1): stopped backend returns `502` promptly with generic body and zero retries. |
| S12-R12 | §5.3 | S12-C4 | Stub test (F1): `counters.json` tracks per-key tokens with zero content. |
| S12-R13 | §2 | S12-C8 | Stub test (F1) + deploy check (F1): missing/bad config or channels refuses startup / all calls. |
| S12-R14 | §5.3 | S12-C9 | Stub test (F1) + deploy check (F1): canary phrase absent from `events.jsonl`, `counters.json`, and `journalctl`. |
| S12-R15 | §3.2, §1.6 | S12-C2 | Stub test (F1) + deploy check (F1): credential mismatch returns `401`, logs `channel_cred_mismatch` (no token), increments `cred_mismatch_total`. |
| S12-R16 | §6.2, §1.5 | S12-C10 | Deploy check (F3/F4): `spm`, `bu-*`, `root` blocked from `8081` (`8082` in F4) and counted by nft; `llm_*.key` unreadable. |
| S12-R17 | §1.2, §6.2 | S12-C11 | Deploy check (F2): `bu-A` blocked from `bu-B`'s port by nft; calls on A's port always counted to A. |
| S12-R18 | §4 | S12-C12 | Stub test (F1) + deploy check (F1/F3): `forebuilding-swap` drains within 30 s, new calls get `503 wait`, resumes after `/health`; no call hits half-loaded backend. |
| S12-R19 | §1.4, §2 | S12-C13 | Stub test (F1): under concurrent flood, stub backend observes max active concurrency `<= N` (1). |
| S12-R20 | §1.6, §6.1 | Deploy + Contract v1.1 | `systemd-analyze security`, no `sudo`, bucket P hashes, watcher/steward Contract v1.1 checks. |

