# Plan B rev 2, audit A: attacker from the internet or with a tester key

Date: 2026-11-22. Auditor: `security-architect` agent (Opus), independent of the other auditors;
did not read plan A or earlier audit records. Audited commit `169b820`. Condensed record written
by the coordinating session. Owner decision on the blocking finding: pending.

**Verdict as given: PASS WITH CHANGES, with 1 blocking finding.** Under section 9 the round
cannot pass until it is fixed. The fix is one corrected sentence and one test. Every
internet-only and stolen-key chain meets at least two independent controls.

## Blocking finding

**B1. The plan says the front door "binds each connection to one stack, from the key" (4.4).**

- `cloudflared` keeps a pool of up to 100 reusable connections to the origin, so requests from
  different clients share connections. The trusted core and its tests are written by agents from
  this text; a literal reading becomes the code and the tests.
- Attack path: tester A's request opens a connection and the front door ties it to A's stack.
  Tester B's request, or a thief's, reuses it and lands in A's stack: cross-tester read and write.
- Control: "binds each request". Add a tenancy test through the real `cloudflared` with
  connection reuse forced, alternating two keys.
- Cost: minutes.

## Non-blocking findings and build requirements

1. **Portal traffic can trip the kill switch.** The host byte threshold counts portal bytes, and
   the portal has no budget. Anyone who passes Access (a tester, or whoever controls a tester's
   mailbox) can force a kill every day, which pushes the owner to loosen signal 4. Count API and
   portal bytes separately; add a WAF rate rule on the portal host; set the API threshold from
   the worst case including one response cap per key, keepalives and error bodies.
2. The `gst-edge` overhead signal can fire falsely: tunnel overhead is per request, not a
   percentage. Model it per request and cover it in the full-budget abuse test.
3. **Watch and expected changes.** Any undeclared audit-log entry is signal 3, with a short list
   of known Cloudflare-generated entries excused. Add to the snapshots: Access groups and
   reusable policies, service tokens, Access organisation settings, load balancers, Worker
   custom domains, zone TLS settings. Policies list emails inline, never through groups. A
   declaration names the expected content hash, not only the class. A permission error or empty
   answer on a watched object is signal 3.
4. Restrict all Cloudflare tokens to the home public IP and give them an expiry.
5. The reply filter must carry state across chunk boundaries for `![` and URL schemes. Corpus:
   bare-domain and `www.` autolinks, KaTeX `\href` and `\url`, Mermaid, literal `&lt;img`.
6. Tag line (plan 02): accept only at one fixed position and once; neutralise the tag prefix in
   replies. For the plan 02 delta audit.
7. On lock or rotate, `gst-cloud` deletes the old hash at once rather than waiting for expiry.
8. No canary where request input can steer SPM or the front door to it.
9. The portal listener has no Worker in front, so client-sent IP, country and network headers
   arrive intact. Use only headers Cloudflare sets there.
10. WAF rules on the shape of the `Authorization` header, so junk is refused before a billed
    Worker invocation. A Workers usage alert.
11. Per-key byte counter: Durable Objects, not KV; record with `waitUntil` so a disconnect
    cannot skip it.
12. Optional: `cloudflared`'s origin-side Access check on the portal rule; usage history shown
    only after a TOTP code.
13. Tester notice: TOTP can be phished in real time by someone who also holds the mailbox.

## Contradictions and wrong statements

- 4.2 "any other change is signal 3" against the 4.8 table's listed classes.
- 4.2 "routing never depends on the Host header": `cloudflared` routes by hostname. Safe, but
  inaccurate.
- Token checks omit `nbf`, which Cloudflare requires.
- 4.4 "however it is split across chunks" holds for `<` only.
- Plan 02 says the front door sets `X-SPM-Card`; plan B prerequisite 7 says SPM ignores it.
- Plan 02 3.4 adds free-text portal settings; plan B's portal table has no such action.

## Sound, do not rework

The layered checks on both hosts; publishing only in-window keys with short expiry; tombstones
that win, written only for published hashes; "lock now" with Access only, then rotate on next
activation; the single attempt counter; one generic failure response; the fail-closed Worker;
the limits on what VM root can publish; the stolen-key analysis and residuals.

## Verified versus believed

Verified in Cloudflare documentation: `cloudflared`'s origin connection pool (up to 100, idle
90 seconds) and its origin-side Access check; KV consistency and negative-lookup caching, and
that KV suits frequent writes to one key poorly; Access key rotation (6 weeks, 7-day overlap),
the assertion header and the required `nbf` check; API token IP filtering and expiry; KV
permissions are account-wide, so the publishing token can write every namespace in the account;
custom rules run before rate-limiting rules. Believed: WAF before Workers; load balancers taking
precedence over DNS records; audit-log coverage; autolinking in the clients. Cannot assess:
whether plain-HTTP requests reach the Worker (documentation disagrees); client rendering;
hardware-key sign-in on the owner's plan.
