# Audit A of plan 01 rev 2: attacker from the internet or with a tester key

Date: 2026-11-21. Auditor: `security-architect` agent (Opus), independent of audits B and C.
This is a condensed record of the auditor's report, written by the coordinating session.
Owner decisions on each finding: pending.

**Verdict: FAIL, but close.** The architecture is sound. Four blocking findings, each fixable in
the plan text plus a small amount of build work. No redesign.

## Blocking findings

| # | Weakness and attack path | Recommended control |
|---|---|---|
| B1 | Chat content leaves the VM through the journal, and wipe stops being real. Section 4.7 keeps content in the VM; 4.8 ships the VM journal off it, append-only. Podman's default log driver here is journald, and SPM logs the full request payload at INFO (`proxy/api/routes.py:1757`) and system-message text in a warning (`routes.py:1791`). A key holder's injected text reaches the "safe for agents" log, and that copy survives wipe and the 30-day deletion. | Write down every log path. Container log driver `none`, or a file inside the stack volume. SPM payload logging off in the tester image. Ship only the operational log plus allow-listed journal fields (unit, priority, exit status), never message text. All retention inside the VM tied to wipe and expiry. Phase 5 test: send a marker string in chat and search the shipped logs for it. |
| B2 | A stolen key comes back to life each time its owner activates it, and the "known key, not activated" response tells the thief when to try. Keys are most likely stolen from the client that uses them daily (Chub storage or servers, Jan config), so the thief gets every 20-hour window until the 30-day rotation. Only the country/network alert stands in the way, and it fails if Chub calls from its servers or the thief uses a VPN in the tester's country. | One generic failure text for every failure, for example "key unknown or not active; see the portal". Count failed uses of known keys and alert above a small threshold. At each activation, show the tester the previous window's usage (requests, distinct networks, failed attempts) with a one-click rotate. "Lock now" also rotates the key. Correct the claim in 4.4. |
| B3 | No detection at the Cloudflare layer, where traffic is decrypted. An account takeover can change the Worker to log keys and bodies, or add an identity provider that asserts a tester's email. Stolen tunnel credentials let a second `cloudflared` run elsewhere as a replica and receive live traffic. | A code-based check from the host, at least hourly, with a read-only API token: Worker script hash, routes and fail mode, WAF rules, Access apps, policies and identity providers, DNS records, tunnel config source, connector count and origin IPs. The portal checks the token's email against its own tester table and pins the expected identity provider. Cloudflare audit-log notifications on. |
| B4 | Enrolment and reset of the second factor have no stated channel. Over email, whoever controls the tester's mailbox (the first factor) also gets the second. An agent with a compromised mailbox can trigger the lockout and then ask for a reset. | Enrol and reset only in person or on a voice or video call; never send the setup code by email. A reset also rotates the key. TOTP secrets encrypted with a unit credential and kept out of off-VM backups. |

## Non-blocking findings

- N1. The free-plan rate-limit rule cannot be "unauthenticated traffic only": one rule, IP only, 10-second period, expression limited to path and verified-bot fields. Use a WAF custom rule that blocks API requests without a Bearer header carrying the key prefix (check the header field is available on the free plan), and set the rate rule high enough for shared Chub IPs.
- N2. VM to host is not one flow by default: libvirt's firewall zone allows dhcp, dns, ssh and tftp to the host. Use a custom zone with only the model port and a reject default; add it to the phase 0 prototype.
- N3. The model server is the main path from VM to host. The scheduler re-serialises every request, allow-lists parameters, clamps `max_tokens` (SPM forwards a client-supplied value with no default, `routes.py:95`); the model server starts without slots, props or metrics endpoints; budget in model-seconds or count prompt tokens.
- N4. "Outbound limited to cloudflared and updates" cannot be enforced by IP against the Fedora mirror network. Use a host-side update proxy or one pinned mirror, plus the tunnel port to Cloudflare ranges.
- N5. Response bodies need the same treatment as headers: fixed error text; `/v1/models` served statically.
- N6. Worker details: route pattern covers every path on the API host; workers.dev and preview URLs disabled; deny on any storage or exception error; cache lifetime 60 s or less; per-key limits need a global counter (the gateway limit stays authoritative).
- N7. The hash-store token probably cannot be scoped to one namespace (unconfirmed): storage-edit only, no script permission, client-IP filtering.
- N8. Chub exposes the key either way (its servers hold it, or it sits in a browser on a site full of user-written cards). Strengthens B2.
- N9. Cross-tester prompt-cache timing on the shared slot: low risk, accept.

## Contradictions and gaps

- 4.7 versus 4.8 on the journal; D15 deletion versus append-only shipped logs.
- D14: Access session lengths come from a fixed list and 20 hours is not confirmed. Separate the two clocks: Access session (for example 12 hours) and the key window (20 hours, enforced by the portal).
- "Strips `X-SPM-*`" is not enough: SPM also takes identity from `X-Session-ID`, `X-Chat-ID`, `X-Conversation-ID` and body `session_id`/`user` (`routes.py:1073-1103`). The allow-list must win.
- Locked, rotated and expired keys must look exactly like unknown keys.
- Revocation and "lock now" must also cut streams already in progress; section 4 does not say so.
- The decoy `/admin` must be evaluated before the WAF path block or it never fires.
- The front door also routes the portal host: host-based routing and the Access token check must happen before any body parsing.
- What a tester sees if a stack cold start runs past the edge timeout.

## Prototype items that could change the design

1. Chub calling from its servers rather than the browser would undermine key confidentiality, the country alert and per-IP limits. It may argue for Jan first.
2. SELinux with mounted sockets: if it fails, the tempting fallback is pod networking, which breaks "no network". Decide a fallback now.
3. Capacity with prompt-cache loss: viability, not security.

## Sound, do not rework

The edge as a filter with every check repeated; fail closed; network-less per-tester pods (the
right answer to SPM's forgeable headers); 256-bit keys hashed with SHA-256; TOTP checked by our own
code; the model on the host behind one keyed port; the VM boundary and phase 0 hardening; the
operational/content log split as a concept; canaries, a coded digest with heartbeat, digest-pinned
images; D16 (one VM, a pod per tester).

## Verified versus believed

Verified against Cloudflare documentation: Workers free plan 100,000 requests a day, fail-closed
returns an error and fail-open bypasses the Worker; `cloudflared` ingress supports Unix sockets;
key-value changes may take 60 seconds or more to propagate; free-plan rate-limit constraints;
Access session options and revocation; tunnel replicas all receive traffic. Verified locally: the
host state in plan section 3, podman's journald default, and the SPM facts cited above. Believed,
not confirmed: WAF custom rules run before Workers; hash-store tokens cannot be scoped to one
namespace; a local tunnel can be migrated to dashboard management by someone with account access;
the roughly 100-second proxy timeout; custom rules can match request headers on the free plan.
