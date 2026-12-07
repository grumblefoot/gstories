# Review: plan D step 2, tailnet policy and console settings

2026-12-06. One reviewer (security-architect brief, Claude), as plan D, D6 asks. Verdict: **pass,
nothing blocking.** The policy itself is in `~/Desktop/Playbooks/home_network_hardening_plan.md`,
appendix.

## Checked

- Against Tailscale's documentation (policy syntax kb/1337, grants kb/1538, Taildrop kb/1106, tags
  kb/1068): host aliases are valid in grant `src`/`dst` and in test `src`; `"ip": ["tcp:8000"]`
  allows TCP only; no exit node or subnet use without a grant or approval; the new file drops the
  default SSH rule and any default `nodeAttrs`. An empty `"ssh": []` is not documented either way
  (the console accepted it).
- On aiserver: the six `hosts` addresses match `tailscale status`; no device tagged, advertising
  routes or offered as an exit node; aiserver has Tailscale SSH on, no operator, web client off.
- Lockout: none possible. Console sign-in goes through the Google account, not the tailnet; the
  console keeps policy history.

## Non-blocking findings and what was done

| # | Finding | Outcome |
|---|---|---|
| N1 | Taildrop works between the owner's devices whatever the grants say | Send Files turned off |
| N2 | The tester tablet is signed in as the owner; suggested tagging it `tag:tester` | Owner declined: the tablet is only handed to testers in person, watched, and returned |
| N3 | Host aliases are IP addresses; a re-added device silently loses access | Noted in the playbook |
| N4 | Tailscale SSH on with no rules: harmless now | The laptop dev flow says to add a check rule or turn Tailscale SSH off |
| N5 | aiserver's key would expire 2027-05-13, cutting off SillyTavern | Key expiry disabled for aiserver |
| N6 | Old playbook appendix out of date; step 2 check should cover SSH and Send Files | Appendix replaced; checks added |
