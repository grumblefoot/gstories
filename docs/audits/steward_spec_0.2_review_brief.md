# Independent D6 Security & Design Review Brief: Steward Cell Spec (v0.2) & Build Plan (v0.1)

You are performing an independent Plan D (D6) security and design review of the Steward cell's
specification and S1–S4 build/verification plan using the security-architect brief
(`.claude/agents/security-architect.md`).

**Read-only review.** Do NOT edit files, do NOT run `ssh amdserver`, and do NOT read `.env`,
`logs/`, `qa-logs/`, credentials, or SillyTavern `data/`.

## Files to review (primary targets)
1. `cells/steward/SPEC.md` (v0.2)
2. `cells/steward/PLAN.md` (v0.1)

## Governing context to cross-check against
3. `AGENTS.md`
4. `cells/README.md`
5. `cells/steward/HANDOFF.md`
6. `cells/watcher/HANDOFF.md` (for interfaces 1, 2, 3 and bucket P / W6 alignment)
7. `docs/plans/drafts/11_plan_E_rev_admin_seat.md` (sections 3, 5.2, 5.3, 5.8, 5.9, 8)
8. `docs/plans/drafts/09_plan_E8_controls_v0.1.md` (H1, H2, H3)
9. `docs/plans/drafts/nobility_seed.md` (sections 2a, 2d, 2f step 1(b), 4)
10. `amdserver/e8/h1/gs-update`, `amdserver/e8/h1/egress.nft`, `amdserver/AGENT.md`
11. `aiserver/hardening/gs_interim_harden.sh`

## What to check
- Security boundaries and privilege isolation on both AMDServer (`gsstew`, `sshd_config.d`,
  `authorized_keys`, `gsstew-dispatch`, `sudoers.d`, root wrappers, `egress.nft`, bucket P) and
  aiserver (`gs-steward`, key generation/storage, root-owned code, `steward_state.json` `setgid`
  directory and `O_NOFOLLOW`/`fstat` validation, systemd unit hardening).
- Fail-closed guarantees: update gating, dual `unreviewed` marks, mid-install failures, SSH drops,
  stale/malformed/forged state files, host-level trigger precedence, restart cooldown integrity,
  and split `act.lock`/`update.lock` behavior.
- Numbers-only / E-D4 compliance: no raw `dnf`, `systemd`, or attacker-written text crossing from
  AMDServer to aiserver logs or control flow.
- Platform & operational correctness on Fedora 45 (OpenSSH, `sudoers`, `dnf5`, `systemd`,
  `nftables`, SELinux labels, `spm-proxy` / stack dependencies, dead-man's switch & rollbacks).
- Completeness of `ST-C1`–`ST-C13` checks, S1–S4 sequencing/dependencies, and alignment with the
  five open owner decisions and the Watcher contract checklist.

## Required output format
1. **Verdict** at the top: `LGTM`, `LGTM with minor notes`, or `Not ready` (with blocking vs.
   should-fix findings listed in priority order).
2. **Reviewed file hashes:** Include the exact `sha256sum` output you computed directly for
   `cells/steward/SPEC.md` and `cells/steward/PLAN.md` (Plan E rev 0.5 section 8 gap 2).
3. **Findings:** For each finding, state severity (`Blocking` / `Should fix` / `Note`), weakness,
   concrete attack path or failure mode, recommended change to `SPEC.md` or `PLAN.md`, and owner
   effort/usability cost.
4. **Verified vs. inferred:** Separate facts verified directly from files/commands from
   experience-based inferences.
5. **What is already solid:** Briefly note controls that are already good enough so effort is not
   wasted churning them.

