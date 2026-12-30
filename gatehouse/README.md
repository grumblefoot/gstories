# Gatehouse

The sign-in gate and home page for gstories users. It keeps attackers out (automated agents and
spies included), verifies that people are who they claim to be, and gives each verified person their
own services and nothing else.

**Status (2026-12-30): spec 0.7, contract 1.1 (draft), and slices 0–9 built and D6-reviewed (`VERDICT: LGTM`, 1,679 tests passing on Python 3.15.3). Not yet deployed onto AMDServer.** Start with
[HANDOFF.md](HANDOFF.md). Name and folder approved
by the owner.

| Stage | Who | How they reach it |
|---|---|---|
| **MVP** | Internal users | Over the Tailscale network |
| Later | Invited outside users | gstories.org, behind Cloudflare |

## What it is, and isn't

| Gatehouse does | Something else does |
|---|---|
| Google sign-in, passkey, whitelist, sessions | Google: passwords and 2-Step Verification |
| The home page | |
| Issue, renew, replace and revoke SPM keys; check them on each request | SPM: chats, memories, the model |
| Send each user to their own SillyTavern and SPM, and nobody else's | Instance setup (S10): creating and deleting those containers |
| | The scheduler (S12): sharing the model and showing how busy it is |
| Show a link to Personal Agent to those allowed | Personal Agent: its own sign-in, passphrase and documents. It stays on aiserver |

## Files

| File | What it holds |
|---|---|
| [SPEC.md](SPEC.md) | What Gatehouse must do and how that is checked. Names no machine |
| [briefs/](briefs/00_contract.md) | Build briefs for the goldfish agents, one per slice |
| [mockup/index.html](mockup/index.html) | Clickable mock-up of sign-in and the home page. Sample data only, not code to build on |
| [../docs/plans/drafts/08_plan_E7b_home_gate_v1.0.md](../docs/plans/drafts/08_plan_E7b_home_gate_v1.0.md) | Bringing it up on AMDServer: network changes, order, moving users. Reviewed 2026-12-27 |
| [../docs/specs/](../docs/specs/README.md) | The gstories service specs Gatehouse implements: S9 (gateway) and the key check from S3 |

Build briefs, code and expression records are added here when building starts.

## How it gets built

- **Elephant:** the orchestrating chat (Antigravity or Claude) that owns this folder. Holds the owner's intent, writes the spec and
  the build briefs, checks the work, commits.
- **Builder goldfish:** build one slice at a time from a brief, in an isolated workspace.
- **Reviewer:** one independent reviewer per slice (plan D, D6); two before gstories.org opens.
- Nothing is built or deployed without the owner's go. No secrets, emails or addresses in git.

## Before the first build

1. Done 2026-12-27: the spec was reviewed (ready with changes, changes made) and the owner's
   decisions are in SPEC.md, section 8.
2. Done 2026-12-28: the home page mock-up is agreed with the owner.
3. Done 2026-12-28: step 7a's P7 is corrected, so the tablets keep Personal Agent.
