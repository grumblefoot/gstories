# Review brief: plan E revision 0.2, aiserver stays the admin seat after go-live

You are an independent security reviewer (plan D: two reviewers before go-live, one not Claude).
Read-only. Do not read `logs/`, `qa-logs/`, any `.env`, credentials, or SillyTavern data.

## Read

1. `docs/plans/drafts/11_plan_E_rev_admin_seat.md` (under review).
2. Context: `docs/plans/06_plan_E_amdserver.md` (steps 3, 4, 8, 9c, section 6);
   `docs/plans/drafts/09_plan_E8_controls_v0.1.md` (H2 `gsmon` pull, H3 admin path);
   `docs/plans/drafts/nobility_seed.md` (sections 1, 2c, 2f, 4, 5);
   `docs/plans/05_plan_D_dev_only_aiserver.md` (step 3, the admin seat);
   `docs/plans/drafts/10_plan_B1a_titan_admin_key.md` (the interim step).

## Setting

- AMDServer will serve other people's chats through a Cloudflare tunnel after go-live; until then it
  serves the household over the tailnet.
- aiserver is the owner's Fedora dev machine: Claude Code, Antigravity and Hermes agents run as the dev
  user `osmon` (no `sudo`, not in `wheel`); the owner has a separate login `osmonadmin` (in `wheel`, no
  agents) used for aiserver's root route. Both logins share one KDE Plasma (Wayland) desktop machine.
- The other candidates for admin device are two Windows machines (a general-purpose laptop and a gaming
  PC) and Android phone/tablet.
- The owner has two Google Titan keys.

## Answer

The questions in section 7 of the draft, plus: is anything stated as fact wrong against the context
documents?

## Output

Findings, each: severity (blocker / should fix / nit), section, what is wrong, the fix. Then one
verdict line: `LGTM`, `LGTM with changes`, or `Not ready`.

## Round 2

Round 1: `docs/audits/plan_E_rev_admin_seat_0.1_review_gemini.md` and
`docs/audits/plan_E_rev_admin_seat_0.1_review_security.md` (both Not ready). Draft 0.2 maps every finding
in its section 10. Also read `docs/research/2026-12-29_admin_access_and_agents.md` (background).
Answer the draft's section 11 questions, say which round 1 findings are not closed, and look for anything
the changes broke. Facts checked since round 1 on aiserver: `osmon` is in no group but its own;
`kernel.yama.ptrace_scope = 0`; `dev.tty.legacy_tiocsti = 0`; `/run/tailscale/tailscaled.sock` is 0666.
