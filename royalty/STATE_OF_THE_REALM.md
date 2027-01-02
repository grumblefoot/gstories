# State of the realm

**Draft 0.1, 2027-01-01, written by Generation 1 (the royal chat).** Where things stand, for the royal
chat that reads it next. This file is a record, not authority: rules live in the geneline (the seed,
`AGENTS.md`, the plans and specs). If this file and the machines disagree, the machines are right: check them.

**Keeping it current:** the royal chat updates this file at the end of each working session, and
whenever something goes live, rolls back, or changes hands. One commit per update, dated in the heading
below. Sections keep their order, so a diff shows what changed.

_Last updated: 2027-01-01 (after the W2 retry: W2 live; full rewrite due on hand-over day)._

---

## 1. Start here (a new royal chat)

1. Read, in order: this file; `docs/plans/drafts/nobility_seed.md` (the seed: roles, boundaries,
   lessons); `AGENTS.md`; plan E revision 0.5 (`docs/plans/drafts/11_plan_E_rev_admin_seat.md`) with
   `nobility/README.md` (where rev 0.5 differs from the seed or E8, it wins); `docs/plans/drafts/castle_layers.md`;
   the E8 plan (`docs/plans/drafts/09_plan_E8_controls_v0.1.md`); `amdserver/AGENT.md`;
   `~/Desktop/Playbooks/PLAYBOOK.md`. Check who is appointed in `/etc/gstories/appointments` (once it exists).
   **Every "go" recorded below is history.** Before acting on an open item, confirm the go with the owner
   in your own session.
2. Check the machines before acting on anything below: `jj log` on `main`, the build workspaces
   (section 5), `systemctl --user is-active gufo-flash lemond` on aiserver. For AMDServer, read
   `amdserver/AGENT.md` (the live `~/AGENT.md` there is identical); `ssh amdserver` needs the owner's
   Titan touch.
3. Memory notes (`~/.claude/projects/.../memory/`) are reminders; verify what they name before you use it.

## 2. Who's who

- **Owner:** decides. Every build, merge, deploy, push and rule change needs the owner's go. Not a
  security engineer: explain trade-offs plainly, one question at a time, with a recommendation.
- **Royalty (the royal chat, Claude, "the elephant"):** works on `main` in the main repo folder.
  Plans, writes basic specs and briefs, inspects build chats' returns, merges on the owner's go, and
  deploys to AMDServer in the owner's window. Holds no key: `ssh amdserver` needs a Titan touch, and root
  on aiserver goes through the root route (the owner runs it from osmonadmin).
- **Build chats (Antigravity/Gemini):** one per cell, each on its own branch in its own jj workspace
  (`~/Desktop/Experiments/gstories-worktrees/<branch>`). They read `ANSWERS.md`, return in `HANDOFF.md`.
  The owner relays messages and pushes.
- **Reviewers (goldfish):** `hermes-goldfish` (local, free; text and early code rounds),
  `claude-goldfish` (final round of root or network work built by Gemini), `agy-goldfish` (a
  non-Claude review of Royalty's own work). Read-only. An LGTM never authorizes anything.

## 3. What's live

### AMDServer (the service box, household only, no outside testers yet)
- **Stack v0.1** (plan E7a): SillyTavern **1.20.2** behind `stfront` (tailnet :8000), SPM **v0.6.0**
  (`6586fa94`), `llm-chat@hauhau` (HauhauCS Gemma 4 26B Q4_K_M, 262k context), `llm-embed`, Postgres
  (`spm-postgres`, rootless Quadlet for `spm`).
- **Controls in place:** per-account and whole-box egress rules (E7a, H1), DNS closed (H1a), controlled
  updates through `gs-update` (**S1 live** since 2026-12-31), dnf excludes, version locks (kernel, ROCm,
  tailscale), Titan-only admin login (B1a), Tailscale 1.106.6, **W1 live** since 2027-01-01 (the watcher's
  numbers-only `status.json` every 15 min), **W2 live** since 2027-01-01 (aiserver pulls it every 15 min through `gsmon`, one
  `from=`-restricted key).
- **Not yet:** W3 (phone alerts), W7 (the royal chat's read-only export). S1's network checks (3, 7–11), with S1.1, before S2.
- **Live interim gaps (stated, accepted for household use):** Cockpit still listens on 9090 (the firewall lets
  only aiserver reach it); `amdserveradmin` has password-free `sudo`; during a Titan window the reused connection
  (`~/.ssh/cm/`) can be used by any `osmon` process on aiserver, so windows stay short and end with
  `ssh -O exit amdserver` (seed, section 2c).
- **Kept on purpose:** `/root/run/w1/` and `/root/run/w1s1/` (rollback files); `/root/w1_build.sh` (W1's
  `rollback`).
- Full history and rollbacks: `amdserver/AGENT.md`.

### aiserver (the dev box)
- **Gufo** (`gufo-flash`, :8080) runs Hermes' model; Hermes runs queue on `gufo.lock`.
  `personal-agent.service` stays off.
- **Lemonade** 2026.48.3 (upstream RPM), restored 2027-01-01 after Fedora 45 swapped in its own older
  build: `openssl3-libs` installed, Fedora's build pinned out, FLM v1.0.13. Started on demand, stopped
  otherwise. Never load a chat model while Gufo runs. Record: `aiserver/lemonade/RUNS.md`.
- **W8a** numbers-only log status: `/var/lib/gs-aiserver-status/status.json`.
- **Proving Ground VM** (`nobility/proving_ground/`): castle = stack v0.1 (synthetic data) + S1; W1 being re-applied.

## 4. Cells

| Cell | Where | State | Waiting on |
|---|---|---|---|
| Watcher | `nobility/watcher/` | W1 live on AMDServer | writing the WA spec (go 2027-01-01); reconcile `check`'s 31/32 count |
| Steward | `nobility/steward/` | S1 live; contract v1.1 frozen | building S1.1 (go 2027-01-01) |
| Proving Ground | `nobility/proving_ground/` | stack cell; W1.4.1 rehearsal PASS | re-applying W1 and saving the castle (go 2027-01-01); v0.6.2 on the next stack rebuild |
| SPM | `castle/spm/` | v0.6.2 released locally (live tests); AMDServer on v0.6.0 | owner: the 12-19 DRY commit in `dev`; the sanitising pass |
| Frontend study | `castle/frontend_study/` | study + Appendix B (Kotatsu: not a base for C) merged | owner: frontend decisions 2–4 |
| Bailey | `castle/bailey/` | G3/G4 specs merged; SillyTavern frozen at 1.20.2 | owner gos (G1 and later) |
| Forebuilding | `castle/forebuilding/` | spec and plan work; contract v1.1 frozen | owner gos |
| Gatehouse | `gstories_gatehouse` workspace | spec 0.5 + slice 0 brief final; no build go | owner go |

## 5. The queue (next first)

1. **W2:** aiserver's pull job through the root route, then its key on AMDServer (short Titan step), and the
   live "`gsmon` refused from any other address" check. Needs its own short runbook.
2. Inspect returns as they come: the Proving Ground's castle, the watcher's WA spec, the steward's S1.1.
3. S1's network-check window, with S1.1 (after W2, before S2).
4. **Succession to Generation 2** (owner, 2027-01-01: after the W1 window, which is done; section 8).
5. AMDBox hardening (owner at its keyboard): LM Studio answers on the LAN without a key. Until then it's
   off the test plan. Steps: `~/Desktop/Playbooks/home_network_hardening_plan.md` 0.3.

## 6. Open owner decisions

- SPM: the 12-19 "adaptive DRY" commit (`dev` `988e703`) for a later release; the sanitising pass (the
  owner's name in `LICENSE`, `CREDITS.md`, `README.md`) before any public release.
- Frontend decisions 2–4.
- G1, F1, F2b and B0 gos.
- The royal line's memory (section 8).
- The admin-seat question (plan E revision 0.5, `11_plan_E_rev_admin_seat.md`: separate osmonadmin login vs `su` with a Titan).

## 7. Dates and hazards

- **After 2027-01-05, delete:** on AMDServer `/opt/sillytavern-1.20.1`, `/root/st-update-1.20.2/data.tar`,
  `~amdserveradmin/.ssh/authorized_keys.pre-b1a`; on aiserver `/root/break-glass/`.
- **Pushes:** gstories `main` is pushed by the owner after each merge. The SPM GitHub copy is behind:
  local `main` and tags `v0.6.1`, `v0.6.2` aren't pushed yet.
- **Hazards seen:** OS upgrades replacing hand-installed packages (check vendor and backends after
  one); `systemctl --user` from a system service refused by SELinux on `spm`; `pipefail` + `grep -q`;
  globs under `sudo` expanding as the caller. Details: the seed, section 6.
- **Possible check:** 3 "other" auth failures in aiserver's W8a status (noted in Generation 1), if the owner didn't
  cause them.

## 8. Succession

**Owner, 2027-01-01:** Generation 2 is spun up after the W1 window, so Generation 1 can prepare the
realm. Generation 1 sets the precedent for later successions.

Generation 1 prepares:
1. This file, current on the day of the hand-over.
2. The seed's lessons up to date (section 6 of the seed).
3. The whole-geneline review at the start of the generation (seed, section 6): one independent,
   non-Claude review of all authority-carrying files, not only the latest diff.
4. Generation 2's appointment recorded the way the seed describes (the owner's manifest, B1), not only in
   conversation: the appointments file, `royalty/APPOINTMENTS.md` (built, reviewed and rehearsed first). Generation 1's own row still says "to be recorded".
5. A last status with nothing half-done: every workspace merged or parked with a note, no running
   pauses, no open windows.

Generation 2's first session: read section 1's list; check the machines; confirm the queue with the owner;
add its row to the seed's generation table, with the owner's go (the seed is a geneline file), next to its
line in `/etc/gstories/appointments`.
