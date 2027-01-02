# Nobility: the management cells

Nobility is the castle's management layer (the platform): small, deterministic cells that look after
the castle services in [`castle/`](../castle/README.md) without being part of them. Today that is three
cells: the watcher and the steward, and the Proving Ground (below). They look after AMDServer from aiserver: first on today's
box, then, regrown from this repo, on the rebuilt one. Each is built in its **own chat** (owner,
2026-12-29) from its hand-off: [watcher/HANDOFF.md](watcher/HANDOFF.md) and
[steward/HANDOFF.md](steward/HANDOFF.md). Every cell chat reads this file first.

**Proving Ground** (owner, 2026-12-30): a third cell, on aiserver only. It runs a disposable Fedora VM,
fenced off from the tailnet and LAN, where AMDServer deploys and the rebuild are rehearsed as root before
they touch the real box. Hand-off: [proving_ground/HANDOFF.md](proving_ground/HANDOFF.md).

*Moved 2026-12-30 (owner): this folder was `cells/`. Paths in older audit records still say `cells/`.*

## When: on today's AMDServer, before the wipe (owner, 2026-12-29)

The cells start running on the **current** AMDServer, not at go-live. This is the discovery and evolution
phase of the build plan:
- grow the cell lines on the live box;
- learn what the environment really does;
- write it down until the DNA is complete.

At 9a the box is wiped and **regrown from the repo alone**, so:
- **The repo is the source, never the box.** Every file a cell puts on AMDServer or aiserver comes from a
  reviewed file in this repo, and goes into E8 H4's recipe (the rebuild scripts). Nothing is fixed by hand
  on the box without the same change landing in the repo the same day.
- **Discovery is recorded as DNA.** What the cell meets on the live box goes into its spec as a dated
  "Found on the live box" note:
  - a sensor that isn't where H2 assumed;
  - a counter that moves at idle;
  - a unit whose state words differ;
  - a threshold that misfires.

  The spec, code and recipe are then revised through review. A finding that changes E8, plan E or the
  seed goes to the royal chat as a proposed revision.
- **Each deployment** gets an `amdserver/AGENT.md` status entry (and its live copy) and an expression
  record.
- **The pre-wipe path is the LAN.** SSH from aiserver's LAN address only (the firewall already allows
  only that address on port 22). After 9b it moves to the tailnet (revision 0.5).
- **Known gaps until go-live, accepted for this phase.** Each spec lists them, with the go-live check
  that closes each:
  1. **No per-account walls on aiserver** (B1 step 2; revision 4, 5.2). Any aiserver account, the goldfish
     web cell included (G7), can reach every port AMDServer opens to aiserver's LAN address: SSH (22) and
     Cockpit (9090, a password login with root power, kept until 9a; E8 H3). Only the cells' keys,
     unreadable to `osmon`, keep agents out of `gsmon` and `gsstew`.
     *Closed by:* B1 step 2's checks (blocking `osmon` on all non-SSH ports including `8000` and `9090`,
     plus containers, the web cell, and `gs-cf`), the B1 steps 4–5 switch (blocking `osmon` on SSH port
     `22`), and Cockpit's removal at 9a.
  2. **Touchless keys on aiserver.** Since B1a, every route to AMDServer needs the owner's touch. The
     cells add two routes that don't:
     - `gsmon`: read only;
     - `gsstew`: the update and the listed stop and restart wrappers.

     `osmon` can't read either. But until `su` from `osmon` ends (`pam_u2f`, `gs-run`, the manifest;
     revision section 4), a hijacked `su` session that reaches root on aiserver gets those keys, and
     with them standing, touchless use of exactly those jobs. That is narrower than the admin key, but
     new.
     *Closed by:* revision section 4's switch, and the aiserver self-watch (watcher W8) to notice
     tampering.
  3. **No `gs-run` or manifest yet** (B1 steps 4–5). Code installs, key generation and baseline
     refreshes go through the root route. The owner checks each file's hash against Royalty's own
     output (the goldfish reviewers have no shell, so Royalty does the hashing), never against the
     authoring chat's summary (revision section 8, gap 2; `AGENTS.md` step 5). For a script Royalty wrote
     itself there is no second hashing party: the owner hashes the committed file or the root copy
     directly.
     The code runs from an interim root-owned path, not the export.
     *Closed by:* `gs-run`, the manifest and the export.
  4. **Closing the front door is checked over SSH only.** There is no outside check of port 8000 until
     `osmon`'s outbound deny to AMDServer:8000 is live and verified as `osmon` (B1 step 2, letting only
     `gs-watch` reach it) and the owner adds the tailnet grant (E8 H2).
     *Closed by:* the watcher's outside check.

  AMDServer serves internal testers now, so the cells' own controls (forced commands, exact wrappers, numbers only) are built as designed from
  the start: they are the DNA being tested.

## What a basic cell is

Seed section 2a (`docs/plans/drafts/nobility_seed.md`): a spec (DNA), fixed code that implements it (the
phenotype), and a hook. **At runtime a cell runs no model.** Agentic capability enters only when a
higher order (Royalty, on the owner's go) changes the phenotype: the spec and code are revised in the
cell's chat, reviewed, and deployed by the owner. This is `AGENTS.md`'s split: runtime survival is
deterministic; evolution happens off-host through reviewed diffs.

| Cell | aiserver account | AMDServer account | Does | Never |
|---|---|---|---|---|
| Watcher | `gs-watch` | `gsmon` (exists, H1): forced command, no shell, no `sudo` | Pulls numbers-only status, checks thresholds and hashes, alerts and a daily heartbeat to the phone (ntfy), writes the state file for the steward | Acts on the castle |
| Steward | `gs-steward` | `gsstew` (new): one key per job, `restrict` + forced command, each calling one exact `sudo -n` wrapper | Weekly `gs-update` on its own timer; closes the front door or stops/restarts a listed unit by fixed rules from the watcher's state file | Holds an ntfy token; takes arguments or paths from anyone |

## Which document governs

1. **Plan E admin-seat revision** (`docs/plans/drafts/11_plan_E_rev_admin_seat.md` 0.6; decided at 0.5 by
   the owner 2026-12-29: aiserver stays the admin seat, one admin account). Sections 3–8 are the cells'
   and admin-seat's authoritative requirements; section 9 is folded into Plan E rev 4, E8 rev 0.16, and
   Seed 0.10 (2027-01-01). Both cells get their own accounts even with one castle, and there is no
   `gs-noble`.
2. **E8 H2 and H3** (`docs/plans/drafts/09_plan_E8_controls_v0.1.md`, rev 0.16): the detailed monitoring
   design (H2) and the admin path (H3).
3. **Seed 0.10** (`docs/plans/drafts/nobility_seed.md`), sections 2a, 2d (cell death and containment),
   2e (watching the watcher), 2f (B1) and 4 (the weekly update's standing approval, limited self-healing).

## The interfaces between them

**1. The state file.** The watcher writes it; the steward reads it; `osmon` can't write it. Fixed words only, checked against a
schema; no arguments, no paths, no free text. The most a taken-over watcher can do through it is ask for
the front door to close or a listed unit to stop or restart, and stop the weekly update (seed 2f; stated
and accepted). A missing, stale or malformed file means **no update and no action** on the steward side.

**Who writes the contract:** the watcher chat drafts `nobility/CONTRACT_state_file.md` in its spec phase.
The steward chat reviews it in its own spec round. The owner freezes it before either cell has code that
writes or reads it. A change after that is a new contract version, reviewed by both chats.

**2. The update's marks and results on AMDServer.** These are written by `gs-update` (steward S1) and
read by the watcher's status writer (W1, W4):
- the unreviewed mark `/var/lib/gs-update/unreviewed`;
- the last run's result as a fixed word;
- "restart or reboot waiting";
- the package list. How it reaches the owner is open: steward Settle #5.

The same contract file covers them, in its own section.

**3. The owner's baseline refresh.** This is the only thing that clears the update pause. It clears
**both** marks: the one on AMDServer and the steward's record on aiserver. It also refreshes H2's
baselines. It is an owner-only path (the root route until `gs-run`), and neither cell can run it. The
watcher chat specifies it (its Settle #6); the steward chat reviews it.

Each chat reads the other's hand-off.

## Rules for the cell chats

- **Spec first, then code, each step on the owner's go.** Write `nobility/<cell>/SPEC.md`, then build in
  small increments. Review follows `AGENTS.md`, "Build-chat flow": the build chat loops with fresh
  reviewers as `AGENTS.md` step 2 routes them (`hermes-goldfish` for text and early code rounds,
  `claude-goldfish` for the final round of anything that runs as root or touches the network, SSH or
  secrets; security briefs apply `docs/reviewers/security-architect.md`) until a clean LGTM, then returns
  to the royal chat for inspection; the owner checks hashes and gives each go. Before go-live, two
  reviewers, one not Claude. Record each build with `docs/specs/templates/expression_record.md`.
- **The chat holds no credentials and never logs in to AMDServer.** Since B1a (2026-12-29) only the
  owner's Titan keys reach AMDServer, through a window the owner opens. Build chats run as `osmon`, and
  so does that window's connection socket. So **never run `ssh amdserver`** (or anything that uses
  `~/.ssh/cm/`), even when a window happens to be open: windows are for the royal chat's deployments.
- **Never read or edit `.env` files**, or other secrets files, on aiserver. Claude Code's managed
  settings enforce this for Claude only. Every other agent keeps it by this rule. Code and scripts are written into
  this repo. **AMDServer changes are deployed by the royal chat** (deployment and controls, E8), one agent
  on AMDServer at a time, with a status entry in `amdserver/AGENT.md` and its live copy. **Root on
  aiserver** goes through the owner's root route (script copied to `/root/run/`, hashed, run from
  `osmonadmin`); write such scripts as `apply` / `check` / `rollback`, like
  `aiserver/hardening/gs_interim_harden.sh`.
- **Each cell's keys are made inside its own account**; only public halves leave. `osmon` (where agents
  and browsers run) can't read them, or the cell's sockets, logs or state.
- **The code runs from root-owned files**, never from the cell's home folder or `osmon`'s tree, so a
  taken-over cell can't rewrite its own program. Target: the root-owned export of the approved commit
  (B1 steps 4–5, with `gs-run` and the owner's manifest; not built yet). Until then, the spec names an
  interim root-owned install path, installed by the owner.
- **Numbers and fixed words only (E-D4).** AMDServer's chats, cards, SPM logs and Postgres chat content
  are attacker-written text: never read, hashed for content, forwarded or shown to an agent. Unit
  descriptions, process names and journal lines count as text too. Everything that crosses from
  AMDServer is size-capped and schema-checked on aiserver.
- **No ports, tailnet grants, tunnels or Cloudflare changes without the owner's OK.** ntfy's port and the
  phone's grant need it (E8 H2). Services listen on 127.0.0.1 unless the owner agrees otherwise.
- **Not the cells' work** (other increments; the specs state the interim and the go-live dependency):
  aiserver's network walls (B1 step 2, revision 5.2); `gs-run`, the manifest and the export (B1 steps
  4–5); `pam_u2f` and the admin account's hardening (revision 5.1); the off-site backup.
- **Repo:** `jj commit <explicit paths> -m ...`, never the whole working copy (`.vscode/settings.json`
  stays out), no push. No secrets, IP addresses, hostnames, tester emails or chat content in git.
  `personal-agent.service` stays off (owner); `hermes-goldfish` runs queue behind the shared lock.
