# Round 4, audit A of plan 01 rev 5: attacker from the internet or with a tester key

Date: 2026-11-21. Auditor: `security-architect` agent (Opus), independent of the other auditors
and of earlier rounds. Condensed record written by the coordinating session.
Owner decision on the blocking finding: pending.

**Verdict: FAIL, on one blocking finding.** The fix is a few sentences in the plan and cheap to run.

## Blocking finding

**B1. A compromised VM decides who can reach it from the internet, and the plan's statement of
this risk is wrong.** (Audit B of the same round found the same weakness independently.)

- The list of key hashes published at Cloudflare comes from inside the VM. `gst-link` checks its
  format and `gst-cloud` publishes whatever it contains. Section 4.2 says VM root can leak data
  only through replies "rebuilt and capped by code outside its control". The front door that
  rebuilds and caps replies runs inside the VM; the Worker and `cloudflared` pass replies through.
- Attack path: a stolen key used in its window, an SPM bug, a container escape, then VM root. VM
  root adds a hash for a key the attacker invented and patches the front door to accept it. The
  attacker then has a permanent, full-speed channel from the internet to every unlocked stack. It
  survives window end, rotation and the tester's attention. No host signal fires.
- Control, all on the host: (a) `gst-cloud` refuses to publish more hashes than the number of
  provisioned testers, held in a root-owned host file the provisioning script updates; (b) every
  hash not seen before sends a push alert naming the stack ID; (c) a host-side daily count of
  bytes from the VM to `gst-edge`, with a threshold that triggers the kill switch; (d) rewrite
  the residual-risk statement.
- Cost: about a day of code, plus one alert per rotation.

## Non-blocking findings and build requirements

- **N1. One key holder can trip the kill switch.** Signal 4 treats every model-filter reject as a
  kill, but the filter's per-minute caps and upstream errors during a model restart are not
  covered by the "slightly looser" rule. The scheduler's rate limits must be strictly tighter
  than the filter's; an upstream error is not a reject; the differential fuzz covers rate and
  timing. Likewise in `gst-link`: flooding the operational log must not fail the whole pull and
  run out the 6-hour timer. Pull the key list and heartbeat separately; on overflow, truncate and
  count dropped lines.
- **N2. The watch misses a change reverted between checks.** Also read the account audit log
  since the last check. Re-arming after a signal-3 kill should force a rotation for every tester,
  since keys may have been harvested.
- **N3. The tombstone guarantee cannot hold as written:** the store is last-write-wins. Keep
  tombstones as separate entries the Worker reads on every request, with the tombstone winning.
  Burn only when the key matches a published entry. Give every published entry an expiry at the
  window's end, so the edge drops keys even if `gst-link` stalls.
- **N4. Activation delay** is about three minutes, not two. A burned key can still pass elsewhere
  for about a minute. Correct the wording.
- **N5. Identity-provider pinning cannot be done from the token:** it carries no such claim, and
  the VM has no internet. Move the check to the watch.
- **N6. The reply filter is the only control against image-beacon leaks.** A short hold-back
  buffer cannot handle reference-style images. Neutralise rather than parse: always break `![`
  and escape `<`. Optionally a second check in the Worker.
- **N7. `cloudflared` on the host** is a net gain. Custom services on Fedora normally run
  unconfined by SELinux (believed), so the host units rely on the systemd sandbox alone: write
  small policies or record the decision. Restrict `gst-edge` to port 7844 and the documented
  tunnel addresses plus DNS.
- **N8. Smaller items.** A separate front-door listener per hostname (a flow-table change, so a
  delta audit); the portal refuses framing and uses a strict content policy; a failed 15-second
  re-check cuts the stream; a per-IP rate rule on the API host; restart timing reveals when
  another tester is active (accept in writing).
- **N9. Plan 02.** The capture should also check whether Chub syncs the API key to its servers as
  an account setting. A bad tag line should return its own fixed error after authentication.

## Contradictions and wording

- "Rebuilt and capped by code outside its control" (B1).
- "The harm is bounded to that one tester's stack" holds only while containment holds; a key is
  also the entry ticket for attacking SPM, the gateway, the filter and the model server.
- "Publishing never overwrites" a tombstone (N3). "Rejects any identity provider other than the
  pinned one" (N5). "About two minutes" (N4). "A model filter reject" needs a definition (N1).

## Sound, do not rework

An internet attacker has no path to any lockdown, kill switch, burn or lockout. The edge and
gateway layering. Publishing only in-window keys. The portal: Access, token verification in the
VM, the tester table, TOTP for anything that matters. In-person enrolment codes, one attempt
counter per account, single-use codes. One pod per tester. The typed log, the wipe delay, the
restart between testers, the VM without an internet route. The stolen-key residual risk is
acceptable for four known testers.

## Verified versus believed

Verified against Cloudflare documentation: key-value propagation, negative-lookup caching,
last-write-wins, expiry minimum; Access token claims (no identity-provider claim); signing-key
rotation every 6 weeks with a 7-day overlap; a route pattern without a scheme matches plain HTTP;
the audit-log API; tunnel egress on port 7844; WAF phase order. Verified locally: SELinux
enforcing; listeners as in section 3; SPM requests `/props` and handles `reasoning_content`. Not
verified: whether Workers run after the WAF; whether a storage token can be limited to one
namespace. Believed: the SELinux domain for custom services; connector-ID behaviour; how Chub
syncs settings.
