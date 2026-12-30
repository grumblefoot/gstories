# Gatehouse whole-system security review (security architect, 2026-12-29)

Second reviewer before G1 (plan D: two before anything opens to the internet). Claude security-architect
subagent, read-only. Scope: all of `gatehouse/` at commit 20fd77f1, plan E7b sections 2–4,
`amdserver/e8/h1/egress.nft` and `cells/watcher/HANDOFF.md`. The royal chat re-checked findings 1, 2
and 3 against the code; all three hold (`egress.nft:42` `oifname "lo" accept`; `home_channel.py:164-171`
checks only the prefix; `framing.py:131` sets a timeout on each read, with no overall deadline).

**Verdict: Ready with changes**

Gatehouse holds up well as a system. `home` really is limited to saying "Google verified this person".
The confirm site and the key pages can't be reached by `home`, and the parsers are strict. One
deployment gap blocks G1: the egress rules for the gh-* accounts don't exist yet. Several cross-slice
fixes are cheap and should be done before testers arrive, and certainly before step 9c (Cloudflare).

## Findings

**1. Blocking for G1: the gh-* accounts have no outbound rules, and a machine-wide loopback rule lets
them reach everything.**
- **Where:** `amdserver/e8/h1/egress.nft:42` (`oifname "lo" accept`, for every account rule 2 doesn't
  name); `gatehouse/deploy/gatehouse-{home,front,watcher}.service:4-5` (`Requires=egress-rules.service`
  only); `gatehouse-install.sh:13-14,240`.
- **What's wrong:** `gh-home`, `gh-front` and `gh-watcher` don't appear in the table at all.
  `Requires=` only proves the table loaded, not that it covers these accounts.
- **Failure:** the owner starts the services before adding the rules, or the rules have a typo.
  `gh-home` then reaches every port on 127.0.0.1, including the per-user SPM and SillyTavern instances.
  Plan E7b §2 records that SPM picks the chat from a header the client sends. A taken-over `home` can
  read chats and send them out over its 443 exit. This is exactly the attack plan E7b §3.6 exists to
  stop. `gh-home` also needs a DNS rule, or sign-in fails, because H1 limits DNS to three programs.
- **Fix:**
  - Write, review and test the three rule sets before the first start (they are G1 checks already).
  - Add a second layer that doesn't depend on nft. In `gatehouse-home.service`:
    `IPAddressDeny=localhost link-local multicast 10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 100.64.0.0/10 fc00::/7`,
    plus `IPAddressAllow=` for the router's DNS. In the front unit: `IPAddressDeny=any`,
    `IPAddressAllow=localhost 100.64.0.0/10` (or the exact upstreams).
  - Add an `ExecStartPre=` that runs `nft list` and fails unless the account's `skuid` lines are
    present.
- **Cost:** about an hour, plus one review.

**2. Should-fix (blocking before 9c): any visitor can tie up the home and confirm ports for good.**
- **Where:** `framing.py:125-141` (the 30 s timeout applies to each read, with no overall deadline);
  `front_server.py:694-695` (site bodies are read in full before any check); `framing.py:79-93`
  (64 connections per port, no limit per source).
- **What's wrong:** a body that trickles in one byte every 29 s keeps its connection open with no end.
  That happens before the source, limits or session are looked at.
- **Failure:** one tailnet device, or a phone that has been taken over, opens 64 connections to each
  of :443 and :8446. Nobody can sign in, and `device_limited` never fires because nothing is ever
  refused. Even without the trickle, reopening connections every 15 s keeps all 64 slots taken.
- **Fix:**
  - One overall deadline per request: head plus body within 30 s on the site ports.
  - A per-source cap in `ConnectionLimiter`, for example 8 connections per source.
- **Cost:** small code change, one review.

**3. Should-fix (blocking before 9c): a taken-over `home` can send the person to any Google page, not
only Gatehouse's sign-in.**
- **Where:** `home_channel.py:164-171`; CONTRACT §2.3 line 67.
- **What's wrong:** `front` checks only that `Location` starts with `https://accounts.google.com/`.
  `home` writes the rest of the URL.
- **Failure:** a hostile `home` redirects to `/o/oauth2/v2/auth` with the attacker's `client_id`, their
  own `redirect_uri`, and `scope=https://mail.google.com/`. The person sees a real Google consent
  screen and may approve it, believing it is the Gatehouse sign-in. That gives the attacker a mailbox
  grant: something beyond "Google verified this person", which GH-R30 / S9-R11 say `home` must not be
  able to do. Some `accounts.google.com` paths with `continue=` may redirect further (plausible, not
  confirmed).
- **Fix:** `front` parses the `Location` and requires:
  - the path to be exactly `/o/oauth2/v2/auth`;
  - `client_id` to equal a value configured in `front`;
  - `redirect_uri` to equal `<home_origin>/auth/callback`;
  - `scope` to equal `openid email profile`, `response_type=code`, `code_challenge_method=S256`;
  - no parameters other than state, nonce, challenge and prompt.

  This needs a contract bump.
- **Cost:** about 40 lines plus tests.

**4. Should-fix: the watcher misses two ways of changing what runs, and one sign-in event.**
- **Where:** `gatehouse-install.sh:151-163`; `watcher.py:58-77`; CONTRACT line 365.
- **What's wrong, and the failure:**
  - A drop-in at `/etc/systemd/system/gatehouse-front.service.d/override.conf` can change `User=`,
    `ExecStart=` or `PYTHONPATH`. It is not watched, so GH-R24's "every change to configuration or
    code" isn't met.
  - `egress-rules.service` and `/etc/nftables/egress*.nft` are not watched either. Loosening the
    `gh-home` rule raises no alert.
  - `google_id_recorded` is "record only". If someone controls a listed person's address before that
    person's first sign-in, their Google account is bound to the person silently.
- **Fix:** watch the three `.d` folders (missing counts as fine), the egress unit and the nft files, and
  make `google_id_recorded` a `single` alert.
- **Cost:** config changes and one contract line.

**5. Should-fix: no off-machine copy or alerting exists yet at G1.**
- **Where:** `cells/watcher/HANDOFF.md` (WG comes after W3); `gatehouse/HANDOFF.md`.
- **What's wrong:** GH-R24 requires the copy off the machine and an alert if copying stops. Until WG and
  ntfy are live, nobody reads `output.jsonl`, so every other detection layer is silent.
- **Fix:** add no tester until WG is live. For an owner-only G1, the owner should accept the gap in
  writing.
- **About the `gsmon` transport:**
  - The root timer's copy must be atomic (write to a temp file, then rename).
  - It must run at least every 60 s, because the collector alerts after 180 s of silence.
  - It needs a byte cap. `MAX_LINES_PER_PULL` (50,000) × 4 KiB is about 200 MB held in memory
    (`watcher_collector.py:95`).
  - The `seq` argument must be digits only.

**6. Should-fix: nothing ties the installed code to the reviewed commit.**
- **Where:** `gatehouse-install.sh:55-59, 64`.
- **What's wrong:** `SHA256SUMS` sits in the same staging folder as the wheels, so it vouches for
  itself. The source folder isn't checked against anything.
- **Failure:** whoever can write to the staging folder, for example a tricked agent on aiserver, swaps
  a wheel and its line in `SHA256SUMS`, and root installs it.
- **Fix:** commit `SHA256SUMS` and a source manifest to git. The script compares them to the reviewed
  copy, or the owner hashes them by the root-route pattern (copy, hash, run).
- **Cost:** small.

**7. Note: the same request token works on both sites.**
- **Where:** `front_session_api.py:136`; `key_routes.py:146-147`; `confirm_site.py:129-131`.
- **What's wrong:** `GET /api/session` on the home site returns the session's token, and the confirm
  site's POSTs accept that same token. Script on the home origin, which a taken-over `home` controls,
  can read it. Only the `Origin` check then stops key revoke on the confirm site.
- **Fix:** derive a separate confirm-site token per session. Cheap defence in depth.

**8. Note: a burst of single alerts can bury a real one.**
- **Where:** `watcher.py:698-699`.
- **Failure:** single events have no cap. A listed tester can produce about 200 `passkey_waiting`
  alerts in 10 minutes per device by repeating the passkey setup. A taken-over `front` can produce any
  number.
- **Fix:** in the ntfy sink, fold more than N single alerts per minute into one "alert flood" message.

**9. Note: because of GH-R16, a hung or hostile `home` takes down every port.**
- **Where:** `front_server.py:610-611`; `home_channel.py:40`.
- **What's wrong:** each slow reply from `home` holds a home-port slot for up to 30 s, and the health
  gate covers all four ports. This follows the spec and is availability only; recording it as accepted
  is enough.

**10. Note: gaps for later steps (G2, G3, 9c), not G1.**
- Plan E7b §3.3 says SillyTavern calls SPM through `front` with an internal credential. Nothing in
  `front_server.py:997-1032` implements that.
- The passkey signature counter isn't checked (`passkeys.py:703-710`). That is acceptable with synced
  passkeys.
- At 9c, `cloudflared` gives every visitor the same source address. Device binding, per-source limits
  and the owner's device check on a new passkey then stop working (spec §6 already says so).
- Port 443 needs `CAP_NET_BIND_SERVICE`, which the front unit leaves out. Either add it or set the home
  origin to `:8443` in plan G1.

## Checked and found sound

- **`home` contained:**
  - The Unix socket checks `SO_PEERCRED` on both ends, before any byte is sent. A symlink swapped in
    for the socket gets refused, because the uid doesn't match.
  - Replies from `home` are checked against a strict table: every status, header, length, cookie
    format and `Gatehouse-Verified` value is validated, and anything else is dropped.
  - `home` can't set cookies other than the attempt cookie, can't touch sessions, and can't reach the
    confirm or key pages.
  - Passkey APIs are disabled on every port but the confirm site (Permissions-Policy), and passkey
    answers must come from the confirm origin, so a hostile home page can't use them.
  - A false "verified" from `home` gives at most a ticket bound to the attacker's own device. That still
    needs the person's passkey, or the owner's approval with a matching code and device; the attempt
    shows up as a `passkey_failed` summary or a `passkey_waiting` alert.
- **OIDC:** each attempt is used up before anything else is checked, and is bound to state and source.
  Also checked:
  - PKCE S256, the nonce, and RS256 only;
  - issuer, audience/azp, expiry and iat windows, `email_verified`, Gmail only;
  - JWKS cached no longer than `Cache-Control` allows, capped at one hour, with refreshes for unknown
    keys limited;
  - bounded memory for unfinished attempts;
  - `sub` pinning and the `id_mismatch` check; `chattr +a` is applied and verified by the installer.
- **Sessions:**
  - `__Host-` cookies: Strict for the session, Lax for the ticket;
  - cookie values stored only as hashes;
  - a new session on every passkey sign-in, which ends the browser's old one;
  - bound to the device, with 12 h / 2 h limits;
  - the whitelist is checked on every request and every 5 s, cutting open replies;
  - Origin plus token on every POST, and Sec-Fetch checks on `/auth/start`;
  - CORP and COOP, a strict CSP, `frame-ancestors 'none'`.
- **WebAuthn and CBOR:**
  - origin, `crossOrigin` and `topOrigin`, RP ID hash, UP and UV flags;
  - the credential must belong to that person; the attested id must equal `rawId`;
  - COSE keys must have exactly the expected fields, and points must lie on the curve;
  - each challenge works once, for one person, action and device;
  - CBOR is bounded at 32 KiB and depth 8, with no tags, floats or indefinite lengths, and repeated
    keys refused. Non-canonical encoding is harmless here.
- **SPM keys:** 256 random bits, stored as SHA-256 only, accepted only in the header, constant-work
  lookup, one chat at a time per key, revoke or replace cuts replies at once, expiry within 5 s,
  issue/renew/replace need the passkey.
- **Proxy:**
  - one request per connection; Transfer-Encoding and Expect refused; a single Content-Length; bare CR
    or LF refused;
  - exact routes for anything that changes data, percent-escape rules for page files;
  - identity headers stripped, including the `_` spelling;
  - Gatehouse cookies removed in both directions;
  - upstreams given as IP addresses, never two people on one instance;
  - replies parsed strictly.
- **Watcher records:** only fixed words, checked ids and digests. They are safe for an agent to read,
  and the hash chain is checked again on the collector side.
- **Deployment:**
  - separate accounts; code and config owned by root; logs written by one account each, in a folder
    owned by root;
  - approved passkeys and the whitelist refused if the running account could change them;
  - the watcher has no network (`PrivateNetwork=yes`, no address families);
  - strong systemd hardening;
  - the TLS key read through `LoadCredential`;
  - the installer never overwrites a record.
