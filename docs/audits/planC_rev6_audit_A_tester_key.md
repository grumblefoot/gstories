# Plan C rev 6, audit A: attacker with the tester's device or key, a second device, the LAN or the internet

Date: 2026-12-02. Auditor: `security-architect` agent, independent of the other auditors; did not
read earlier audit records. Audited commit `05b019c`. Brief read: the repository copy of
`.claude/agents/security-architect.md`, sha256 `ee67a0ce…28f67428d009b`. Condensed record written
by the coordinating session. Owner decision on the blocking finding: pending.

**Verdict: FAIL, on one blocking finding, one sentence to fix.**

## Blocking finding

**A-1. The tester's Postgres role is unspecified, and SPM as shipped expects a superuser.**

- 4.3 says a key holder who gets code execution through SPM cannot persist code between windows,
  resting on the root-owned read-only checkout. The database is the other writable, persistent
  thing in the tenant, and the plan never says what the `spm` role may do. `spm init` (`spm/db.py`
  125-150) connects to the maintenance database, creates the database and expects to create the
  `vector` extension; the compose gives it the Postgres superuser. Carried unchanged to the native
  shape, the identity-mapped role is a superuser.
- Attack path: a key holder sends crafted card or chat text; SQL injection as a superuser is code
  execution (`COPY ... TO PROGRAM` runs a shell as `pg-t`; `ALTER SYSTEM` or files in the data
  directory persist across the window's stop and start). Reach is small (socket only, no GPU, no
  home, no egress) but it is a foothold that survives, and the `execve` audit rule names only `spm`
  and `gst-fd`.
- Control: database and `vector` extension created once at the admin seat as the Postgres
  superuser; the `spm` role owns the database and nothing else: `NOSUPERUSER NOCREATEDB
  NOCREATEROLE`, not a member of the server-file or server-program roles; the tester instance runs
  only against the existing database. Extend the `execve` audit rule to `pg-t` and `llm-t`. Sprint 4
  check: from the `spm` role, `COPY ... TO PROGRAM` and `ALTER SYSTEM` are refused.
- Cost: ten minutes at the admin seat; one sentence in 4.3 and one line in sprint 4.

## Non-blocking findings and build requirements

1. **C8 contradicts 4.2.** C8 promises tester-visible errors carry a reference code; 4.2 intercepts
   400, 413, 500, 502 and 503 and replaces the body. SPM emits useful 413 and 502 or 503 bodies with
   exception text (`routes.py` 2716, 3038, 3048). Intercepting is right (the text can name the
   backend); carry reference codes only in 200-status bodies or drop the sentence from C8. Also 409
   `turn_superseded` (3059) is not intercepted and passes exception text; add 409.
2. **Unify status codes, not only bodies.** `error_page` without a replacement code keeps the
   upstream status, so a key holder learns "down" from "rate limited" from "bad route". Harmless
   against a strong key, but D21 should say same text and same status, with one chosen code
   throughout.
3. **Response headers are not mentioned in 4.2.** `X-SPM-Self-Goals` is gated by a debug setting
   (`routes.py` 5176-5183); require it unset in the tester instance and hide the header at nginx as
   a second layer. Other `X-SPM-*` response headers reveal game state to the card's own player;
   acceptable, record it.
4. **Grants, not only the `ssh` section.** Tailscale documents that a wildcard source in a grant
   covers share recipients. Extend the monthly check to "no wildcard or `autogroup:shared` source in
   any grant other than the tester's".
5. **Sharee-peer check needs its own sprint 5 assertion**: the second device appears in the
   sharee-peer set before any request, and the push fires.
6. **The `llama-server` prediction cap is untested as a second layer.** Add a direct call from the
   `spm` account with `max_tokens` above the server's cap and confirm the reply stops at the cap.
7. **Notice wording.** "Every device signed in to your Tailscale account", not "every device in your
   tailnet".
8. **Small correction.** nginx creates its body temp directory 0700; the control (buffer equal to the
   cap, or private tmp) is still right; fix the reason.

## Already good enough

Node sharing: the invite is redeemable by any account, so the grant naming the login plus the
console check is the correct binding; the sharer's policy governs; the shared node is quarantined.
Tailscale SSH: two layers, the `ssh` source is the owner's login and SSH to a shared node works
only for tagged nodes, and aiserver is untagged; the policy docs confirm `tests` accept user emails
and host aliases. Front door against the extension and SPM: the seven headers are exactly the
extension's macros minus the shadow header; the session-identity headers SPM honours are dropped;
undeclared body fields are dropped by the request model, so a key holder cannot pass grammar, LoRA
or prediction fields to the model server; the fixed `/v1/models` body is needed; `Authorization`
emptied, case-insensitive `map`, `include` inside `map`, empty keys uncounted, in-flight counting:
C16 as worded works. Admin routes, three layers. The interface-only input rule's reasoning holds.
`IPAddressAllow` filters both directions on IP only, so the unit statement is correct. Nothing in
rev 6 reopens the LAN or the internet.

## Verified versus judgement

Verified: HEAD and brief hash; Tailscale 1.104.7, no tags, one user, five peers, daemon socket
0666; nginx not installed; firewalld and nftables versions; `ip_unprivileged_port_start=1024`;
SELinux enforcing; listeners; SPM `proxy/api/routes.py`, `proxy/api/admin_auth.py`, `proxy/main.py`,
`spm/db.py`, `config/Containerfile`, both compose files, `st_extension/SPM-Chat-ID/index.js`
(474-486); Tailscale KB 1084, 1193, 1337, device-visibility and inviting-versus-sharing pages; nginx
map, limit_conn, limit_req and proxy module pages; llama.cpp server README; `systemd.resource-control`.

Judgement: the superuser default of the compose's database user; `COPY TO PROGRAM` and
`ALTER SYSTEM` as persistence; the server's prediction clamp; nginx temp directory mode; what
`tailscale status` on a shared node lists.
