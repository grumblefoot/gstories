# Plan C rev 3, round 3 resolution

Date: 2026-12-01. Audits A, B and C of commit `bfb2d21` (records `planC_rev3_audit_*.md`), five
blocking findings, three distinct. Owner decisions recorded here; fixes are in plan C rev 4.

## Owner decisions taken during the round

- **Browsers (C18).** The auditors asked for no Google-signed-in browser on aiserver. The owner
  declined: the personal Google account is the sign-in for Tailscale, Claude, Antigravity and games
  on this machine, Advanced Protection is already on, and the account is registered with Google as
  a feature tester, so Google monitors it. Accepted instead: no browser session survives the browser
  closing (root-owned policy clears cookies on exit, sync and browser sign-in off), sign-in flows in
  a dedicated profile closed after use, the Tailscale console preferably from the phone, a
  signed-in-account count of zero at rest in the snapshot, and a tailnet policy and device-list
  check every few minutes as the layer behind it. Residual accepted in writing in C2 and C18.
- **Tester model server (C19).** Accepted: two fixed `llama-server` units under their own account
  with a credential-delivered key only the tester's SPM holds; the owner's Lemonade is never on the
  tester path; the stop rule frees the tester side when the owner needs the memory.
- **Antigravity (C17)** signs in with the same personal Google account; recorded, covered by C18.

## Blocking findings and their resolution

| Audit | Finding | Resolution in rev 4 |
|---|---|---|
| A, B | A-1 and B2: the front-door port can be squatted outside the window; a leaked key works from loopback | C6, 4.1, 4.2, 4.4: nginx as `User=gst-fd` on a port below 1024 with `CAP_NET_BIND_SERVICE`, running all the time and answering the generic error while the tester target is down; an nftables input rule accepting the front-door port only from the Tailscale interface; the foreign-listener check extended to every tester port; sprint 4 checks that the dev account cannot bind the port; the C16 residual extended; the sprint 5 second-client test runs from the tester's second device |
| B | B1: the plain Lemonade key held by uid 1000 controls the server that sees every tester prompt | C19, 4.3, 4.4: the tester's model is served by two fixed `llama-server` units under `llm-t` with a key from a root-owned credential delivered only to `llm-t` and `spm`; no load, pull or configuration routes; Lemonade stays the owner's; `CacheDirectoryMode=0750`; the sprint 3 test rewritten |
| B, C | B3 and C-1: no rule on where the trusted-core web consoles are used; the browser on aiserver holds live Google sessions | C18 and 4.7, by owner decision as above |

## Non-blocking findings

All folded into rev 4: email invite as the single-use kind; `limit_req` directives in one block;
`IPAddressAllow` with the tailnet ranges on `gst-fd` and established-state egress; `User=gst-fd`
with `LoadCredential=`; `X-SPM-Shadow` dropped on purpose and body fields noted; two firewall rules
per entry for IPv6 and one device for the C16 check; re-run triggers named; "do not forward the
invite link" in the notice (4.1, 4.2, 4.9); `--network none` and a static user namespace for the
container, `RestrictNamespaces`, `CapabilityBoundingSet`, `ProtectSystem=strict`, `UMask`,
`LimitMEMLOCK`; `lemond.service` named and the user unit masked; `podman.socket` and the AMD box
grant on the turndown list; GPU residue and the router page in the C2 residual; the polkit dialog
rule; service-account creation moved out of "prepare early" (4.3, 4.4, 4.7, section 5); the managed
settings prevention keys, the wider persistence list, diffs reviewed at the admin seat, a root-owned
copy of the reviewer brief; ABRT masked and in the marker test; the snapshot split and baseline
accept; a dead-man alive check; the admin password never typed in the dev session; the Apple
recovery wording; append-only on the event file, `map` default literal, Postgres terse errors,
snapshot free text through the viewer, the wipe sequence widened, `pamu2fcfg` on aiserver stated
(4.6, 4.7, 4.9).
