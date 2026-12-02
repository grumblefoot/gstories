# Plan C: secure the owner and aiserver first, then one tester over Tailscale

Rev 1, 2026-12-01. Status: draft for its first audit round. Nothing in part 2 is built.

Plans A and B assumed a public endpoint on Cloudflare and, in B, a dedicated machine. Both kept
failing audits on the edge and release-path controls. On 2026-12-01 the owner narrowed the goal:
no public endpoint, no second machine, one external tester the owner knows, on a device we do not
control, reaching aiserver over Tailscale, for one service (SPM). Plan B is deferred, not
abandoned; its records stay in `docs/audits/`.

The plan has two parts, done in order and in small sprints:

- **Part 1 (sprints 1 to 3): secure the owner and aiserver.** Agent-driven attacks are now cheap,
  fast and patient, and coding agents already run on this machine under the owner's account. The
  owner's identity, the tailnet, the machine's services and the agents' reach are tightened before
  anyone else is let in.
- **Part 2 (sprints 4 to 6): the first tester.** A keyed front door for SPM, SPM moved off the
  owner's account, logs split so agents can read the typed stream only, then the tester's device
  shared in through Tailscale.

Sources for this draft: the security-architect consultation of 2026-12-01 (tailnet onboarding,
SillyTavern versus SPM, log split), the home-network hardening plan of 2026-11-22
(`~/Desktop/Playbooks/home_network_hardening_plan.md`, not copied here), and plan B sections 1, 3,
4.4, 4.7 and 4.8, which this plan reuses where they still fit.

## 1. Goal, threat model and trust

Goal: one invited tester uses SPM from their own device through an OpenAI-compatible endpoint and
a personal key, over Tailscale, with the model served by aiserver. Nobody else can reach it. A
compromise of the tester's device or key must not reach the owner's account, the owner's other
devices, the LAN, or anything on aiserver except the SPM service. A compromised or prompt-injected
agent on aiserver must not become root, must not take over the owner's accounts, and must not be
able to read tester content.

Starting positions for an attacker:

- **A coding agent on aiserver**, prompt-injected through a web page, a dependency, a repository, a
  log file or tester text. It runs as the owner's user and can do whatever that user can without
  `sudo` or a key touch. This is the position part 1 is about.
- **A compromised owner device** on the tailnet (laptop, phone, tablet), with whatever the tailnet
  policy grants it.
- **The tester's device**, compromised, or the tester's key stolen. It has whatever the share and
  the front door grant it.
- **A device on the LAN**, including the routers and guests' devices. aiserver already refuses the
  LAN.
- **The open internet.** Nothing listens for it; this plan adds nothing that does. Tailscale's own
  control plane and the owner's Google account are the exposed surface, hence the hardware keys.

Two people and two Google accounts (owner, 2026-12-01):

- **Rowan**, the owner: the only developer and the only user of aiserver and its agents; Android
  phone and tablet; the Google account that signs into Tailscale and the hardware, with
  GitHub and the SPM remote.
- **Zosazin**, the owner's wife: not technical, never uses aiserver or local agents. She uses
  claude.ai heavily for day-to-day life (voice, scheduling, mail and calendar through
  connectors) on her personal Apple laptop and iPhone. Until sprint 1, her claude.ai Max
  subscription is also the login that agent sessions on aiserver sign in with. Verified
  2026-12-01: the Google Calendar, Drive, Sheets and Gmail connectors attached to agent sessions
  here are authorised into her Google account.

The consequence: today a prompt-injected agent on aiserver can read or act in Zosazin's mail,
drive and calendar, which are the hub of her daily life, while she gains nothing from that link.
No Remote Control or cloud-session bridge runs on aiserver (verified), so the path does not run
the other way: her devices and account cannot reach the machine.

Principles for part 1 (owner, 2026-12-01):

- **Obscurity is gone.** Agent-driven attackers enumerate everything, so a small home network is
  not safe by being uninteresting. Every control is assumed to fail at some point and needs a
  second layer and a way to be noticed.
- **Protect by capability.** An attacker who gains an agent-capable machine (aiserver, AMDBox)
  gets far more power than one who gains a light bulb or a tablet. The capable machines and the
  accounts that control them are hardened first, then everything else is kept away from them.
- **Zosazin keeps her quality of life.** She has asked for her accounts to be hardened and wants
  voice, scheduling and connectors to keep working on her Apple devices. A control that breaks her
  daily use is the wrong control; find another.
- **Rowan owns the plan and its upkeep.** Creating it, applying it and the monthly maintenance are
  Rowan's. Zosazin's part is the key touches and sign-ins that only she can do.
- **Many devices, one flat network today.** Less secure devices (IoT, visitors' devices, old
  laptops) move to guest networks that cannot see the main network. Phase 1 of the hardening plan
  becomes a sprint here rather than "later".

What is trusted, and what is not:

- **SPM is untrusted code** (plan B, D34): agent-written, unreviewed, 39 admin routes without
  authentication on the same port as `/v1`, identity from client headers, f-string SQL, unclamped
  `max_tokens`. It runs under its own Unix user and is reached only through the front door.
- **The owner's account (uid 1000) is where agents work.** Everything that account can read, an
  agent can read; everything it can run, an agent can run. Secrets, tester content and root
  privileges are kept outside it.
- **The trusted core** here is small: the tailnet policy, the host firewall rules, the front door's
  configuration, the systemd units and file permissions that separate the service users, the SPM
  event-log schema, and the `sudo` key-touch setup. Each is a short, reviewed file.
- **Tester text is attacker-written**, in both directions (AGENTS.md). It is never read by an
  agent with shell or tool access. In this plan the rule is enforced by file ownership, not only by
  the owner's discipline (section 4.5).
- **Third parties that see tester text:** Tailscale carries encrypted traffic and sees none. The
  model server (Lemonade, `llama-server`) and Postgres see all of it, as today.

## 2. Decisions

Carried over from plans A and B (owner decisions, 2026-11-20 to 11-22), with their numbers:

| # | Decision |
|---|---|
| D2 | Testers get an endpoint and a key, never the owner's SillyTavern. Confirmed for this scope on 2026-12-01: SillyTavern runs as the owner, any logged-in account can make it call localhost services, and its own documentation says it is not safe to expose. The tester runs SillyTavern on their own device. |
| D8 | Data is self-contained per tester. |
| D9, D28, D39 | Nothing in part 2 is built until this plan passes the audit gate (section 8). |
| D12 | The owner reads tester logs and chats for debugging. The invite says so. Content is never pasted into an agent session. |
| D21 | Every key failure at the front door returns the same generic text. |
| D24 | No backups of the external tester's data during alpha. |
| D34 | SPM is untrusted code. |
| B7 | Agent-assisted debugging happens in a staging copy with made-up data. |

Plan C decisions (owner, 2026-12-01; all decided unless marked otherwise):

| # | Decision |
|---|---|
| C1 | No public endpoint and no Cloudflare. Access is over Tailscale only. |
| C2 | One machine. aiserver stays the dev machine with coding agents; the service runs on it under its own Unix user. The residual (agents and tester data on one box) is accepted in writing and told to the tester. |
| C3 | Part 1 is finished and verified before any part 2 work starts. |
| C4 | Four Titan keys, two per person. Rowan's pair: the Google account that signs into Tailscale, then GitHub and the password manager. Zosazin's pair: her Google account (the claude.ai login, whose connectors hold her mail, drive and calendar) and her Apple account, which needs two keys. Enrolled from a phone, never from aiserver; recovery codes printed and kept with each second key. The tester never needs a hardware key; they get a bearer key string. |
| C5 | **Approved 2026-12-01.** The tester's device is onboarded by Tailscale node sharing of aiserver to the tester's own tailnet: they are a shared-in node, not a user of the owner's tailnet. Fallback only if sharing proves unreliable: invite as a user with device approval and a named grant. |
| C6 | **Approved 2026-12-01 (nginx).** The front door is software, running on aiserver: a stock reverse proxy (nginx recommended, Caddy acceptable) from the Fedora repositories, under its own Unix user, started by systemd, bound to aiserver's Tailscale address on one port. It checks a per-tester bearer key, allows only the `/v1` routes the SPM extension needs, sets identity itself and caps size, rate and time. Its whole configuration is one reviewed file. No appliance and no custom code. SPM stays on 127.0.0.1. Pass-through is tested end to end on the staging copy before the tester sees it (sprint 4). |
| C7 | **Approved 2026-12-01.** The external tester gets their own SPM instance and database under the `spm` user, separate from the household SillyTavern setup, so no cross-tenant question is asked of SPM's own code. The tester lacks the hardware to run an SPM backend; we provide it in exchange for their testing of our service. |
| C8 | SPM's log is split into a typed event log (agents may read it) and a content log (owner only). The daily digest reads the event log only. Tester-visible errors carry a short reference code that matches an event. |
| C9 | Agents never hold the `sudo` password. `sudo` requires a hardware-key touch as well. Root work happens at aiserver's own keyboard. |
| C11 | **Decided 2026-12-01 (owner and Zosazin).** Two separate claude.ai accounts. Zosazin downgrades her Max plan to Pro and keeps every quality-of-life feature and connector on her own devices. Rowan opens a Pro plan on his own account for dev work, with Max as an option later if usage warrants; that account gets no connectors and is used for development only. On aiserver, Claude Code logs out of her account and in with his, and `disableClaudeAiConnectors: true` is set as a second layer so no connector can appear even if one is ever added. Checked against the Claude Code documentation: a Max plan cannot be shared with a second login, so separate plans are the only clean split. Rowan's Google account is also his personal account, so a dev tool that signs in with Google is not used on aiserver for now; a separate dev identity that holds nothing personal is the rule for any agent tool here. Result: an agent on aiserver can reach at most Rowan's dev account, which holds nothing of anyone's. |
| C10 | Part 1 changes that are already in the hardening plan of 2026-11-22 (reviewed then) may be applied sprint by sprint on the owner's go; part 2 waits for the audit gate. |

## 3. Starting point (verified 2026-12-01)

- aiserver: Fedora 44, SELinux enforcing, Tailscale 1.104.7 with Tailscale SSH on. Firewall: LAN
  zone allows only Tailscale's UDP port; `tailnet` zone allows 22 and 8000. Password SSH off.
  Wi-Fi interface down. No `tailscale serve` or funnel configuration.
- Listening beyond loopback: SSH (22), SillyTavern (8000, as uid 1000). On loopback: SPM 5050
  and 4005, Lemonade 13305 and 9000 (no API key), Postgres 5432 (rootless podman), `llama-server`
  8001, plus several editor and agent listeners on ephemeral ports. Lemonade and `llama-server`
  share a UDP socket on all addresses (service broadcast).
- SillyTavern 1.19.1 (past the 1.18.0 security fixes), pulled from its git repository, multi-user,
  tester accounts without passwords, tailnet whitelist. Household testers are offline.
- SPM v0.6 (`dev` branch) runs as uid 1000 from the main checkout; one log stream of about 460 log
  calls, about 23 of which write chat or prompt text; a daily digest built by regular expressions
  over that stream, one of which copies memory-check claim text.
- Tailnet: one user, six devices, default allow-all policy, no device approval, no Tailnet Lock.
- Owner: four Google Titan keys in hand, not yet enrolled anywhere. Neither Google account has a
  hardware key yet.
- Home routers: two ASUS units on end-of-line firmware; phase 0 of the hardening plan not applied.

## 4. Architecture

### 4.1 Network and access

```
tester's device ──(their tailnet)── Tailscale share ──> aiserver:<FD port>  front door (user gst-fd)
                                                              │ 127.0.0.1:5050
                                                              ▼
                                                        SPM proxy (user spm) ── 127.0.0.1:4005 world engine (spm)
                                                              │ 127.0.0.1:13305 (API key)         │ 127.0.0.1:5432 Postgres (spm)
                                                              ▼
                                                        Lemonade / llama-server (owner's GPU)
owner's laptop ──(owner's tailnet, check-mode SSH + 8000)──> aiserver     phones/tablets ──> aiserver:8000 only
LAN, internet ──> nothing
```

- **Tailnet policy** replaces the allow-all default. It is the appendix policy of the hardening
  plan plus one grant: `autogroup:shared` may reach aiserver on the front-door port and nothing
  else. No Tailscale SSH rule names `autogroup:shared`. Device approval is on; key expiry stays on
  for mobile devices. Tailnet Lock is deferred: it is exclusive with device approval, needs two
  signing nodes, and makes shared-in devices awkward. Revisit after part 2.
- **Node sharing (C5).** The share gives the tester's account access to aiserver alone; they see
  none of the owner's other devices, tags and groups are stripped, and the shared machine cannot
  open connections to them. The owner revokes the share from the console at any time. The tester
  needs a free Tailscale account of their own. If sharing proves unreliable, the fallback is a user
  invite (the Personal plan allows six users) with device approval, key expiry and a grant that
  names the tester, never `autogroup:member`.
- **Second layer on the host.** The `tailnet` firewall zone gets a rich-rule pair for the tester's
  Tailscale address: accept the front-door port, drop everything else from that address. A policy
  mistake in the console then cannot open 22 or 8000 to the tester. The front door binds to the
  Tailscale address only, so a firewall mistake cannot expose it to the LAN.
- **No TLS is needed** over Tailscale for a desktop client; WireGuard encrypts the path. If a
  browser frontend ever needs HTTPS, `tailscale serve` in front of a loopback-bound front door is
  the boring option. Not in this plan's sprints.

### 4.2 The front door (C6)

A reverse proxy is an ordinary program that accepts web requests, checks them, and passes the ones
it accepts to another program on the same machine. Here it is the only thing on aiserver that
listens for the tester. It runs as its own Unix user `gst-fd`, is started by systemd, listens on
aiserver's Tailscale address on one port, and forwards to SPM on 127.0.0.1:5050. SPM, which has no
login of its own and serves its admin routes on the same port as `/v1`, is never reachable from the
tailnet directly.

Why a stock proxy: nginx and Caddy are free software with long exposure to hostile traffic, are
packaged by Fedora (nginx with an SELinux policy), and the whole configuration is one file of
about forty lines that a reviewer reads in full. No agent-written code sits in this path. nginx is
recommended because rate limiting, body caps, streaming pass-through and long timeouts are built
in; Caddy needs a plugin for rate limiting.

What the configuration does:

- Bearer key per tester, compared in constant time; one generic error text for any failure (D21).
- Route allow-list: `POST /v1/chat/completions` and `GET /v1/models` to start. Any other route the
  SPM extension needs is added only after being confirmed in `st_extension/` source. Everything
  else, including every admin route, returns 404.
- Identity: the front door sets `X-SPM-User` from the key and strips any client copy. Only the
  `X-SPM-*` headers the extension needs are forwarded, from an explicit list; `X-SPM-Export-Path`
  and `X-SPM-Shadow` are never forwarded (plan 02, section 2).
- Caps: request body size, request rate per key, connection and read timeouts long enough for
  SPM's card-intake wait (up to 45 s to first token) and for streaming replies. `max_tokens` is
  clamped inside SPM (a small change in the SPM repository), since a stock proxy does not rewrite
  JSON bodies.
- Access log: key id, route, status, bytes, duration. No body, no headers.
- Streaming (server-sent events) passes through unbuffered.

**Pass-through tests (sprint 4, on the staging copy, with made-up cards).** The owner runs
SillyTavern with the SPM extension on one of their own devices and points it at the front door.
Checked: a streamed reply arrives token by token with no buffering; a first reply that waits for
card intake (up to 45 s) does not time out; a long chat near the body cap succeeds and one over it
gets the generic error; swipe, continue and a new chat behave as they do against SPM directly
(the forwarded `X-SPM-*` headers are complete); `X-SPM-User` sent by the client is replaced by the
key's id; a wrong key, a missing key and an admin path each get the expected response; the access
log has no body text. Each result is written into the sprint 4 record.

### 4.3 Service users and what each may reach

| User | Runs | May connect to | Files it owns |
|---|---|---|---|
| `gst-fd` | front door | 127.0.0.1:5050 | its config, its access log |
| `spm` | SPM proxy, world engine, Postgres container, embeddings calls | 127.0.0.1:4005, 5432, 13305 | the external tester's instance: code checkout, `.env` with the Lemonade key, content log, database volume |
| owner (uid 1000) | SillyTavern (household use), dev work, agents | as today | everything else |

Outbound rules by user (nftables, `skuid`) make the "may connect to" column a fact rather than a
convention: `gst-fd` reaches 5050 only; `spm` reaches its three ports and the git remote for
updates. The owner's account cannot read `spm`'s content log or database files; `sudo` is needed,
with a key touch.

Rootless podman under the `spm` user is the alternative to per-user rules for SPM itself. If used,
verify from inside the container that neither 127.0.0.1 nor the gateway address reaches host
loopback services other than the allowed ports; the gateway mapping is the known trap.

### 4.4 SillyTavern

Stays the owner's and the household's tool, reached only by the owner's own devices under the
tailnet policy. Hardening in sprint 2: passwords on every account, discreet login, a session
timeout, `localhost` removed from the import whitelist, host whitelist on, kept at or above the
current release. It is never shared with the external tester (D2).

### 4.5 Logs (C8)

Plan B section 4.7 applies, with the streams now separated by Unix user instead of by machine:

| Stream | Holds | Readable by |
|---|---|---|
| Event log (`events.jsonl`) | Timestamp, tester id, chat hash, turn number, event code from a fixed list, integers, durations, finish reason as an enum. No string a tester or a model wrote. Memory-check claims appear as a hash and a length. | owner, `spm`, agents (group-readable) |
| Front-door access log | Key id, route, status, bytes, duration | same |
| Content log and database | Everything SPM writes today, chat text included | `spm` only; the owner through `sudo` and a plain viewer that strips control characters |
| Daily digest | Built by code from the event log only | owner, agents |

- Event codes cover what SPM already computes: turn finished and how, reply cut off at the cap,
  memory check pass or fail, repeat guard fired, player-voice hit, goal promoted or eroded, card
  intake waited, bulk import started, backend timeout or error, front-door rejection.
- A tester-visible error carries a short reference code and time that match one event. The tester
  reports the code, not the chat.
- The improvement loop: digest, then the owner reads the flagged turns in the viewer, writes a
  made-up reproduction in their own words, an agent fixes it on the staging copy (B7), paired
  runs confirm it. Content never enters that loop.
- The log split is SPM work and lives in the SPM repository.

### 4.6 Owner identity and agent containment (part 1)

- **Hardware keys (C4).** Rowan's pair on the Tailscale Google account, GitHub and the password
  manager; Zosazin's pair on her Google and Apple accounts. Enrolled from a phone, never from
  aiserver; recovery codes printed and kept with each second key. Google Advanced Protection on
  both Google accounts once both keys are registered. On Zosazin's account, check first that
  Advanced Protection leaves the Claude connectors she relies on working; if it blocks them, keep
  the keys and skip Advanced Protection on that account.
- **Separate accounts (C11).** Order of operations in sprint 1: `~/.claude` (local session
  transcripts, memory, settings) is copied to the external disk; Rowan's Pro account is created
  with no connectors; Claude Code on aiserver logs out of Zosazin's account (which removes her
  stored credentials from the machine) and in with Rowan's; `disableClaudeAiConnectors: true`
  goes into the user settings as a second layer, since a `true` in any settings file wins and a
  project cannot re-enable it; then Zosazin downgrades to Pro. Verified by a fresh session that
  shows Rowan's account and lists no connector tools. Until the switch is done, no agent session
  on aiserver is given a task that reads untrusted text from the web, a repository or a log.
- **Zosazin's accounts and devices.** Her pair of keys on her Google and Apple accounts; recovery
  codes printed; the two of them named as each other's Apple recovery contact; a review of which
  third-party apps hold access to her Google account, removing what she does not use; a password
  manager with unique passwords, keys on the manager too. Her Apple laptop and iPhone follow phase
  2 of the hardening plan: automatic updates, FileVault, firewall. Nothing here changes how she
  uses claude.ai, voice or scheduling; the one exception to check is whether Advanced Protection
  interferes with the Claude connectors, and if it does, the keys stay and Advanced Protection
  waits. Her devices never join the tailnet and never reach aiserver.
- **Guest networks (hardening plan, phase 1).** Two guest networks on the current routers with
  "access intranet" off: one for IoT and the family's older or unmanaged devices, one for
  visitors. The main network keeps the adults' phones, Zosazin's Apple devices, the wired PCs and
  aiserver. Known trade-offs: casting and printing do not cross networks; a TV that must be cast to
  stays on the main network. After a router upgrade, the full split (an AI segment for aiserver
  and AMDBox) replaces this.
- **`sudo` with a key touch (C9)** via `pam-u2f`, set up as a reviewed script with a root console
  kept open until a second terminal confirms the touch works and a plain password alone does not.
  Agents never receive the password; the touch cannot be made by software.
- **SSH.** Tailscale SSH stays, in check mode from the owner's laptop only, to the owner's user
  only. `ed25519-sk` keys are an option after part 2, not now.
- **Secrets out of uid 1000's reach:** the Lemonade key moves into the `spm` user's `.env`; the
  git credential for the private SPM remote becomes an SSH deploy key with a passphrase held in
  the agent-free shell, or a per-user key under `spm` for pulls; the SillyTavern admin password
  file stays but is `0600`.
- **Agents.** Approval gates stay on (Hermes without `--yolo`; Claude Code permissions as set).
  No agent session carries connectors to the owner's mail or drive while it works on this
  machine's services (verified attached today; resolved by C11 in sprint 1).
- **Backups the agent cannot delete.** Nightly configuration and repository backups to a local
  external disk, plus an off-site copy that aiserver can only append to. Tester data is excluded
  (D24).
- **Noticing.** A push notification on each new SSH session; a daily listener and policy snapshot
  compared with the previous day; the digest's "alive" line.

## 5. Sprints

Each sprint leaves the machine strictly tighter than before, and each ends with the checks listed.
Part 1 items that duplicate the hardening plan point to it rather than repeat it.

### Part 1: secure the owner and aiserver

| Sprint | Work | Verified at the end |
|---|---|---|
| **1. Identity and tailnet** | Rowan's keys on the Tailscale Google account, GitHub, password manager; Zosazin's keys on her Google and Apple accounts; recovery codes printed; Advanced Protection where it does not break her connectors. C11: Rowan's own Pro account for dev work, Claude Code on aiserver switched to it, connectors disabled as a second layer; Zosazin moves to Pro on her own account. Tailnet policy from the hardening-plan appendix replaces allow-all; device approval on; key expiry on for mobiles. Router phase 0 (hardening plan 0.1). | Policy `tests` pass on save. From the phone only 8000 answers; from the laptop 22 and 8000; from AMDBox nothing. Each Google and Apple sign-in on a fresh browser demands a key. A fresh agent session on aiserver shows Rowan's account and lists no connector tools; her credentials are gone from the machine's Claude configuration. Zosazin's claude.ai apps still work on Pro. Router admin page not reachable from outside; its SSH-key box is empty. |
| **2. Services and the home network** | Lemonade API key, one planned session with SPM stopped (SPM `.env`, Hermes, audio scripts); Lemonade broadcast off. SillyTavern: passwords, discreet login, session timeout, import whitelist without `localhost`, host whitelist. Confirm Wi-Fi stays off across reboot. SPM nightly backup and digest cron reviewed for what they read. Guest networks (hardening plan phase 1) created and the less secure devices moved; Zosazin's accounts hardened per 4.6, her devices per phase 2. | `curl` to 13305 without the key fails and with it succeeds; SPM and Hermes still work. No UDP socket on all addresses for Lemonade. SillyTavern login needs a password for every account. `nmcli` shows the Wi-Fi radio off after a reboot. From a guest-network device the internet works while the router page and aiserver do not answer; the router's client list shows each device where intended. Zosazin's claude.ai, voice and scheduling still work after her account changes. |
| **3. Agent containment and recovery** | `pam-u2f` for `sudo` with both keys registered, root console open during setup. Secrets out of uid 1000 (4.6). SSH-session push notification; daily listener and policy snapshot. Backups to an external disk and an append-only off-site target; one restore test. | `sudo` fails on password alone and succeeds with password plus touch, in a fresh terminal. The `sudo` password is in no agent configuration or history file. One file restored from each backup target. Notification arrives for a test SSH session. |

**Gate:** part 1 verified, and this plan has passed its audit round (section 8), before sprint 4.

### Part 2: the first tester

| Sprint | Work | Verified at the end |
|---|---|---|
| **4. Separate the service** | Create `spm` and `gst-fd` users. Second SPM instance and database under `spm` (C7), Postgres container under `spm` on 127.0.0.1. Per-user outbound rules. Front door (nginx) on the Tailscale address with key and route allow-list, port chosen and recorded here. `max_tokens` clamp in SPM. SPM log split and event-coded digest, built on the staging copy first (C8). Tester notice drafted. | From uid 1000: the content log and database files are unreadable without `sudo`; the event log is readable. From the front door's port on the tailnet, with the key: the two routes work; without it: one generic error; any admin path: 404. A marker string sent in a chat appears in no file uid 1000 can read. The pass-through tests in 4.2 all pass from the owner's own SillyTavern. Nothing new is exposed yet (no share, no firewall opening). |
| **5. Let the tester in** | Firewall rich-rule pair for the tester's Tailscale address; share aiserver to the tester's account; the key issued in person or on a call, with the tester notice; the SPM extension handed over the same way. Test the whole path from the owner's phone first, then with the tester present. | From the tester's device: `/v1` works with the key, generic error without, admin paths 404, ports 22 and 8000 refused. `tailscale status` shows the share and nothing else new. The owner's devices still work as before. Digest for the day shows the tester's turns with no text. |
| **6. Operate** | Monthly key rotation; service hours published (the GPU is shared with Hermes and games); content-log size caps; monthly `ss` and policy check; incident runbook (revoke the share, rotate the key, stop the instance, tell the tester within 24 hours) walked once. | Runbook walked end to end, timed. One key rotation done with the tester. |

**Upkeep (Rowan, monthly, from sprint 3 on):** router client list and firmware page; `ss` on
aiserver against the previous snapshot; tailnet device list and policy; new-device alerts from the
router and Tailscale; the two Google accounts' security pages (new sign-ins, third-party access);
Zosazin's devices' update state. Half an hour. The checklist lives in the hardening plan.

Later, after part 2 and not scheduled here: Tailnet Lock review; `ed25519-sk` SSH keys; a second
tester (needs tenancy decisions C7 revisited); Chub or Jan without the extension (plan 02).

## 6. What changes from plan B

**Dropped at this scope:** Cloudflare Worker, WAF, Access and the watch; the tunnel; portal, TOTP
and activation windows; the testbox, its firewall device and console-only administration; release
VM, baseline fingerprints and the engineer's paper copy; LUKS per stack; kill switch and byte
counters; the four-key split by machine; per-tester pods and model restarts between testers.

**Still applies:** D2 (endpoint and key, never the owner's SillyTavern); tester text is
attacker-written and never read by a tool-using agent; SPM is untrusted and does not run as the
owner; identity set by the front door, never taken from the client; caps on `max_tokens` and body
size; the tester notice (owner reads chats; software mostly agent-written; no backups of tester
data; agents share the machine); rotate on suspicion; content stays in SPM's own files.

**New here:** file ownership as the technical control behind "agents never read content"; a
hardware-key touch on `sudo`; a tailnet policy that names what each owner device may reach.

## 7. Open decisions

1. **Advanced Protection and the Claude connectors.** Verified 2026-12-01 from inside a Claude
   Code session on aiserver: the claude.ai connectors for Google Calendar, Google Drive, Google
   Sheets, Gmail, Claude Docs, Griply and Asana were attached, authorised into Zosazin's Google
   account; a Calendar read succeeded; Gmail's sign-in had expired. Hermes has none of these. C11
   is decided (connectors off in Claude Code). Still to check at sprint 1: whether Google Advanced
   Protection on her account leaves the Claude connectors she uses working.
2. **Household testers.** Default, owner may change: they return on the owner's SillyTavern under
   the owner's devices, as before, after sprint 2; the external tester's instance is separate (C7).
   Moving them to the front door with their own keys is a later option.
3. **Front-door port** and the tester's Tailscale address: filled in at sprint 4 and 5.
4. **Which `/v1` routes the extension uses** beyond the two: confirmed from `st_extension/` source
   at sprint 4.
5. **Service hours.** Default, owner may change: a published daily window during which the
   tester's SPM instance runs; outside it the instance is stopped and the front door returns one
   fixed "service closed" code. The owner takes the GPU back only at the window's end, never
   mid-window; an urgent stop is announced to the tester first. The window is written here at
   sprint 5.

## 8. Audit gate

- Part 1 sprints apply controls that were reviewed in the 2026-11-22 consultations and the
  hardening plan; they may proceed on the owner's go (C10). Each root-level change is a script the
  owner reads and runs at aiserver's keyboard.
- Part 2 is built only after this plan passes one audit round: three independent
  `security-architect` runs on the brief in `.claude/agents/security-architect.md`, covering (A) the
  tester's device and key, (B) containment between the service users, the owner's account and the
  tailnet, and (C) logs, agents and single-owner operation. A blocking finding blocks until fixed
  in the text or accepted in writing by the owner. Records go in `docs/audits/planC_rev<N>_*`.
- Owner rule (memory, 2026-11): no build until the plan passes the audits.
