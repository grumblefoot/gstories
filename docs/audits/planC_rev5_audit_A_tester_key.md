# Plan C rev 5, audit A: attacker with the tester's device or key, a second device, the LAN or the internet

Date: 2026-12-01. Auditor: `security-architect` agent, independent of the other auditors; did
not read earlier audit records. Audited commit `a071251`. Brief read: the repository copy of
`.claude/agents/security-architect.md`, sha256 `ee67a0ce…28f67428d009b` (no root-owned copy exists
yet). Condensed record written by the coordinating session. Owner decision on the blocking
finding: pending.

**Verdict: FAIL, on one blocking finding, a one-sentence text fix.** Everything else in scope
passes with build requirements.

## Blocking finding

**A-1. C16's push condition is weaker than 4.1 and 4.7 assume; a patient key holder slips
through it.**

- C16 triggers on "a second address seen for a key within the same day". 4.1 and 4.7 speak of an
  "unknown address" check; the digest lists distinct client addresses per key but not new ones. An
  implementer following C16 builds a same-day comparator.
- Attack path: the attacker holds the key plus a device already in the tester's tailnet (the
  tester's idle phone, or a phished identity). Node sharing is to the user, so every device in the
  tester's tailnet is a sharee peer from day one (verified); the peer-count watcher's baseline
  already includes it. The attacker uses the key only on days the tester does not: one address per
  day, never two, no push, ever.
- Control: reword C16 and 4.7 to "any client address not in the key's accepted set raises a push
  within minutes; the set is baselined at the sprint 5 call and extended only at the admin seat".
  Same for sharee peers: any peer not in the accepted set, not a count. The digest adds "new
  addresses for key: N".
- Cost: text now; at build, one small file of accepted addresses and one comparison in the existing
  root watcher. Zero usability cost.

## Non-blocking findings and build requirements

2. **`llama-server` public routes.** Besides the health routes, the model-list routes are also
   unauthenticated in the server as the auditor knows it (the README names only health as public;
   verify at the sprint 4 build check). Only loopback callers reach them and they reveal only the
   model file name; change the sentence so the build check does not fail on a known fact. Add two
   cheap second layers behind SPM's clamp and pin: a prediction cap on the chat unit (the server
   clamps request length to its own cap; verify on the installed version) and never router mode, so
   the unit serves one model whatever the request names.
3. **Request bodies on disk.** nginx spills bodies larger than its body buffer to a temp path;
   chat bodies near the cap will spill. Set the buffer equal to the body cap, or put the temp path
   in the unit's private tmp; add the temp directory to the marker test and the wipe list.
4. **`error_page` list.** nginx answers 408, 414, 494 to 497 and 501 with its own page; add them.
   With `server_tokens off` the leak is only the word "nginx".
5. **SPM checkout and `ReadWritePaths`.** A key holder who gets code execution through SPM runs as
   `spm`; the checkout and `.env` must not be writable by `spm` (root-owned, read-only), so there is
   no code persistence between windows. Edge of scope A; auditor B should confirm.
6. **Notice.** Add one line: every device in the tester's own tailnet can reach the front door's
   port once the share is accepted (they still need the key), which is why the key must not be in
   synced backups.

## Already good enough

Node sharing plus grant plus console check match the documentation; the `ssh` rule's reasoning is
now correct and `autogroup:self` with the dev user cannot match a sharee; the sprint 5 real SSH
attempt is the right check. The firewall allow-list and interface rule. The front door process
model, `LoadCredential=`, `map` with include and a fixed default, hex key, `Authorization` emptied,
`X-SPM-User` from the key id; `limit_conn` counts only in-flight requests, so the cap does what C16
now claims and no more; `limit_req` on the address handles the empty-key case. Header and route
allow-list against SPM: the seven pass-through headers are exactly the extension macros; SPM's
other routes, including memories, imports and the 39 admin routes, are all blocked; fixed
`/v1/models` is mandatory. The tester model server from the key side: nothing a key holder sends
can change what is loaded. Window, timers, notice, pass-through tests and re-run triggers. Nothing
in rev 5 reopens the LAN or the internet.

## Verified versus judgement

Verified: plan text (lines cited); playbook and hardening plan; `proxy/api/routes.py` routes and
header reads, `/v1/models` listing backend ids; `proxy/main.py` 69-72; `proxy/api/admin_routes.py`
prefix and route count; `st_extension/SPM-Chat-ID/index.js`; SELinux enforcing,
`httpd_can_network_connect` off, nginx and llama-cpp not installed, Tailscale 1.104.7, listeners,
zones, nftables inactive; Tailscale KB 1084 and 1193; nginx limit_conn, map and core module pages.

Judgement: the public endpoint set of `llama-server` beyond health and its prediction cap are from
memory of the source; `tailscale status` on the shared node listing all sharee devices is expected
from how netmaps work; policy `tests` accepting a sharee email is untested, as the plan says.
