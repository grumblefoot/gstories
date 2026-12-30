# Bailey Step G3 Build Spec: SPM Keys, Basic Users, and Port 8445

DRAFT 0.2, 2026-12-30. Text-only build specification refining `docs/plans/drafts/14_plan_E7b_G3_spm_keys.md` (draft 0.1) against `castle/bailey/BUILD_SPEC.md` (draft 0.6), `castle/bailey/b1/` (merged B1/B1.1), `gatehouse/src/gatehouse/front_server.py`, `gatehouse/src/gatehouse/front_main.py`, and `docs/specs/S12_model_scheduler.md` (v0.2). Addresses all Round 1 Hermes findings (`docs/audits/g3_g4_spec_r1_hermes.md`). No scripts built yet; awaits Round 2 Hermes LGTM, Royal inspection, and owner answers to Q9–Q10.

---

## 1. Goal & Gatehouse Confirmation (Settles G3 §6 Item 1)

Every user can chat from an external client using a Gatehouse-issued SPM key on HTTPS port `8445` against **their own per-user SPM instance**:
- **`basic` users:** Postgres + SPM engine + SPM proxy + `bailey-relay` only (no SillyTavern, no `p_st`, no `8444` route).
- **`privileged` users:** Full B1 instance (SillyTavern + SPM), keeping `8444` and adding `8445` to the same SPM instance.

### Verified against Gatehouse source: **zero `front` code changes required**

Direct inspection of `gatehouse/src/gatehouse/front_server.py` and `gatehouse/src/gatehouse/front_main.py` confirms `front` already supports G3 and `basic` users out of the box:
1. **Independent upstream maps (`front_server.py:238-251`, `front_main.py:174-175`):** `user_upstreams` (port `8444`) and `spm_upstreams` (port `8445`) are validated and stored independently. A `basic` user can appear in `spm_upstreams` with no entry in `user_upstreams`. `FrontConfig.__post_init__` (`front_server.py:249-251`) enforces uniqueness of `(address, port)` across both maps combined, which Bailey's disjoint `18001–18099` (`p_st`) and `19001–19099` (`p_sp`) ranges satisfy by construction.
2. **Port `8444` refuses `basic` users (`front_server.py:1000-1019`):** `_proxied_port` first checks `self._has_service(exchange.whitelist, user_id)` (returning `no_service` when `sillytavern` is absent from the user's whitelist entry), and if no `user_upstreams` entry exists, returns `unavailable` (`service_down`).
3. **Port `8445` routes keyed API calls (`front_server.py:127-138, 372-375, 1031-1066`):**
   - Allows only `POST /v1/chat/completions` (`chat_completions`) and `GET /v1/models` (`models`).
   - Verifies the key in constant time, checks `has_keyed_service` (`kind == "keyed_api"`), enforces one in-flight `chat_slot` per key (`models` does not consume the slot), strips all cookies and injects `X-SPM-User: <user_id>`, sets `watch_client=True` to cancel promptly on client disconnect, and forwards to `spm_upstreams[user_id]`.
4. **Firewall already ready (`castle/bailey/b1/egress.nft.patch`):**
   - The loopback port wall `ip daddr 127.0.0.1 tcp dport { 18001-18099, 19001-19099 } meta skuid != "gh-front" counter drop` is already in place from B1.
   - `gh-front` can connect only to ports present in `@front_ports`. Adding `p_sp` (`19000 + slot`) to `@front_ports` opens the exact per-user SPM port to `gh-front` and no other account.

---

## 2. Changes to `inst` and Host Config

### 2.1 Instance modes (`--mode basic | privileged`)

- `inst create [--mode privileged|basic] <u_id>`:
  - Default mode is `privileged` (today's B1 full instance).
  - `--mode basic` creates Postgres, engine, proxy, and relay only (`p_st: null`, no `bailey-st.container`, no `8444` route, no `PublishPort=...:8001`).
  - Existing B1 flag `--spm-only` is retained as a backward-compatible alias for `--mode basic`.
  - Schema normalization in `instances.json`: accept legacy `"full"` / `"spm-only"` on read, write `"privileged"` / `"basic"` on new writes (preserving `slot`, `uid`, `p_st`, `p_sp`, `state`, `created_at`).
- `MAX_INSTANCES = 4` and `SPM_MAX_TOKENS_CAP = 1024` remain single constants (see Q10 for household cap).

### 2.2 Publishing `p_sp` atomically across all three layers

For every instance (`privileged` and `basic`), `p_sp = 19000 + slot` is published consistently across:
1. **`bailey.pod`:** add `PublishPort=127.0.0.1:<p_sp>:5050` (bound to `bailey-relay`, which bridges `127.0.0.1:5050` inside the pod to `/run/bailey/proxy/proxy.sock` on `bailey-proxy`).
   - `bailey-relay` (`uds-relay.py`) already supports concurrent TCP connections up to `MAX_CONNS=32`, so SillyTavern (inside the pod) and `gh-front` (from host loopback via `p_sp`) share `bailey-relay` safely without modifying SPM `v0.6.0`.
   - On client disconnect or key revocation/expiry (when `front` cuts the connection within 1 minute), `uds-relay.py` immediately aborts the proxy UDS transport so GPU work stops.
2. **nftables `@front_ports` (live set + `/etc/nftables/egress.bailey.nft`):**
   - `render_egress_bailey(rows)` includes `p_sp` for every non-`deleting` row alongside `p_st` (for `privileged` non-`deleting` rows).
   - `inst create` adds both `p_st` (if `privileged`) and `p_sp` to live `front_ports` before rewriting `egress.bailey.nft` with `nft -c -f` pre- and post-rename validation.
   - `inst delete` removes both `p_st` (if present) and `p_sp` from live `front_ports` (using B1.1's rollback-aware `_nft_delete_if_present`) and omits both from `egress.bailey.nft` while keeping `uid` in `bailey_uids` until delete finishes.
3. **Gatehouse `/etc/gatehouse/front.json`:**
   - `update_front_upstreams` populates:
     - `user_upstreams`: `active` rows with `mode == "privileged"` and `p_st is not None`.
     - `spm_upstreams`: **all** `active` rows (`privileged` and `basic`) with `p_sp is not None` (`{"address": "127.0.0.1", "port": p_sp}`).
   - `stopped` and `deleting` rows appear in neither `user_upstreams` nor `spm_upstreams`.
   - Stability poll (`ActiveState`/`MainPID`/`NRestarts`) and recovery rules from B1/B1.1 apply unchanged (`restore_on_fail=True` on `create`/`start`, `restore_on_fail=False` on `stop`/`delete`).

### 2.3 `inst set-mode <u_id> <basic|privileged>` (Settles G3 §6 Item 2)

Changes an existing instance's mode in place **without losing Postgres, SPM, or SillyTavern data**.

**Preconditions & locking:**
- Acquires exclusive `/run/bailey-inst.lock` (same timeout and signal guards as `start`/`stop`/`delete`).
- Refuses unknown `<u_id>`, invalid mode, or rows in `creating`/`deleting` state.
- If the row is already in the requested mode **and** live state (`bailey-st.container` presence, `bailey.pod` `PublishPort`, `front_ports`, and `front.json`) already matches that mode, logs `set_mode_idempotent` and exits `0` without touching units or `front.json`. If the row's `mode` matches the target but live state drifted (e.g. from a mid-transition crash), `set-mode` is re-entrant and converges the remaining steps to completion.

**Transition A: `privileged -> basic`**
1. **Sever 8444 route first (fail-closed):**
   - Record `old_p_st = ST_PORT_BASE + slot`, update row (`mode = "basic"`, `p_st = None`), and persist `instances.json`.
   - Regenerate `front.json` (`user_upstreams` drops `u_id`; `spm_upstreams` keeps `u_id` if `active`) and restart `gatehouse-front.service` (`restore_on_fail=False` so a freed `p_st` is never re-exposed).
   - **Open session impact:** restarting `gatehouse-front.service` clears all users' in-memory sessions and terminates all in-flight `8444`/`8445` connections across the host (acceptable at ≤4-user household scale in a quiet window). Any subsequent `8444` request from the downgraded user is refused with `no_service` (once whitelist drops `sillytavern`) or `service_down`.
2. **Stop SillyTavern and unpublish `p_st` (preserve `bailey_st_data`):**
   - If `user@<uid>.service` is active: `systemctl --user --machine=bu-<8>@ stop bailey-st.service`.
   - Remove `~bu-<8>/.config/containers/systemd/bailey-st.container` (if present).
   - Re-render `~bu-<8>/.config/containers/systemd/bailey.pod` without `PublishPort=127.0.0.1:<old_p_st>:8001` (keeping `PublishPort=127.0.0.1:<p_sp>:5050`).
   - Run `systemctl --user --machine=bu-<8>@ daemon-reload`. If `state == "active"`, restart `bailey-pod.service` (and confirm `bailey-proxy`/`bailey-relay` are active; ~2–5 s brief interruption on `8445`, zero data loss).
   - **Do NOT delete `bailey_st_data` volume:** existing SillyTavern chats remain untouched on disk if the user is later promoted back to `privileged`.
3. **Remove `p_st` from firewall:**
   - Remove `<old_p_st>` from live `front_ports` via `_nft_delete_if_present` and rewrite `egress.bailey.nft` via `safe_rewrite_egress_bailey`.
4. **Failure handling & re-entrancy (fail-closed):**
   - Steps A1–A3 mirror `stop`/`delete` tolerance: if `front` reload fails in A1, `set-mode` records the error, keeps the reduced `front.json`, and **still** completes A2–A3 (stopping `bailey-st.service`, removing `PublishPort=...:8001`, and removing `old_p_st` from `front_ports`/`egress.bailey.nft`) before exiting non-zero.
   - If the process crashes mid-transition (e.g. after A1 persists `instances.json` but before A2/A3 finish), re-running `inst set-mode <u_id> basic` is safe and re-entrant, converging `front.json`, Quadlets, and `front_ports` to the `basic` target; `inst check` flags any drift (`front_upstreams_mismatch`, `extra_front_port`, `mode_quadlet_mismatch`) until converged.
5. **Update Gatehouse whitelist (operator/Royal chat step):** remove `sillytavern` from the user's entry in `/etc/gatehouse/whitelist.json` so `8444` returns `no_service` and the home page hides the SillyTavern link.

**Transition B: `basic -> privileged`**
1. Compute deterministic `new_p_st = ST_PORT_BASE + slot` (no slot renumbering; verify not in use by another row).
2. If `bailey_st_data` does not yet contain `default-user/settings.json`, run B1's Oneshot 2 (`node -e` seeding `settings.json` and checking `_errors`/`_css` `10002:10002` ownership; idempotent — never overwrites an existing `settings.json` if the user was previously `privileged`).
3. Add `new_p_st` to live `front_ports` and rewrite `egress.bailey.nft`.
4. Stage `bailey-st.container` and updated `bailey.pod` (with both `PublishPort=...:<new_p_st>:8001` and `PublishPort=...:<p_sp>:5050`).
5. If `state == "active"`: run `daemon-reload`, restart `bailey-pod.service`, and start `bailey-st.service`.
6. Update `instances.json` (`mode = "privileged"`, `p_st = new_p_st`) and regenerate `front.json` (`strict=True`, `restore_on_fail=True`; note that restarting `front` clears all users' in-memory sessions as in A1).
7. **Rollback on failure:** if any step fails before step 6 succeeds, restore `bailey.pod` (without `8001`), remove `bailey-st.container`, remove `new_p_st` from `front_ports`/`egress.bailey.nft`, restore `mode = "basic"` / `p_st = None` in `instances.json`, and exit non-zero.
8. **Update Gatehouse whitelist (operator/Royal chat step):** add `sillytavern` to the user's entry in `/etc/gatehouse/whitelist.json` so `8444` admits the promoted user and the home page shows the SillyTavern link.

### 2.4 `inst check` additions

`inst check [<u_id>]` additionally verifies:
1. `front.json` `spm_upstreams` exactly equals `{r["user_id"]: {"address": "127.0.0.1", "port": r["p_sp"]}}` for all `active` rows (reports `front_spm_upstreams_mismatch` on drift).
2. Live `front_ports` set and `egress.bailey.nft` contain `p_sp` for every non-`deleting` row and zero extra ports.
3. For each non-`deleting` row, `bailey.pod` contains `PublishPort=127.0.0.1:<p_sp>:5050`, and `bailey-st.container` exists iff `mode == "privileged"` (reports `mode_quadlet_mismatch:<u_id>` on drift).

### 2.5 G3 Deploy Script (`castle/bailey/g3/g3_enable_spm_ports.sh`)

Modeled on `b1_build.sh` (`apply | check | rollback`, run as root on AMDServer by the Royal chat after owner's go):
- **`apply`:**
  1. Verifies B1 is installed and `gatehouse-front.service` is active.
  2. Installs updated `/usr/local/sbin/inst` (root:root `0755`, `restorecon`).
  3. Migrates any existing B1 instances: re-renders `bailey.pod` to add `PublishPort=127.0.0.1:<p_sp>:5050`, adds each non-`deleting` `p_sp` to live `front_ports`, rewrites `egress.bailey.nft` (`nft -c -f` verified), reloads `bailey-pod.service` for `active` instances, regenerates `front.json` (`spm_upstreams` populated), and restarts `gatehouse-front.service` with stability poll.
  4. Opens TCP `8445` in the `tailnet` firewalld zone only (`firewall-cmd --zone=tailnet --add-port=8445/tcp --permanent && firewall-cmd --reload`), verifying `8445` is NOT open in `public` or any other zone.
- **`check`:** verifies `8445/tcp` is open only in `tailnet`, `gatehouse-front.service` is listening on `<tailnet-ip>:8445`, and `inst check` exits `0`.
- **`rollback`:** see §5.

---

## 3. Forebuilding F1/F2/F3 Relationship (Settles G3 §6 Item 3 -> Q9)

- **One user (owner) before Forebuilding F1:** Safe to deploy G3 for the owner's own instance before F1 lands because only one SPM calls `127.0.0.1:8081` (`--parallel 1`).
- **Second user's key vs. Forebuilding F1 (Owner Question Q9):** With two or more active keys, SPMs compete for the single chat slot. Recommended default: **wait for Forebuilding F1** (S12 fair scheduling) before issuing a second user's key; alternative: allow a named time-boxed trial under first-come-first-served (`SPM_MAX_TOKENS_CAP=1024`).
- **Forward compatibility with Forebuilding F2/F3 (S12-R16, S12-R17):** G3 does not alter how `bailey-proxy` reaches `8081`/`8082`. When Forebuilding F3 lands, `bailey.pod` replaces `pasta -T,8081,-T,8082` with the forebuilding per-instance channel and removes `backend_key`/`embedding_key` from `bailey-proxy`; G3's `p_sp`, `bailey-relay`, `front_ports`, and `spm_upstreams` stay unchanged.

---

## 4. Verification Checks

### Offline tests on `aiserver` (`castle/bailey/tests/test_g3.py`, scratch `BAILEY_TEST_ROOT`, refuses `euid == 0`)
1. `inst create --mode basic` and `--mode privileged`: correct Quadlet sets, `PublishPort` lines, `front_ports`, `egress.bailey.nft`, `user_upstreams`, and `spm_upstreams`.
2. `inst set-mode` both directions (`privileged -> basic` and `basic -> privileged`): preserves `bailey_st_data`, updates `front.json` and `front_ports`, restarts `gatehouse-front.service`, rolls back cleanly on failure, refuses `creating`/`deleting`.
3. `inst check` catches missing/extra `p_sp` in `front_ports`, `spm_upstreams` drift, and `mode_quadlet_mismatch`.
4. `g3_enable_spm_ports.sh apply | check | rollback` migrates a pre-G3 B1 instance cleanly and rolls back without losing data.

### Deploy-window checks on AMDServer (from `14_plan_E7b_G3_spm_keys.md` §4)
1. External client on another tailnet device chats via `https://<tailnet-host>:8445/v1/chat/completions` with the issued key (`GET /v1/models` succeeds too).
2. Replaced, revoked, and expired keys fail within 1 minute, cutting an in-progress streamed reply (verified by `uds-relay.py` aborting proxy UDS).
3. Stories and memories are unchanged after key replace, revoke-then-issue, and expiry-then-issue.
4. Privileged user's SillyTavern on `8444` keeps working throughout and sees the same SPM state.
5. Second concurrent `POST /v1/chat/completions` with the same key receives Gatehouse's `"busy"` (`key_in_use`) reply.
6. Key create, renew, and replace each require passkey confirmation on `8446`.
7. User B's key sending User A's `X-SPM-Chat-ID` reaches nothing of A's (separate SPM containers and Postgres volumes).
8. Basic user has no `user_upstreams` entry and no `sillytavern` whitelist service; `8444` refuses them.
9. `inst check` exits `0` with `p_sp`, `front_ports`, `egress.bailey.nft`, and `spm_upstreams` all consistent.

---

## 5. Rollback (`g3_enable_spm_ports.sh rollback`)

1. Close TCP `8445` in `firewalld` (`tailnet` zone) and reload `firewalld`.
2. Rewrite `/etc/gatehouse/front.json` with `spm_upstreams: {}` and restart `gatehouse-front.service` (stability-polled).
3. Remove all `p_sp` entries from live `front_ports` and rewrite `/etc/nftables/egress.bailey.nft` (keeping `bailey_uids` and `privileged` `p_st` intact).
4. Re-render each instance's `bailey.pod` without `PublishPort=...:5050` and reload active pods.
5. All instances, Postgres/SPM/ST volumes, and the v0.1 stack on `8000` remain untouched.

