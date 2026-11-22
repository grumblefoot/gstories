# Round 2, audit A of plan 01 rev 3: attacker from the internet or with a tester key

Date: 2026-11-21. Auditor: `security-architect` agent (Sonnet), independent of the other auditors
and of round 1. Condensed record written by the coordinating session.

**Verdict: PASS WITH CHANGES. No blocking finding.** Items 1 to 3 are decisions rather than
details and should be written into the plan before the human engineer sees it.

## Non-blocking findings and build requirements

1. **Enrolment can be raced.** D25 is a procedure, not enforced by the portal. If any allowed
   email can enrol TOTP on first login, an attacker with a tester's mailbox enrols first. Fix:
   enrolment and reset work only with a single-use, short-lived token the owner issues over
   operator SSH.
2. **Rotation may bypass TOTP.** 4.4 requires a fresh code only for wipe. If rotation needs only
   the Access session, a mailbox thief rotates, sees the new key and takes over. Fix: rotation
   needs a fresh TOTP code and a new key starts inactive. "Lock now" may need only Access, since
   it reduces access. A test for each rule.
3. **The stolen-key section overstates its layers.**
   - The generic failure text does not help against a thief holding a real key, who polls and
     sees success when the window opens. Keep D21 for enumeration, but do not list it as a layer.
   - The 20-hour window mainly protects dormant keys.
   - The out-of-window counter and the one-in-flight rule are weak against a patient thief.
   - "Cannot read stored chats" understates it: a key holder can ask the model to recite memory
     and can write into the tester's memory. The notice should say that anyone with the key can
     read and alter what the stack remembers.
   - Residual risk for a four-person alpha: acceptable. Per-tester separation is the real control.
4. **Key over plain HTTP.** A tester who types `http://` sends the key in the clear. The Worker
   treats any key seen over plain HTTP as burned and rotates it. Minimum TLS 1.2.
5. **Registrar and DNS are a separate trust anchor.** A registrar takeover redirects the domain
   and the Cloudflare watch would not see it. Strong sign-in and lock at the registrar, DNSSEC, a
   CAA record, and an external nameserver check in the watch.
6. **Worker-to-gateway events** need an HMAC with a Worker secret and timestamp, checked before
   parsing; a bad one gets the generic failure; no free text. Test for false alarms: clients may
   call `/v1/models/`, `HEAD` or other paths and fire the "valid key probing" alert.
7. **Automatic lockdown triggers.** Lock down on a change to the Worker script, routes, DNS or
   Access policy, or an unknown tunnel connector. Do not lock down on connector origin-address
   changes (a dynamic home IP or a reconnect would trigger it). Exclude the owner's own scans from
   the canary-file alert. The lockdown, 48-hour and dead-man rules cannot be triggered from the
   internet. Alerts name the stack ID, not the tester's email.
8. **Failure-path oracle.** The maintenance 503, lockdown and tunnel-down give a valid key a
   different response from an unknown key. The Worker should catch origin failure and return the
   generic failure; a maintenance response is shown to everyone or no one. Compare timing as well
   as bytes.
9. **Budgets.** Count model-seconds or prompt-processing time, not only tokens. Allow-list `n`
   (force 1), `logit_bias`, `logprobs`, `stop`, `stream_options`. TOTP rate limit per account
   first; the global limit only as a backstop, or one mailbox can block every tester's activation.
10. **Edge flood.** A free-plan WAF rule on method and path (certainly available) sheds most junk
    without the header match. Free key-value reads are also capped at about 100,000 a day. Make
    "quota exhausted" distinguishable from lockdown in the heartbeat.
11. **Portal details.** The flow table omits the fetch of Access signing certificates (the team
    domain). Cloudflare address ranges need a refresh job. A token limited to the home IP breaks
    on a dynamic address. The front door accepts only an allow-list of Cloudflare headers.
12. **Wipe wording.** Deleting a key file on a copy-on-write filesystem leaves residue; the
    guarantee holds against anyone without the VM passphrase. Say so.
13. **Chub in the browser.** CORS is not the control. Return the exact origin with `Vary: Origin`.
    The real exposure is the key in Chub's browser storage; add it to the notice.
14. **A chain with one control:** an injected dev agent writes a root script and the owner runs
    it. The only layer is the owner's attention. Acceptable if stated.

## Contradictions and wording

- State once which responses are identical for whom (other path, out-of-window key, maintenance).
- Define the re-authentication each portal action needs.
- "Access has no 12-hour option" is resolved: durations run from 15 minutes to one month.
- "Cache lifetime 60 seconds or less": the documented minimum is 30 seconds, default 60.
- "Fails closed" is used for both the route setting and the Worker's own errors; name both.

## Sound, do not rework

The edge as a filter with gateway re-checks; outbound-only tunnel, `workers.dev` disabled, login
certificate removed, Access token checked before body parsing; request rebuilding and fixed error
bodies; one Unix user, pod and encrypted volume per tester with no network; SHA-256 of 256-bit
keys; double validation of typed logs; fail closed; scheduler and model-server confinement.

## Verified versus believed

Verified against Cloudflare documentation: Worker free limits (100,000 requests a day, error 1027
over the cap, fail-open and fail-closed route modes); 5 free custom rules; free rate limiting (one
rule, path and verified-bot fields, per IP, 10-second periods); free key-value limits; Access
session durations; one-time PIN expiry. Believed, not verified: whether free custom rules can
match a header; whether the WAF runs before a Worker; dashboard override of a local tunnel config;
key-value consistency delay; token scoping. Not checked: SPM source claims.
