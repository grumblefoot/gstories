# Round 3, audit A of plan 01 rev 4: attacker from the internet or with a tester key

Date: 2026-11-21. Auditor: `security-architect` agent (Fable), independent of the other auditors
and of earlier rounds. Condensed record written by the coordinating session.

**Verdict: PASS WITH CHANGES. No blocking finding.** The stolen-key section is honest and its
residual risk is reasonable for four known testers. The items below are wording fixes and build
requirements.

## Non-blocking findings and build requirements

- **N1. Polling a stolen key is free.** Sustained use of a real key outside its window should
  mark it "must rotate at next activation" automatically; a false positive costs one rotation.
  Optional: bind the live window to the network that did the activation (costs re-activation on a
  network change; useless if Chub calls from its servers).
- **N2. Rotation does not undo memory poisoning.** A thief can write into the stack's memory, and
  ordinary links are not removed from replies. The notice and runbook should say "suspected theft
  means rotate and wipe"; wipe should force a rotation.
- **N3. Publish only in-window key hashes to the edge.** Otherwise a stolen but inactive key
  passes the Worker and reaches the front door at any hour, and timing separates unknown from
  known-inactive keys. Cost: up to about 60 seconds between activation and first use. The gateway
  checks key and window before reading the body or starting a stack.
- **N4. One TOTP attempt counter for every action** (activate, rotate, wipe, enrol). Otherwise an
  attacker with the mailbox can brute-force the code on rotate and be shown a new key; that chain
  has one control. The enrolment code is bound to one account, high-entropy and attempt-limited.
- **N5. The reply filter must cover every text field.** SPM streams `reasoning_content` as well
  as `content` (`proxy/api/routes.py`, around lines 1687 to 1706). Rebuild each stream chunk from
  a field allow-list; filter statefully across chunk boundaries; cover markdown, reference-style
  and HTML image forms; remove all remote image links. Requests: text content only, no image
  parts, tools or response format.
- **N6. The plain-HTTP burn can be undone by a later publish** if the edge list is one value. Use
  per-key entries or a tombstone the portal never overwrites. "Always Use HTTPS" must stay off on
  the API host or the Worker never sees the request (prototype item).
- **N7. Alert 4 lets one key holder stop the service for everyone.** If the scheduler and the
  model filter disagree on any cap, a crafted request passes one and is rejected by the other,
  firing the kill switch. One shared allow-list source, filter caps slightly looser than the
  scheduler's, a differential fuzz test. "A healthy VM produces no dropped packets" is optimistic
  (late packets on expired connections are routine): soak-test first and trigger on
  new-connection drops only.
- **N8. Cloudflare watch gaps.** Add Worker bindings and settings; redirect, transform, origin
  and snippet rules; account members and API tokens; logging state. Connector IDs probably change
  on each `cloudflared` start, so "unknown connector" should mean a count other than one or a
  mismatch with the ID the gateway reports. Define behaviour when the watch's own token fails:
  alert first, kill only after sustained failure. An account thief has up to an hour; the
  runbook's rotate-everything is the answer.
- **N9. Portal request forgery.** "Lock now" needs only the Access session, so any page in the
  tester's browser can try it. Forgery tokens, an Origin check and SameSite cookies on every
  portal action.
- **N10. Smaller items.** The Worker never logs the Authorization header; Worker logs off;
  billing alerts; kill-switch re-arm also cancels activations; the generic failure carries CORS
  headers.

**Denial of service and oracle summary.** An internet attacker without a key cannot trigger
lockdown, the kill switch, wipes, lockouts or the timed rules. A key thief can exhaust one
tester's budget and queue slot, which is bounded and is itself a signal. The generic response
gives guessers nothing; for a thief, `429` and timing still reveal a live key, as the plan says.
The real cost of the 48-hour rule is habituation.

## Contradictions and wording

- The optional Bearer-prefix WAF rule must exempt `OPTIONS`.
- The front door checks the Access token but has no network to fetch signing keys: say the portal
  backend supplies them.
- The route's fail-closed mode is documented only for the free plan's daily limit; under the paid
  plan it is moot. The Worker's own deny-on-error is the control; ban `passThroughOnException`.
- "Streams cut" on lock and rotate has no mechanism; state a re-check interval.
- Lock now followed by activate and rotate needs two codes while a code cannot be reused: make it
  one combined step.
- "Until the owner resets it": define a counter unlock as distinct from an authenticator reset.
- "No uninvited party gets any response from our machines" is untrue for a stolen inactive key
  unless N3 is adopted; the timing test in section 6 likewise.

## Sound, do not rework

The edge as a filter with gateway re-checks; the paid plan; 256-bit keys as SHA-256; rotate and
wipe behind TOTP; admin-issued enrolment code; no internet admin interface; canaries unreachable
from the internet; the per-tester pod as the bound for a stolen key; one request in flight,
round-robin, budgets; the front door building a new request; plan 02's tag grammar and HMAC;
Bot Fight Mode off; the narrower triggers.

## Verified versus believed

Verified against Cloudflare documentation: the free daily request limit and its absence on the
paid plan; route failure modes (fail open bypasses the Worker, fail closed returns an error);
no duration limit on a streaming Worker; `passThroughOnException` behaviour; key-value cache
times and negative-lookup caching; free rate-limiting constraints; Bot Fight Mode cannot be
skipped; one-time PIN behaviour. Verified locally: SPM's `reasoning_content` stream field.
Believed, not confirmed: WAF rules run before Workers; header matching on the free plan; a
plain-HTTP request reaching the Worker; connector IDs changing per start; dashboard migration of
a local tunnel; Chub rendering images in replies. All belong in the phase 0 prototype list.
