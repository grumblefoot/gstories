**LGTM with changes**

There are no blocking findings. Eleven of Round 1's twelve items are cleanly resolved. The fix for finding 2 (transition order) is correct where it was made, but it leaves one should-fix in the surrounding text. Everything below comes from reading the files. I did not check live state or the diff.

## Should-fix

**1. "After B1 step 2" no longer means `osmon` is walled off.**

- **Where the new rule is:** `nobility_seed.md:297-302` and `:309` now delay `osmon`'s outbound deny until the switch at B1 steps 4–5.
- **Where the old meaning survives:**
  - **Port 8000 check:** `nobility_seed.md:248-250`, `09_plan_E8_controls_v0.1.md:378-381` and `nobility/README.md:67-68`.
  - **Gap closure:** `06_plan_E_amdserver.md:130-131` and `:307-308`, `09_plan_E8_controls_v0.1.md:407-408` and `:432-434`, `nobility_seed.md:185` and `:391`.
- **Failure path:** Step 2 lands with `osmon`'s deny still pending. Someone reads "after B1 step 2" and adds the tailnet grant from `aiserver` to AMDServer:8000. Every agent running as `osmon` can then reach the household's chats, which is the outcome that ordering was meant to prevent. The seed and E8 also state the real condition (only the watcher's account can reach the port), which is why this isn't blocking. The README gives only the step number.
- **Attribution problem:** The seed cites section 4 of the admin-seat revision for the whole ordering. That section (`11_plan_E_rev_admin_seat.md:110-126`) covers `pam_wheel`, the password change and the re-baseline. It doesn't mention delaying `osmon`'s network deny or deleting the B1a keys. A longer-lived security gap is therefore credited to an owner-decided document that doesn't contain it.
- **Smallest fix:**
  1. Add to section 4 of the admin-seat revision: "`osmon`'s deny to AMDServer's SSH port and the deletion of B1a's key handles take effect at the switch. Its deny to every other AMDServer port, 8000 and 9090 included, can land with B1 step 2."
  2. Match that in seed 2f.
  3. In the three port 8000 passages, write "only after `osmon`'s deny to port 8000 is live and checked as `osmon`".
  4. In the gap-closure lines, write "until the B1 switch (steps 4–5)" for `osmon`'s SSH path.
- **Cost:** A few lines of text. The early deny also closes `osmon`'s path to Cockpit sooner. First confirm that no interim job run as `osmon` needs those ports. The owner should explicitly accept that the SSH gap stays open until the switch.

## Notes

**2. The ongoing isolation probe can't show that the router's isolation broke.** `06_plan_E_amdserver.md:110-116` has AMDServer probe home devices while its own firewall drops that traffic, which is why the probe needs a drop-counter allowance. No reply therefore proves only that at least one wall holds.
   - The same limit applies to the 9b check at `:104-106`. If AMDServer's inbound block stays on in pass one, "no reply" says nothing about the router.
   - The by-hand rerun after router updates is the real check. Have the 9a/9b plan say so, and make pass one lift the inbound block too.

**3. Record this round before committing.** `06_plan_E_amdserver.md:8-9` already says the fold was reviewed and cites `r2`, and `nobility_seed.md:487` cites the Round 2 file without a verdict. Save this report under that name, add the verdict to the seed row, and include the file in the commit.

**4. Stale version labels.** The admin-seat file is now 0.6, but these still say 0.5:
   - the seed's reading list (`nobility_seed.md:89`);
   - `06_plan_E_amdserver.md:300` and `:311-312`;
   - `docs/reviewers/security-architect.md:16`.

   The paths are right, so nobody is sent to the wrong file. "Decided at 0.5" wording can stay.

## Answers

**1. Are Round 1's findings resolved?**

| Round 1 item | Result |
|---|---|
| 1 Tailscale console on the phone | Resolved (Plan E step 4, E8 H3) |
| 2 Transition order | Resolved in seed 2f; leftover text in finding 1 above |
| 3 Future controls in the present tense | Resolved; "Required by go-live" and "Open today" are clearly separated |
| 4 Ownership of the isolation checks | Resolved; E8 section 1 and Plan E agree (limit in note 2) |
| 5 False pass at 9b | Resolved for `osmon`'s wall (limit in note 2) |
| 6 Precedence and missing requirements | Resolved in Plan E steps 8 and 9c, and in seed 2f |
| 7 `gsstew` loopback | Resolved; E8 H1, H2 and H3 match ST-R8, and the H1 change is marked not built |
| 8 Admin-seat header and key type | Resolved |
| 9 `AllowUsers` naming | Resolved |
| 10 Seed wording | Resolved; `gs-svc` matches ST-R7 |
| 11 Verifier key | Resolved; spot checks run through `gs-run` |
| 12 Plan E status line | Resolved once note 3 is done |

- **New contradiction:** one, finding 1.
- **Overstated open gaps:** none. The `osmon` gap is understated, because it lasts until the switch and not just until step 2.
- **Authority by text:** I found no path that lets an agent approve or run anything. The attribution in finding 1 should still be corrected, so the owner accepts that delay knowingly.

**2. Is it a clean LGTM for the owner's go to commit?** Not quite. Fix finding 1 and complete note 3 first. Both are text-only, and the design doesn't need reopening. Notes 2 and 4 can wait.

## Already good enough

The 9c token handoff, the `gs-run` requirements, the `gsstew` restrictions, the separation of current gaps from go-live controls, and the residual-risk statement need no more work.

This verdict does not authorize a commit or a rule change; only the owner does.
