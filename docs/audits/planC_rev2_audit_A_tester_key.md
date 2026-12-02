# Plan C rev 2, audit A: attacker with the tester's device or key, a second device, the LAN or the internet

Date: 2026-12-01. Auditor: `security-architect` agent, independent of the other auditors; did
not read earlier audit records. Audited commit `6fa75cf`. Condensed record written by the
coordinating session. Owner decisions on the blocking findings: pending.

**Verdict: FAIL, on two blocking findings, both text-level and cheap to fix.**

## Blocking findings

**A-1. The SSH section's reasoning is wrong; one plausible edit gives the tester a shell as the
dev account.**

- 4.1 says no `ssh` rule covers shared-in users because the rule is `autogroup:member` to
  `autogroup:self` and shared-in users are not members. Tailscale's documentation says the
  opposite for the SSH section: granting access to `autogroup:member` also grants access to
  external invited users if the destination device is shared with them. What keeps the tester out
  today is `dst: autogroup:self` (same user as the source); the stated reason is false.
- Attack path: the owner later widens the destination to `aiserver`, for example to let the laptop
  SSH under a second Unix user. The tester, or whoever holds their device, runs SSH to the dev
  account; check mode asks them to re-sign-in with their own identity provider, which they can;
  they get a shell as the dev account: every agent capability, the household SillyTavern, the SPM
  `.env`, the stop-only sudo rule.
- Control: change the SSH rule's `src` from `autogroup:member` to the owner's login or the laptop
  host alias; keep `dst: autogroup:self`. Add to the trusted-core review list and the monthly
  check: the `ssh` section never names `autogroup:member` or `autogroup:shared`. Sprint 5 test: an
  actual SSH attempt from the tester's device must fail; "port 22 refused" does not test Tailscale
  SSH, which `tailscaled` intercepts before the firewall.
- Cost: one line of policy, one test.

**A-2. 4.1 claims a second device on the tester's account "fails closed"; it does not.**

- The front-door rich rule accepts from any tailnet address and the grant names the tester's
  login; both admit every device the tester, or anyone holding their identity account, enrols.
  Only 22 and 8000 are per device.
- Attack path: the tester's identity account is phished. The attacker reads the key from the chat
  or mail where the handover ended up pasted, enrols a laptop into the tester's tailnet, and has
  full access to the tester's persistent-memory instance from an address the owner has never seen,
  inside the published window. Nothing alerts.
- Control: either pin the front-door rich rule to the tester's device addresses (IPv4 and IPv6,
  learned at sprint 5 on the call), making "one device" enforced rather than requested; or correct
  the text and accept in writing. In both cases: the daily digest counts distinct client addresses
  per key and a new address raises a push (the access log holds the field). Key handover by voice
  or a disappearing end-to-end message, never mail; the notice asks for 2-step verification on the
  account the tester signs into Tailscale with.
- Cost: one rule edit when the tester changes device; one digest column.

## Non-blocking findings and build requirements

1. **Rate limit on wrong keys does nothing as written.** nginx does not account requests whose
   zone key is empty; with a zone on the key id, a failed key yields an empty value and is never
   limited. Key the zone on the client address, optionally a second zone per key.
2. **`tests` and `sshTests` with the tester's email: unverified either way.** Docs list user email,
   group, tag and host as `src` and are silent on non-members. Try it on save; if the editor
   refuses, the sprint 5 live tests are the only check, and the `sshTests` sentence must go.
3. **Model pin and `max_tokens`.** `request.model` is used in about twenty places in `routes.py`;
   coerce it to the pinned id right after validation, not at the Lemonade call.
   `budget.clamp_max_tokens` already caps the backend call at `backend_max_tokens`; the client value
   still drives the public parser cap and the shadow path. Pass-through tests: a different
   installed model name and a huge `max_tokens` leave the loaded model and reply length unchanged.
   Make the fixed `/v1/models` body mandatory: SPM's own route lists Lemonade's real model names.
4. **nginx build notes.** Do not set `Content-Length` by hand (it breaks chunked bodies);
   `proxy_http_version 1.1`, `proxy_buffering off`; `error_page` for 413, 429 and 503 to the
   generic text; `map` matching is case-insensitive, so issue the key as hex.
5. **IPv6.** The appendix `hosts` block is IPv4 only; the rich rules need each owner device's IPv6
   address too. A host-alias destination resolves to one address, so hand the tester the IPv4
   address or add an IPv6 alias. The zone's default target rejects rather than drops; say which.
6. **SELinux.** `httpd_t` connecting to a Unix socket created by an unconfined service usually
   needs a local policy module; the loopback port with `semanage port` plus
   `httpd_can_network_relay` is the boring path. Expect the socket to cost a module.
7. **Sharing details for the notice.** Access respects both tailnets' policies; the recipient must
   be owner or admin of their tailnet; accepting exposes the physical IPs of the sharer's machines,
   so the tester's device learns the home public IP. Router phase 0 must precede sprint 5; the
   plan's order already does this.

## Already good enough

Node sharing with a grant naming the login (verified in docs); single-use links that expire unused
after 30 days; the sharer sees the recipient's email and can revoke. Never tagging aiserver, no
operator. Front door bound to Tailscale addresses; `proxy_pass_request_headers off`; emptying
`Authorization` is the documented way to drop a header. The allowed header list matches exactly
the headers the extension sets and `routes.py` reads; `X-SPM-Shadow` is dropped and nothing in
`proxy/` reads it. Two routes match SillyTavern's custom source. A stolen key alone is useless
without a tailnet identity and vice versa. Outside the window the port answers with a reset,
revealing only the published schedule; no "closed" code is needed and D21 holds. Nothing in rev 2
reopens the LAN or the internet.

## Verified versus judgement

Verified: current `tailnet` zone (ssh, 8000/tcp, no rich rules), listeners, SELinux enforcing,
Tailscale 1.104.7 with IPv4 and IPv6 addresses, nginx not installed; SPM header reads (12 names),
routes list, `ChatCompletionRequest`, raw-header logging under `SPM_LOG_HEADERS`,
`proxy/rag/budget.py:78`, `proxy/backend_client/lemonade_client.py:19-20`,
`st_extension/SPM-Chat-ID/index.js`, `st_extension/AGENTS.md`, `docs/st_extension_setup.md`;
Tailscale KB 1084, 1337 (SSH note, `autogroup:self`, `tests` src types), 1193; nginx limit_req, map
and proxy module docs; firewalld rich-language man page.

Judgement: `autogroup:self` is what blocks the tester's SSH today; whether the tester's device
appears in the sharer's `tailscale status`; that the sharer has no device approval over sharee
devices; the SELinux socket denial; that the key will in practice travel through the tester's mail
or chat.
