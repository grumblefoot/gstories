# Plan E7b, step G1: Gatehouse on AMDServer, owner only

DRAFT 0.1, 2026-12-29. Brings Gatehouse's `home`, `front` and watcher up on AMDServer, reachable on the
tailnet only, with the owner as its only user. It follows:
- plan E7b (`08_plan_E7b_home_gate_v1.0.md`), step G1 and section 3.6;
- the whole-system security review (`docs/audits/gatehouse_system_review_security.md`), whose findings
  1, 6 and 10 land here.

Not built; needs one review (plan D, D6) and the owner's go. Each port or grant change needs the owner's
OK, as noted.

## 1. Before it starts

| # | Precondition | Who |
|---|---|---|
| P1 | Slice 9 (`gatehouse/briefs/09_review_fixes.md`) built, reviewed, and contract 1.1 frozen | builder, reviewer, owner |
| P2 | A Google OAuth web client for Gatehouse, with redirect URI `https://<AMDServer tailnet name>:8443/auth/callback` (or `:443`, see section 2) | owner |
| P3 | Tailscale HTTPS certificates switched on in the tailnet's admin console. The machine's tailnet name then shows in public certificate logs (E7b 3.6) | owner |
| P4 | Only the household uses AMDServer (owner, 2026-12-29) | — |

**Accepted for an owner-only G1** (owner, 2026-12-29, review finding 5): no copy of Gatehouse's alerts
leaves the machine, and nobody is alerted, until the watcher cell's collector (WG) and ntfy are live. **No
other user is added to the whitelist until WG is live.**

Also accepted, from E7b sections 4 and 5:
- port 8000 bypasses the gate until G4;
- anyone with `sudo` on AMDServer can read every user's data.

## 2. Owner's decision: the home site's port

| Option | What it takes | Recommendation |
|---|---|---|
| **8443** | Nothing extra. The example configs already use it; the address becomes `https://<name>:8443` | **Recommended.** At 9c, Cloudflare serves port 443 in front of it anyway |
| 443 | `front` gets `CAP_NET_BIND_SERVICE` (bounding set and ambient), one more power for the account that faces the network | Only if typing `:8443` is a real problem on the phone or tablet |

The confirm site stays on 8446. The proxied and API ports (8444, 8445) belong to G2 and G3 and stay
closed in the firewall.

## 3. Steps

Deployment steps run from the royal chat inside a window the owner opens. One agent on AMDServer at a
time. Each step is written as a reviewed script with `apply`, `check` and `rollback` modes, as H1 was.

**D0. Stage on aiserver.**
- Run slice 9's release step: the wheels at the tested versions for CPython 3.15 x86_64 (cryptography
  51.0.1, httpx 0.29.0 and their dependencies), downloaded on aiserver (E-D8), and the installer with
  every hash written inside it.
- Install exactly those wheels into a fresh venv and run the full test suite against them.
- Commit the generated installer. Record its SHA-256 from the reviewer's own output.
- Copy the staging folder to AMDServer (`~/staging-gh/`) and check the installer's hash there.

**D1. Outbound rules** (`amdserver/e8/h1/egress.nft`, rule 2, before the loopback exception). This is
review finding 1.
- `gh-home`:
  - DNS to the router (UDP and TCP 53);
  - TCP 443 to public addresses only (`!= @nonpublic4/6`), so the tailnet, LAN and loopback are
    blocked;
  - everything else counted and dropped.
- `gh-front`: nothing at G1 (counted and dropped). Its clients' connections come in and are answered
  under rule 1. Its channel to `home` is a Unix socket, which these rules don't see. G2 adds the
  per-user upstream ports on loopback.
- `gh-watcher`: nothing (counted and dropped; it also has `PrivateNetwork=yes`).
- Loaded with `systemctl restart egress-rules`, the way H1 is.
- Checks, run as each account with `systemd-run -p User=…`:
  - `gh-home` reaches a public 443 and resolves a name;
  - it can't reach 127.0.0.1:5050, 8001 or 8081, a LAN address or a tailnet address;
  - `gh-front` and `gh-watcher` reach nothing.
- Recorded in the H2 bucket P list (`cells/watcher/HANDOFF.md`).

**D2. Install** (as root, in the window).
- Run the installer from `~/staging-gh/` after its hash check. It creates the accounts, code, records
  and units, and starts nothing.
- Then the owner-only parts, which no agent sees:
  - **Google client secret.** The owner writes it to `/etc/gatehouse/secrets/google_client_secret`
    (`root:root 0400`) from their own terminal, piped to `sudo install -m 0400 /dev/stdin <path>`. It
    never goes through an agent session, a command argument or git.
  - **Whitelist.** The owner's Gmail address only, with 2-Step Verification confirmed (GH-R5). The
    owner writes it, or the agent writes it from the owner's dictation; either way it never goes into
    git.
- `home.json` and `front.json` come from the examples:
  - the tailnet name, the chosen port and 8446;
  - `listen_address` is AMDServer's tailnet IPv4;
  - `google_client_id` (slice 9) and the router address for the home unit's DNS drop-in (slice 9).

  Neither file holds a secret. The router and tailnet addresses stay out of git: they are filled in on
  the box, as `egress.local.nft` is.
- `allowlist.json`: an empty list at G1, since no services are proxied yet.

**D3. Certificate.**
- `tailscale cert` for the tailnet name, into `/etc/gatehouse/tls/` (`root:root 0400`).
- A root timer renews it monthly and restarts `gatehouse-front` (`LoadCredential` keeps the copy it
  read at start; review notes).
- `tailscaled` already has the outbound access this needs (H1 rule 3).

**D4. Firewall and tailnet** (**owner's OK**).
- Open 8443 (or 443) and 8446 in AMDServer's `tailnet` zone.
- The owner adds a tailnet grant from their own devices to `tag:amdserver` on those two ports.
- Port 8000 stays as it is.

**D5. Start, in order: watcher, home, front.** Slice 9's start check refuses each service while its
account has no egress lines.

**D6. Check** (E7b G1's "done when" and the host checks in the Gatehouse hand-off):
- **The owner signs in from the phone or tablet** (GH-C5 in a real browser). This covers the Google
  sign-in, the passkey on the confirm site, the home page, and a correct origin and session cookie on
  each site.
- A Google account not on the whitelist gets the generic refusal.
- Removing the owner from the whitelist ends their session within 5 s. Put the owner back afterwards.
- With the whitelist file broken, or `home` stopped, nobody gets in. Restore it.
- `google_ids.jsonl` is append-only (`lsattr`).
- **GH-C12:** the checks of D1, repeated with the services running. Also: `home` reaches nothing on
  loopback, the LAN or the tailnet except DNS.
- **GH-C18:** from an owner device on the tailnet, only 8443 (or 443), 8446 and 8000 answer on
  AMDServer.
- The watcher writes records and a heartbeat (`output.jsonl` grows). Its records hold only fixed words
  and ids (GH-R21). The watcher is read by eye for now; ntfy comes with WG.
- SELinux: no new denials.
- The existing services are unaffected: 8000 and the stack's health checks.

**D7. Records.**
- An `amdserver/AGENT.md` entry, and its live copy.
- An expression record.
- Gatehouse's paths added to the watcher cell's hash categories: `/etc/gatehouse/`, the units and their
  drop-in folders, and `/usr/local/lib/gatehouse/` (already under `/usr/local/`).

## 4. Rollback

| Stage | Undo |
|---|---|
| D1 | `egress.nft` back to its previous version (kept as `.pre-g1`); `systemctl restart egress-rules` |
| D2–D3 | Stop and disable the three units. The installed files can stay; nothing runs. Records are kept, never deleted (the installer won't make a lost one anew) |
| D4 | Close the two ports; the owner removes the grant |

The v0.1 stack on 8000 is untouched throughout.

## 5. Review

One reviewer (plan D, D6). It is tailnet-only and inbound from the internet stays closed. This plan is
written by Claude, so the reviewer is Gemini. Before 9c (internet), two reviewers.
