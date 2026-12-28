**Verdict: not ready**

Two blocking isolation gaps must be closed in the plan before building, alongside spec inconsistencies, cross-port cookie hardening, and missing gate checks.

---

### 1. Shared per-user UID breaks SillyTavern-to-SPM isolation
- **Severity:** blocking
- **File and line:** [08_plan_E7b_home_gate_v1.0.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/08_plan_E7b_home_gate_v1.0.md#L115), [L136-L138](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/08_plan_E7b_home_gate_v1.0.md#L136-L138); [07_plan_E7a_stack_v0.1.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/07_plan_E7a_stack_v0.1.md#L166-L175), [L335-L339](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/07_plan_E7a_stack_v0.1.md#L335-L339)
- **Problem:** Each user's four containers (SillyTavern, SPM proxy, SPM engine, Postgres) run under one Linux account. UID-based `egress-rules.service` cannot simultaneously restrict SillyTavern to `front` only and allow SPM to reach its engine, Postgres, and model ports. Because SillyTavern lets users write arbitrary backend URLs via `/api/settings/save`, a user or hostile card can point SillyTavern straight at their unauthenticated SPM engine (`4005`) or raw proxy (`/admin`, `/v1/memories/*`, `/v1/imports*`), bypassing `front` and S1-R3 with no second layer. The plan also leaves unspecified how per-user loopback ports are blocked from other users' containers.
- **Fix:** Put each user's SPM proxy, engine, and Postgres in a private Podman pod/network with no host-published ports for engine/Postgres (proxy exposed only via a Unix socket or dedicated loopback port), and run SillyTavern under a separate UID (or a `--network=none` / socket-only netns reaching only `front`'s per-user socket).
- **Basis:** Verified in the files.

### 2. `home` egress rule omits loopback, enabling chat exfiltration if `home` is compromised
- **Severity:** blocking
- **File and line:** [08_plan_E7b_home_gate_v1.0.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/08_plan_E7b_home_gate_v1.0.md#L45), [L50-L52](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/08_plan_E7b_home_gate_v1.0.md#L50-L52), [L162-L168](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/08_plan_E7b_home_gate_v1.0.md#L162-L168), [L195](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/08_plan_E7b_home_gate_v1.0.md#L195)
- **Problem:** `home` has outbound internet TCP 443 and `front` trusts `home` to issue keys and resolve sessions without S10-R4 proof. Section 3.6 blocks `home` from LAN and tailnet ranges, but does not block loopback (`127.0.0.1`/`::1`) or specify DNS. If `home` can connect to loopback (`front` `:8445`/`:8444` or any user's ST/SPM port), a taken-over `home` can mint a key for any user, read their chats/memories locally, and exfiltrate them over TCP 443 with no second layer.
- **Fix:** Allow `home` outbound TCP 443 to public IPs only (plus `127.0.0.53:53` if using `systemd-resolved`), explicitly drop all other loopback traffic for `home`, lock the `home`↔`front` Unix sockets to `0660` between those two accounts, and verify this in G1.
- **Basis:** Verified in the files.

### 3. Cross-port browser separation on one host misses `document.cookie` and `same-site` attacks
- **Severity:** should-fix
- **File and line:** [08_plan_E7b_home_gate_v1.0.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/08_plan_E7b_home_gate_v1.0.md#L101-L109); [auth_routes.py](file:///home/osmon/Desktop/WifeAI/PersonalAgent/backend/app/api/auth_routes.py#L611)
- **Problem:** Stripping server `Set-Cookie` headers in `front` does not stop hostile JS in a SillyTavern page (`:8444`) from using `document.cookie`: (a) 3.2 does not mandate `__Host-` prefixes, so `:8444` JS can shadow `home`'s `Path=/` `HttpOnly` cookie with a `Path=/api` cookie; (b) even with `__Host-`, `:8444` shares the browser cookie jar and can evict `home` cookies via cookie flooding and plant an attacker's OAuth `flow_id` (login CSRF); (c) 3.2 strips only one cookie, missing the OAuth flow cookie; (d) `auth_routes.py:611` blocks only `cross-site`, letting `:8444` (`same-site`) exhaust `MAX_PENDING_FLOWS` via `no-cors` fetches to `/google/start`.
- **Fix:** Mandate `__Host-` on both `home` cookies; strip all `home` cookies on `:8444`; reject `sec-fetch-site != "same-origin"` on non-navigate `/google/start`; note residual cookie-jar eviction/login-CSRF as accepted until separate hostnames at gstories.org.
- **Basis:** Verified in the files.

### 4. Spec inconsistencies across S9, S10, S11, and S13
- **Severity:** should-fix
- **File and line:** [S9_access_gateway.md](file:///home/osmon/Desktop/Experiments/gstories/docs/specs/S9_access_gateway.md#L133); [S10_instance_lifecycle.md](file:///home/osmon/Desktop/Experiments/gstories/docs/specs/S10_instance_lifecycle.md#L28-L31), [L58](file:///home/osmon/Desktop/Experiments/gstories/docs/specs/S10_instance_lifecycle.md#L58), [L75](file:///home/osmon/Desktop/Experiments/gstories/docs/specs/S10_instance_lifecycle.md#L75); [S11_data_privacy.md](file:///home/osmon/Desktop/Experiments/gstories/docs/specs/S11_data_privacy.md#L32); [S13_owner_admin.md](file:///home/osmon/Desktop/Experiments/gstories/docs/specs/S13_owner_admin.md#L36), [L42](file:///home/osmon/Desktop/Experiments/gstories/docs/specs/S13_owner_admin.md#L42)
- **Problem:** (a) S9 §6 omits `replace`, `revoke`, and S10-R4 proof. (b) S10-R11 flags "an instance with no key" as a mismatch, contradicting S10-R5 (revoked/expired keys leave valid keyless instances). (c) S10-R7 adds an abuse block on new keys, but neither S10-R1 nor S13-R3/R10 defines a "lift block" command. (d) S11 §3 ties `instance id` deletion to key expiry + 30 days and omits Google `sub` (which plan 3.1 stores, violating S11-R1).
- **Fix:** Update S9 §6; change S10-R11 to reconcile users↔instances and active keys↔instances; add `lift abuse block` to S10-R1 and S13-R3/R10; separate `instance id` and add `sub` in S11 §3.
- **Basis:** Verified in the files.

### 5. S10-R4 edge proof limits and lost automatic deletion bound
- **Severity:** should-fix
- **File and line:** [S10_instance_lifecycle.md](file:///home/osmon/Desktop/Experiments/gstories/docs/specs/S10_instance_lifecycle.md#L40-L44), [L70-L72](file:///home/osmon/Desktop/Experiments/gstories/docs/specs/S10_instance_lifecycle.md#L70-L72); [S11_data_privacy.md](file:///home/osmon/Desktop/Experiments/gstories/docs/specs/S11_data_privacy.md#L94-L98)
- **Problem:** Under Cloudflare Access, the portal receives the user's Access JWT on every routine page load, so a live taken-over portal can harvest a recent JWT and forge `replace`/`delete` (it only stops offline takeover); also S10 has no internet to fetch JWKS directly. Separately, dropping the expiry grace period while leaving S11-R15 retention unset removes the only automatic data-deletion bound in the alpha.
- **Fix:** Specify JWKS delivery over S7-R12 in S10-R4 and note that full live-portal resistance requires an action-bound proof (e.g., WebAuthn/passkey). Explicitly record unbounded alpha retention in plan §5.
- **Basis:** Spec text verified in files; Cloudflare Access JWT delivery behavior is a belief.

### 6. G0–G4 allowlist leftovers, missing checks, and G4 cutover risk
- **Severity:** should-fix
- **File and line:** [08_plan_E7b_home_gate_v1.0.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/08_plan_E7b_home_gate_v1.0.md#L204-L220); [stfront_allowlist.json](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e7/stfront_allowlist.json#L5-L7), [L59](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e7/stfront_allowlist.json#L59), [L70](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e7/stfront_allowlist.json#L70)
- **Problem:** `stfront_allowlist.json` still allows `/api/users/{list,login,logout}`, `/login`, and `/login.html` despite ST accounts being off. G1–G3 "done when" checks omit: `home` loopback block, fail-closed on bad whitelist/stopped `home`, per-container isolation, Layer 2 read-only locks, ST internal credential surviving key replace/revoke, S3-R4 active stream kill, S3-R6 busy slot, S9-R4 10-min re-auth, and S9-C4 data persistence. G4 closes port 8000 in the same step as migrating everyone without first confirming Layer 2 re-locking and `_check_bulk_import` memory rebuild per user.
- **Fix:** Remove ST login/user routes for `:8444`; add the missing checks to G1–G3; keep port 8000 open until each user's `:8444` migration, Layer 2 locks, and memory rebuild are verified.
- **Basis:** Verified in the files.

### 7. M6 review status in Personal Agent sign-in code
- **Severity:** note
- **File and line:** [google_oidc.py](file:///home/osmon/Desktop/WifeAI/PersonalAgent/backend/app/auth/google_oidc.py#L85); [security.py](file:///home/osmon/Desktop/WifeAI/PersonalAgent/backend/app/api/security.py#L110); [claude_review.md](file:///home/osmon/Desktop/WifeAI/PersonalAgent/docs/audits/m6_reviews/claude_review.md#L9-L44)
- **Problem:** P1 and P2 #1, #2, #3, #4, #5, and #7 are fixed. Two P2 items remain: P2 #6 (`_MAX_ALLOWED_EMAILS = 10`, acceptable for gstories' <10 users) and P2 #8 (`"http://testserver"` in `allowed_origins_for_config` in dev mode).
- **Fix:** Do not copy `"http://testserver"` into `home`'s allowed origins.
- **Basis:** Verified in the files.
