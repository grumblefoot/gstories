# gstories gateway

Invite-only gateway that lets external testers use SPM (Sovereign Persistence Mesh) through an
OpenAI-compatible endpoint on `gstories.org`, without exposing the homelab behind it.

**Status:** AMDServer serves the roleplay stack to the household over Tailscale (plan E), with E8's
outbound rules, the watcher's W1 and the steward's S1 live. What is live and what is next:
`royalty/STATE_OF_THE_REALM.md` (kept current by the royal chat).

Scope since 2026-12-06: make aiserver a dev-only machine and secure the owner's accounts, in
small steps each reviewed on its own (plan D). Since 2026-12-15, plan E brings up the dedicated
service box (AMDServer) for SPM and, later, the tunnel and allowlisted users.

## Layout

- `castle/`: the services users touch (bailey now; Gatehouse moves in after G1). See `castle/README.md`.
- `nobility/`: the management cells that look after the castle (watcher, steward) and the Proving Ground,
  the rehearsal VM. See `nobility/README.md`.
- `royalty/`: the royal chat's own records: `STATE_OF_THE_REALM.md`, where things stand, kept current each
  session; `APPOINTMENTS.md`, the appointments file's design; `succession/`, the succession build chat's
  hand-off and tools. A record, not authority (the seed: `docs/plans/drafts/nobility_seed.md`).
- `gatehouse/`: the Gatehouse service, until it moves into `castle/`.
- `amdserver/`, `aiserver/`: machine setup, tuning and benches; sorted into `hosts/` at the rebuild recipe (E8 H4).
- `docs/`: plans, specs, audits, research.

## Plans

- **Plan D**, [docs/plans/05_plan_D_dev_only_aiserver.md](docs/plans/05_plan_D_dev_only_aiserver.md):
  the active plan since 2026-12-06. Nine small steps: accounts, aiserver as a dev-only machine,
  GitHub and backups, monitoring, the new home router. The service box is a follow-up plan. Written
  after a simplicity review (`docs/audits/simplicity_review_2026-12-06.md`) found plan C too large
  for its scope.
- **Plan E**, [docs/plans/06_plan_E_amdserver.md](docs/plans/06_plan_E_amdserver.md):
  AMDServer, the service box (2026-12-15, draft). First part: install Fedora Server, run models,
  benchmark and monitor speed, power and temperatures. Second part: SPM, hardening, the isolated
  network, then the Cloudflare tunnel with an allowlist. Rebuilt from a reviewed recipe on a USB
  stick prepared on aiserver. Since then (plan E rev 0.5, owner 2026-12-29) aiserver stays the admin
  seat: the owner's Titan-key windows, and the watcher's read-only pull (W2).
- **Plan A**, [docs/plans/01_security_architecture.md](docs/plans/01_security_architecture.md):
  the tester service on aiserver, next to dev work. Rev 5 did not pass its fourth audit round; on hold.
- **Plan B**, [docs/plans/03_plan_B_dedicated_machine.md](docs/plans/03_plan_B_dedicated_machine.md):
  the tester service on a dedicated machine. Rev 1 did not pass its first audit round (two
  blocking findings, both on the release path). Rev 2 fixed both and did not pass its second round
  (three distinct blocking findings: the baseline's coverage, no reset of the testbox before
  invites, and one wording error on connection reuse). Deferred on 2026-12-01 in favour of plan C.
- **Plan C** (frozen 2026-12-06, reference only), [docs/plans/04_plan_C_tailnet_tester.md](docs/plans/04_plan_C_tailnet_tester.md):
  secure the owner and aiserver first (sprints 1 to 3), then one tester over Tailscale through a
  keyed front door to SPM (sprints 4 to 6). Rev 1 did not pass its first audit round (seven
  blocking findings, all text-level: loopback and journal side channels, the agents' account as
  the admin account, the firewall second layer, root-owned watchers, the review exemption). Rev 2
  fixes all seven and adds the owner's pivot: the local agent stack retired, the model server in
  its own account, three access tiers. Rev 2 did not pass its second round (six blocking findings:
  the dev account in the `input` group, loopback port squatting, the admin key minted before the
  admin seat, the SSH rule's reasoning, a second tester device, the event log trusting its writer).
  Rev 3 fixed all six, with one owner decision (one active access at a time rather than a device
  pin), and did not pass its third round (three distinct blocking findings: the front door's own
  port, the shared model-server key, browser sessions on aiserver). Rev 4 gives the tester its own
  model server, keeps the front door on a privileged port and always running, and makes browser
  sessions per use by owner decision. Rev 4's fourth round: audit A passed with changes; B and C
  failed on six text-level findings (service-account egress to loopback, the Postgres container
  under a sandbox, Flatpak Chrome, nftables flushing firewalld, the browser residual, the household
  log). Rev 5 fixes all six: RPM Chrome, tailnet management from the phone, Quadlet or native
  Postgres, no outbound from the tester's model server. Rev 5's fifth round failed on five
  text-level findings (the new-address push, the Postgres socket layout, nftables stop, sprint 1
  root work in the dev session, the household-log deny rule). Rev 6 (2026-12-02) fixes all five,
  records SPM's containerisation and admin password in the starting point, keeps the tester instance
  native with the container stack as a later delta, and accepts auto memory in writing; the owner
  then chose the container shape first (C20). Rev 6's sixth round failed on five text-level findings
  (the database role, running processes keeping groups, loopback with one layer, the audit gate
  reading agent-writable steering, the bootstrap password). Rev 7 fixes all five. Awaiting its
  seventh audit round. Frozen 2026-12-06 as a record; plan D replaced it.
- [docs/plans/02_frontend_compat_research.md](docs/plans/02_frontend_compat_research.md): making SPM
  work with Chub and Jan without the SillyTavern extension's tags. Written against plan B; not
  needed for plan C's first tester, who uses the extension.
- Audit records: `docs/audits/`.

## Related

- SPM source: `../SillyTavern/SovereignPersistanceMesh` (private repo). SPM changes go there, not here.
- Machine and network rules: `~/Desktop/Playbooks/PLAYBOOK.md`, section "Network security".

## Repo rules

- No secrets in git: keys, Cloudflare tokens, tunnel credentials and tester emails stay in ignored
  files (see `.gitignore`).
- No tester chat content in this repo, ever.
