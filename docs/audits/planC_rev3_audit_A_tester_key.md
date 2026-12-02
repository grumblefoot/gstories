# Plan C rev 3, audit A: attacker with the tester's device or key, a second device, the LAN or the internet

Date: 2026-12-01. Auditor: `security-architect` agent, independent of the other auditors; did
not read earlier audit records. Audited commit `bfb2d21`. Condensed record written by the
coordinating session. Owner decision on the blocking finding: pending.

**Verdict: FAIL, on one blocking finding, text-level.** Rev 3 closed port squatting for SPM, the
engine, Postgres and Lemonade but left the one port that carries the tester's bearer key, the
front door's own, on an unprivileged port with no foreign-listener check.

## Blocking finding

**A-1. The front-door port can be squatted outside the window, and the key works from loopback.**

- 4.4 stops nginx at the window's end; 4.1 and 4.2 bind it to the Tailscale addresses on "one
  port" with no statement that the port is below 1024, and the start timer's foreign-listener check
  covers Lemonade only. Any uid 1000 process can bind the Tailscale address on that port while nginx
  is down. The firewall rule accepts the port from any tailnet address regardless of which process
  listens. Separately, a local connection to aiserver's own Tailscale address arrives on `lo`, which
  firewalld has in no zone (verified) and which the tailnet policy never sees.
- Attack path: a prompt-injected agent binds the front-door port after the window closes. The
  tester's SillyTavern reconnects (it fetches `/v1/models` on connect, sending `Authorization`) or
  the tester tries to chat early; the fake listener logs the key and the chat text. The agent now
  holds the key and, during the next window, uses it over loopback against the real front door:
  policy and firewall bypassed, tester instance reached. The C16 push fires on the new address, but
  the plan's own goal is already broken, and the C16 residual omits this path, where no identity is
  needed.
- Control: (a) the front door listens on a port below 1024 with `CAP_NET_BIND_SERVICE`, or the
  Fedora unit's root master with `user gst-fd;` for the workers; (b) the start timer runs the
  foreign-listener check for the front-door port too; (c) one nftables input rule: accept the
  front-door port only with `iifname "tailscale0"`, drop otherwise, so a key used from the box
  itself fails closed; (d) the C16 residual gains "a leaked key is usable from any address the
  policy and firewall admit", and the sprint 5 second-client test runs from the tester's second
  device rather than from an owner device that would need a grant.
- Cost: one port number, three unit and nftables lines, one extra check in a planned script.

## Non-blocking findings and build requirements

1. **Invite type.** Email invites yield a single-use link; copied links are reusable up to 1,000
   times for 30 days. Require the email invite, or revoke a copied link right after the one
   acceptance. Second layer already present: the grant names the tester's login.
2. **`limit_req` inheritance.** nginx inherits `limit_req` only if the current level defines none;
   the per-address zone and the per-key zone must sit in the same block.
3. **`IPAddressAllow=localhost` on `gst-fd` blocks the tester.** systemd filters packets sent and
   received. Allow the tailnet ranges (IPv4 and the tailnet's IPv6 prefix) for `gst-fd` only; keep
   `localhost` on `spm` and `lemonade`.
4. **Header allow-list versus extension.** The extension registers eight macros including
   `X-SPM-Shadow`, read in `proxy/core/shadow.py:123`. Dropping it is right for a text-only tester;
   say so, so the build does not "fix" the mismatch by adding it. Body fields `session_id` and `user`
   still reach SPM; harmless within one instance, but `_extract_session_id` falls back to them when
   the header is absent.
5. **Key file ownership.** A root-owned 0600 key file cannot be read by a master running as
   `gst-fd`; state which process model is used (ties to the blocking finding).
6. **IPv6.** firewalld rich rules with a source need a family; two rules per entry. The C16 address
   check should treat a device's IPv4 and IPv6 addresses as one device.
7. **Re-run rule.** Name nginx package updates and updates of the tester's SillyTavern or extension
   as triggers.
8. **Tester notice.** Add: do not forward the invite link. The home-IP exposure is an owner-side
   fact and need not be in the notice.

## Already good enough

The SSH rule (docs confirm `autogroup:member` covers shared-in users; the owner's login as source
with `autogroup:self` as destination excludes the sharee; the sprint 5 real SSH attempt is the right
final check). Never tagging aiserver. Node sharing facts match the docs; a grant by recipient email
is a documented source. `tests` by email is honest as "try on save, live test counts". C16
mechanics: `limit_conn` counts a connection only once a request header is fully read, so one per
key equals one in-flight generation; empty-key requests are not counted by either module, so the
per-address zone for failed keys is correct. `map` is case-insensitive, so lower-case hex loses
nothing. The fixed `/v1/models` body is necessary (`routes.py:112` lists real model ids). Nothing in
rev 3 reopens the LAN or the internet.

## Verified versus judgement

Verified: plan rev 3; playbook and hardening plan; `proxy/api/routes.py` (88-110, 112, 1048),
`proxy/api/admin_routes.py` (router prefix, no auth), `proxy/core/shadow.py`,
`st_extension/SPM-Chat-ID/index.js`; `firewall-cmd --list-all --zone=tailnet` and
`--get-zone-of-interface lo` (no zone); `ss`; `tailscale ip` (IPv4 and IPv6); SELinux enforcing;
nftables inactive; nginx not installed; `systemd.resource-control` on `IPAddressDeny`; Tailscale KB
1193, 1084, 1337; nginx limit_conn, limit_req and map docs.

Judgement: firewalld accepts `lo` traffic in its base chain; a non-root process can bind any local
address above 1023; device approval and key expiry apply only to the sharer's tailnet; the Fedora
nginx unit runs the master as root and drops workers.
