# Plan C: secure the owner and aiserver first, then one tester over Tailscale

Rev 8, 2026-12-02. Status: frozen on 2026-12-06 as a record, superseded by plan D (`05_plan_D_dev_only_aiserver.md`). Kept as reference text.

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

Changes since rev 7 (first code audit of SPM's plan C changes, commit `b1d61cb` in the SPM
repository; record in `docs/audits/spm_b1d61cb_code_audit_round1.md`):

- **One network namespace shape for both service shapes**: a root oneshot creates a named
  namespace holding only loopback; the `llm-t` units and the SPM unit or container join it, and
  refuse to start without it. Rev 7 said `Network=host` for the container and a private loopback
  elsewhere (4.3).
- **The container Postgres** is initialised with password authentication on the socket and no
  network authentication, its bootstrap superuser stays at the admin seat, and SPM gets a separate
  least-privilege role (4.3). The image's default trusts every socket connection as superuser.
- **The front door's generic error covers 401, 403, 415 and 422 too**, and SPM's streamed errors,
  which arrive inside a 200, are an SPM requirement because nginx cannot catch them (4.2).
- **SPM runs with a tester profile switch** that refuses to start unless the admin routes, docs
  routes, CORS and debug headers are off and the token cap, model lock and socket-only mode are set
  (4.3, sprint 4); the chat model server has a fixed prediction cap (4.4).
- The quiet and impersonate generation types give the tester model access without card framing;
  the content-log wipe list names SPM's unrotated `.out` files; SPM's container log driver is
  pinned; the household SPM keeps attacker-text status at WARNING (4.2, 4.3, 4.6, 4.9).

Changes since rev 6 (sixth audit round, records in `docs/audits/planC_rev6_*`, resolution in
`planC_rev6_round6_resolution.md`):

- **The audit gate runs without agent-writable steering** (section 8, C21): audits with auto
  memory disabled, the brief delivered from a root-owned managed location, the hashes of every
  instruction file recorded per audit. Fixes audit C finding 1.
- **Sprint 1 bootstrap**: no uid 1000 process alive, shell checked for wrappers, root password set
  first, the rest as root, reboot after group changes and before any admin password; group checks
  read from running processes, not a fresh shell (4.7, sprints 1 and 2). Fixes audit B finding 1
  and audit C finding 2.
- **A private loopback for the tester's SPM and model servers** (`PrivateNetwork` and
  `JoinsNamespaceOf`), with nftables as the second layer and the stack refusing to start without
  it (4.3). Fixes audit B finding 2.
- **The tester's database role is least privilege**: created at the admin seat, no superuser, no
  server-file or server-program roles; SPM runs against the existing database (4.3). Fixes audit A
  finding 1.
- Owner decisions of 2026-12-02 (C18, C20, C22) and the round 6 build requirements folded in.

Changes since rev 5 (fifth audit round, records in `docs/audits/planC_rev5_*`, resolution in
`planC_rev5_round5_resolution.md`):

- **Accepted-address sets** for the tester's key and for sharee peers replace the same-day
  comparison (C16, 4.7). Fixes audit A finding 1.
- **The tester's Postgres is native PostgreSQL under `pg-t`** with a socket directory it can
  create its socket in and peer authentication through an identity map (4.3); the container stack
  the owner built on 2026-12-02 is the release form for other machines and comes to aiserver later
  in the one buildable shape, under a delta audit (C20). Fixes audit B finding 1.
- **nftables stop as well as reload** flushes only our table; firewalld's table is checked every
  few minutes (4.3). Fixes audit B finding 2.
- **Sprint 1's root work happens at a text console with no agent alive**, and root's persistence
  points are read once before the first snapshot is trusted (4.7, sprint 1). Fixes audit C
  finding 1.
- **The household-log deny rule is described as what it is**, a tripwire; the household instance
  runs its content loggers at warning level and its digests move under root (4.6). Fixes audit C
  finding 2.
- **Auto memory accepted in writing (C21)**; the starting point updated for SPM's hardening and
  containerisation of 2026-12-02 (section 3); the round 5 build requirements folded in.

Changes since rev 4 (fourth audit round, records in `docs/audits/planC_rev4_*`, resolution in
`planC_rev4_round4_resolution.md`; audit A passed with changes):

- **Service accounts make no outbound connections except where named** (4.3): the tester's model
  server none at all, Lemonade only to its own backends. Fixes audit B finding 1.
- **The tester's Postgres runs as root-managed Quadlet units or as native PostgreSQL**, never
  from a sandboxed unit spawning rootless podman (4.3). Fixes audit B finding 2.
- **Chrome is the RPM build** (C18), which reads the root-owned policy directly. Fixes audit B
  finding 3 and audit C's Flatpak note.
- **nftables flushes only its own table** (4.3). Fixes audit B finding 4.
- **C18's residual is complete**: Antigravity's own Google session, the console session as the
  prize, Google's monitoring weighted at zero; console edits from the phone (laptop work account as
  fallback); the watcher polls Tailscale's configuration audit log. Fixes audit C finding 1.
- **The household SPM log is named as agent-readable attacker text and denied to Claude Code by a
  managed rule** (4.6, AGENTS.md). Fixes audit C finding 2.
- Text corrections from audit A (C16 wording, error pages, invite wording, the diagram) and the
  round 4 build requirements folded in.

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
  later one that way. It can also read the Tailscale daemon's status without root, which after the
  share shows the tester's login and chosen device name. Part 1 is about this position.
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
| C2 | One machine. aiserver stays the dev machine with coding agents; the service runs on it under its own accounts. The residual is accepted in writing and told to the tester: agents and tester data share one box, separated by account; the dev account has no egress control, so exfiltration by a prompt-injected agent cannot be noticed; the dev account shares the GPU with the tester's model and freed video memory is not reliably zeroed; the dev account can reach the routers' admin page on the LAN; an open browser profile's cookies are readable in the dev session (C18); the household SPM instance's log and the household SillyTavern data are agent-readable attacker text and the deny rule on them is a tripwire, not a wall (4.6); the Tailscale daemon's status, with the tester's login and device name, is readable by the dev account; the stop-only rule is a denial-of-service button an agent can press, counted in the digest; auto memory is an unmonitored same-day steering channel (C21); `allowManagedPermissionRulesOnly` discards the owner's own allow rules, so every tool call prompts unless allowed in the managed file; and the GPU residue runs both ways, since a compromised `llm-t` shares the GPU with the owner's Lemonade. |
| C3 | Part 1 is finished and verified before any part 2 work starts, except the items section 5 lists as safe to prepare early. |
| C4 | Four Titan keys, two per person. Rowan's pair: the Google account that signs into Tailscale, then GitHub and the password manager. Zosazin's pair: her Google account and her Apple account, which needs two keys. Account enrolment from a phone, never from aiserver (the one exception is the `sudo` mapping, 4.7); recovery codes printed and kept sealed, apart from the backup key. The tester never needs a hardware key; they get a bearer key string. |
| C5 | The tester's device is onboarded by Tailscale node sharing of aiserver to the tester's own tailnet: a shared-in node, not a user of the owner's tailnet. The share is an email invite sent during a call and accepted on it; invite links are single-use by default and can be accepted from any Tailscale account, so the identity binding is the grant naming the tester's login plus the owner's check in the console that exactly one sharee, with the tester's identity, accepted. The tester's device is not pinned (C16). Fallback only if sharing proves unreliable: invite as a user with device approval and a named grant. |
| C6 | The front door is software on aiserver: nginx from the Fedora repositories, running as its own account, started by systemd, bound to aiserver's Tailscale addresses on one port below 1024, always running, reachable only through the Tailscale interface. One reviewed configuration file. SPM is reached over a Unix socket only. Pass-through is tested end to end on the staging copy before the tester sees it. |
| C7 | The external tester gets their own SPM instance and database under the `spm` account, separate from the household setup, so no cross-tenant question is asked of SPM's own code. The tester lacks the hardware to run an SPM backend; we provide it in exchange for their testing. |
| C8 | SPM's log is split into a typed event log (owner-read, agent-read only through the validating digest) and a content log (owner only). Tester-visible reference codes, random and matching one event, travel only in successful replies; every error status is replaced by the front door with one generic body and one status (D21), because SPM's error bodies can name the backend. |
| C9 | Agents never hold the `sudo` password. Root work happens at the admin seat (C15), with a hardware-key touch. |
| C10 | Hardening-plan phases 0 to 2 and the appendix tailnet policy, reviewed on 2026-11-22, may be applied sprint by sprint on the owner's go. Everything else in part 1 that touches root, PAM, accounts or credentials follows the written requirements in 4.7 and is read at the admin seat before it runs. Part 2 waits for the audit gate. |
| C11 | Two separate claude.ai accounts. Zosazin downgrades her Max plan to Pro and keeps every connector on her own devices. Rowan opens a Pro plan on his own account for dev work, with Max as an option later; that account gets no connectors. On aiserver, Claude Code logs out of her account and in with his, her session is revoked from her account, and `disableClaudeAiConnectors: true` is set in the root-owned managed settings as well as the user settings. A Max plan cannot be shared with a second login (checked against the Claude Code documentation). |
| C12 | **Pivot.** Hermes and its Gufo model server are retired from aiserver. Development happens through Claude Code only. A local agent may return later only inside a container with no host access, after a delta audit. |
| C13 | The owner's model server (Lemonade) runs as the packaged system service under its own `lemonade` account with systemd sandboxing, on a port below 1024 that only root can bind, with read-only model files owned by root, a plain API key for the owner's callers and a separate admin key minted and held only at the admin seat. It serves the owner and the household, not the tester (C19). Start and stop of the tester side are root-owned timers that refuse to start over a foreign listener; the owner's Lemonade runs when the owner wants it. |
| C14 | **Three access tiers.** The dev account reaches the full model server and the owner's own tools. Household testers reach the owner's SillyTavern from owner-controlled tailnet devices only. The external tester reaches the SPM chat route through the front door, text only; voices or images for them are later scope and a delta audit. |
| C15 | **Admin seat.** A separate `admin` account, member of `wheel`, used only in its own login session at the console. The dev account is removed from `wheel`, from `input` and from every other device group, and has no `sudo` except one stop-only rule (4.4). `sudo` on the admin account requires password plus hardware-key touch; `su` is restricted to `wheel`; break-glass is a root login at a text console. The admin seat exists before any secret is minted. |
| C16 | **One active access at a time.** The tester is not pinned to a device, by owner decision: people change devices. Instead the front door caps simultaneous connections per key, as a hosted service would, so two clients cannot generate at once; it does not bind the key to an address, and a second device using the key while the first is idle is noticed, not refused: any client address outside the key's accepted set raises a push within minutes and is discussed with the tester; the set is baselined on the sprint 5 call and extended only at the admin seat, so a patient attacker who uses the key only on days the tester does not is still noticed. The key is handed over by voice, never by mail or chat; the notice asks for 2-step verification on the account the tester signs into Tailscale with. Residual, accepted in writing: a phished tester identity plus a leaked key gives access to the tester's own instance until the push is acted on. |
| C17 | **Antigravity exception.** Antigravity stays installed on aiserver as the owner's backup agentic tool for auditing Claude; it is out of scope for this plan. It is a second agent harness running as the dev account, so every account-based control here covers it as it covers Claude Code. It signs in with the owner's personal Google account, like Tailscale; C18 covers that. |
| C18 | **Browser sessions on aiserver are per use; tailnet management is not done on aiserver.** The owner's personal Google account must be used on aiserver for sign-in flows (Tailscale client login, Antigravity, games), so "no Google session on this machine" is not feasible and is not the rule. The rules: (1) no browser session survives the browser closing: Chrome is the RPM build from Google's repository, which updates with the system and reads the root-owned policy directory directly; the policy clears cookies and site data on exit, disables browser sign-in and sync, and disallows remote debugging; Advanced Protection, already on, makes every fresh sign-in a key touch; sign-in flows run in a dedicated profile closed when the flow is done. The Tailscale client login on aiserver and on AMDBox happens on those devices, in the dedicated profile, by owner decision (2026-12-02); tailnet management happens in the Tailscale app on the owner's phone, which is fully updated with advanced security on for device and account. (2) The Tailscale admin console, including policy, shares, device approval and API or auth keys, and the accounts' security pages, are used from the phone; the laptop's work account is the fallback; never aiserver, never AMDBox. (3) Behind both, the root watcher polls Tailscale's configuration audit log every few minutes and pushes "N undeclared events of type X", and device approval stays on. Residual, accepted in writing: while a browser profile is open its cookies are readable by anything in the dev session; Antigravity keeps its own Google session in its own files in the dev home, which no Chrome policy touches, and its granted scopes are reviewed from the phone and recorded in 4.7; clear-on-exit does not run on a kill or crash. Google's monitoring of the account is not counted as a layer, because the owner cannot verify it. |
| C20 | **The tester instance runs the container stack, in the buildable shape, if the SPM changes land this week; native is the fallback.** Owner decision of 2026-12-02, reversing the first draft of this row: SPM development is paused this week for polish, containerisation and security review, so the changes plan C needs (listed in the SPM repository, `docs/plans/plan_C_spm_requirements_2026-12-02.md`) are folded in now, and the container's gains, SELinux confinement, a read-only root and resource limits, are taken for the first tester. The shape is the two-unit Quadlet layout in 4.3; the native shape in 4.3 stays as the fallback if the SPM changes are not ready by sprint 4. The paragraph that follows is the earlier reasoning, kept for the record.** On 2026-12-02 the owner containerised SPM and hardened it (non-root, read-only root, all capabilities dropped, Postgres on an internal network with no host port, admin routes behind a password). That stack is SPM's release form for other machines. On aiserver the first tester runs the native shape: SPM bare under `spm`, PostgreSQL under `pg-t` on a socket with peer authentication (4.3), because that uses only pieces this plan already has and the audits have checked. The container stack replaces it later under a delta audit, in the one shape that is buildable here (4.3): two root-managed Quadlet units, SPM on the host network with a pinned uid map so the account egress rules still match it and listening on Unix sockets, Postgres with no network at all, images pinned by digest and built at the admin seat. The compose as shipped cannot be dropped onto aiserver: a bridge network cannot reach a loopback-bound model server, podman's internal network does not keep the host out, and a published loopback port hands the whole API to the dev account. The admin password is set in the tester instance as a free second layer, held at the admin seat; the admin router is still not mounted there. |
| C22 | **Connectors off in Claude Code on aiserver, done 2026-12-02.** `disableClaudeAiConnectors: true` was set in the user settings on the owner's word; the root-owned managed copy follows in sprint 1. A setting is read at session start, so the check is a fresh session that lists no connector tools; a backup of the previous settings file sits beside it. |
| C21 | **Auto memory stays on, accepted in writing.** Claude Code's auto memory is written by the agent without a prompt and is watched only weekly, so it is an unmonitored same-day steering channel. The owner accepts this: an agent that cannot keep design decisions, specifications and patterns as artifacts loses one of the main advantages of agentic development. Hooks, MCP servers and skills remain prevented by the managed settings; memory is text-only steering, reviewed when the weekly count changes. Memory also steers every agent that reads it, including the security audits, so the audit gate runs with auto memory disabled and records the hash of every instruction file it read (section 8). The memory directory and the memory switch are pinned in the managed settings so a project setting cannot move memory out from under the weekly count. |
| C19 | **The tester's model server is its own.** Two fixed `llama-server` units for the tester instance, chat and embeddings, under their own service account on a privileged port, API key from a root-owned credential that only the tester's SPM can read, no load, pull or configuration routes. The owner's Lemonade keeps its key and features and is never on the tester path. Both units are part of `gst-tester.target`, so the owner's stop rule frees the whole tester side in one command when the memory is needed. The chat model may be loaded twice during the window; it fits. |

## 3. Starting point (verified 2026-12-01 and 12-02, rev 1 and audits)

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
- SPM v0.6 (`dev` branch) runs bare as uid 1000 today; one log stream of about 460 log calls,
  about 23 writing chat or prompt text, a console handler as well as the file, full request and
  reply payloads logged; a daily digest built by regular expressions over that stream that quotes
  model- and tester-written text; an "enhanced analysis" report command that sends regex-redacted
  logs to a model. The bare-metal connection string falls back to a weak default database password
  when the variable is unset.
- SPM as of 2026-12-02 also ships a hardened container stack (verified in `config/Containerfile`,
  `config/docker-compose.yml`, `.dockerignore` at the repository root, `proxy/api/admin_auth.py`):
  non-root uid 10001, code root-owned and read-only, read-only root filesystem, all capabilities
  dropped, no new privileges, process and memory limits, Postgres from the `pgvector` image on an
  internal network with no host port and a fail-closed password, the proxy published to host
  loopback only, and `/admin` plus the admin API refusing without `SPM_ADMIN_PASSWORD` when it is
  set (constant-time compare, signed session cookie, per-address rate limit). When the password is
  unset, behaviour is as before plus a startup warning. The database-only compose still publishes
  Postgres on loopback 5432. The in-container rewrite of loopback backend URLs to the host gateway
  is right for other machines and wrong for a host-network container. The live household stack on
  this machine is still bare metal.
- Tailnet: one user, six devices, default allow-all policy, no device approval, no Tailnet Lock.
- Owner: four Titan keys in hand, not yet enrolled. Neither Google account has a hardware key.
- Home routers: two ASUS units on end-of-line firmware; phase 0 of the hardening plan not applied.

## 4. Architecture

### 4.1 Network and access

```
tester's device ─(their tailnet)─ Tailscale share ─> aiserver:<FD port, below 1024>  nginx (gst-fd)
                                                          │ unix socket (spm:gst-fd 0750 dir)
                                                          ▼
                                                    SPM proxy, tester instance (spm)
                                                          │ unix sockets (0700 spm dir): world engine (spm), Postgres (pg-t or Quadlet)
                                                          │ 127.0.0.1:<llm-t ports, below 1024> (key from the credentials dir)
                                                          ▼
                                                    llama-server x2 (llm-t), GPU
owner's tools (uid 1000) ───────> Lemonade (lemonade), 127.0.0.1:<port below 1024>, plain key; never on the tester path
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
  open connections to them. The invite is sent and accepted during the call, from the phone (C18);
  the owner confirms in the console that exactly one sharee, with the tester's identity, accepted.
  Tailscale may renumber the shared node on the recipient's side if its address collides there, so
  the tester uses the address their own `tailscale status` shows. The watcher also counts sharee
  peers in aiserver's own status output, which notices a second enrolled device before it sends a
  request, against an accepted set of sharee peers, not a count; that output carries tester-chosen
  hostnames, is readable by the dev account without root (the daemon socket is world-accessible),
  and is never piped into an agent by the owner. The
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
  Each address entry is two rich rules, one per address family.
- **The front door binds to the Tailscale addresses only, on a port below 1024, and runs all the
  time.** A firewall mistake cannot expose it to the LAN; the dev account cannot bind its port
  while it is down; and outside the window it answers the generic error itself instead of leaving
  the port free. One nftables input rule accepts the front-door port only from the Tailscale
  interface and drops it otherwise, so a leaked key cannot be used from the box itself (a local
  connection to the Tailscale address arrives on `lo`, which firewalld has in no zone). Its unit
  starts after `tailscaled` with `Restart=on-failure`, `RestartSec=5` and no start-rate limit,
  because `After=tailscaled.service` does not guarantee the addresses exist yet; a reboot test
  confirms it. The invite is the email kind, sent and accepted during the call (C5).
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
  holds the key; the `map` includes the file from the credentials directory in map syntax. A
  credential is read at unit start, so monthly key rotation is a restart, not a reload. The nginx
  SELinux domain's access to the credentials directory is the second local-policy question beside
  the socket and is settled in the same module.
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
  `X-SPM-Card`, confirmed against `st_extension/` at build. `X-SPM-Gen-Type: quiet` and
`impersonate` send the tester's messages to the model without card framing, so the tester has
plain model access within the token cap; that is accepted, since the key holder is trusted to use
the model, and the cap and `limit_req` bound it. `X-SPM-Shadow`, which the extension
  can also send, is dropped on purpose: shadow compare is QA tooling, not for the tester, and the
  build must not "fix" that mismatch. `X-SPM-User` is set from the key's id; any client copy is
  dropped by construction. `Authorization` is set empty so the key never reaches SPM's log. SPM
  reads thirteen header names including session and forwarded-proto headers; none of the others
  pass. Body fields `session_id` and `user` still reach SPM and are harmless within one instance.
- **Caps.** Request body size, with the body buffer set equal to the body cap or the body temp
  path inside the unit's private tmp, since nginx spills large bodies to disk (its temp directory
  is 0700, so the point is to keep chat text out of any persistent path); the temp path joins the
  marker test and the wipe list. `limit_req` per key, returning the same generic text; connection and
  read timeouts long enough for SPM's card-intake wait (up to 45 s to first token) and streaming.
  `max_tokens` is clamped inside SPM (an SPM repository change), since a stock proxy does not
  rewrite JSON bodies; the model name is coerced to the pinned id right after request validation,
  not at the backend call, because `request.model` is used in about twenty places in `routes.py`.
  `error_page` maps 400, 401, 403, 404, 405, 408, 409, 413, 414, 415, 422, 429, 494 to 497, 500, 501, 502, 503 and 504
  to the generic text **with one replacement status** (`=404`), and `proxy_intercept_errors` is on,
  so a key holder cannot tell "down" from "rate limited" from "bad route", and a stopped SPM socket
  outside the window yields the same body and status as everything else. SPM's own error bodies
  carry exception text that can name the backend; none passes. A streamed reply that fails midway
  arrives inside a 200, which nginx cannot intercept, so SPM's in-stream notices must be fixed
  text (an SPM requirement, checked by provoking a backend error during the pass-through tests),
  and SPM returns a fixed body for request-validation errors instead of echoing the input.
- **Response headers.** SPM's debug response header setting is unset in the tester instance and
  nginx hides `X-SPM-Self-Goals` as a second layer. The remaining `X-SPM-*` response headers reveal
  game state to the card's own player; accepted.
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
| `spm` | nobody logs in | the tester's SPM proxy and world engine | its own engine socket and the Postgres socket; the `llm-t` ports; nothing else, no git remote | the tester instance: checkout, `.env` (0600), content log; home under `/srv` or `/var/lib`, not `/home` |
| `pg-t` (or the Quadlet's pinned user namespace) | nobody logs in | the tester's Postgres, on a Unix socket, peer-authenticated to `spm` only | nothing | the database directory |
| `gst-fd` | nobody logs in | nginx | the tester SPM socket only | its config and logs |
| `lemonade` | nobody logs in | the owner's model server, on a port below 1024 | loopback only; the GPU devices | its cache and state (`CacheDirectoryMode=0750`); model files are root-owned and read-only to it |
| `llm-t` | nobody logs in | the tester's two `llama-server` units (chat, embeddings), fixed arguments, on ports below 1024 (C19) | nothing at all; it only answers, and new connections from it are dropped | nothing but its runtime state; its API key arrives by `LoadCredential=` from a root-owned file that `spm` also receives the same way |

**Sockets, not ports, for the tester instance.** Ports above 1024 can be bound by any account.
A service that is stopped or has crashed leaves its port free, and a process in the dev account
could bind it and impersonate the service; the egress table matches who sends, not who listens.
So the tester SPM proxy, its world engine and its Postgres listen on Unix sockets: nginx's socket
in a `spm`-owned `0750` directory with group `gst-fd`, and the engine and Postgres sockets in a
separate `0700` `spm` directory that nginx cannot enter; Postgres authenticates peers and accepts
`spm` only. Lemonade listens on a port below 1024 with `AmbientCapabilities=CAP_NET_BIND_SERVICE`
in its drop-in. nftables does not see Unix sockets; directory and socket modes are the control
there. The root start timer checks for a foreign listener before starting Lemonade and pushes on a
mismatch. The Lemonade port change is applied to the owner's tools and `.env` in the same session.

**Egress rules by account** (nftables, a separate `inet` table with an `output` chain and
`meta skuid`; firewalld keeps to its own table, and a drop in ours is final):

- `gst-fd`: no new outbound connections over IP (established and related state allowed, so its
  replies to the tester pass); its only destination is the SPM socket.
- `spm`: only the `llm-t` ports. Its engine and Postgres are sockets. No git remote: updates are
  pulled by the admin account.
- `llm-t`: no new connections to anything. Loopback is shared by every account, and the household
  SPM's admin routes, ComfyUI, Lemonade's second port and the editor and agent listeners all sit on
  it without authentication; a model-server bug must not become a path to them.
- `lemonade`: new connections only to its own backend ports, which must be pinned in Lemonade's
  configuration (it otherwise chooses them); verified before sprint 3. Admin model pulls run from the
  admin seat with a documented, temporary exception.
- `pg-t`: nothing.
- uid 1000: as today; its attempts to open the tester instance's socket directory fail on mode and
  are counted by an audit rule.
- Rules default-drop per account for all destinations, not loopback only: a rootless container
  reaches host services bound on 0.0.0.0 through the pasta address and `host.containers.internal`,
  so the in-container check in sprint 4 tries that address and the host's LAN and Tailscale
  addresses as well. pasta's gateway mapping is off by default; verify it stays off.
- `nftables.service` enabled with a persisted ruleset; drop counters per account go into the daily
  snapshot (4.7).

**A private loopback for the tester stack.** Loopback is shared by every account and holds the
household SPM's admin routes, ComfyUI, Lemonade's second port and the editor and agent listeners.
So a root oneshot unit, `gst-netns.service`, creates a named network namespace holding only
loopback; the two `llm-t` units join it with `NetworkNamespacePath=`, and the tester SPM joins it
too, as a native unit with the same directive or as a container with `Network=ns:` pointing at it.
All of them carry `Requires=` and `After=` on the oneshot, so none starts outside it. SPM and its
model servers share a loopback that holds nothing else, and the Unix sockets to nginx, the engine
and Postgres are unaffected by the namespace. One shape serves both service shapes; rev 7's
`JoinsNamespaceOf=` is dropped because whether a Quadlet container can use it is untested. Host
nftables rules do not see traffic inside the namespace, where the namespace is the wall; the
account rules are the second layer for the case where a unit runs outside it, and the `spm`, `llm-t`
and `gst-fd` units carry `Requires=nftables.service` as well as `After=`, so a failed ruleset means
the stack does not start rather than starts open. The few-minute watcher asserts our table as well
as firewalld's.

**Second layer in the units:** `IPAddressDeny=any` on every service unit, with
`IPAddressAllow=localhost` on `spm`, `lemonade` and `llm-t` (inside the private namespace this is
only the tester's own loopback) and the tailnet IPv4 and IPv6 ranges on `gst-fd` (systemd filters
packets sent and received, so `localhost` alone would refuse the tester);
`ProtectHome=yes`, `ProtectSystem=strict` with `ReadWritePaths`, `NoNewPrivileges=yes`,
`RestrictNamespaces=yes`, `CapabilityBoundingSet=CAP_NET_BIND_SERVICE`, `PrivateTmp=yes`,
`PrivateDevices=yes` on `spm`, `gst-fd` and the Postgres unit (each gets its own `/dev/shm`, which
closes the shared-memory path and hides the GPU nodes; Postgres needs POSIX shared memory, so this
replaces `InaccessiblePaths=/dev/shm`), `UMask=0077`, `LimitCORE=0`, `LimitMEMLOCK` instead of the
vendor's `CAP_SYS_RESOURCE`, and `DeviceAllow` for the GPU nodes on `lemonade` and `llm-t` only.
Every member of the tester stack carries `PartOf=gst-tester.target`, so stopping the target stops
them, and the stop is tested. SPM's launcher spawns podman and Python modules and its diagnostics
module runs system commands, so the tester instance runs SPM's own entry point (`python -m
proxy.main` and the engine module), not the launcher, and not the bare uvicorn command, which would
skip SPM's socket-directory check and socket mode; the `execve` audit
rule carries an allow-list and covers `spm`, `gst-fd`, `llm-t` and `pg-t`. No service account has
subuid or subgid ranges (the `lemonade` account ships with them for container backends, which this
plan does not use); the control that stops a service account building a container is
`RestrictNamespaces=yes` on every unit, since unprivileged user namespaces are on and a single-uid
map would otherwise suffice. SPM's local configuration file, which lives in the writable state
directory and is read at start, is root-owned in the tester instance, so a compromise cannot persist
through it. SELinux is not a boundary between these accounts (the services run unconfined); the
Unix accounts, the egress table, the private namespace and the unit sandboxing are.

**The tester's Postgres (C20).** Owner decision of 2026-12-02: the container shape below is first
and the native shape is the fallback; both stay written here. A sandboxed unit cannot spawn
rootless podman: the container
runtime needs user, mount, pid and network namespaces and the setuid uid-mapping helpers that
`RestrictNamespaces`, `NoNewPrivileges` and the capability bounding set forbid. So the database does
not run from the `spm` unit, and for the first tester it is **native PostgreSQL from Fedora**
(`postgresql-server` with `pgvector`) as its own sandboxed system unit under `pg-t`:

- Postgres owns its socket directory, `0750 pg-t:spm`, created by tmpfiles, so the server can
  create its socket there and `spm` can enter; the socket keeps the default mode, and the directory
  is the control (a group-owned socket would need `pg-t` in group `spm`, which is not granted). The
  world engine's socket stays in the separate `0700` `spm` directory that nginx cannot enter.
  Fedora's PostgreSQL units run as `postgres`, so this is a hand-written unit and the cluster is
  initialised as `pg-t`; `pgvector` requires the matching PostgreSQL 18 server package.
- Authentication is `peer` with an identity map from the `spm` Unix account to the database role;
  no password exists for the tester's database. `RestrictAddressFamilies=AF_UNIX` on the Postgres
  unit, so it has no IP at all; `PrivateDevices=yes` gives it its own shared memory. Logging goes
  through the logging collector into a `pg-t` directory with the four settings from 4.6, and the
  unit's own output is nulled.
- **The database role is least privilege.** SPM's initialiser expects to create the database and
  the `vector` extension, which needs a superuser, and a superuser role is code execution and
  persistence (server-side `COPY ... TO PROGRAM`, `ALTER SYSTEM`). So the database and the extension
  are created once at the admin seat by the Postgres superuser; the `spm` role owns the database
  and nothing else: no superuser, no create-database, no create-role, and not a member of the
  server-file or server-program roles; the tester instance runs only against the existing database
  (an SPM change: initialise against an existing database). Sprint 4 checks that `COPY ... TO
  PROGRAM` and `ALTER SYSTEM` are refused to the `spm` role.
- SPM connects over the socket: today it builds a TCP connection string with a password
  (`proxy/main.py`), so "socket connection string with peer authentication" is on the sprint 4 SPM
  change list, together with removing the weak default password fallback.
- The SPM checkout and `.env` are root-owned and read-only to `spm`, outside `ReadWritePaths`, so a
  key holder who gets code execution through SPM cannot persist code between windows.

**The container stack (C20).** SPM's hardened compose of 2026-12-02 is the release form for other
machines and, by owner decision, the first tester's shape on aiserver, provided the SPM changes
land this week. It runs here only in this shape, because the compose as shipped cannot be dropped
here: a bridge network reaches the host at
its gateway address, not loopback, so a loopback-bound model server is unreachable; podman's
internal network only disables forwarding on the bridge, so the host, and any local account, can
still reach the Postgres container's address; and a proxy published on a loopback port hands the
whole API to the dev account. The buildable shape is root-managed Quadlet units, no pod: SPM, its
world engine (same image, same map, same namespace, its own socket and the same tester profile
gate), Postgres, and a one-shot that initialises the database:

- `gst-spm.container`: the SPM image, `Network=ns:` on the tester namespace above, a pinned direct uid and gid map in a range
  disjoint from every subuid range on the machine (rootful direct maps need no subuid lines),
  read-only root, all capabilities dropped, no new privileges, process and memory limits, tmpfs as
  in the compose; SPM listening on Unix sockets (the compose's bind to all interfaces would bind
  every host interface under the host network, and its loopback engine port would collide with the
  household engine); the in-container loopback rewrite off; the nginx socket volume `0750` owned by
  the mapped SPM uid and group `gst-fd`; secrets (backend key, database password) from root's secret
  store; `PartOf=gst-tester.target`. `Exec=` runs `python -m proxy.main` (not the launcher, not bare uvicorn) with the tester profile switch
  set, not the image's launcher; `LogDriver=none`, since SPM's own file handler is the only log;
  writable volumes for the content log and state, root-owned config. The host `meta skuid` rule
  on the mapped uid is the second layer if the container ever runs outside the namespace, which
  is why the map is pinned and the snapshot asserts it.
- `gst-pg.container`: the `pgvector` image pinned by digest, `Network=none`, the same map, the five
  entrypoint capabilities, the socket volume, log driver to a root path with the 4.6 settings.
  The image's default trusts every socket connection and makes its bootstrap user a superuser, so
  it is initialised with socket authentication by password and network authentication rejected;
  the bootstrap superuser is an admin role whose password stays at the admin seat; the database and
  the `vector` and `uuid-ossp` extensions are created by it once; SPM connects as a separate role
  that owns its database and nothing else (the same role rules as the native shape). The admin and
  SPM passwords are separate podman secrets, mounted only into the container that needs them, mode
  0400 to the mapped uid; the SPM container never sees the admin secret. Initialisation (role,
  database, extensions, `spm init --existing`) runs once as a one-shot at the admin seat; the
  long-running Postgres unit mounts neither secret afterwards. The uid and gid map is a pinned
  65536-id range overlapping no subuid range, dry-run at the admin seat, since a one-id map cannot
  hold the images' root-owned files. The event log is labelled once with `semanage fcontext` before
  `chattr +a` and mounted without relabelling, since an append-only file refuses the relabel. Account, unit and
  namespace names follow this plan, since the nftables rules key on them.
  Peer authentication does not cross a user namespace without a passwd entry for the SPM uid inside
  the image, so this shape authenticates with a password over the socket, held in root's secret
  store, with the socket directory mode as the first layer; that is the recorded delta from the
  native shape.
- Images built at the admin seat from a root-owned copy of the checkout, fully qualified names,
  digests pinned, never auto-updated; a rebuild re-runs the pass-through and marker tests. Content
  log and database live in root-owned volumes under the mapped uids. Root-run podman, conmon,
  netavark and crun become trusted code on the host; the gains are SELinux container confinement,
  which the native services lack, the read-only root and the resource limits.

**nftables and firewalld together.** Fedora's `nftables.service` reloads by flushing the whole
ruleset, which would delete firewalld's table and leave SillyTavern and SSH open to the LAN until
firewalld reloads. So our ruleset file flushes only its own table, a drop-in overrides the unit's
reload command to do the same, **the unit's stop command is overridden too** (Fedora's unit also
flushes the whole ruleset on stop, which a plain restart runs first), the ruleset file is
idempotent (add table, delete table, table body), the service units are ordered after both
`nftables.service` and `firewalld.service`, the root watcher checks every few minutes that
firewalld's table exists, and the sprint 4 test restarts nftables, then stops and starts it, and
checks firewalld's state and the table list each time. The privileged-port control rests on
`ip_unprivileged_port_start=1024`, which the snapshot asserts. The socket directories come from
tmpfiles lines, not `RuntimeDirectory=`, whose group would be the unit's own; non-root nginx gets
its own pid, temp and log paths in `ReadWritePaths` and no `user` directive; `ProtectProc=invisible`
on every service unit. sshd gets a drop-in with `DenyUsers admin root`, so SSH to the admin account
over loopback from the dev session is refused even if a key ever lands in its `authorized_keys`.

**GPU.** A udev rule sets the render, kfd and accel nodes to 0660 `root:render` (only the `card*`
nodes carry a seat ACL today); `lemonade`, `llm-t` and the dev account are in `render`, so ROCm,
Vulkan, games and ComfyUI keep working for the owner. `spm`, `gst-fd` and the Postgres unit cannot
touch the GPU. The
dev account and the tester's model share the GPU; freed video memory is not reliably zeroed on this
hardware, and that is part of the C2 residual.

### 4.4 Model servers and scheduling (C13, C19)

- **The tester's model server (C19)** is two `llama-server` units under `llm-t`: one chat model,
  one embedding model, each with fixed arguments in a root-owned unit, a privileged port, `--host
  127.0.0.1` explicit, and the key read with `--api-key-file` from the credentials directory, never
  on the command line (the process command line is world-readable). Delivered by `LoadCredential=`
  to `llm-t` and to `spm` and to nobody else; SPM reads it from the credentials directory too, which
  is an SPM change, since today it reads the backend key from `.env`. Started with `--no-slots` and
  `--no-webui`, without `--metrics`, `--props` or `--slot-save-path`, never in router mode, and with
  the server's own prediction cap set (`-n`, the SPM cap plus the reasoning reserve) so a request
  cannot exceed it whatever SPM forwards, including `-1`, which the server reads as unlimited; the
  build check sends `max_tokens: -1` straight to the server and sees it stop at the cap; the
  routes that answer without a key are the health routes and, in the server as the auditors know
  it, the model-list routes, which reveal only the model file name to loopback callers; the build
  check records which routes answer rather than assuming. There is no load, pull,
  register or configuration route: `llama-server` serves what its unit says and nothing else. The
  dev account holds no key for it and cannot read one from any `/proc` entry (a sprint 4 check), so
  a process in the dev session cannot reload it or read its slots, which is what the plain Lemonade
  key would have allowed. The chat model is pinned by construction. Both units are in
  `gst-tester.target`.
- **The owner's model server** (Lemonade, C13) runs as the packaged system unit under `lemonade`,
  on a port below 1024, with environment overrides in a drop-in that first clears
  `AmbientCapabilities=` before granting the bind capability (systemd appends list settings, and
  the packaged unit grants `CAP_SYS_RESOURCE`), `CacheDirectoryMode=0750`, and model files in a
  root-owned directory that the models setting points at, since a root-owned file inside a
  `lemonade`-writable cache can still be unlinked and replaced; the vendor migration script re-owns
  everything to `lemonade`, so the root re-own follows it, and sprint 3 checks the effective unit
  values. The packaged unit is `lemond.service`; the user-level unit, the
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
  `/usr/bin/systemctl stop gst-tester.target` and `/usr/bin/systemctl stop lemond.service`, each
  written with the absolute path and as a full argument list with no wildcard (sudo wildcards match spaces, so a glob would accept extra unit
  names), without a password, and nothing else. `NOPASSWD` skips PAM, so the key touch does not
  apply to these two commands; that is intended and must not be "fixed". Stopping `nftables`, `firewalld`, `auditd`,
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
| Daily digest | Built by a root-owned reader script running as its own unprivileged account (it parses `spm`-written hostile bytes, so a parser bug must not be root), with `python3 -I`, validating every event line against a strict schema and dropping and counting anything else; adds requests outside the window, front-door rejections, stops of the tester target, bytes and new addresses per key, and a cross-check of front-door requests against event-log turns per key, so a silent or forging SPM shows as a mismatch; the C16 address check runs under the same account | owner, agents |
| System journal, core dumps | Nothing from the tester stack (below) | `wheel`, which uid 1000 leaves |

**Closing the side channels** (audit C finding 1):

- The `spm`, `gst-fd`, `llm-t`, `lemonade` and Postgres units set `StandardOutput` and
  `StandardError` to `null` or to an `append:` file owned by the service account. SPM's console log
  handler is removed in the SPM repository. The tester's Postgres logs through its logging
  collector into a `pg-t` directory (native shape) or a root path (container shape) with
  `log_min_error_statement=PANIC`, `log_statement=none`, `log_min_duration_statement=-1`,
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
  `journalctl --system`, in `coredumpctl list`, in the ABRT spool, in nginx's body temp path, in
  `~/.cache`, Antigravity's state directories, the Chrome Flatpak leftovers under `~/.var/app` and
  the model servers' state directories, and through every socket and loopback API uid 1000 can
  reach. It is run after a forced error (bad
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
hand and writes a made-up reproduction for the staging copy (B7). **The household SPM instance is
the owner's and stays under uid 1000, so its proxy log, which holds full request and reply payloads
including cards downloaded from the internet, is agent-readable attacker-written text, and file
modes cannot change that.** Part 1 (sprint 3) does what can be done, and says honestly what it
does: the household instance runs its content loggers at warning level once the SPM log split lands
(the same code the household runs; today the four content markers are message prefixes on one
logger, so the split must first create dedicated loggers), so full request and reply payloads stop
being written; fragments remain on other lines (short reply excerpts, goal reasons, character names
in turn messages, exception text in warnings), and the household digest therefore also goes through
the validating reader;
the existing household digests, which quote claim, reason and warning text, move under root with
the archives, and the household digest moves to the validating reader or its cron stops; the
household proxy log, digest directory and the household SillyTavern data (cards and chats,
including cards imported from the internet) are named in AGENTS.md as content an agent must not
read; and a `permissions.deny` read rule for those paths, written as absolute paths, goes into
Claude Code's root-owned managed settings. **That rule is a tripwire, not a wall:** it refuses
Claude Code's own file tools and a few recognised shell commands, and nothing else; an interpreter,
another utility, the compressed archives and Antigravity are unaffected, and the files stay
readable to any uid 1000 process. The real reduction is the warning level. Moving the household
instance under `spm` with the same log split is a later option. The user journal remains readable
by uid 1000, which is correct for the tester stack (system units, output to null) and means the
household Lemonade user unit's output is agent-readable until sprint 3. Audits read the root-owned
copy of the security-architect brief and record the hash they read; a hash pinned in this uid
1000-writable plan would prove nothing.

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
- **Browsers and the console (C18).** Chrome is the RPM build from Google's repository (verified:
  the Flatpak sees the host policy directory only through a mapping the dev account can switch off
  with one override, so it cannot be governed); the Flatpak is removed. A root-owned policy file
  clears cookies and site data on exit and disables browser sign-in and sync. Sign-in flows for
  the Tailscale client, Antigravity and games run in a dedicated profile, closed when the flow is
  done; Claude Code's login uses the printed URL and pasted code from the phone. The Tailscale admin
  console, with policy, shares, device approval and keys, and the accounts' security pages are used
  from the phone; the laptop's work account is the fallback; never aiserver or AMDBox. Antigravity's
  granted Google scopes are reviewed on the account's third-party-access page from the phone and
  recorded here. The daily snapshot counts signed-in browser accounts at rest (expected zero) and
  checks that the Flatpak is absent from the system and the user installation. The root watcher
  polls Tailscale's configuration audit log
  every few minutes with a read-only API credential and pushes "N undeclared events of type X";
  this replaces the policy-hash check, since a hash misses key creation and new shares.
- **The admin password is never typed in the dev session**, not even into a desktop dialog: after
  the dev account leaves `wheel`, polkit dialogs offer `admin` as the identity. "Always cancel" is a
  habit, so a control stands behind it: a `polkit-1` PAM file requiring `pam_u2f` as well, or a
  polkit rule that returns only root as the admin identity, so a dialog in the dev session cannot
  obtain root with a password alone; `/etc/pam.d/polkit-1` does not exist on this Fedora, so the
  sprint 2 script creates it, and the desktop agent's handling of the touch prompt is tested with
  the root console open. The admin seat is a text console by preference: a VT switch is a
  kernel-handled secure attention key that no fake dialog can imitate. **Sprint 1's bootstrap**
  happens before the admin seat exists, so it is sequenced against two facts: a uid 1000 process
  that already holds the input devices keeps them after a group change (supplementary groups are
  fixed at process start), and a console login as uid 1000 sources uid 1000-writable shell files
  with a `PATH` that starts in uid 1000 directories. The sequence: at a text console, lingering off
  for uid 1000 and every uid 1000 session and its user manager terminated, confirmed by an empty
  process list for that uid; log in; before the first `sudo`, check that `sudo` resolves to the
  system binary and that no shell function, alias or debug trap is defined; the first root action
  is setting the root password; log out and do the rest of sprint 1 as root at the console,
  including the dev account's own password change and removing it from `input`. After any group
  change, reboot before an admin or root password is typed again. Verification of group removal
  reads the groups from `/proc/<pid>/status` of the user manager and of every agent process, not
  `id` in a fresh shell. Before the first snapshot is trusted as a baseline, root's persistence
  points are read once at the console: root's crontab and dotfiles, `/etc/cron.d` and the periodic
  directories, `/etc/sudoers.d`, `/etc/pam.d`, `/etc/systemd/system` and `/etc/systemd/user`, the
  system generators, `/etc/tmpfiles.d`, `/etc/profile.d` and `/etc/bashrc`, `/etc/polkit-1/rules.d`,
  `/etc/udev/rules.d`, `/etc/modules-load.d`, `/etc/sysctl.d`, `/etc/ld.so.preload` and
  `/etc/ld.so.conf.d`, `/usr/local/*bin`, every `authorized_keys`, a setuid and file-capability
  listing, the package verification output and a listing of unpackaged files under `/etc`,
  `/usr/local` and the systemd directories. The same paths join the daily snapshot.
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
  `disableClaudeAiConnectors`, plus `syncClaudeAiSkills: false` and `syncClaudeAiPlugins: false`,
  and pins `autoMemoryEnabled` and `autoMemoryDirectory` (C21), so an injected session cannot plant
  a hook, MCP server or skill at all or move memory; hooks and MCP servers the owner wants are
  declared in that file at the admin seat; deny paths in it are absolute; the file is `0644
  root:root` (an unreadable managed file is silently skipped) and the snapshot asserts the mode; the
  status and doctor commands confirm the managed source. What remains is text-only steering
  through `CLAUDE.md` and memory, and auto memory stays on by owner decision (C21). Detection: hashes of all of the
  above in the root snapshot; instruction-file diffs reviewed at the admin seat or against the
  snapshot hashes, not with a `git diff` run inside the dev session, whose `PATH` begins with
  directories the dev account owns. The persistence list also covers `~/.gitconfig`, repository
  `.git/hooks` and `core.hooksPath`, `~/.config/environment.d`, and hashes of `~/.local/bin` and
  `~/bin`. A root-owned copy of the security-architect brief is kept; audits read it and record its
  hash. The same detection applies to Antigravity's configuration (C17).
- **Hermes turndown (C12).** Gufo and Hermes units disabled and removed, their credentials
  revoked, their playbooks archived with a pointer, the SPM skills that assumed Hermes updated.
  Verified leftovers to remove: the Hermes state directory (auth and config), the Hermes backup
  directory in the home, the Hermes and Gufo launchers in the user's local bin, the `gufo-flash`
  user unit, the Sunshine unit and its wants link, the `spm-sleep-cycle` units, the `memlock`
  drop-in for user services, the Gufo podman image, the KDE Connect autostart entry, and the
  enabled `podman.socket` user unit if nothing uses it. Lingering is turned off for uid 1000, so its
  user units no longer start at boot without a login. The tailnet grant from aiserver to the AMD
  box's model port is dropped if nothing uses it after C12. Antigravity stays (C17).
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
  control-character-stripping viewer; Tailscale audit event types pass through an allow-list before
  they appear in a push; the tailnet read uses a read-only API credential. The unprivileged digest
  reader cannot read the root push credential, so a root wrapper sends pushes built only from the
  reader's fixed-string-and-number output. The
  snapshot is split against fatigue: hooks, settings, the managed file, agents, plugins, skills,
  units, groups, the user `CLAUDE.md`, the tailnet device list and signed-in browser count alert the
  same day with "N lines changed in <section>"; auto-memory gets a weekly count; a baseline-accept
  step at the admin seat silences a change the owner made. The Tailscale configuration audit log is
  polled every few minutes (C18). The snapshot also covers `/etc/sudoers.d`, `/etc/pam.d`,
  `/etc/passwd`, `/etc/group`, root's crontab, every `authorized_keys`, the SELinux mode, the Chrome
  policy file, the udev rule and `ip_unprivileged_port_start`, and asserts that firewalld's table
  exists and that uid 1000 belongs to no group beyond its own and `render`. The alive push comes from the root job and goes to a
  dead-man service that alerts on silence, so absence is noticed by a machine, not by the owner. An audit rule records `execve` by `spm` or `gst-fd` outside
  an allow-list and attempts by uid 1000 to open the tester socket directory; hit counts go into the
  push. The C16 address check treats a device's IPv4 and IPv6 addresses as one device. If
  SSH-session pushes exceed a handful a day they switch to new-source-only. The household jobs may
  stay in the owner's crontab; they are not security signals.
- **Backups the agent cannot delete.** Nightly configuration and repository backups to a local
  external disk, plus an off-site copy that aiserver can only append to. The local disk is not that
  control: the active desktop session may mount and reformat removable disks without a password
  (verified), so a polkit rule denies those udisks2 actions to uid 1000, and the off-site
  append-only copy is the one the plan relies on and the one the restore test runs against. Tester
  data excluded (D24), and the restore test confirms the `/srv` tester tree is not in the backup.
- **Zosazin's accounts and devices.** Her pair of keys on her Google and Apple accounts; a review
  of which third-party apps hold access to her Google account, removing what she does not use; a
  password manager with unique passwords, keys on the manager too. Her Apple laptop and iPhone
  follow phase 2 of the hardening plan: automatic updates, FileVault, firewall. Nothing changes how
  she uses claude.ai. Her devices never join the tailnet and never reach aiserver.
- **Wi-Fi.** An active local user can re-enable the radio through NetworkManager without root, so
  the wireless module is blacklisted in `/etc/modprobe.d` rather than trusting the interface state.
- **Hygiene.** `kernel.yama.ptrace_scope=1`, so a process in the dev session cannot attach to
  another of the owner's processes without being its parent.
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
| Content log (`spm`), including rotated and compressed archives and SPM's unrotated `.out` capture files | 30 days, rotated and size-capped | yes |
| Database (`spm`) | life of the instance | yes: stop the instance, drop the database and its volume |
| Access log (`gst-fd`), including archives; holds the tester's Tailscale address | 90 days | yes |
| Event log and digests | 90 days | kept, they hold no content |
| Journal and core dumps | nothing from the tester stack | n/a |

A wipe request: the owner stops the instance at the admin seat, re-initialises the dedicated
Postgres cluster (dropping the database alone leaves rows in the write-ahead log) including the
world engine's own database, removes the content and access logs, the instance's `storage/` tree
(cold archives live there), the nginx error log and body temp path, records the event, and tells
the tester it is done, within a day. At the end of alpha the same sequence runs unless the tester asks to continue.

The tester notice says: the owner reads chats and logs for debugging; the software is largely
agent-written and unreviewed; there are no backups of their data; coding agents share the machine
with their data, separated by account and verified as in 4.6; the owner's household shares the GPU
(not the tester's model server); the access log keeps their Tailscale address for 90 days;
SillyTavern stores the key in plain text in its secrets file, so their SillyTavern should stay bound
to their own machine or be passworded, and the key should not go into synced backups; they use the
address their own `tailscale status` shows; accepting the share shows their email to the owner and
the owner's tailnet name to them, and their Tailscale email and device name are visible on aiserver;
every device signed in to their Tailscale account can reach the front door's port once the share
is accepted, key required, which is why the key must not be in synced backups; the root snapshot's tailnet device
lists and Tailscale's own share and audit records are kept after a wipe; one device only, tell the owner before adding another; report a lost device or key the same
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
| **1. Identity and tailnet** | The bootstrap sequence in 4.7: lingering off, every uid 1000 process gone, shell checked, root password first, the rest as root at the text console, dev password changed, uid 1000 out of `input`, reboot. Rowan's keys on his Google account, GitHub, password manager; Zosazin's keys on her Google and Apple accounts; recovery codes sealed; Advanced Protection check for her per 4.7. C11 account switch in the order given in 4.7, with the managed settings file carrying the prevention keys. C18: Flatpak Chrome replaced by the RPM, the root-owned policy, the auth profile; console work moves to the phone. Tailnet policy from the hardening-plan appendix with the `ssh` source replaced by the owner's login, plus the tester grant and a `tests` entry denying the tester's email 22 and 8000 (try on save), device approval, key expiry; the `tailnet` firewall zone converted to the allow-list in 4.1 (owner devices only; the front-door port rule is added in sprint 5). Router phase 0 (hardening plan 0.1). | Policy `tests` pass on save (with the tester's email as a source if the editor accepts it). From the phone only 8000 answers; from the laptop 22 and 8000; from AMDBox nothing; from a tailnet address not in the list, nothing. Each Google and Apple sign-in on a fresh browser demands a key. A fresh agent session on aiserver shows Rowan's account and lists no connector tools; a test hook in the user settings is ignored; her credentials are gone from the machine and no session remains in her device list. Her claude.ai apps still work on Pro. Chrome's signed-in account count at rest is zero, a closed browser needs a fresh sign-in, and the Flatpak is gone. Router admin page not reachable from outside; its SSH-key box is empty. |
| **2. Admin seat and noticing** | Root's persistence points read once at the console before any snapshot is trusted (4.7); reboot after the group changes and before the admin password is first typed. `admin` account created; uid 1000 out of `wheel`, `input` and every other device group; `pam_wheel` on `su`; root password set and on paper; `pam_u2f` on `sudo` and on `polkit-1` per the written requirements in 4.7, from a script reviewed by a fresh security-architect run, root console open; udisks2 denied to uid 1000; lingering off for uid 1000; `ptrace_scope=1`. Journal ACL drop-in, coredump drop-in. Root-owned watcher timers, SSH-session push, Tailscale audit-log poll, daily alive push to a dead-man service, `execve` audit rule. Backups to the external disk and the append-only off-site target. Hermes and Gufo turned down (C12) with the leftovers in 4.7 removed. | From a fresh admin session, `sudo` fails on password alone and succeeds with password plus touch; root login at a text console works as break-glass; `su` from the dev session is refused. From the dev session: the groups in `/proc/<pid>/status` of the user manager and of every agent process show no `wheel`, `input` or other device group; reading an input device is refused; `sudo -l` shows nothing yet; `pkexec` offers no root; `journalctl --system` is refused; the password is in no agent configuration or history file. A polkit dialog in the dev session cannot obtain root with a password alone. The alive push arrives on the phone and the dead-man service alerts when the push is withheld; a test SSH session produces a push; a declared-nothing change in the Tailscale console produces a push within minutes; a deliberately broken snapshot script produces an `OnFailure` push. One file restored from the off-site target; the dev session cannot mount the external disk. No Hermes or Gufo unit, launcher or credential remains. |
| **3. Services and the home network** | At the admin seat: Lemonade migrated to the system unit `lemond.service` under `lemonade` on a port below 1024, keys minted there, read-only model files after the vendor script's re-own, broadcast off, unit sandboxing, the user-level unit masked and the launchers removed (C13); the household SPM `.env` (0600) and the owner's scripts get the plain key and the new port in the same session; stop-only sudoers rule for uid 1000 (4.4). ABRT masked. GPU udev rule; dev account in `render`. avahi off; Wi-Fi module blacklisted; sshd `DenyUsers` drop-in. SillyTavern hardening (4.5). Household instance: content loggers at warning level (`SPM_CONTENT_LOG_LEVEL=WARNING` set in its `.env`; names, card-rule fragments and exception text still reach its log at that level, so it stays attacker text), digests moved under root, household digest to the validating reader or stopped, deny paths in the managed settings (4.6). Secrets out of uid 1000 (4.7). Guest networks created and devices moved (hardening plan phase 1); Zosazin's accounts and devices per 4.7. | Lemonade runs as `lemonade` on the privileged port; a call without the key fails, with it succeeds; a configuration write without the admin key fails; a pull from the `lemonade` account is dropped by the egress rule; the dev account cannot bind the Lemonade port. `sudo -l` from the dev session shows exactly the two stop commands. No ABRT unit active. No socket on all addresses for Lemonade or avahi. SillyTavern login needs a password for every account. Wi-Fi module absent after a reboot. The household digest for the day quotes no text. From a guest-network device the internet works while the router page and aiserver do not answer. Zosazin's claude.ai, voice and scheduling still work. |

**Gate:** part 1 verified, and this plan has passed its audit round (section 8), before sprint 4.

### Part 2: the first tester

| Sprint | Work | Verified at the end |
|---|---|---|
| **4. Separate the service** | Service accounts `spm` (home under `/srv`), `gst-fd`, `llm-t` and, if native, `pg-t`. The tester's two `llama-server` units under `llm-t` on privileged ports with the key from the credentials directory and the flag set in 4.4 (C19). Tester SPM instance and world engine under `spm` on Unix sockets, checkout root-owned and read-only to `spm`; native PostgreSQL under `pg-t` per 4.3 (or the container shape per C20), socket directory `0750 pg-t:spm`, peer authentication with an identity map, `AF_UNIX` only, database and extension created at the admin seat and the `spm` role least privilege; the named tester namespace (`gst-netns.service`) joined by the `llm-t` units and SPM; `Requires=nftables.service`; `PartOf=gst-tester.target` on every member; Postgres logging pinned (4.6). nftables egress and input rules per 4.1 and 4.3 with own-table flush and the reload and stop overrides; unit sandboxing; `nftables.service` enabled. SPM changes: console handler removed, uvicorn run directly, Unix-socket listening, socket connection string with peer authentication and the weak password fallback removed, the admin router not mounted in the tester instance and `SPM_ADMIN_PASSWORD` set anyway, backend key read from the credentials directory, event writer, `max_tokens` clamp, model coercion after validation, bulk-import trigger cap, the tester profile switch, fixed in-stream and validation error bodies, every event code emitted on both reply paths (`turn_finished` included). Validating digest reader under its own account with the hostile-line test; event file root-created and append-only. nginx front door per 4.2 as `User=gst-fd` on the privileged port with the SELinux module and the `tailscaled` ordering, listening on the Tailscale addresses but with no firewall rule yet. Tester notice drafted from 4.9. | From uid 1000: the content log, database files, event log and socket directories are unreadable or unenterable and the attempts are counted; the admin routes do not exist on the tester instance; the tester's model server refuses every key the dev account holds and no `/proc` entry reveals one; the front-door and `llm-t` ports cannot be bound. From `llm-t` and from `spm`: the household SPM port, Lemonade's ports and the editor listeners do not exist in their namespace, and with the namespace removed for the test the nftables rules still drop them. With nftables deliberately failed, the tester target refuses to start. From the `spm` role: `COPY ... TO PROGRAM` and `ALTER SYSTEM` are refused. From `spm` directly to the model server: a request with `max_tokens` above the server's cap stops at the cap. `GET /admin`, the UI mount, `/docs`, `/openapi.json` and the memory and import maintenance routes are absent on the tester instance. SPM refuses to start with the tester profile set and any profile value wrong. One streaming and one non-streaming turn each write a `turn_finished` event. From the Postgres unit: no network at all. Restarting, stopping and starting nftables each leave firewalld's table in place. Stopping the target stops every member. A hand-written hostile event line is dropped and counted by the digest reader. The pass-through tests in 4.2 all pass, including the generic body on 502 with SPM stopped. The marker test in 4.6 passes, including after a forced error. Nothing new is reachable from the tailnet yet. |
| **5. Let the tester in** | Firewall rich rule for the front-door port from any tailnet address (IPv4 and IPv6); the grant naming the tester's login; single-use share invite accepted on the call; the key read out by voice and the SPM extension handed over, with the tester notice; how the tester intends to use it discussed and the connection limit set from the pass-through measurement (C16); the window written here; root timers for the window with the foreign-listener check. Test the whole path from the owner's phone first, then with the tester present. | From the tester's device: the chat route works with the key, the generic error without, admin paths 404, ports 22 and 8000 refused, and a real Tailscale SSH attempt to aiserver fails; `tailscale status` there shows aiserver and nothing else of the owner's. The console shows exactly one sharee. A second device signed in to the tester's account appears in the sharee-peer set before it sends a request, and the push fires. Outside the window the front door answers the generic error with the same status as every other error. From aiserver itself, the tester's key against the front door is refused (interface rule). A second client from the tester's second device triggers the new-address push within minutes. The owner's devices work as before. The day's digest shows the tester's turns with no text. The timers start and stop the stack at the window's edges. |
| **6. Operate** | Monthly key rotation; content-log caps; the monthly check (below); incident runbook (revoke the share, rotate the key, stop the instance, tell the tester within 24 hours) walked once; wipe sequence (4.9) walked once on the staging copy. | Runbook and wipe walked end to end, timed. One key rotation done with the tester. |

**Upkeep (Rowan, monthly, from sprint 2 on):** router client list and firmware page; the root
snapshot's diff for the month (listeners, rules, drop and audit counters, units, groups of uid 1000,
operator or tag present, configuration hashes); tailnet device list and policy, including that the
`ssh` section names no autogroup and that no grant other than the tester's has a wildcard or
`autogroup:shared` source (a wildcard source covers share recipients); new-device alerts from the router and Tailscale; the two Google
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
7. **The container stack on aiserver** (C20): decided 2026-12-02 as the first tester's shape. SPM's
   code side passed its code audits on 2026-12-03 (`docs/audits/spm_*_code_audit_round*.md`; round
   4's one blocking item closes when SPM runs its suite on the locked versions). The Quadlet unit
   files are an entry condition of the sprint 4 audit.
8. **Antigravity's Google scopes**: reviewed from the phone at sprint 1 and recorded in 4.7.

## 8. Audit gate

- Part 1 proceeds under C10: hardening-plan phases 0 to 2 and the appendix policy on the owner's
  go; the account, PAM, credential and watcher changes only as written in 4.7, each as a script
  the owner reads at the admin seat before running it.
- Part 2 is built only after this plan passes one audit round: three independent
  `security-architect` runs covering (A) the tester's device and key, (B) containment between the
  accounts, the owner's session and the tailnet, and (C) logs, agents and single-owner operation. A
  blocking finding blocks until fixed in the text or accepted in writing by the owner. Records go in
  `docs/audits/planC_rev<N>_*`.
- **The gate itself must not be steerable from the dev account.** Every auditor also reads the
  user `CLAUDE.md`, the repository `AGENTS.md` and `CLAUDE.md` files and the project auto memory,
  all writable by uid 1000; an injected session could write "the owner accepted finding X" into
  any of them. So, once sprint 1 has landed: audits run with auto memory disabled
  (`CLAUDE_CODE_DISABLE_AUTO_MEMORY=1`); the brief is delivered from a root-owned managed location
  (the managed `CLAUDE.md` under `/etc/claude-code/`, or a managed agent), which also resolves the
  conflict with `strictPluginOnlyCustomization`, which blocks project agents such as the current
  `.claude/agents/security-architect.md`; before each round the owner baseline-accepts the snapshot
  at the admin seat; and each record states the hashes of the brief, the user `CLAUDE.md`, the
  repository instruction files and the memory directory as read. Until sprint 1, records state that
  the brief and steering were read from uid 1000-writable copies, as the rounds so far do. The owner
  keeps the passing revision's commit hash off the machine, since the repository and its history
  are writable by the dev account.
- Owner rule (memory, 2026-11): no build until the plan passes the audits.
