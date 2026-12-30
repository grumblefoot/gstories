**LGTM with changes**

### Round 1 findings

| # | Finding | Status | Note |
|---|---|---|---|
| 1 | Accounts missing when `egress.nft` loads | Resolved | D1/D2 swapped; installer creates accounts first and starts nothing, and slice 9's start check blocks premature starts. |
| 2 | Empty-list `allowlist.json`; `rp_id`; sample upstreams | Resolved | D1 specifies the object schema, `rp_id`, and `{}` upstreams. |
| 3 | Agent writing `whitelist.json` from dictation | Resolved | D1 has the owner write it from their own terminal with `two_step_confirmed` and G1 services. |
| 4 | `egress-rules` restart disruption; missing `oifname != "tailscale0"` | Partly | `oifname != "tailscale0"`, P5 quiet window, and post-checks added; D2's restart assumption introduces new finding 1 below. |
| 5 | `tailscale cert` filenames; renewal timer & order in rollback | Resolved | D3 sets `--cert-file`/`--key-file`, `0400`, and `try-restart`; §4 reverses order and stops/disables the timer. |
| 6 | Passkey approval; fourth-account socket check; GH-C5 scope | Resolved | D6 adds GH-R31 approval and `stfront`/`gsmon` socket checks; §1 defers GH-C5's SillyTavern half to G2. |
| 7 | Finding 9 missing from §1 accepted gaps | Resolved | Intro and §1 now include findings 5 and 9. |

### New findings

1. **D2 & §4 — `systemctl restart egress-rules` stops the v0.1 stack without restarting it**
   - **What:** D2 states that because the v0.1 units carry `Requires=egress-rules.service`, they restart with `systemctl restart egress-rules`. In systemd, `PartOf=` (on `tailscaled`) propagates restarts, but `Requires=` only propagates **stop**: the six v0.1 stack units and `user@986.service` (`spm-postgres.service`) remain stopped after `systemctl restart egress-rules` until explicitly started. Both D2 and §4's D2 rollback would leave the v0.1 stack down and fail D2's own health checks.
   - **Source:** [12_plan_E7b_G1_deploy.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/12_plan_E7b_G1_deploy.md#L106-L108), [12_plan_E7b_G1_deploy.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/12_plan_E7b_G1_deploy.md#L163), [h1_build.sh](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e8/h1/h1_build.sh#L33-L36), [h1_build.sh](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e8/h1/h1_build.sh#L88-L89), [AGENT.md](file:///home/osmon/Desktop/Experiments/gstories/amdserver/AGENT.md#L152).
   - **Fix:** In D2 and §4's D2 rollback, explicitly start `spm-postgres.service` (as `spm`, or via `user@986.service`) and the six v0.1 units (`llm-chat@hauhau`, `llm-embed`, `spm-engine`, `spm-proxy`, `sillytavern`, `stfront`) right after `systemctl restart egress-rules`, matching `h1_build.sh`.
   - **Blocking:** Yes.

2. **D2 — Validate `egress.nft` with `nft -c -f` before overwriting the live file**
   - **What:** During `systemctl restart egress-rules`, systemd runs `ExecStop=/usr/sbin/nft delete table inet egress` *before* `ExecStartPre=/usr/sbin/nft -c -f /etc/nftables/egress.nft`. A syntax error in the installed file would delete the live table and fail to reload.
   - **Source:** [egress-rules.service](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e8/h1/egress-rules.service#L13-L16), [h1_build.sh](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e8/h1/h1_build.sh#L79).
   - **Fix:** State in D2 that the apply script runs `nft -c -f` on the candidate file before copying it over `/etc/nftables/egress.nft` and restarting `egress-rules`.
   - **Blocking:** No (should-fix).
