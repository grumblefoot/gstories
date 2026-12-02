# Plan C: secure the owner and aiserver first, then one tester over Tailscale

Rev 4, 2026-12-01. Status: draft for its fourth audit round. Nothing in part 2 is built.

Plans A and B assumed a public endpoint on Cloudflare and, in B, a dedicated machine. Both kept
failing audits on the edge and release-path controls. On 2026-12-01 the owner narrowed the goal:
no public endpoint, no second machine, one external tester the owner knows, on a device we do not
control, reaching aiserver over Tailscale, for one service (SPM). Plan B is deferred, not
abandoned; its records stay in `docs/audits/`.

The plan has two parts, done in order and in small sprints:

- **Part 1 (sprints 1 to 3): secure the owner and aiserver.** Agent-driven attacks are now cheap,
  fast and patient, and coding agents run on this machine under the owner's account. The owner's
  identity, the tailnet, the machine's services and the agents' reach are tightened before anyone
  else is let in.
- **Part 2 (sprints 4 to 6): the first tester.** A keyed front door for SPM, SPM and the model
  server moved off the owner's account, logs split so agents can read the typed stream only, then
  the tester's device shared in through Tailscale.

Changes since rev 3 (third audit round, records in `docs/audits/planC_rev3_*`, resolution in
`planC_rev3_round3_resolution.md`):

- **Front door on a privileged port, always running, tailnet interface only** (4.2, 4.4). Fixes
  audit A finding 1 and audit B finding 2, the same gap found twice.
- **Browser sessions on aiserver are per use (C18)**: cookies cleared on exit by a root-owned
  policy, sync off, Advanced Protection already on, policy-change detection behind it. Fixes audit
  B finding 3 and audit C finding 1 by owner decision, with the residual accepted.
- **The tester's model server is its own pair of `llama-server` units (C19)** with a key only the
  tester's SPM holds; the owner's Lemonade is never on the tester path. Fixes audit B finding 1.
- Managed-settings prevention for Claude Code (4.7), ABRT closed (4.6), snapshot split against
  fatigue, a dead-man alive check, and the rest of the round 3 build requirements folded in.

Changes since rev 2 (second audit round, records in `docs/audits/planC_rev2_*`, resolution in
`planC_rev2_round2_resolution.md`):

- **Admin seat before any secret** (sprints 2 and 3 swapped). Fixes audit B finding 3.
- **Device groups and `su`** (4.7): the dev account leaves `input` and every device group; `su`
  restricted to `wheel`; break-glass is a root login at a text console. Fixes audit B finding 1.
- **Sockets required, Lemonade on a privileged port** (4.3, 4.4), so a stopped service's port
  cannot be squatted by the dev account. Fixes audit B finding 2.
- **SSH rule names the owner's login** (4.1); the stated reason for the tester's exclusion was
  wrong. Fixes audit A finding 1.
- **One active access at a time (C16)** instead of a device pin; a new address per key raises a
  push within minutes. Fixes audit A finding 2 by owner decision.
- **Event log read through a root-owned validating reader** (4.6); the raw log is owner-only.
  Fixes audit C finding 1.
- **Antigravity exception (C17)**; Claude Code's own configuration named as a persistence surface
  (section 1, 4.7); build requirements from all three audits folded in.

Changes since rev 1 (first audit round, records in `docs/audits/planC_rev1_*`, resolution in
`planC_rev1_round1_resolution.md`):

- **The pivot (C12 to C14).** The local agent stack (Hermes and its Gufo model) is retired from
  aiserver; development happens through Claude Code only. The model server moves into its own
  account with SPM-first scheduling. Three access tiers: the dev account has the full model server;
  household testers use the owner's SillyTavern from owner devices; the external tester gets the
  SPM route, text only.
- **Admin seat (C15).** A separate admin account does root work; the dev account leaves `wheel`.
  Fixes audit B finding 2.
- **Loopback and journal closed, not just files** (4.3, 4.6). Fixes audit B finding 1 and audit C
  finding 1.
- **Firewall zone becomes an allow-list** (4.1). Fixes audit A finding 1.
- **Watchers run as root with a daily alive push** (4.7). Fixes audit C finding 2.
- **C10 narrowed; `sudo` key-touch requirements written** (section 8, 4.7). Fixes audit C
  finding 3.
- Build requirements from all three audits folded into 4.2 to 4.9; owner experiments (4.8) and
  data lifecycle (4.9) added.

Sources: the security-architect consultation of 2026-12-01, the three rev 1 audits, the
home-network hardening plan of 2026-11-22 (`~/Desktop/Playbooks/home_network_hardening_plan.md`,
not copied here), and plan B sections 1, 3, 4.4, 4.7 and 4.8 where they still fit.

## 1. Goal, threat model and trust

Goal: one invited tester uses SPM from their own device through an OpenAI-compatible endpoint and
a personal key, over Tailscale, with the model served by aiserver. Nobody else can reach it. A
compromise of the tester's device or key must not reach the owner's account, the owner's other
devices, the LAN, or anything on aiserver except the SPM service. A compromised or prompt-injected
agent on aiserver must not become root, must not take over the owner's accounts, and must not be
able to read tester content, through files, the journal or a loopback API.

Starting positions for an attacker:

- **A coding agent on aiserver**, prompt-injected through a web page, a dependency, a repository, a
  log file or tester text. It runs as the dev account and can do whatever that account can without
  a key touch at the admin seat, including writing to the agent's own configuration: Claude Code's
  user settings and hooks, the user `CLAUDE.md`, the memory directories, skills and plugins, and
  the `CLAUDE.md` and `AGENTS.md` files in every repository. One injected session can steer every
  later one that way. Part 1 is about this position.
- **A compromised owner device** on the tailnet, with whatever the tailnet policy grants it.
- **The tester's device**, compromised, or the tester's key stolen, or a second device enrolled in
  the tester's identity account. It has whatever the share, the firewall and the front door grant
  it, which is the tester's own instance and nothing else; a second device is noticed within
  minutes, not blocked (C16).
- **A device on the LAN**, including the routers and guests' devices. aiserver refuses the LAN.
- **The open internet.** Nothing listens for it. Tailscale's control plane and the two Google
  accounts are the exposed surface, hence the hardware keys.

Two people and two Google accounts (owner, 2026-12-01):

- **Rowan**, the owner: the only developer and the only user of aiserver and its agents; Android
  phone and tablet; one personal Google account that signs into Tailscale, Claude, Antigravity,
  games and GitHub, on aiserver as well as on the phone. Google Advanced Protection is already on
  for it, and the owner has registered the account with Google as a feature tester, so Google
  monitors it and can investigate a compromise. The dev identity for Claude Code is a separate
  Pro account that holds nothing personal (C11); the Google account is still used for sign-in flows
  on this machine, which C18 governs.
- **Zosazin**, the owner's wife: not technical, never uses aiserver or local agents. She uses
  claude.ai heavily for day-to-day life (voice, scheduling, mail and calendar through connectors)
  on her personal Apple laptop and iPhone. Until sprint 1, her claude.ai subscription is also the
  login that agent sessions on aiserver sign in with. Verified 2026-12-01: the Google Calendar,
  Drive, Sheets and Gmail connectors attached to agent sessions here are authorised into her
  Google account. No Remote Control or cloud-session bridge runs on aiserver (verified), so her
  devices and account cannot reach the machine.

Principles for part 1 (owner, 2026-12-01):

- **Obscurity is gone.** Agent-driven attackers enumerate everything. Every control is assumed to
  fail at some point and needs a second layer and a way to be noticed.
- **Protect by capability.** An attacker who gains an agent-capable machine gets far more than one
  who gains a light bulb. The capable machines and the accounts that control them come first.
- **Zosazin keeps her quality of life.** A control that breaks her daily use is the wrong control.
- **Rowan owns the plan and its upkeep.** Zosazin's part is the key touches and sign-ins only she
  can do.
- **Many devices, one flat network today.** Less secure devices move to guest networks.
- **Fewer agents, less surface.** One agent harness on the machine, not two (C12).

What is trusted, and what is not:

- **SPM is untrusted code** (plan B, D34): agent-written, unreviewed, 39 admin routes without
  authentication on the same port as `/v1`, identity from client headers, f-string SQL, unclamped
  `max_tokens`, full request and reply text in its log. It runs under its own account, reached
  only through the front door, and its process output goes nowhere an agent can read.
- **The dev account (uid 1000) is where agents work.** Everything it can read, an agent can read;
  everything it can run, an agent can run; every password typed into its session, an agent can
  capture, and so can any process that can read raw input devices, which is why the dev account
  leaves the `input` group (4.7). Secrets, tester content and root are kept outside it, and root
  work happens in a different login session (C15). The dev account has no egress control, so
  exfiltration by a prompt-injected agent cannot be noticed; that is part of the accepted residual
  in C2.
- **The model server is untrusted from the owner's side** once it holds a key that lets callers
  pass arguments to `llama-server`: it runs as its own account with read-only model files (C13).
- **The trusted core** is small: the tailnet policy, the host firewall rules, the nftables egress
  table, the front door's configuration, the systemd units and file permissions for the service
  accounts, the SPM event-log schema, the root-owned watcher scripts, and the `sudo` key-touch
  setup. Each is a short, reviewed file, read at the admin seat before it is applied.
- **Tester text is attacker-written**, in both directions, and so are the tester's messages and
  bug reports (AGENTS.md). None of it is read by an agent with shell or tool access. The rule is
  enforced by file ownership, unit configuration and egress rules, not only by discipline (4.6).
- **Third parties that see tester text:** Tailscale carries encrypted traffic and sees none. The
  model server and Postgres see all of it.

## 2. Decisions

Carried over from plans A and B (owner decisions, 2026-11-20 to 11-22), with their numbers:

| # | Decision |
|---|---|
| D2 | Testers get an endpoint and a key, never the owner's SillyTavern. Confirmed for this scope on 2026-12-01: SillyTavern runs as the owner, any logged-in account can make it call localhost services, and its own documentation says it is not safe to expose. The external tester runs SillyTavern on their own device. |
| D8 | Data is self-contained per tester. |
| D9, D28, D39 | Nothing in part 2 is built until this plan passes the audit gate (section 8). |
| D12 | The owner reads tester logs and chats for debugging. The invite says so. Content is never pasted into an agent session. |
| D21 | Every key failure at the front door returns the same generic text, with no reference code. |
| D24 | No backups of the external tester's data during alpha. |
| D34 | SPM is untrusted code. |
| B7 | Agent-assisted debugging happens in a staging copy with made-up data. |

Plan C decisions (owner, 2026-12-01; all decided):

| # | Decision |
|---|---|
| C1 | No public endpoint and no Cloudflare. Access is over Tailscale only. |
| C2 | One machine. aiserver stays the dev machine with coding agents; the service runs on it under its own accounts. The residual is accepted in writing and told to the tester: agents and tester data share one box, separated by account; the dev account has no egress control, so exfiltration by a prompt-injected agent cannot be noticed; the dev account shares the GPU with the tester's model and freed video memory is not reliably zeroed; the dev account can reach the routers' admin page on the LAN; and an open browser profile's cookies are readable in the dev session (C18). |
| C3 | Part 1 is finished and verified before any part 2 work starts, except the items section 5 lists as safe to prepare early. |
| C4 | Four Titan keys, two per person. Rowan's pair: the Google account that signs into Tailscale, then GitHub and the password manager. Zosazin's pair: her Google account and her Apple account, which needs two keys. Account enrolment from a phone, never from aiserver (the one exception is the `sudo` mapping, 4.7); recovery codes printed and kept sealed, apart from the backup key. The tester never needs a hardware key; they get a bearer key string. |
| C5 | The tester's device is onboarded by Tailscale node sharing of aiserver to the tester's own tailnet: a shared-in node, not a user of the owner's tailnet. The share uses a single-use invite handed over on a call, and the grant names the tester's login, not `autogroup:shared`. The tester's device is not pinned (C16). Fallback only if sharing proves unreliable: invite as a user with device approval and a named grant. |
| C6 | The front door is software on aiserver: nginx from the Fedora repositories, running as its own account, started by systemd, bound to aiserver's Tailscale addresses on one port below 1024, always running, reachable only through the Tailscale interface. One reviewed configuration file. SPM is reached over a Unix socket only. Pass-through is tested end to end on the staging copy before the tester sees it. |
| C7 | The external tester gets their own SPM instance and database under the `spm` account, separate from the household setup, so no cross-tenant question is asked of SPM's own code. The tester lacks the hardware to run an SPM backend; we provide it in exchange for their testing. |
| C8 | SPM's log is split into a typed event log (agents may read it) and a content log (owner only). The daily digest reads the event log only. Tester-visible errors behind the front door carry a random reference code that matches one event. |
| C9 | Agents never hold the `sudo` password. Root work happens at the admin seat (C15), with a hardware-key touch. |
| C10 | Hardening-plan phases 0 to 2 and the appendix tailnet policy, reviewed on 2026-11-22, may be applied sprint by sprint on the owner's go. Everything else in part 1 that touches root, PAM, accounts or credentials follows the written requirements in 4.7 and is read at the admin seat before it runs. Part 2 waits for the audit gate. |
| C11 | Two separate claude.ai accounts. Zosazin downgrades her Max plan to Pro and keeps every connector on her own devices. Rowan opens a Pro plan on his own account for dev work, with Max as an option later; that account gets no connectors. On aiserver, Claude Code logs out of her account and in with his, her session is revoked from her account, and `disableClaudeAiConnectors: true` is set in the root-owned managed settings as well as the user settings. A Max plan cannot be shared with a second login (checked against the Claude Code documentation). |
| C12 | **Pivot.** Hermes and its Gufo model server are retired from aiserver. Development happens through Claude Code only. A local agent may return later only inside a container with no host access, after a delta audit. |
| C13 | The owner's model server (Lemonade) runs as the packaged system service under its own `lemonade` account with systemd sandboxing, on a port below 1024 that only root can bind, with read-only model files owned by root, a plain API key for the owner's callers and a separate admin key minted and held only at the admin seat. It serves the owner and the household, not the tester (C19). Start and stop of the tester side are root-owned timers that refuse to start over a foreign listener; the owner's Lemonade runs when the owner wants it. |
| C14 | **Three access tiers.** The dev account reaches the full model server and the owner's own tools. Household testers reach the owner's SillyTavern from owner-controlled tailnet devices only. The external tester reaches the SPM chat route through the front door, text only; voices or images for them are later scope and a delta audit. |
| C15 | **Admin seat.** A separate `admin` account, member of `wheel`, used only in its own login session at the console. The dev account is removed from `wheel`, from `input` and from every other device group, and has no `sudo` except one stop-only rule (4.4). `sudo` on the admin account requires password plus hardware-key touch; `su` is restricted to `wheel`; break-glass is a root login at a text console. The admin seat exists before any secret is minted. |
| C16 | **One active access at a time.** The tester is not pinned to a device, by owner decision: people change devices. Instead the front door allows one active session per key, as a hosted service would, and no concurrent use from two addresses; a second address seen for a key within the same day raises a push within minutes and is discussed with the tester. The key is handed over by voice, never by mail or chat; the notice asks for 2-step verification on the account the tester signs into Tailscale with. Residual, accepted in writing: a phished tester identity plus a leaked key gives access to the tester's own instance until the push is acted on. |
| C17 | **Antigravity exception.** Antigravity stays installed on aiserver as the owner's backup agentic tool for auditing Claude; it is out of scope for this plan. It is a second agent harness running as the dev account, so every account-based control here covers it as it covers Claude Code. It signs in with the owner's personal Google account, like Tailscale; C18 covers that. |
| C18 | **Browser sessions on aiserver are per use.** The owner's personal Google account must be used on aiserver for sign-in flows (Tailscale, Antigravity, games), so "no Google session on this machine" is not feasible and is not the rule. The rule: no session survives the browser closing. A root-owned Chrome policy clears cookies and site data on exit and disables browser sign-in and sync; Advanced Protection, already on, makes every fresh sign-in a key touch; sign-in flows run in a dedicated profile that is closed when the flow is done; the Tailscale console and account security pages are preferably opened on the phone, and on aiserver only in that profile. Behind it, the root watcher checks the tailnet policy hash and device list every few minutes and pushes on any change the owner did not declare, and device approval stays on. Residual, accepted in writing: while a browser profile is open its cookies are readable by anything in the dev session; Google's monitoring of the account and the policy-change push are the layers behind that. |
| C19 | **The tester's model server is its own.** Two fixed `llama-server` units for the tester instance, chat and embeddings, under their own service account on a privileged port, API key from a root-owned credential that only the tester's SPM can read, no load, pull or configuration routes. The owner's Lemonade keeps its key and features and is never on the tester path. Both units are part of `gst-tester.target`, so the owner's stop rule frees the whole tester side in one command when the memory is needed. The chat model may be loaded twice during the window; it fits. |

## 3. Starting point (verified 2026-12-01, rev 1 and audits)

- aiserver: Fedora 44, SELinux enforcing (SPM and Lemonade run unconfined), Tailscale 1.104.7
  with Tailscale SSH on, no operator set, no serve or funnel, no advertised routes. Firewall: LAN
  zone allows only Tailscale's UDP port; `tailnet` zone allows 22 and 8000 from any tailnet
  address. Password SSH off. Wi-Fi interface down. `nftables.service` inactive.
- Listening beyond loopback: SSH (22), SillyTavern (8000, as uid 1000). On loopback: SPM 5050
  and 4005, Lemonade 13305 and 9000 (no API key, running as a uid 1000 user service although the
  package ships a system unit with its own user), Postgres 5432 (rootless podman, log driver
  `journald`), `llama-server` 8001, editor and agent listeners. Lemonade's UDP broadcast socket and
  avahi listen on all addresses.
- uid 1000 is in `wheel`, which is the sudoers group and polkit's admin identity; `PATH` starts
  with uid 1000-owned directories. `/var/log/journal` is readable by `wheel` without `sudo`.
  `systemd-coredump` is active. GPU device nodes are world read-write. The git credential store is
  a plaintext token. The owner's crontab runs the SPM digest, log rotation and the nightly dump.
- SillyTavern 1.19.1, pulled from its git repository, multi-user, tester accounts without
  passwords, tailnet whitelist. Household testers are offline.
- SPM v0.6 (`dev` branch) runs as uid 1000; one log stream of about 460 log calls, about 23
  writing chat or prompt text, a console handler as well as the file, full request and reply
  payloads logged; a daily digest built by regular expressions over that stream that quotes
  model- and tester-written text; an "enhanced analysis" report command that sends regex-redacted
  logs to a model.
- Tailnet: one user, six devices, default allow-all policy, no device approval, no Tailnet Lock.
- Owner: four Titan keys in hand, not yet enrolled. Neither Google account has a hardware key.
- Home routers: two ASUS units on end-of-line firmware; phase 0 of the hardening plan not applied.

## 4. Architecture

### 4.1 Network and access

```
tester's device ─(their tailnet)─ Tailscale share ─> aiserver:<FD port>  nginx (gst-fd)
                                                          │ unix socket or 127.0.0.1:<SPM-T>
                                                          ▼
                                                    SPM proxy, tester instance (spm)
                                                          │ 127.0.0.1:<engine-T>   │ 127.0.0.1:<pg-T> Postgres (spm)
                                                          │ 127.0.0.1:13305 (plain key)
                                                          ▼
                                                    Lemonade (lemonade), GPU
owner's laptop ─(owner's tailnet)─> aiserver:22 (Tailscale SSH, check mode) and :8000
owner's phones and tablets ─────> aiserver:8000 only (household SillyTavern, uid 1000)
LAN, internet ──────────────────> nothing
```

- **Tailnet policy** replaces the allow-all default: the appendix policy of the hardening plan,
  plus one grant that lets the tester's login reach aiserver on the front-door port and nothing
  else. **The `ssh` rule names the owner's login as its source**, never `autogroup:member`: Tailscale
  documents that an `autogroup:member` SSH rule also covers invited users of a shared device. The
  destination stays `autogroup:self` and the user stays the dev account, so `admin` is unreachable
  over the network. The monthly check and the trusted-core review forbid `autogroup:member` and
  `autogroup:shared` anywhere in the `ssh` section. Device approval on; key expiry on for mobile
  devices. Whether the policy `tests` accept a shared-in user's email as a source is unverified; it
  is tried on save, and the sprint 5 live tests from the tester's device, including a real
  Tailscale SSH attempt, are the check that counts. Tailnet Lock is deferred: it is exclusive with
  device approval, needs two signing nodes, and makes shared-in devices awkward.
- **Node sharing (C5).** The share gives the tester's account access to aiserver alone; they see
  none of the owner's other devices, tags and groups are stripped, and the shared machine cannot
  open connections to them. The invite is a single-use link, handed over on the call; the owner
  confirms in the console that exactly one sharee, with the tester's identity, accepted. The
  sharer has no device approval or key expiry over the sharee's devices, so the tester notice
  says: one active device at a time, and tell the owner when changing devices (C16). Accepting
  the share exposes the physical addresses of the owner's machines, so the tester's device learns
  the home public IP; router phase 0 precedes sprint 5. The recipient must be owner or admin of
  their own tailnet. The owner revokes the share from the console at any time.
- **aiserver is never tagged** (a shared tagged device can be reached as any user when policy
  allows) and **no Tailscale operator is ever set** for the dev account; that is what stops a
  uid 1000 agent from running `serve` or `funnel`. Both are written into the monthly check.
- **Host firewall as an allow-list.** The `tailnet` zone keeps no open services and its target
  drops. Rich rules accept: 22 from the owner's laptop addresses; 8000 from the owner's device
  addresses (the policy's `hosts` block, extended with each device's IPv6 address); the front-door
  port from any tailnet address (the policy, the bearer key and the concurrency rule gate it). An
  unknown address reaching 22 or 8000 fails closed; an unknown address reaching the front door
  with a valid key is the C16 case, noticed and not blocked. Tailscale SSH is handled by
  `tailscaled` in userspace, so the host firewall does not govern it; the policy's `ssh` section
  does. Before writing any address rule, `tailscale status` is checked for address collisions.
  The tester is given aiserver's IPv4 Tailscale address.
- **The front door binds to the Tailscale addresses only, on a port below 1024, and runs all the
  time.** A firewall mistake cannot expose it to the LAN; the dev account cannot bind its port
  while it is down; and outside the window it answers the generic error itself instead of leaving
  the port free. One nftables input rule accepts the front-door port only from the Tailscale
  interface and drops it otherwise, so a leaked key cannot be used from the box itself (a local
  connection to the Tailscale address arrives on `lo`, which firewalld has in no zone). Its unit
  starts after `tailscaled` and restarts on failure; a reboot test confirms it. The invite is the
  email kind, which yields a single-use link; a copied link is reusable and is revoked right after
  the one acceptance if ever used.
- **No TLS is needed** over Tailscale for a desktop client. If a browser frontend ever needs HTTPS,
  `tailscale serve` in front of a loopback-bound front door is the boring option. Not in scope.

### 4.2 The front door (C6)

A reverse proxy is an ordinary program that accepts web requests, checks them, and passes the ones
it accepts to another program on the same machine. nginx is the only thing on aiserver that listens
for the tester. It runs as `gst-fd`, listens on the Tailscale addresses on one port, and forwards to
the tester's SPM instance over a Unix socket in a directory only `spm` and `gst-fd` can enter. A
socket, not a loopback port, because a port left free by a stopped or crashed service can be bound
by any account (4.3). SPM, which has no login and serves its admin routes on the same path space as
`/v1`, is never reachable from the tailnet directly.

Why a stock proxy: nginx is free software with long exposure to hostile traffic, packaged by Fedora
with an SELinux policy, and the whole configuration is one file of about forty lines that a
reviewer reads in full. No agent-written code sits in this path.

What the configuration does:

- **Process model.** The unit runs nginx as `User=gst-fd` with no root master, with
  `AmbientCapabilities=CAP_NET_BIND_SERVICE` for the privileged port. The key file reaches it
  through `LoadCredential=` from a root-owned 0600 file, so nothing readable by the dev account
  holds the key.
- **Key check.** `Authorization: Bearer <key>` compared against the tester's key, 32 random bytes
  issued as lower-case hex (nginx `map` matching is case-insensitive), by a `map` whose default is
  a fixed literal, never the raw header, and that also yields the key id for the log. Any failure
  returns one generic text (D21) with no reference code. Stock nginx cannot compare in constant
  time; the key length and the rate limit are the controls.
- **One active access (C16).** `limit_conn` per key id, set to the small number of connections one
  SillyTavern client opens, measured in the pass-through tests; a request over the limit gets the
  generic text. `limit_req` keyed on the client address, since nginx does not count requests whose
  zone key is empty and a failed key yields an empty id; a second zone per key id for valid keys.
  Both `limit_req` directives sit in the same block, because nginx inherits them only when the
  current level defines none.
- **Route allow-list.** `POST /v1/chat/completions` and `GET /v1/models`, which are what
  SillyTavern's custom OpenAI source calls (verified in `st_extension/`). `GET` on the chat route,
  any admin path, and anything else return the generic error or 404. `/v1/models` is a fixed body
  served by nginx, mandatory, because SPM's own route lists the backend's real model names.
- **Headers.** `proxy_pass_request_headers off`, then one `proxy_set_header` per allowed header:
  `Content-Type` (nginx derives `Content-Length` itself; setting it by hand breaks chunked bodies)
  and the SPM extension headers `X-SPM-Chat-ID`,
  `X-SPM-Parent-Chat-ID`, `X-SPM-Parent-Chat`, `X-SPM-Gen-Type`, `X-SPM-User-Turns`, `X-SPM-Char`,
  `X-SPM-Card`, confirmed against `st_extension/` at build. `X-SPM-Shadow`, which the extension
  can also send, is dropped on purpose: shadow compare is QA tooling, not for the tester, and the
  build must not "fix" that mismatch. `X-SPM-User` is set from the key's id; any client copy is
  dropped by construction. `Authorization` is set empty so the key never reaches SPM's log. SPM
  reads thirteen header names including session and forwarded-proto headers; none of the others
  pass. Body fields `session_id` and `user` still reach SPM and are harmless within one instance.
- **Caps.** Request body size; `limit_req` per key, returning the same generic text; connection and
  read timeouts long enough for SPM's card-intake wait (up to 45 s to first token) and streaming.
  `max_tokens` is clamped inside SPM (an SPM repository change), since a stock proxy does not
  rewrite JSON bodies; the model name is coerced to the pinned id right after request validation,
  not at the backend call, because `request.model` is used in about twenty places in `routes.py`.
  `error_page` maps 413, 429 and 503 to the generic text.
- **Streaming** passes through with `proxy_http_version 1.1` and `proxy_buffering off`.
  `server_tokens off`.
- **Access log:** key id, a route code from a `map` of matched locations with a fixed default
  (never the raw request line), status, bytes, duration, and the client's Tailscale address. The
  `log_format` is set at `http` level so malformed request lines use it too. No body, no user
  agent, no referer. `error_log` at `crit`, owned by `gst-fd`, outside the agent-readable set; bind
  and configuration failures go to the journal, which the dev account cannot read. Until the event
  schema test has run at deploy, the access log is the trustworthy agent-facing stream.
- **SELinux:** nginx runs as `httpd_t`. Connecting to a socket created by an unconfined service
  is expected to need a small local policy module; that module is part of the trusted core and is
  reviewed like the configuration. `httpd_can_network_connect` is never set.

**Pass-through tests (sprint 4, on the staging copy, with made-up cards).** The owner runs
SillyTavern with the SPM extension on one of their own devices against the front door. Checked:
a streamed reply arrives token by token; a first reply that waits for card intake does not time
out; a long chat near the body cap succeeds and one over it gets the generic error; swipe,
continue and a new chat behave as against SPM directly; a client-sent `X-SPM-User` is replaced;
with SPM's header logging on, only the listed headers arrive and `Authorization` never does; a
wrong key, a missing key, `GET` on the chat route, an admin path and the rate limit each get the
expected response; a request with a different installed model name and one with a huge
`max_tokens` leave the loaded model and the reply length unchanged; a second client over the
connection limit gets the generic text; the access and error logs hold no body text; `ss` shows
the bind on the Tailscale addresses only; the service survives a reboot. Each result goes into the
sprint record, and the tests are re-run after every SPM update to the tester instance, after any
nginx package update or unit change, and after any update of the tester's SillyTavern or the
extension, since those change the header set.

### 4.3 Accounts and what each may reach

| Account | Who | Runs | May connect to | Owns |
|---|---|---|---|---|
| `admin` | the owner, in its own login session at the console | root work through `sudo` with key touch | anything, by hand | the admin key for Lemonade, the u2f mapping, the watcher scripts (as root) |
| `osmon` (dev, uid 1000) | the owner and every agent | dev work, household SillyTavern, household SPM and Postgres, ComfyUI, the staging copy, Antigravity (C17) | as today, except the tester instance's sockets, which it cannot open | everything of the owner's; no `sudo` except the stop-only rule; in `render` for the GPU; in no other device group |
| `spm` | nobody logs in | the tester's SPM proxy and world engine, its Postgres container | its own engine socket and Postgres socket; the `llm-t` ports; nothing else, no git remote | the tester instance: checkout, `.env` (0600), content log, database volume; home under `/srv` or `/var/lib`, not `/home` |
| `gst-fd` | nobody logs in | nginx | the tester SPM socket only | its config and logs |
| `lemonade` | nobody logs in | the owner's model server, on a port below 1024 | loopback only; the GPU devices | its cache and state (`CacheDirectoryMode=0750`); model files are root-owned and read-only to it |
| `llm-t` | nobody logs in | the tester's two `llama-server` units (chat, embeddings), fixed arguments, on ports below 1024 (C19) | nothing; it only answers | nothing but its runtime state; its API key arrives by `LoadCredential=` from a root-owned file that `spm` also receives the same way |

**Sockets, not ports, for the tester instance.** Ports above 1024 can be bound by any account.
A service that is stopped or has crashed leaves its port free, and a process in the dev account
could bind it and impersonate the service; the egress table matches who sends, not who listens.
So the tester SPM proxy, its world engine and its Postgres listen on Unix sockets in a `spm`-owned
`0750` directory (group `gst-fd` for nginx's socket; the Postgres socket directory mounted into the
container), and Lemonade listens on a port below 1024 with `AmbientCapabilities=CAP_NET_BIND_SERVICE`
in its drop-in. nftables does not see Unix sockets; directory and socket modes are the control
there. The root start timer checks for a foreign listener before starting Lemonade and pushes on a
mismatch. The Lemonade port change is applied to the owner's tools and `.env` in the same session.

**Egress rules by account** (nftables, a separate `inet` table with an `output` chain and
`meta skuid`; firewalld keeps to its own table, and a drop in ours is final):

- `gst-fd`: no new outbound connections over IP (established and related state allowed, so its
  replies to the tester pass); its only destination is the SPM socket.
- `spm`: only the `llm-t` ports. Its engine and Postgres are sockets. The Postgres container and SPM
  share one uid and are one trust domain. No git remote: updates are pulled by the admin account.
- `lemonade` and `llm-t`: loopback only. Admin model pulls run from the admin seat with a
  documented, temporary exception.
- uid 1000: as today; its attempts to open the tester instance's socket directory fail on mode and
  are counted by an audit rule.
- Rules default-drop per account for all destinations, not loopback only: a rootless container
  reaches host services bound on 0.0.0.0 through the pasta address and `host.containers.internal`,
  so the in-container check in sprint 4 tries that address and the host's LAN and Tailscale
  addresses as well. pasta's gateway mapping is off by default; verify it stays off.
- `nftables.service` enabled with a persisted ruleset; drop counters per account go into the daily
  snapshot (4.7).

**Second layer in the units:** `IPAddressDeny=any` on every service unit, with
`IPAddressAllow=localhost` on `spm`, `lemonade` and `llm-t` and the tailnet IPv4 and IPv6 ranges on
`gst-fd` (systemd filters packets sent and received, so `localhost` alone would refuse the tester);
`ProtectHome=yes`, `ProtectSystem=strict` with `ReadWritePaths`, `NoNewPrivileges=yes`,
`RestrictNamespaces=yes` and `CapabilityBoundingSet=CAP_NET_BIND_SERVICE` (together these close
podman's container recipe, which `NoNewPrivileges` alone does not), `PrivateTmp=yes`, `UMask=0077`,
`InaccessiblePaths=/dev/shm` on `spm` and `gst-fd`, `LimitCORE=0`, `LimitMEMLOCK` instead of the
vendor's `CAP_SYS_RESOURCE`, `DevicePolicy=closed` on `spm` and `gst-fd`, and `DeviceAllow` for the
GPU nodes on `lemonade` and `llm-t` only. SPM's launcher spawns podman and Python modules and its
diagnostics module runs system commands, so the tester instance runs uvicorn directly and the
`execve` audit rule carries an allow-list. The Postgres container runs with `--network none` (it
listens on a socket) and from the `spm` unit with a static user namespace rather than a lingering
user manager, because processes under a user manager get none of the unit's restrictions; if
linger is ever used, the same restrictions go into a drop-in for that user manager. SELinux is not
a boundary between these accounts (the services run unconfined); the Unix accounts, the egress
table and the unit sandboxing are.

**GPU.** A udev rule sets the render, kfd and accel nodes to 0660 `root:render` (only the `card*`
nodes carry a seat ACL today); `lemonade`, `llm-t` and the dev account are in `render`, so ROCm,
Vulkan, games and ComfyUI keep working for the owner. `spm` and `gst-fd` cannot touch the GPU. The
dev account and the tester's model share the GPU; freed video memory is not reliably zeroed on this
hardware, and that is part of the C2 residual.

### 4.4 Model servers and scheduling (C13, C19)

- **The tester's model server (C19)** is two `llama-server` units under `llm-t`: one chat model,
  one embedding model, each with fixed arguments in a root-owned unit, a privileged port, and
  `--api-key` from a root-owned credential delivered by `LoadCredential=` to `llm-t` and to `spm`
  and to nobody else. There is no load, pull, register or configuration route: `llama-server`
  serves what its unit says and nothing else. The dev account holds no key for it, so a process in
  the dev session cannot reload it with a log-file or slot-save flag, which is what the plain
  Lemonade key would have allowed. The chat model is pinned by construction. Both units are in
  `gst-tester.target`.
- **The owner's model server** (Lemonade, C13) runs as the packaged system unit under `lemonade`,
  on a port below 1024, with environment overrides in a drop-in, `CacheDirectoryMode=0750`, and
  model files chowned to root, read-only, after the vendor migration script (which re-owns
  everything to `lemonade`) has run. The packaged unit is `lemond.service`; the user-level unit, the
  start script and the desktop launcher are removed. Two keys, both minted at the admin seat after
  C15 is in place: the plain key, held by the dev account's own tools and the household SPM; the
  admin key, which gates the internal routes, held only at the admin seat. The plain key allows
  load with `llama-server` arguments, pull, delete and register-from-path, which is why it is never
  on the tester path; within the owner's own account that power is accepted. New models are pulled
  from the admin seat. The LAN broadcast is off. Test at sprint 3: the dev account cannot reach the
  tester's model server with any key it holds; a read-only cache still loads (lock files are a
  known trap).
- **The tester window.** Root-owned systemd timers start `gst-tester.target` (the two `llm-t`
  units, the tester SPM instance, its Postgres) at the window's start and stop it at the end,
  refusing to start over a foreign listener on any of its ports. The front door runs all the time
  and answers the generic error while the target is down, so its port is never free (4.2). Outside
  the window the GPU is the owner's. The window is written here at sprint 5 and in the tester
  notice.
- **Stop-only rule for the dev account.** Sudoers entries let uid 1000 run exactly
  `systemctl stop gst-tester.target` and `systemctl stop lemond.service`, each written as a full
  argument list with no wildcard (sudo wildcards match spaces, so a glob would accept extra unit
  names), without a password, and nothing else. Stopping `nftables`, `firewalld`, `auditd`,
  `tailscaled` or any watcher timer is never allowed. The rule exists so the owner can free the GPU
  before a game without a seat switch. With sockets and the privileged port (4.3) the worst an
  agent can do with it is close the window early; the unit files and the code they run are root-
  or `spm`-owned.
- **Gufo is gone (C12).** The "one big model at a time" rule survives only as "Flux and ComfyUI do
  not run during the window". The tester's chat model and the owner's may both be loaded during
  the window; the owner's stop rule frees the tester side when the owner needs the memory, which
  closes the window early and is announced to the tester.

### 4.5 SillyTavern and the three access tiers (C14)

| Tier | Who | Reaches | Through |
|---|---|---|---|
| Dev | the owner, as uid 1000 | the full model server, ComfyUI, the household SPM, everything of the owner's | localhost |
| Household testers | people in the house, supervised | the owner's SillyTavern | owner-controlled tailnet devices on port 8000 |
| External tester | one invited person | SPM chat and models routes, text only | the front door |

SillyTavern stays the owner's and the household's tool. Hardening in sprint 2: passwords on
every account, discreet login, a session timeout, `localhost` removed from the import whitelist,
host whitelist on, kept at or above the current release. It is never shared with the external
tester (D2). Any logged-in SillyTavern account can still make it call localhost services, which
is why the household tier is owner devices only and why the Lemonade key and the tester
instance's egress rules exist.

### 4.6 Logs (C8)

Plan B section 4.7 applies, with the streams separated by account and by unit configuration:

| Stream | Holds | Readable by |
|---|---|---|
| Event log (`events.jsonl`) | Timestamp, tester id, a server-side hash of the client's session id, turn number, an event code from a fixed list, integers, durations, finish reason mapped through an allow-list. No string a tester, a card or a model wrote. Memory-check claims appear as a hash and a length. | `spm` writes; the owner reads at the admin seat; agents do not read it |
| Front-door access log | Key id, route code, status, bytes, duration, client Tailscale address | owner, agents |
| Content log and database | Everything SPM writes today, chat text included | `spm` only; the owner through the admin seat and a plain viewer that strips control characters |
| Daily digest | Built by a root-owned reader that validates every event line against a strict schema and drops and counts anything else; adds requests outside the window, front-door rejections, bytes and distinct client addresses per key | owner, agents |
| System journal, core dumps | Nothing from the tester stack (below) | `wheel`, which uid 1000 leaves |

**Closing the side channels** (audit C finding 1):

- The `spm`, `gst-fd` and `lemonade` units set `StandardOutput` and `StandardError` to `null` or
  to an `append:` file owned by the service account. SPM's console log handler is removed in the
  SPM repository. The tester's Postgres container runs with a file log driver into the `spm` volume
  and `log_min_error_statement=PANIC`, `log_statement=none`, `log_min_duration_statement=-1`,
  `log_error_verbosity=terse` (detail lines echo row values otherwise), so no statement text is
  logged.
- A tmpfiles drop-in removes the `wheel` read ACL from `/var/log/journal`; with C15 the dev
  account is no longer in `wheel` anyway.
- ABRT, Fedora's crash reporter, is installed and active today (verified) and captures crash
  environments and Python tracebacks, and may upload reports off the machine. Its units are masked
  or the packages removed; its spool directory joins the marker test.
- `ProcessSizeMax=0` in a coredump drop-in and `LimitCORE=0` on the units, so a crash of the model
  server or SPM leaves no readable core holding a prompt. Lemonade and `llama-server` verbose
  logging off.
- **The marker test** (sprint 4, and again after every SPM update to the tester instance and
  after any nginx or unit change): a marker string sent in a chat is searched for in every file uid
  1000 can read, including the digest output and the Claude Code transcripts, in
  `journalctl --system`, in `coredumpctl list`, in the ABRT spool, in `~/.cache` and the model
  servers' state directories, and through every socket and loopback API uid 1000 can reach. It is run after a forced error (bad
  JSON, Postgres stopped) as well as after a normal turn.

**The event log is written by untrusted code.** SPM writes it, and SPM is untrusted (D34), so
the file's contents are not trusted either. Two controls, in order of weight: the reader validates,
and the raw file is kept away from agents. The event writer accepts a dataclass of enums, integers
and fixed-pattern strings and raises on anything else, but that is hygiene, not the control. The
control is the root-owned digest job: it parses `events.jsonl` with a fixed key set, enum
allow-lists, integer ranges, fixed-pattern strings and a line-length cap, drops and counts every
line that fails, bounds line length before parsing, drops on any parse exception, counts drops,
and renders only fixed strings and numbers. Its test feeds a hand-written hostile line into the
file, not only into the writer, and inspects the rendered digest; it re-runs on any reader or schema
change, like the marker test. Root creates the event file and sets the append-only attribute on the
file itself (an append-only directory does not stop the owner truncating its own file); the root
job rotates it with a size cap. The file is readable by the owner at the admin seat only; agents
read the digest and the access log. Character
ids and names (card text) never appear in events. The current digest's database reads and its
quoting of claim, event, reason and warning text go. Reference codes shown to the tester are random,
never sequential, and are never attached to the generic key error.

**Rules that still rest on the owner.** The `spm report` enhanced analysis sends regex-redacted
logs to a model; it is never run on the tester instance, and the redaction module is not a
control. Tester messages and bug reports are content: the owner transcribes the reference code by
hand and writes a made-up reproduction for the staging copy (B7). The household SPM instance's
digest under uid 1000 quotes model text today and its proxy log holds full payloads, world-readable;
that is agent containment, not tester work, so it is fixed in part 1 (sprint 3): the household
digest moves to the validating reader or its cron stops, and the household proxy log becomes
0600.

### 4.7 Owner identity, the admin seat and agent containment (part 1)

- **Hardware keys (C4).** Rowan's pair on his Google account, GitHub and the password manager;
  Zosazin's pair on her Google and Apple accounts. Account enrolment from a phone, never from
  aiserver; the one exception is `pamu2fcfg` for the `sudo` mapping, which must run on aiserver with
  the keys plugged in, at the admin seat. Google Advanced Protection on Rowan's account; on Zosazin's only after checking that
  it leaves her Claude connectors, voice, iOS Mail and Calendar working, since Advanced Protection
  admits only Google-verified third-party apps. If it breaks them, the keys stay and Advanced
  Protection waits. Recovery codes printed and sealed, kept apart from the backup key (the
  hardening plan is corrected to say the same).
- **Lockout page.** Advanced Protection recovery can take days, during which the Tailscale console
  may be unreachable. The host firewall rule is the fallback for revoking the tester and must be
  reachable from the admin seat with the break-glass below. Zosazin gets one printed sheet: what to
  do if a key is lost. Zosazin names Rowan as her Apple recovery contact; Rowan's Google recovery
  uses the sealed codes and the second key.
- **Browsers (C18).** A root-owned Chrome policy file clears cookies and site data on exit and
  disables browser sign-in and sync; whether the Flatpak build reads the system policy directory is
  checked at sprint 1, and if it does not, the RPM build replaces it. Sign-in flows for Tailscale,
  Antigravity and games run in a dedicated profile, closed when the flow is done; Claude Code's
  login uses the printed URL and pasted code from the phone. The Tailscale console and the
  accounts' security pages are opened on the phone by preference. The daily snapshot counts
  signed-in browser accounts at rest; the expected count is zero.
- **The admin password is never typed in the dev session**, not even into a desktop dialog: after
  the dev account leaves `wheel`, polkit dialogs offer `admin` as the identity, and the answer is
  always to cancel and do the work at the admin seat. Sprint 1's root work (firewall allow-list,
  managed settings) is done before the admin seat exists, so it uses a password that is retired
  when `admin` is created.
- **The admin seat (C15), created before any secret is minted.** An `admin` account, member of
  `wheel`, with its own home that uid 1000 cannot read. Used only in its own login session: a text
  console or a second graphical session, never `su` from inside the dev session, because anything
  typed in the dev session can be captured by an agent running there. uid 1000 is removed from
  `wheel`, which also removes its polkit admin identity, so GUI password dialogs no longer offer
  root to a process in the dev session. **uid 1000 also leaves `input` and every other device
  group** (verified: it is in `input` today, a remote-desktop leftover): the input device nodes
  carry no seat ACL, so a member of `input` can read every keyboard in the house, including the
  admin password typed at a text console. Reading an input device from the dev session must fail
  after the change; a game controller that needs raw access gets a per-device `uaccess` rule
  instead. `pam_wheel.so use_uid` goes into `/etc/pam.d/su`, so only `wheel` may attempt `su`.
  Break-glass is a root login at a text console, never `su` from a session. Root work is a
  five-minute seat switch, a few times a month.
- **`sudo` with a key touch, written requirements** (audit C finding 3; the owner reads the short
  PAM script line by line at the admin seat, and the fresh security-architect review is a third
  layer, not the control): `pam_u2f` as
  `auth required` before the `system-auth` include, only in `/etc/pam.d/sudo`; the mapping file
  root-owned under `/etc` (never under a home directory, which its owner could delete); no
  `nouserok`, so a missing mapping fails rather than falls back to password only; both of Rowan's
  keys enrolled; a root password set and on paper; `su -` at a text console tested as break-glass;
  a root console kept open until a second terminal confirms touch-plus-password works and
  password alone fails. Set up from a script reviewed by a fresh `security-architect` run that is
  not its author, then read at the admin seat. Root scripts reference no path under the dev home
  and fetch nothing.
- **Agent-written scripts for root.** Copied first into a root-owned folder, read there, run from
  there. The copy in the dev home can change between reading and running; the root copy cannot.
- **Secrets out of uid 1000.** The git credential store (a plaintext token) is replaced by a key
  scoped to the SPM repository; the `spm` account does not pull at all. The Lemonade admin key
  lives only at the admin seat. Nothing moved out of uid 1000 lands in the desktop wallet, which
  any uid 1000 process reads while it is unlocked. The SillyTavern admin password file is 0600.
- **Account switch (C11), order of operations.** Copy `~/.claude` (transcripts, memory, settings)
  to the external disk, excluding the credentials file and its backups, stored root-owned or
  encrypted since uid 1000 mounts that disk; create Rowan's Pro account with no connectors; log
  Claude Code out of Zosazin's account; in her claude.ai account, confirm no Claude Code session
  remains in the device list; confirm the credentials file is gone from `~/.claude` and
  `~/.claude/backups/`; log in with Rowan's; set `disableClaudeAiConnectors: true` in the
  root-owned managed settings file and in the user settings; then Zosazin downgrades to Pro.
  Verified by a fresh session that shows Rowan's account and lists no connector tools. Past
  transcripts may hold small amounts of her connector data (a calendar list from 2026-12-01); they
  stay under uid 1000 by owner choice, as the dev history, and that is noted here. Until the switch
  is done, no agent session on aiserver takes a task that reads untrusted text.
- **Claude Code's own configuration is a persistence surface, prevented as well as detected.**
  The user settings (hooks run shell on tool calls), `~/.claude.json` (MCP definitions and trust
  decisions), the user `CLAUDE.md`, the memory directories, skills, plugins, local settings,
  `.mcp.json`, `.claude/agents/*.md` and every `CLAUDE.md` and `AGENTS.md` in the repositories are
  writable by uid 1000 and read on every session. Prevention: the root-owned managed settings file
  sets `allowManagedHooksOnly`, `allowManagedMcpServersOnly`, `strictPluginOnlyCustomization`,
  `disableSideloadFlags`, `disableSkillShellExecution`, `allowManagedPermissionRulesOnly` and
  `disableClaudeAiConnectors`, so an injected session cannot plant a hook, MCP server or skill at
  all; hooks and MCP servers the owner wants are declared in that file at the admin seat. What
  remains is text-only steering through `CLAUDE.md` and memory. Detection: hashes of all of the
  above in the root snapshot; instruction-file diffs reviewed at the admin seat or against the
  snapshot hashes, not with a `git diff` run inside the dev session, whose `PATH` begins with
  directories the dev account owns. A root-owned copy of the security-architect brief is kept and
  its hash pinned here, since the working copy is uid 1000-writable. The same detection applies to
  Antigravity's configuration (C17).
- **Hermes turndown (C12).** Gufo and Hermes units disabled and removed, their credentials
  revoked, their playbooks archived with a pointer, the SPM skills that assumed Hermes updated.
  Verified leftovers to remove: the Hermes state directory (auth and config), the Hermes backup
  directory in the home, the Hermes and Gufo launchers in the user's local bin, the `gufo-flash`
  user unit, the Sunshine unit and its wants link, the `spm-sleep-cycle` units, the `memlock`
  drop-in for user services, the Gufo podman image, the `cua-driver` directory, and the enabled
  `podman.socket` user unit if nothing uses it. The tailnet grant from aiserver to the AMD box's
  model port is dropped if nothing uses it after C12. Antigravity stays (C17).
- **Watchers run as root** (audit C finding 2). The daily snapshot (listeners, firewall rules,
  nftables drop counters per account, tailnet device list and policy hash, unit file hashes, the
  presence of an operator or a tag, the groups of uid 1000, uid 1000's persistence points: crontab,
  user units, autostart, shell rc files, Claude Code and Antigravity configuration hashes), the
  SSH-session push, the per-key client-address check (C16, every few minutes from the access log)
  and the daily alive push run from root-owned systemd timers with root-owned scripts and a push
  credential in `/etc` mode 0600, with `OnFailure=` sending a push. Pushes and snapshot diffs are
  fixed strings plus counts, never a value copied from the system (the tailnet device list carries
  the tester's chosen hostname); the snapshot is root-only and read at the admin seat, never
  pasted into an agent; free text in it (tailnet hostnames) is rendered through the
  control-character-stripping viewer; the tailnet read uses a read-only API credential. The
  snapshot is split against fatigue: hooks, settings, the managed file, agents, plugins, skills,
  units, groups, the policy hash, device list and signed-in browser count alert the same day with
  "N lines changed in <section>"; memory and `CLAUDE.md` get a weekly count; a baseline-accept step
  at the admin seat silences a change the owner made. The tailnet policy hash and device list are
  also checked every few minutes (C18). The alive push comes from the root job and goes to a
  dead-man service that alerts on silence, so absence is noticed by a machine, not by the owner. An audit rule records `execve` by `spm` or `gst-fd` outside
  an allow-list and attempts by uid 1000 to open the tester socket directory; hit counts go into the
  push. The C16 address check treats a device's IPv4 and IPv6 addresses as one device. If
  SSH-session pushes exceed a handful a day they switch to new-source-only. The household jobs may
  stay in the owner's crontab; they are not security signals.
- **Backups the agent cannot delete.** Nightly configuration and repository backups to a local
  external disk, plus an off-site copy that aiserver can only append to. Tester data excluded
  (D24). One restore test per target.
- **Zosazin's accounts and devices.** Her pair of keys on her Google and Apple accounts; a review
  of which third-party apps hold access to her Google account, removing what she does not use; a
  password manager with unique passwords, keys on the manager too. Her Apple laptop and iPhone
  follow phase 2 of the hardening plan: automatic updates, FileVault, firewall. Nothing changes how
  she uses claude.ai. Her devices never join the tailnet and never reach aiserver.
- **Wi-Fi.** An active local user can re-enable the radio through NetworkManager without root, so
  the wireless module is blacklisted in `/etc/modprobe.d` rather than trusting the interface state.
- **Guest networks (hardening plan, phase 1).** Two guest networks on the current routers with
  "access intranet" off: one for IoT and the family's older or unmanaged devices, one for
  visitors. The main network keeps the adults' phones, Zosazin's Apple devices, the wired PCs and
  aiserver. Casting and printing do not cross networks; a TV that must be cast to stays on the main
  network. After a router upgrade, the full split replaces this. avahi is disabled on aiserver.

### 4.8 Owner experiments

The owner's experiments (image, video, speech, transcription, music, SillyTavern extensions
wiring them together) keep their capability; the plan changes scheduling and ownership only.

- Speech, transcription, embeddings and NPU models co-reside with the pinned chat model and keep
  working during the window from the owner's SillyTavern and scripts, which call Lemonade with the
  plain key.
- Flux inside Lemonade, and ComfyUI, do not co-reside. They run outside the window. During the
  window nothing asks Lemonade to swap models.
- ComfyUI stays a rootless container under uid 1000 with no host mounts beyond its models and
  outputs, and is never reachable from the network. Its custom nodes are arbitrary code running as
  the owner; that is the same risk class as an agent and is accepted under the dev account's
  containment.
- The external tester gets text only (C14). Voices or images for them would be one new front-door
  route per feature and a delta audit.

### 4.9 Data lifecycle and the tester notice

| Stream | Retention | Wiped on request or at end of alpha |
|---|---|---|
| Content log (`spm`) | 30 days, rotated and size-capped | yes |
| Database (`spm`) | life of the instance | yes: stop the instance, drop the database and its volume |
| Access log (`gst-fd`) | 90 days | yes |
| Event log and digests | 90 days | kept, they hold no content |
| Journal and core dumps | nothing from the tester stack | n/a |

A wipe request: the owner stops the instance at the admin seat, drops the database and volume,
removes the content and access logs, the instance's `storage/` tree (cold archives live there) and
the nginx error log, records the event, and tells the tester it is done, within a day. At the end of alpha the same sequence runs unless the tester asks to continue.

The tester notice says: the owner reads chats and logs for debugging; the software is largely
agent-written and unreviewed; there are no backups of their data; coding agents share the machine
with their data, separated by account and verified as in 4.6; the owner's household shares the
model server; accepting the share shows their email to the owner and the owner's tailnet name to
them; one device only, tell the owner before adding another; report a lost device or key the same
day; do not forward the invite link; the service window; how incidents are reported to them
(within 24 hours, with advice to treat chats as exposed); how to request a wipe, and that the event log (key id, session hash, counts)
is kept after a wipe; one active device at a time and the new-address push (C16); 2-step
verification on the account they sign into Tailscale with; and that replies are text only.

## 5. Sprints

Each sprint leaves the machine strictly tighter than before, and each ends with the checks listed.
Part 1 items that duplicate the hardening plan point to it rather than repeat it. Items marked
*prepare* may be written and tested on the staging copy before part 1 is verified, since they
expose nothing and need no root: the SPM log split and event writer, the `max_tokens` clamp and
model coercion, the nginx configuration draft, the nftables table and unit texts. Creating the
service accounts is root work and waits for the admin seat.

### Part 1: secure the owner and aiserver

| Sprint | Work | Verified at the end |
|---|---|---|
| **1. Identity and tailnet** | Rowan's keys on his Google account, GitHub, password manager; Zosazin's keys on her Google and Apple accounts; recovery codes sealed; Advanced Protection check for her per 4.7. C11 account switch in the order given in 4.7, with the managed settings file carrying the prevention keys. C18 browser policy and the auth profile. Tailnet policy from the hardening-plan appendix plus the tester grant, device approval, key expiry; the `tailnet` firewall zone converted to the allow-list in 4.1 (owner devices only; the front-door port rule is added in sprint 5). Router phase 0 (hardening plan 0.1). | Policy `tests` pass on save (with the tester's email as a source if the editor accepts it). From the phone only 8000 answers; from the laptop 22 and 8000; from AMDBox nothing; from a tailnet address not in the list, nothing. Each Google and Apple sign-in on a fresh browser demands a key. A fresh agent session on aiserver shows Rowan's account and lists no connector tools; a test hook in the user settings is ignored; her credentials are gone from the machine and no session remains in her device list. Her claude.ai apps still work on Pro. Chrome's signed-in account count at rest is zero and a closed browser needs a fresh sign-in. Router admin page not reachable from outside; its SSH-key box is empty. |
| **2. Admin seat and noticing** | `admin` account created; uid 1000 out of `wheel`, `input` and every other device group; `pam_wheel` on `su`; root password set and on paper; `pam_u2f` on `sudo` per the written requirements in 4.7, from a script reviewed by a fresh security-architect run, root console open. Journal ACL drop-in, coredump drop-in. Root-owned watcher timers, SSH-session push, daily alive push, `execve` audit rule. Backups to the external disk and the append-only off-site target. Hermes and Gufo turned down (C12) with the leftovers in 4.7 removed. | From a fresh admin session, `sudo` fails on password alone and succeeds with password plus touch; root login at a text console works as break-glass; `su` from the dev session is refused. From the dev session: `id` shows no `wheel`, `input` or other device group; reading an input device is refused; `sudo -l` shows nothing yet; `pkexec` offers no root; `journalctl --system` is refused; the password is in no agent configuration or history file. The alive push arrives on the phone; a test SSH session produces a push; a deliberately broken snapshot script produces an `OnFailure` push. One file restored from each backup target. No Hermes or Gufo unit, launcher or credential remains. |
| **3. Services and the home network** | At the admin seat: Lemonade migrated to the system unit `lemond.service` under `lemonade` on a port below 1024, keys minted there, read-only model files after the vendor script's re-own, broadcast off, unit sandboxing, the user-level unit masked and the launchers removed (C13); the household SPM `.env` (0600) and the owner's scripts get the plain key and the new port in the same session; stop-only sudoers rule for uid 1000 (4.4). ABRT masked. GPU udev rule; dev account in `render`. avahi off; Wi-Fi module blacklisted. SillyTavern hardening (4.5). Household digest to the validating reader or stopped; household proxy log 0600 (4.6). Secrets out of uid 1000 (4.7). Guest networks created and devices moved (hardening plan phase 1); Zosazin's accounts and devices per 4.7. | Lemonade runs as `lemonade` on the privileged port; a call without the key fails, with it succeeds; a configuration write without the admin key fails; a pull from the `lemonade` account is dropped by the egress rule; the dev account cannot bind the Lemonade port. `sudo -l` from the dev session shows exactly the two stop commands. No ABRT unit active. No socket on all addresses for Lemonade or avahi. SillyTavern login needs a password for every account. Wi-Fi module absent after a reboot. The household digest for the day quotes no text. From a guest-network device the internet works while the router page and aiserver do not answer. Zosazin's claude.ai, voice and scheduling still work. |

**Gate:** part 1 verified, and this plan has passed its audit round (section 8), before sprint 4.

### Part 2: the first tester

| Sprint | Work | Verified at the end |
|---|---|---|
| **4. Separate the service** | Service accounts `spm` (home under `/srv`), `gst-fd` and `llm-t`. The tester's two `llama-server` units under `llm-t` on privileged ports with the credential-delivered key (C19). Tester SPM instance, world engine and Postgres under `spm` on Unix sockets in the `0750` directory, the container with `--network none` (4.3); container log driver to file; Postgres logging pinned (4.6). nftables egress and input rules per 4.1 and 4.3 and unit sandboxing; `nftables.service` enabled. SPM changes: console handler removed, uvicorn run directly, Unix-socket listening (SPM binds host and port today), event writer, `max_tokens` clamp, model coercion after validation, bulk-import trigger cap. Root-owned validating digest reader with the hostile-line test; event file root-created and append-only. nginx front door per 4.2 as `User=gst-fd` on the privileged port with the SELinux module and the `tailscaled` ordering, listening on the Tailscale addresses but with no firewall rule yet. Tester notice drafted from 4.9. | From uid 1000: the content log, database files, event log and socket directory are unreadable or unenterable and the attempts are counted; the admin routes are unreachable; the tester's model server refuses every key the dev account holds; the front-door and `llm-t` ports cannot be bound. From inside the Postgres container: no network at all. A hand-written hostile event line is dropped and counted by the digest reader. The pass-through tests in 4.2 all pass. The marker test in 4.6 passes, including after a forced error. Nothing new is reachable from the tailnet yet. |
| **5. Let the tester in** | Firewall rich rule for the front-door port from any tailnet address (IPv4 and IPv6); the grant naming the tester's login; single-use share invite accepted on the call; the key read out by voice and the SPM extension handed over, with the tester notice; how the tester intends to use it discussed and the connection limit set from the pass-through measurement (C16); the window written here; root timers for the window with the foreign-listener check. Test the whole path from the owner's phone first, then with the tester present. | From the tester's device: the chat route works with the key, the generic error without, admin paths 404, ports 22 and 8000 refused, and a real Tailscale SSH attempt to aiserver fails; `tailscale status` there shows aiserver and nothing else of the owner's. The console shows exactly one sharee. Outside the window the front door answers the generic error. From aiserver itself, the tester's key against the front door is refused (interface rule). A second client from the tester's second device triggers the new-address push within minutes. The owner's devices work as before. The day's digest shows the tester's turns with no text. The timers start and stop the stack at the window's edges. |
| **6. Operate** | Monthly key rotation; content-log caps; the monthly check (below); incident runbook (revoke the share, rotate the key, stop the instance, tell the tester within 24 hours) walked once; wipe sequence (4.9) walked once on the staging copy. | Runbook and wipe walked end to end, timed. One key rotation done with the tester. |

**Upkeep (Rowan, monthly, from sprint 2 on):** router client list and firmware page; the root
snapshot's diff for the month (listeners, rules, drop and audit counters, units, groups of uid 1000,
operator or tag present, configuration hashes); tailnet device list and policy, including that the
`ssh` section names no autogroup; new-device alerts from the router and Tailscale; the two Google
accounts' security pages; Zosazin's devices' update state; Lemonade, nginx and SillyTavern versions.
Half an hour. The checklist lives in the hardening plan.

Later, after part 2 and not scheduled here: Tailnet Lock review; `ed25519-sk` SSH keys; a second
tester (C7 revisited); voices or images for the external tester (C14); Chub or Jan without the
extension (plan 02); a containerised local agent (C12); the full network split after a router
upgrade.

## 6. What changes from plan B

**Dropped at this scope:** Cloudflare Worker, WAF, Access and the watch; the tunnel; portal, TOTP
and activation windows; the testbox, its firewall device and console-only administration; release
VM, baseline fingerprints and the engineer's paper copy; LUKS per stack; kill switch and byte
counters; the four-key split by machine; per-tester pods and model restarts between testers.

**Still applies:** D2 (endpoint and key, never the owner's SillyTavern); tester text and tester
messages are attacker-written and never read by a tool-using agent; SPM is untrusted and does not
run as the owner; identity set by the front door, never taken from the client; caps on
`max_tokens`, body size and rate; the tester notice; rotate on suspicion; content stays in SPM's
own files and nowhere else.

**New here:** account separation enforced by egress rules and unit configuration, not only file
ownership; an admin seat distinct from the agents' account; a hardware-key touch on `sudo`; a
tailnet policy and a host allow-list that name what each device may reach; root-owned watchers
with an alive signal; one coding-agent harness in the main flow (plus the owner's audit tool,
C17); sockets and a privileged port so a stopped service cannot be impersonated.

## 7. Open items

1. **Advanced Protection and Zosazin's connectors.** A check at sprint 1 (4.7).
2. **Household testers.** Default: they return on the owner's SillyTavern from owner devices after
   sprint 2 (C14). Moving them to the front door with their own keys is a later option.
3. **Ports or socket, the front-door port and the tester's addresses.** Filled in at sprints 4 and 5.
4. **Which headers and routes the extension uses.** Confirmed from `st_extension/` at sprint 4;
   the current list is in 4.2.
5. **The tester window.** Default: a published daily window run by root timers (4.4); written at
   sprint 5. Flux and ComfyUI stay outside it.
6. **How the tester will use the service** (one device, several, shared household device): talked
   through on the sprint 5 call; it sets the connection limit and what counts as a surprising second
   address (C16).
7. **The `spm` Postgres container** runs from the `spm` unit with a static user namespace and
   `--network none`; if that proves impractical at sprint 4, linger with a restricted user manager
   is the fallback (4.3).
8. **Flatpak Chrome and the system policy directory** (C18): checked at sprint 1.

## 8. Audit gate

- Part 1 proceeds under C10: hardening-plan phases 0 to 2 and the appendix policy on the owner's
  go; the account, PAM, credential and watcher changes only as written in 4.7, each as a script
  the owner reads at the admin seat before running it.
- Part 2 is built only after this plan passes one audit round: three independent
  `security-architect` runs on the brief in `.claude/agents/security-architect.md`, covering (A) the
  tester's device and key, (B) containment between the accounts, the owner's session and the
  tailnet, and (C) logs, agents and single-owner operation. A blocking finding blocks until fixed
  in the text or accepted in writing by the owner. Records go in `docs/audits/planC_rev<N>_*`.
- Owner rule (memory, 2026-11): no build until the plan passes the audits.
