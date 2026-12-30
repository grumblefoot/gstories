# Review brief: plan E revision 0.4, aiserver stays the admin seat after go-live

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

## Round 4

Rounds 1–3: `docs/audits/plan_E_rev_admin_seat_0.{1,2,3}_review_{gemini,security}.md`. Round 2 verdicts (for history):
security architect LGTM with changes; Gemini Not ready (blocker: a browser in `osmonadmin`). Draft 0.3
maps every round 2 finding in section 10 ("Round 2"). Where the two reviewers differed on Cloudflare,
0.3 takes Gemini's stricter line with a separate `gs-cf` account (5.6). Answer the draft's section 11
questions, say which round 2 findings are not closed, look for anything the changes broke, and end with
one verdict line: `LGTM`, `LGTM with changes`, or `Not ready`.

Round 3 verdicts: security architect Not ready (blocker G1, `/dev/uinput`), Gemini LGTM with changes.
Draft 0.4 maps every round 3 finding in section 10 ("Round 3"). This round: confirm round 3's findings are
closed and nothing broke; keep to that scope.
