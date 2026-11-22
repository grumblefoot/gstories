# gstories gateway

Invite-only gateway that lets external testers use SPM (Sovereign Persistence Mesh) through an
OpenAI-compatible endpoint on `gstories.org`, without exposing the homelab behind it.

**Status (2026-11-22): planning only. Nothing is built or deployed.**

## Plans

- **Plan A**, [docs/plans/01_security_architecture.md](docs/plans/01_security_architecture.md):
  the tester service on aiserver, next to dev work. Rev 5 did not pass its fourth audit round; on hold.
- **Plan B**, [docs/plans/03_plan_B_dedicated_machine.md](docs/plans/03_plan_B_dedicated_machine.md):
  the tester service on a dedicated machine. Rev 1 did not pass its first audit round (two
  blocking findings, both on the release path). Rev 2 fixed both and did not pass its second round
  (three distinct blocking findings: the baseline's coverage, no reset of the testbox before
  invites, and one wording error on connection reuse). This is the active plan.
- [docs/plans/02_frontend_compat_research.md](docs/plans/02_frontend_compat_research.md): making SPM
  work with Chub and Jan without the SillyTavern extension's tags. Written against plan B.
- Audit records: `docs/audits/`.

## Related

- SPM source: `../SillyTavern/SovereignPersistanceMesh` (private repo). SPM changes go there, not here.
- Machine and network rules: `~/Desktop/Playbooks/PLAYBOOK.md`, section "Network security".

## Repo rules

- No secrets in git: keys, Cloudflare tokens, tunnel credentials and tester emails stay in ignored
  files (see `.gitignore`).
- No tester chat content in this repo, ever.
