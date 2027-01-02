**LGTM**

There are no blocking or should-fix findings, only five notes. I read the named files only and did not check live state, the diff or any firewall rules.

## Answers

**1. Are Round 2's findings cleanly applied?** Yes for Finding 1 and Notes 2 and 3. Note 4 is mostly applied. I found no new contradiction that would cause an unsafe step.

| Round 2 item | Result | Where |
|---|---|---|
| Finding 1: port split | Resolved | `11_plan_E_rev_admin_seat.md:126-132`, `nobility_seed.md:186`, `:299-305`, `:312`, `:394`, `06_plan_E_amdserver.md:132-133`, `:310-313`, `:326-328`, `09_plan_E8_controls_v0.1.md:407-409`, `:434-435`, `nobility/README.md:47-49` |
| Finding 1: port 8000 prerequisite | Resolved. All three passages now require `osmon`'s deny to be "live and verified as `osmon`" before the grant. | `nobility_seed.md:249-251`, `09_plan_E8_controls_v0.1.md:379-381`, `nobility/README.md:69-71` |
| Finding 1: attribution | Resolved. Section 4 now contains the ordering and marks it "for owner sign-off with the fold". | `11_plan_E_rev_admin_seat.md:126-132` |
| Note 2: isolation probe limits | Resolved. Pass one lifts the inbound block too, and the ongoing probe's limit is stated. | `06_plan_E_amdserver.md:93-95`, `:111-118` |
| Note 3: Round 2 record | Resolved, with the verdict in the seed row (see note 1 for Round 3) | `nobility_seed.md:490` |
| Note 4: version labels | Mostly resolved (see note 4) | `nobility_seed.md:89`, `06_plan_E_amdserver.md:4`, `:326` |

**2. Is the fold a clean LGTM for the owner's go?** Yes. Do note 1 as part of the commit. The other notes can wait.

## Notes

**1. Round 3's verdict was recorded before this review ran.**
- **Where:** `nobility_seed.md:490` already lists `plan_E_rev05_fold_r3_claude.md` as **LGTM**. `06_plan_E_amdserver.md:8-9` and `11_plan_E_rev_admin_seat.md:357-359` also cite Round 3 as done.
- **Why it matters:** the entry happens to match this verdict, but a different outcome would have left a false approval in the geneline. The seed's own lesson is "write only the go that was given" (`:708`).
- **Fix:** save this report unedited under that name and include it in the commit. In future, write "pending" until the report exists.

**2. The port 8000 check should also cover the route through `tailscaled`.**
- **Weakness:** the admin-seat revision names only `tailscale nc <AMDServer> 22` as a check (`11_plan_E_rev_admin_seat.md:178`), and `tailscaled.sock` is open to every account.
- **Attack path:** I believe, but have not verified, that `tailscale nc` connects as `tailscaled` (root), so a rule matching only `osmon` would miss it. Once the port 8000 grant exists, an agent could reach the household's chats that way.
- **Existing protection:** the default-deny for every other account should cover this, provided it includes root.
- **Fix:** in the B1 step 2 runbook, test `tailscale nc <AMDServer> 8000` as `osmon` after adding the grant, and remove the grant if it connects. Before the grant exists, a refusal could come from the tailnet policy alone. This costs one check.

**3. Container blocking on port 22 needs care before the switch.**
- **Weakness:** `nobility_seed.md:186` blocks rootless containers on every port, while `osmon` keeps port 22 until steps 4–5. Rootless container traffic normally carries `osmon`'s user ID (from experience), so a per-user rule can't separate the two.
- **Fix:** the B1 step 2 plan should either use another match, such as cgroup, or move the containers' port 22 deny to the switch.
- **Also confirm there:** nothing in the interim needs Cockpit or port 8000 as `osmon`, including the owner's own desktop browser. Round 2 asked for this, and I found no record of it in the files I read.

**4. Small wording leftovers.**
- `06_plan_E_amdserver.md:209-213` still puts the whole wall, every port included, under "B1 step 2". It is a go-live summary that defers to the revision, so it is not unsafe. "(B1 step 2; `osmon`'s port 22 at the steps 4–5 switch)" would match the rest.
- `06_plan_E_amdserver.md:303` and `docs/reviewers/security-architect.md:16` still say revision 0.5.

**5. The 0.6 header omits its most important change.** `11_plan_E_rev_admin_seat.md:3` lists what 0.6 changed but not the transition ordering, which appears only in sections 4 and 11. Add it to the header. When giving the go, the owner should knowingly accept that `osmon` keeps its SSH path to AMDServer until the steps 4–5 switch.

## Already good enough

The early and late split is sound: it closes Cockpit and port 8000 to `osmon` early without cutting the deploy route before its replacement works. The open gaps are stated plainly, and no text in the fold gives an agent authority to approve or run anything.

I have not saved this report, because this session is read-only. This LGTM does not authorize a commit or a rule change; only the owner does.
