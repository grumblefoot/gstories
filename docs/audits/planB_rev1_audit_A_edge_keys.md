# Plan B rev 1, audit A: attacker from the internet or with a tester key

Date: 2026-11-21. Auditor: `security-architect` agent (Sonnet), independent of the other auditors;
did not read plan A or earlier audit records. Condensed record written by the coordinating session.

**Verdict: PASS WITH CHANGES. No blocking finding.** Every chain is stopped by at least two
controls, except client-side exfiltration through a reply, which is limited to the tester's own
data and accepted by the plan.

## Attack chains

| Chain | Stopped by |
|---|---|
| Internet, no key, API | WAF path and method; Worker key and window check; front door check |
| Internet, no key, portal | Access; front door token check; portal token check |
| Stolen key in window plus a poisoned card producing an image or link leak | The reply filter and the client only (single control; harm limited to that tester's stack) |
| Stolen key outside its window | Edge rejection; the front door's window check |
| Stolen key in window attacking SPM | Front door allow-list; model filter; network-less pod; per-stack volume |
| Key holder attempting denial of service | Signals designed not to be triggerable, except the byte threshold (item 2) |

## Non-blocking findings and build requirements

1. **Reply filter against real clients.** Breaking `![` and escaping `<` covers inline and
   reference-style images, raw HTML, autolinks and style tags. Before claiming "every fetch", add
   a test that renders hostile payloads in the actual Chub and Jan builds, looking for other
   fetching features (markdown plugins, math or diagram renderers, link unfurling, entity
   decoding). Cost to legitimate replies: `<` in code, "<3" and "a < b" show as entities, the
   client echoes them back, and SPM stores them. A zero-width break after `<` may be cleaner if
   it still defeats HTML parsing. The chat matcher must hash post-filter text.
2. **The byte threshold as a denial of service.** It must exceed the worst case compliant key
   holders can produce (budgets times four testers, plus margin), or any tester can switch
   everyone off. Add it to the abuse test.
3. **The watch against the owner's own changes.** Adding a tester to the Access allowlist would
   trigger a kill and rotate every key. Add an "expected change" step declared at the console and
   accepted once.
4. **Stolen-key detection is weak.** Add a digest and activation-page line for use from a new
   country or network. Tell testers that an unexpected `429` may mean theft.
5. **Plain-HTTP burn.** Only currently published keys can be burned; never create tombstones for
   unpublished hashes; tombstones must outlive rotation. Refusing port 80 with a WAF rule would
   stop the Worker seeing the key. Decide which behaviour is wanted and prototype it.
6. **Edge cost flood.** Reject a missing header, wrong prefix or wrong length in the Worker
   before any storage read. Check the rate-rule needs against the zone plan.
7. **Access token validation** must be spelled out: the assertion header, signature by key ID,
   issuer, audience, expiry. Signing keys rotate every 6 weeks with a 7-day overlap, so delivery
   through `gst-link` runs at least daily, fails closed, and alerts if stale for more than 3 days.
8. **The hash path.** Add a sequence number and a maximum age so a frozen VM cannot keep an old
   list alive. Make the `gst-cloud` to `gst-link` directories one-way and cap files going into
   the VM.
9. **TOTP.** Allow at most one step either side and reject reuse. A mailbox holder can lock a
   tester out, which is a nuisance only.
10. **Account-compromise residual** is honest but incomplete: an attacker with the Cloudflare
    account can also mint Access identities, so TOTP is the real second factor for the portal.
    Say so in the notice and the runbook.
11. `Cache-Control: no-store` on portal pages and API responses. The watch also covers cache and
    logging rules.
12. Model and queue design is enough at four testers; the restart timing oracle is accepted.

## Contradictions and wording

- "The owner's email allowlist" must include the four testers, which makes their mailbox
  security part of the design.
- "Refuse port 80" conflicts with burning keys sent over HTTP.
- History hashes for chat matching must be defined over post-filter text.
- The wipe hold rule and the incident hold should be one stated rule.
- `cloudflared` only needs port 7844; its optional port 443 destinations only log errors when
  blocked. "Metrics listener off" may not be possible; it is believed to be localhost-only.
- Plan 02 still refers to a staging VM, a dev VM, plan 01 and D26.

## Sound, do not rework

Per-key entries with expiry, tombstones that win, the front door as final authority; generic
failure text; the hash cap, new-hash alert and typed one-way data; the watch design; fail-closed
host-driven signals with no internet path to any kill or lockout; the stolen-key statement; the
wipe delay with its hold rule; the tester notice; the timers.

## Verified versus believed

Verified against Cloudflare documentation: key-value consistency and negative-lookup caching;
expiry and cache minimums; Access token validation, rotation and overlap; tunnel outbound needs;
audit logs (which events appear for Workers, Access policies and tokens was not confirmed: test
in phase 0); WAF phase order (the Worker's place not confirmed); one free rate-limit rule.
Believed: the 100-second proxy timeout; WAF before Workers; how Chub and Jan render markdown,
HTML and entities; hardware-key sign-in being available on the owner's Cloudflare plan. Cannot
assess: the SPM source and host or VM internals beyond the plan text.
