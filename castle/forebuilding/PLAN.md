# Forebuilding Build Plan (S12: Model Scheduler Gate & Inner Gatehouse)

Version 0.3 (draft), 2026-12-30 (incorporates all Hermes Round 1 findings `B1, S1–S5, N1–N5` and Round 2 Notes 1–3). Small, independently reviewed increments implementing
`castle/forebuilding/SPEC.md` (v0.3). Every increment follows Plan D (D6): built on a dedicated
branch on aiserver, reviewed in the build-chat loop (Hermes early rounds + Claude final round for
root/network/firewall/secret changes), inspected by Royalty, and deployed onto AMDServer by the
**royal chat** in an owner-approved quiet window (as for G1 and W1).

---

## 1. Increment Order & Rationale

Reordered slightly from `HANDOFF.md`'s initial draft (`F2` and `F3` swapped) so that if Bailey
instances are already active on AMDServer, they migrate to forebuilding channels **before** the
inner gatehouse closes direct access to `:8081`. *(If zero Bailey instances exist yet on AMDServer
when F1 completes, F3 may run before F2 with no risk.)*

| # | Increment | Where | Deployed by | Prerequisite |
|---|---|---|---|---|
| **F0** | Owner decisions & Contract v1.1 sign-off: build-vs-adopt, channel kind (Option b), limits, and routing Contract v1.1 (`"forebuilding"` in watcher/steward) | Repo / cells | Royal chat + Owner | This spec & plan reviewed |
| **F1** | Gate daemon + `forebuilding-swap` + unit + stub test suite (`S12-C2..C9, C12, C13`) + `egress.nft` channel rules + household v0.1 `spm` moved behind gate `:20000` (direct `:8081` still open for instant rollback) | aiserver (build + stub tests) → AMDServer (deploy) | Royal chat (owner window) | F0 owner go |
| **F2** | Bailey `inst` integration: per-instance channels (`20001–20099`), per-instance credentials (hashed in `channels.json`), dynamic `forebuilding_channels` nft updates, `reload_channels` hook, and `inst migrate` for pre-F2 instances (`S12-C2, C11`) | aiserver → AMDServer | Royal chat (owner window) | F1 live; Bailey B1 live |
| **F2b** | *(Out-of-repo SPM follow-up)* ~10-line reviewed change in `../SillyTavern/SovereignPersistanceMesh` (`ScheduledLLMClient.generate_stream()`) to send `X-SPM-Call-Class: interactive \| background`, staged as a pinned SPM revision so S12-R9 activates in production for real SPM background jobs | SPM repo → aiserver → AMDServer | Royal chat (owner window) | F1 live |
| **F3** | Inner gatehouse (chat `:8081`): remove `:8081` from `spm` and `bailey_uids`, enforce `meta skuid != "forebuilding"` drop on `:8081`, rotate `/etc/gstories/secrets/llm_chat.key` (`S12-C1, C10`) | AMDServer | Royal chat (owner window) | F1 live; all active Bailey instances on F2 (or 0 Bailey instances) |
| **F4** | Embeddings behind the gate (`:8082`): add `embed` backend + `20100–20199` channels, move household `spm` and Bailey `inst` embeddings behind gate, lock down `:8082` in inner gatehouse, rotate `llm_embed.key` (`S12-C1, C10, S1-C16`) | aiserver → AMDServer | Royal chat (owner window) | F3 live |
| **F5** | Records & nobility wiring: expression record, `amdserver/AGENT.md`, H2 bucket P baseline refresh, watcher/steward Contract v1.1 activation (`"forebuilding"` in `required_units` and steward allowlist) | Repo / aiserver / AMDServer | Royal chat + Owner (Interface 3/4) | F1 (initial), updated after F3 & F4 |

**Standard deploy-window discipline (applies to every AMDServer increment F1, F2, F3, F4):**
1. Whenever the watcher cell is active, open an **Interface 4 change-window hold** (`reason:
   "deploy"`) before editing any bucket-P file (`egress.nft`, units, `/usr/local/*`, `inst`).
2. After any full `systemctl restart egress-rules.service` (F1, F3, F4), restart dependent stack
   units, start `user@<uid>.service` **only** for rows with `state == "active"` in
   `/etc/bailey/instances.json` (never reviving `stopped` instances; Bailey `BUILD_SPEC.md` §4),
   and run `systemctl try-restart gatehouse-front.service`.
3. Before releasing the Interface 4 hold, run an **Interface 3 baseline refresh** so bucket-P
   changes never latch `front_door = "close"`.

---

## 2. Increment Details, Checks, and Rollback

### F1: Gate Daemon, Swap Wrapper, and Household Migration

**Deliverables (built & tested on aiserver, staged to AMDServer):**
- `/usr/local/lib/forebuilding/server.py` (and small stdlib modules: HTTP framing, scheduler,
  counters, admin socket, stdlib `sd_notify("READY=1")` over `$NOTIFY_SOCKET`, boot-scoped
  `/run/forebuilding/drain` persistence, startup `/health` gate).
- `/usr/local/sbin/forebuilding-swap` (root-only swap wrapper calling `drain` → `llm-switch.sh` →
  `reopen`).
- `/usr/local/libexec/forebuilding/check-egress.sh` (fail-closed `ExecStartPre=+` check asserting
  exact rule order ahead of `meta skuid "spm"`, `@bailey_uids`, and `oifname "lo" accept`).
- `/etc/systemd/system/forebuilding.service`, `/etc/tmpfiles.d/forebuilding.conf`
  (`d /var/lib/forebuilding 2750 forebuilding gsmon -` and `d /run/forebuilding 0750 forebuilding
  root -`), `/etc/logrotate.d/gs-forebuilding`.
- `/etc/gstories/forebuilding/config.json` and `channels.json` (household channel `20000`,
  `max_tokens_cap=4096`).
- `/etc/gstories/secrets/fb_household.key` (generated on AMDServer, `root:root 0600`).
- Patch to `/etc/nftables/egress.nft` adding `forebuilding_channels` set, `forebuilding` egress
  rule (`127.0.0.1:8081` only), and `@forebuilding_channels` accept+drop rules, plus
  `/etc/nftables/egress.forebuilding.nft` (keeping `:8081` open for `spm` during F1).
- Update `/etc/gstories/spm.env` (`BACKEND_LLM_URL=http://127.0.0.1:20000/v1`) and
  `spm-proxy.service` (`LoadCredential=llm_chat_key:/etc/gstories/secrets/fb_household.key`,
  `After=forebuilding.service`).
- Offline test suite (`castle/forebuilding/tests/test_forebuilding.py`) running on aiserver against
  an in-process stub OpenAI/llama.cpp HTTP server.

**Checks:**
- *On aiserver (automated, stdlib `unittest`, stub backend):*
  - `S12-C2`: channel A with B's credential returns `401`, logs `channel_cred_mismatch` (no token),
    increments `cred_mismatch_total`; body claiming B is counted to A.
  - `S12-C3`: 1 key saturates stub backend with 0 added delay; 4 concurrent keys stay within ±15%
    token share; `interactive` dispatches ahead of queued `background`.
  - `S12-C4`: `background` + `interactive` token totals in `counters.json` match stub backend totals.
  - `S12-C5`: >4 per-key or >16 total requests get `429 busy` + `Retry-After`; slow stub call
    aborted at `call_timeout_s`; `max_tokens` clamped and runaway stream aborted at cap.
  - `S12-C6`: `background` loop cut off at 6 calls / 4096 tokens while other keys keep being served;
    resets after an `interactive` turn completes.
  - `S12-C7`: wrong model name rewritten to `gstories-chat`; stopped stub backend returns generic
    `502` promptly with 0 retries.
  - `S12-C8`: missing/malformed `config.json` or `channels.json` causes fail-closed startup exit.
  - `S12-C9`: unique canary phrase sent in prompt and reply is absent from `events.jsonl` and
    `counters.json`.
  - `S12-C12`: `drain` persists `/run/forebuilding/drain`, rejects queued/new calls with `503 wait,
    retry at <UTC>`, waits/aborts in-flight call at timeout, stays `draining` across a simulated
    daemon restart while `/run/forebuilding/drain` exists, and `reopen` waits for `/health` before
    unlinking the marker and admitting new calls.
  - `S12-C13`: concurrent flood never exceeds `max_concurrency=1` active call on stub backend.
  - Framing, `sd_notify`, and cancel tests (mirroring `test_stfront.py`): `Transfer-Encoding`,
    duplicate `Content-Length`, oversized body, `Expect`, bad path, excess connections closed
    immediately on accept, non-root `SO_PEERCRED` on `admin.sock` refused, `READY=1` datagram sent
    to mock `NOTIFY_SOCKET`, client disconnect cancels queued and dispatched calls.
- *On AMDServer (deploy window, with Interface 4 change-window hold if watcher is active):*
  - Deploy `egress.nft` with `nft -c -f` and 5-minute dead-man's switch (G1/H1 pattern).
  - `systemd-analyze security forebuilding.service` recorded (target <= 4.5 OK); verify
    `forebuilding` fails to start when `egress-rules.service` is stopped (`S12-C8`).
  - As `forebuilding`: connect to `127.0.0.1:8081` succeeds; connect to `127.0.0.1:8082`, LAN,
    tailnet, and `1.1.1.1:443` fails (`S12-C1` gate half).
  - Household SillyTavern streams a chat turn end-to-end through `stfront -> st -> spm-proxy ->
    forebuilding:20000 -> llm-chat:8081`; `counters.json` increments; canary phrase absent from
    `events.jsonl` and `journalctl -u forebuilding` (`S12-C9`).
  - Run `sudo /usr/local/sbin/forebuilding-swap hauhau` while a test call is in flight: call
    finishes/aborts within 30 s, concurrent probe gets `503 draining`, and chat resumes after
    `/health` (`S12-C12`).

**Rollback (F1):**
1. Revert `/etc/gstories/spm.env` (`BACKEND_LLM_URL=http://127.0.0.1:8081/v1`) and
   `spm-proxy.service` (`LoadCredential=llm_chat_key:/etc/gstories/secrets/llm_chat.key`),
   `systemctl daemon-reload && systemctl restart spm-proxy.service` (~2 s, household back online).
2. `systemctl disable --now forebuilding.service`.
3. Optionally restore pre-F1 `egress.nft` (or leave empty `forebuilding_channels` set).

---

### F2: Bailey `inst` Per-Instance Channels & Credentials

**Deliverables:**
- Reviewed diff to `castle/bailey/b1/inst` (and its offline unit tests):
  - `create`: allocates `p_fb_chat = 20000 + slot`, creates fresh random `backend_key` secret
    (never reading `/etc/gstories/secrets/llm_chat.key`), writes `token_sha256` into
    `/etc/gstories/forebuilding/channels.json`, updates `forebuilding_channels` nft set +
    `egress.forebuilding.nft`, calls `reload_channels` over `admin.sock`, renders `bailey.pod` with
    `-T,<p_fb_chat>` and `bailey-proxy.container` with `BACKEND_LLM_URL=http://127.0.0.1:<p_fb_chat>/v1`.
  - `delete`: removes channel from `channels.json` + calls `reload_channels`, removes nft element,
    destroys secrets.
  - `migrate <u_id>` / `migrate --all`: migrates any pre-F2 Bailey instance from direct `:8081` +
    shared `llm_chat.key` copy to its dedicated `p_fb_chat` channel and fresh `backend_key` secret
    (stops pod, replaces Podman secret, re-renders `bailey.pod` and `bailey-proxy.container`,
    updates `channels.json` + `forebuilding_channels` + `reload_channels`, restarts pod, verifies
    chat health).
  - `check`: verifies `channels.json`, `egress.forebuilding.nft`, and live nft set consistency.

**Checks:**
- *On aiserver:* `inst` offline test suite verifies `create`/`delete`/`migrate`/`check` channel
  lifecycle, rollback on `reload_channels` failure, and zero plaintext tokens in `channels.json`.
- *On AMDServer (with two Bailey instances A and B):*
  - Both A and B stream chats through their own channels (`20001`, `20002`); `counters.json`
    attributes tokens separately (`S12-C2`, `S12-C4`).
  - From inside `bu-A`'s `bailey-proxy` (and as `bu-A` on host): TCP connect to `127.0.0.1:20002`
    is dropped by `egress.nft` and counted (`S12-C11`).
  - From inside `bu-A`'s `bailey-st` (no credential): request to `127.0.0.1:20001` returns `401`
    and increments `cred_mismatch_total` (`S12-C2`, `S12-R15`).
  - `inst delete <B>` immediately causes `20002` to stop listening and removes `uid_B . 20002` from
    live `forebuilding_channels` (`S12-C2`).

**Rollback (F2):** Revert `inst`, restore `bailey.pod` `-T,8081` + `llm_chat.key` for any migrated
test instances (while F3 has not yet locked `:8081`).

---

### F2b: SPM `X-SPM-Call-Class` Header (Out-of-Repo Follow-Up for Production S12-R9)

**Deliverables (in `../SillyTavern/SovereignPersistanceMesh`, reviewed separately):**
- Update `proxy/core/llm_scheduler.py` (`ScheduledLLMClient.generate_stream()`) and
  `LemonadeLLMClient.generate_stream()` (~10 lines) to send `X-SPM-Call-Class: background` for
  `job_kind in {"gm", "lore", "utility", "mind", "sleep", "batch"}` and `interactive` otherwise.
- Pin the new SPM revision and deploy to household `spm` and Bailey's `localhost/bailey-spm` image.

**Checks:** Live SPM chat turn followed by post-turn memory/world updates shows `interactive_calls`
and `background_calls` counted separately in `counters.json`; forced background loop trips
`bg_turn_limit` while interactive turns continue unaffected (`S12-C6` in production).

**Rollback (F2b):** Revert to SPM `v0.6.0` (gate treats missing header as `interactive`, so no
breakage).

---

### F3: Inner Gatehouse (Chat `:8081` Firewall & Key Lockdown)

**Precondition:** Household `spm` (F1) and all active Bailey instances (F2, if any) are verified
routing chat through `forebuilding`.

**Deliverables:**
- `egress.nft` update: remove `8081` from `spm` and `@bailey_uids`; add global
  `ip daddr 127.0.0.1 tcp dport 8081 meta skuid != "forebuilding" counter drop` (and IPv6 `::1`
  equivalent) ahead of `oifname "lo" accept`.
- Rotate `/etc/gstories/secrets/llm_chat.key` (`root:root 0600`), restart `llm-chat@*.service` and
  `forebuilding.service`.

**Checks (AMDServer, deploy window with dead-man's switch):**
- `S12-C1`, `S12-C10`: TCP connect to `127.0.0.1:8081` fails and increments nft drop counters as
  `spm`, every active `bu-*`, `st`, `stfront`, `amdserveradmin`, and `root`; succeeds ONLY as
  `forebuilding`.
- `/etc/gstories/secrets/llm_chat.key` is `root:root 0600` (unreadable to `spm`, `bu-*`, `st`,
  `gsmon`).
- Household SillyTavern and Bailey test instance(s) chat end-to-end; `forebuilding-swap hauhau`
  succeeds (proving `reopen` `/health` check works under F3 without root connecting to `:8081`).

**Rollback (F3):** Restore pre-F3 `egress.nft` via dead-man's switch or `systemctl restart
egress-rules` (with `spm` / `bailey_uids` re-allowed on `:8081` if needed).

---

### F4: Embeddings Behind the Gate (`:8082`)

**Deliverables:**
- Enable `embed` backend (`127.0.0.1:8082`, `max_concurrency: 1`, `LoadCredential=llm_embed_key`)
  in `forebuilding.service` and `config.json`.
- Add channel `20100` for household `spm` (`/etc/gstories/secrets/fb_household_embed.key`) and
  `20100 + slot` in Bailey `inst` (`-T,<p_fb_embed>`, fresh `embedding_key` Podman secret).
- Update `egress.nft`: allow `forebuilding` to `8082`; remove `8082` from `spm` and `@bailey_uids`;
  extend inner gatehouse drop to `{ 8081, 8082 }`; rotate `/etc/gstories/secrets/llm_embed.key`.

**Checks:**
- `S12-C1`, `S12-C10` extended to `8082` and `llm_embed.key`.
- `S1-C16`: after a chat turn on both household `spm` and a Bailey instance, stored memories are
  embedded (`embedded_rows == total_rows`, dim 1024, no silent text fallback); wrong embedding
  credential fails startup probe and increments `cred_mismatch_total`.

**Rollback (F4):** Point `EMBEDDING_URL` back to `127.0.0.1:8082/v1` + `llm_embed.key` and restore
pre-F4 `egress.nft`.

---

### F5: Records, Bucket P, and Nobility Cell Wiring

**Deliverables:**
- Expression record in `castle/forebuilding/expression_record.md` (following
  `docs/specs/templates/expression_record.md`).
- Update `amdserver/AGENT.md` (and live copy) with `forebuilding` account, ports `20000–20199`,
  unit, and `forebuilding-swap`.
- Contract v1.1 deployed in order (Contract §4.2): aiserver watcher validator first, then AMDServer
  `gsmon-status` / `gsmon-hash` (bucket P + `forebuilding` unit/drops), then steward `gs-svc`
  allowlist, then owner Interface 3 baseline refresh.

**Checks:**
- Watcher pull accepts `status.json` with `"forebuilding": "active"`; stopping `forebuilding`
  triggers a single steward restart (and respects 24 h cooldown).
- Simulated credential mismatch (`401` on `20000`) raises `fb_cred_mismatch` ntfy alert on phone.
- Full cold reboot: `egress-rules`, `forebuilding`, `llm-chat@*`, `llm-embed`, `spm-proxy`, and
  active Bailey instances all come up cleanly and pass `S12-C1..C13`.

---

## 3. Cross-Family Review Gate (Plan D, D6)

- **Spec & plan (this branch):** Hermes review rounds (`docs/audits/forebuilding_spec_r<N>_hermes.md`),
  up to 5 rounds until clean LGTM, then Royalty inspection and owner go.
- **Code & firewall increments (F1–F4):** Hermes for early code rounds; **`claude-goldfish`**
  (cross-family, applying `docs/reviewers/security-architect.md`) for the **final round** of every
  increment touching root scripts (`forebuilding-swap`, `check-egress.sh`, `inst`), `egress.nft`,
  or secrets (`AGENTS.md`).

