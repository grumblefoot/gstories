# Plan C rev 1, audit A: attacker with the tester's device or key, on the LAN or the internet

Date: 2026-12-01. Auditor: `security-architect` agent, independent of the other auditors; did
not read earlier audit records. Audited commit `38dc806`. Condensed record written by the
coordinating session. Owner decision on the blocking finding: pending.

**Verdict: FAIL, on one blocking finding.** A text-level fix. The design is sound: node sharing,
a stock reverse proxy bound to the Tailscale address, SPM on loopback.

## Blocking finding

**B1. The firewall "second layer" covers one address; the zone stays open to every other tailnet
source.**

- Section 4.1 says a console mistake "cannot open 22 or 8000 to the tester". The rich-rule pair
  drops traffic from one tester address, while the `tailnet` zone keeps 22 and 8000 open to any
  source on `tailscale0` (verified). The sharer has no device approval or key expiry over the
  sharee's devices. A second device the tester adds, or anyone who accepts a leaked invite link,
  arrives from an address the rule never saw.
- Attack path: tester's account compromised, attacker enrols their own device in the tester's
  tailnet, an ACL slip lets it reach aiserver:8000 (SillyTavern, uid 1000) with no host layer left.
- Control: invert the zone to an allow-list. In `tailnet`, 22 and 8000 accepted only from the
  owner's device addresses (the policy's `hosts` block already lists them); the front-door port
  accepted from any tailnet source (the ACL and the bearer key gate it); nothing else. Unknown
  addresses then fail closed without per-device rule edits. Tailscale SSH is handled by
  `tailscaled` in userspace, so the host firewall never governs it; what keeps SSH from a sharee
  is the policy's `ssh` section (`autogroup:member` to `autogroup:self`; sharees are not members).
  State this and add an `sshTests` entry.
- Cost: one more place to update when an owner device is added. Ten minutes.

## Non-blocking findings and build requirements

1. **Header allow-list mechanism.** nginx forwards every unknown request header by default. Use
   `proxy_pass_request_headers off` plus one `proxy_set_header` per allowed header (`X-SPM-Chat-ID`,
   `-Parent-Chat`, `-Gen-Type`, `-User-Turns`, `-Char`, `-Card`, `Content-Type`, `Content-Length`)
   and `X-SPM-User` from the key's `map`. This also keeps `Authorization` out of SPM, which logs
   raw headers when `SPM_LOG_HEADERS=1` and logs the full payload always (`routes.py` 1734-1736).
   SPM reads 13 header names including `X-Session-ID`, `X-Chat-ID`, `X-Conversation-ID` and
   `x-forwarded-proto`; none should pass. Test on staging with header logging on.
2. **Drop the "constant time" claim**; stock nginx cannot do it. Rely on a 32-byte random key,
   `limit_req` per key, and a `map` for the key id in the log. Key file `0600 root`, not inside
   the main config (default 0644, readable by uid 1000 agents).
3. **Share invites.** An email invite is a single-use link that can be accepted from any account;
   reusable links allow 1,000 uses; unused links expire in 30 days. Use single-use, hand it over on
   the call, confirm in the console that exactly one sharee with the tester's identity accepted.
   Prefer a grant naming the tester's login over `autogroup:shared`, which matches every future
   accepted share.
4. **Client-chosen model.** The request's `model` passes to Lemonade unchanged when unknown
   (`lemonade_client.py` 296-324), and `/v1/models` returns the real backend list. A key holder can
   force model loads on the shared GPU. Pin the model for the external instance in SPM settings;
   optionally serve a fixed `/v1/models` body from nginx.
5. **Bulk import.** Body `session_id` mints sessions freely; a first request with more than 10
   messages starts an embedder job (CPU only). Single tenant, so cost only; `limit_req` bounds it.
   Carry the plan B prerequisite (cap the trigger) as an SPM task.
6. **Front-door build requirements.** SELinux `httpd_can_network_connect` is off (verified): label
   5050 and the front-door port `http_port_t` rather than flipping the boolean. `ip_nonlocal_bind`
   is 0, so nginx fails if `tailscale0` has no address yet: unit drop-in `After=tailscaled.service`,
   `Restart=on-failure`, reboot test. Never tag aiserver (shared tagged devices can be reached as
   any user, root included, when policy allows).
7. **Access log:** add `$remote_addr` (a Tailscale address, not content) so a second tester device
   shows in the daily check.
8. **Pass-through tests to add:** unknown and `Authorization` headers not forwarded; `GET` on the
   chat route gets the generic error; the rate limit returns the same generic text; `ss` shows the
   bind on the Tailscale address only; service survives reboot; on the tester's device
   `tailscale status` shows aiserver and nothing else of the owner's; the share reveals the owner's
   tailnet name (accepted; say so in the notice).
9. **Tester notice:** accepting the share shows their email to the owner and the owner's tailnet
   name to them; one device only, tell the owner before adding another; report a lost device or
   key the same day.
10. **For auditor B:** 4.3 says the owner "as today" may connect anywhere, so uid 1000 and any
    agent reach the tester instance's loopback admin routes and Postgres directly.

## Already good enough

- Node sharing matches documented semantics: visible to the invited user only, tags and groups
  stripped, shared node cannot start connections, the sharer's policy governs, revocation is
  immediate. Tailnet Lock and device approval are mutually exclusive, so deferring Lock is right.
- Two routes are enough: SillyTavern's custom source calls `/v1/models` and `/v1/chat/completions`;
  the extension only adds headers (`st_extension/AGENTS.md`, `docs/st_extension_setup.md`).
  `X-SPM-Shadow` is settings-gated inside SPM, default off.
- A stolen key alone is inert; it works only from the tester's Tailscale identity. Monthly rotation,
  the revoke-the-share runbook and the generic error (D21) are adequate.
- Nothing reopens the LAN or the internet: LAN zone allows only 41641/udp, no serve or funnel, no
  advertised routes (verified).

## Verified versus judgement

Verified: firewall zones, listeners, SELinux state and booleans, Tailscale prefs, `ip_nonlocal_bind`,
nginx not installed (local commands); sharing, SSH, policy syntax, device approval and Tailnet Lock
semantics (Tailscale KB 1084, 1193, 1337, 1099, 1226); nginx header behaviour (nginx proxy module
docs); SPM behaviour (`proxy/api/routes.py` 60-111, 1048-1145, 1662-1911, 3694-3764,
`proxy/backend_client/lemonade_client.py` 296-324, `proxy/core/shadow.py`,
`proxy/rag/import_worker.py`, `st_extension/AGENTS.md`).

Judgement: sharer-side device approval and key expiry do not reach sharee devices (docs silent);
timing attacks on a 256-bit key over WireGuard are not practical; whether a sharee's address can
collide with an owner device's address is undocumented, so check `tailscale status` before writing
any address-based rule.
