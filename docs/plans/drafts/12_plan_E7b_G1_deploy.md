# Plan E7b, step G1: Gatehouse on AMDServer, owner only

DRAFT 0.5, 2026-12-30. Brings Gatehouse's `home`, `front` and watcher up on AMDServer, reachable on the
tailnet only, with the owner as its only user. It follows:
- plan E7b (`08_plan_E7b_home_gate_v1.0.md`), step G1 and section 3.6;
- the whole-system security review (`docs/audits/gatehouse_system_review_security.md`), whose findings
  1, 5, 6, 9 and 10 land here.

0.2 answers Gemini's round 1 (`docs/audits/g1_deploy_0.1_review_gemini.md`, Not ready, findings 1–7);
0.3 applies round 2 (`g1_deploy_0.2_review_gemini.md`, LGTM with changes: the stack is started again
after the rules restart, and the candidate rules are checked first). 0.4 (owner, 2026-12-30): the installer is copied to a root-owned path, then hashed and run from there (Claude's slice 9 review). 0.5: Gemini round 3 (`g1_deploy_0.4_review_gemini.md`, LGTM, two non-blocking notes applied): `/root/run` created, full source path, hash source named; a named 15-minute dead-man's switch cancelled once access and egress are proven; `spm-postgres` started first. Map in section 6. Not built; needs a review (plan D, D6) and the owner's go. Each port or grant change
needs the owner's OK, as noted.

## 1. Before it starts

| # | Precondition | Who |
|---|---|---|
| P1 | Slice 9 (`gatehouse/briefs/09_review_fixes.md`) built, reviewed, and contract 1.1 frozen | builder, reviewer, owner |
| P2 | A Google OAuth web client for Gatehouse, with redirect URI `https://<AMDServer tailnet name>:8443/auth/callback` | owner |
| P3 | Tailscale HTTPS certificates switched on in the tailnet's admin console. The machine's tailnet name then shows in public certificate logs (E7b 3.6) | owner |
| P4 | Only the household uses AMDServer (owner, 2026-12-29) | — |
| P5 | A quiet time the owner picks, with the household told: step D2 restarts the v0.1 stack and reloads the model for a few minutes | owner |

**Accepted for an owner-only G1** (owner, 2026-12-29):
- **Review finding 5:** no copy of Gatehouse's alerts leaves the machine, and nobody is alerted, until
  the watcher cell's collector (WG) and ntfy are live. **No other user is added to the whitelist until
  WG is live.**
- **Review finding 9:** a hung or hostile `home` holds the home-port slots and, through the health gate
  (GH-R16), takes all of Gatehouse's ports down. This affects availability only.

Also accepted, from E7b sections 4 and 5:
- port 8000 bypasses the gate until G4;
- anyone with `sudo` on AMDServer can read every user's data.
- GH-C5's SillyTavern half (a script in a real SillyTavern page on 8444) waits for G2. G1 checks only the
  home and confirm sites.

## 2. The home site's port: 8443 (owner, 2026-12-29)

**Decided: 8443.** The home site is at `https://<name>:8443`. `front` gets no capability: the unit keeps
an empty `CapabilityBoundingSet=`. The example configs already use 8443, and at 9c Cloudflare serves
port 443 in front of it. 443 was rejected because it would give the account that faces the network one
more power (`CAP_NET_BIND_SERVICE`).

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
- Copy the staging folder to AMDServer (`~/staging-gh/`).

**D1. Install** (as root, in the window).
- Copy the installer out of the staging folder to a root-owned path first:
  `install -d -o root -g root -m 0700 /root/run`, then
  `install -o root -g root -m 0700 /home/amdserveradmin/staging-gh/gatehouse-install.sh /root/run/gatehouse-install.sh`
  (a full path: `~` in a root shell means `/root`). Then check **that copy's** SHA-256 against the royal
  chat's or the reviewer's own output, never the build chat's summary or a file in `staging-gh/`, and
  run that copy. The admin
  account can write `~/staging-gh/`, so hashing and running from there would let a swap between the
  check and the run slip past the manifests embedded in the installer (slice 9 review, R1–R3). The
  installer then checks every staged file against those embedded hashes. It creates:
  - the accounts `gh-home`, `gh-front` and `gh-watcher` (D2's rules name them, and nft refuses names
    that don't exist yet);
  - the code, the records and the units.

  It starts nothing.
- **The owner's parts, which no agent sees or writes:**
  - **Google client secret.** The owner writes it to `/etc/gatehouse/secrets/google_client_secret`
    (`root:root 0400`) from their own terminal, piped to `sudo install -m 0400 /dev/stdin <path>`.
  - **Whitelist.** The owner writes `/etc/gatehouse/whitelist.json` (`root:root 0644`) from their own
    terminal, the same way. It holds:
    - the owner's Gmail address;
    - the `two_step_confirmed` date (GH-R5);
    - G1's service list.

    Agents never write or edit it (GH-R6, GH-R27).

  Neither goes through an agent session, a command argument, a log or git.
- **`home.json` and `front.json`**, from the examples:
  - the tailnet name in every origin, 8443 and 8446;
  - `rp_id` set to the tailnet name;
  - `listen_address` is AMDServer's tailnet IPv4;
  - `google_client_id` (slice 9);
  - `user_upstreams` and `spm_upstreams` set to `{}`, with the example's sample users removed;
  - the router address for the home unit's DNS drop-in (slice 9).

  Neither file holds a secret. The router and tailnet addresses stay out of git: they are filled in on
  the box, as `egress.local.nft` is.
- **`allowlist.json`:** `{"sillytavern": {"non_get_exact": [], "get_exact": [], "get_prefixes": []}}`
  (`root:root 0644`). Nothing is proxied at G1, and an empty list `[]` would stop `front` starting.

**D2. Outbound rules** (`amdserver/e8/h1/egress.nft`, rule 2, before the loopback exception). This is
review finding 1.
- `gh-home`:
  - DNS to the router (UDP and TCP 53), `oifname != "tailscale0"`;
  - TCP 443 to public addresses only, `oifname != "tailscale0"` and `!= @nonpublic4/6` (H1's
    definition), so the tailnet, LAN and loopback are blocked;
  - everything else counted and dropped.
- `gh-front`: nothing at G1 (counted and dropped). Its clients' connections come in and are answered
  under rule 1. Its channel to `home` is a Unix socket, outside `table inet`. G2 adds the per-user
  upstream ports on loopback.
- `gh-watcher`: nothing (counted and dropped; it also has `PrivateNetwork=yes`).
- **Loading it, the way `amdserver/e8/h1/h1_build.sh` does:**
  1. `nft -c -f` on the candidate file, before anything is replaced. The unit's `ExecStop` deletes
     the live table before its own check runs, so a bad file must never reach `/etc/nftables/`.
  2. A named dead-man's switch: `systemd-run --unit=g1-deadman --on-active=15m` runs the rollback
     unless it is cancelled (`systemctl stop g1-deadman.timer`).
  3. Install the file. Keep the old one as `.pre-g1`.
  4. `systemctl restart egress-rules`.
  5. **Start everything again, explicitly.** `Requires=` stops the v0.1 units with the rules but
     doesn't start them again, and `tailscaled` follows through `PartOf=`. So:
     - `systemctl start tailscaled`;
     - `spm-postgres` as the `spm` user (`systemctl --user`), as H1 did, before the units that use it;
     - then the six stack units: `llm-chat@hauhau`, `llm-embed`, `spm-engine`, `spm-proxy`,
       `sillytavern` and `stfront`.

     The model reloads. This runs in P5's quiet time.
  6. Cancel the dead-man's switch as soon as `tailscaled` is online, SSH still answers, and the
     per-account egress checks below pass. Then check the stack's health after the model reloads; if
     that fails, run section 4's D2 rollback by hand (the box is still reachable).
- **Checks after loading:**
  - the stack's health (8000, 8081, 8082, 5050, 4005);
  - `tailscaled` online, `tailscaled_cg` filled, `tailscale0` in the `tailnet` zone;
  - then, as each account with `systemd-run -p User=…`:
    - `gh-home` reaches a public 443 and resolves a name;
    - it can't reach 127.0.0.1:5050, 8001 or 8081, a LAN address or a tailnet address;
    - `gh-front` and `gh-watcher` reach nothing.
- Recorded in the H2 bucket P list (`nobility/watcher/HANDOFF.md`).

**D3. Certificate.**
- `tailscale cert --cert-file /etc/gatehouse/tls/cert.pem --key-file /etc/gatehouse/tls/key.pem
  <tailnet name>`, then `chmod 0400` and `chown root:root` on both.
- A root timer, `gatehouse-cert.timer`, renews it monthly and runs `systemctl try-restart
  gatehouse-front`. `try-restart` never starts a stopped service, and `LoadCredential` keeps the copy
  `front` read at start, so it must restart to pick up a new certificate.
- `tailscaled` already has the outbound access this needs (H1 rule 3).

**D4. Firewall and tailnet** (**owner's OK**).
- Open 8443 and 8446 in AMDServer's `tailnet` zone.
- The owner adds a tailnet grant from their own devices to `tag:amdserver` on those two ports.
- Port 8000 stays as it is.

**D5. Start, in order: watcher, home, front.** Slice 9's start check refuses each service while its
account has no egress lines.

**D6. Check** (E7b G1's "done when" and the host checks in the Gatehouse hand-off):
- **The owner signs in from the phone or tablet**, the browser half of GH-C5:
  - Google sign-in;
  - the passkey made on the confirm site;
  - the owner **approves that new passkey on the machine** after comparing the short code (GH-R31;
    `approved_passkeys.json` starts empty), using the owner tool from the owner's own terminal;
  - the home page;
  - a correct origin and session cookie on each site.
- A Google account not on the whitelist gets the generic refusal.
- Removing the owner from the whitelist ends their session within 5 s. The owner edits the file, and
  puts themselves back afterwards.
- With the whitelist file broken, or `home` stopped, nobody gets in. Restore it.
- `google_ids.jsonl` is append-only (`lsattr`).
- **GH-C12:**
  - the D2 checks again, with the services running;
  - `home` reaches nothing on loopback, the LAN or the tailnet except DNS;
  - a fourth account (`stfront` and `gsmon`) can't open `/run/gatehouse/home.sock`.
- **GH-C18:** from an owner device on the tailnet, only 8443, 8446 and 8000 answer on AMDServer.
- The watcher writes records and a heartbeat (`output.jsonl` grows). Its records hold only fixed words
  and ids (GH-R21). The watcher is read by eye for now; ntfy comes with WG.
- SELinux: no new denials.
- The v0.1 stack is healthy on 8000.

**D7. Records.**
- An `amdserver/AGENT.md` entry, and its live copy.
- An expression record.
- Gatehouse's paths added to the watcher cell's hash categories: `/etc/gatehouse/`, the units and their
  drop-in folders, `gatehouse-cert.timer`, and `/usr/local/lib/gatehouse/` (already under
  `/usr/local/`).

## 4. Rollback, in reverse order

| Stage | Undo |
|---|---|
| D5 | Stop the three Gatehouse units |
| D4 | Close the two ports; the owner removes the grant |
| D3 | Stop and disable `gatehouse-cert.timer` |
| D2 | `egress.nft` back to `.pre-g1`; `systemctl restart egress-rules`; start `tailscaled`, `spm-postgres` and the six stack units again, in D2 step 5's order; then the D2 health checks. The dead-man's switch runs this same rollback |
| D1 | Disable the three units. The installed files can stay; nothing runs. Records are kept, never deleted (the installer won't make a lost one anew) |

Apart from D2's brief restart, the v0.1 stack on 8000 keeps running.

## 5. Review

One reviewer (plan D, D6). It is tailnet-only and inbound from the internet stays closed. This plan is
written by Claude, so the reviewer is Gemini. Before 9c (internet), two reviewers.

## 6. Round 1 map (Gemini, Not ready)

| # | Finding | Where answered |
|---|---|---|
| 1 | The accounts don't exist when the rules load (blocking) | D1 and D2 swapped: install first |
| 2 | An empty-list allowlist stops `front`; sample upstreams (blocking) | D1: the allowlist object, `rp_id`, upstreams `{}` |
| 3 | An agent writing the whitelist from dictation (blocking) | D1: the owner writes it; agents never do |
| 4 | Restarting the rules restarts the stack; `oifname != "tailscale0"` missing | P5, D2 (stated, checked after), D2 rules, section 4 |
| 5 | Certificate file names; the renewal timer in rollback; rollback order | D3, section 4 |
| 6 | Passkey approval; the fourth-account socket check; GH-C5 scope | D6, section 1 |
| 7 | Finding 9 missing from the accepted gaps | Section 1 |

**Round 2** (Gemini, LGTM with changes): round 1's 1–3 and 5–7 resolved, 4 partly.

| # | Finding | Where answered |
|---|---|---|
| 1 | `Requires=` stops the stack with the rules but doesn't start it again (blocking) | D2 step 5 and section 4: explicit starts, as `h1_build.sh` does |
| 2 | Check the candidate with `nft -c -f` before it replaces the live file | D2 step 1; a dead-man's switch added (step 2), as H1 had |
