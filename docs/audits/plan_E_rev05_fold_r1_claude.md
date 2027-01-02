**LGTM with changes**

There are no blocking findings. Every section 9 row is present in the folded documents, and I found no new authority-by-text path. Fix findings 1–4 before the commit: two leave a control weakened or without an owner, one breaks the B1 build order, and one blurs gaps that are still open.

I read only the six files the brief names. I did not check any live state, the diff against the old text, or `nobility/steward/SPEC.md`.

## Should-fix

**1. The Tailscale console rule was dropped, and its replacement contradicts the design.**
- **Where:** `06_plan_E_amdserver.md:130` (step 4); source is rev 0.5 section 5.7, `11_plan_E_rev_admin_seat.md:218`.
- **Weakness:** The source says "Console changes on the phone". None of the three folded documents carries this. Step 4 instead says the auth key is "created from the admin seat", but that seat is `osmonadmin`, which never runs a browser.
- **Failure path:** The owner opens the Tailscale console in `osmon`'s browser. A hijacked `osmon` process then uses that session to change grants or mint keys.
- **Fix:** "The auth key and every tailnet policy change are made in the Tailscale console on the owner's phone, never in a browser on `aiserver`."
- **Cost:** typing one key from the phone at AMDServer's console.

**2. The seed's B1 order conflicts with the `su` and window transition.**
- **Where:** `nobility_seed.md:294-301` (2f), against `:186`, `:188` and `:448-454`.
- **Weakness:** 2f says the steps run "in order".
  - Step 1(c) already includes `pam_wheel` and deleting B1a's handles.
  - Step 2 blocks `osmon` from AMDServer.
  - `gs-run` only arrives in steps 4–5, which is when 2c, section 5 and rev 0.5 section 4 place the switch.
- **Failure path:** Built as written, the interim deploy route disappears before its replacement exists. That invites an improvised bypass.
- **Fix:** Add to 2f: "Step 1(c)'s `pam_wheel`, the B1a key deletion and step 2's deny for `osmon` take effect at the switch, once `gs-run`, the manifest and the export (steps 4–5) work. G7 and the other accounts' denies can land earlier."
- **Cost:** `osmon`'s network gap stays open until the switch. The owner should accept that explicitly.

**3. Plan E describes future controls in the present tense.**
- **Where:** `06_plan_E_amdserver.md:122-126` (step 4) and `:281-291` (section 5). A smaller case is `09_plan_E8_controls_v0.1.md:58`.
- **Weakness:** The text says the firewall "blocks `osmon`", `osmonadmin` "is console-only" and `pam_wheel` is "refusing `su`". The "step 8" labels only partly signal that this is the target state. E8 says admin SSH "requires the owner's Titan touch", but that holds only for each new connection.
- **Fix:** Begin the section 5 controls with "Required by go-live", and use "will be blocked" in step 4. Then add: "Open today: no per-account outbound walls (until B1 step 2); `su` from `osmon` works (until B1 steps 4–5); an open B1a window's `~/.ssh/cm/` socket is usable by any `osmon` process without a touch; `amdserveradmin` has password-free `sudo` and LAN Cockpit is on (until 9a)." In E8 row 58, write "each **new** admin connection".

**4. The ongoing isolation checks have no owner.**
- **Where:** `06_plan_E_amdserver.md:107-110` and `:186-188`, against `09_plan_E8_controls_v0.1.md:40-42` and `:239-245`.
- **Weakness:** Plan E says H2 carries the daily isolation and wired-interface checks. E8 section 1 defers them to the 9a/9b plan and still names the retired "alive push". H2's status fields include neither check.
- **Failure path:** A router update breaks guest isolation, and the heartbeat still reports "all green".
- **Fix:** In E8 section 1, remove "alive push" and say the isolation probes and wired-interface state are added to H2's status at 9a/9b. Plan E should say the same. The probe needs its own drop-counter allowance, or H2 will treat it as a host-level trigger.

**5. One 9b check can pass falsely.**
- **Where:** `06_plan_E_amdserver.md:103`.
- **Weakness:** "From aiserver: no reply from AMDServer" will succeed as `osmon` because of `aiserver`'s own outbound wall, even if the router's isolation is broken.
- **Fix:** "From `aiserver`'s `osmonadmin` (not `osmon`, whose own wall would hide a failure): no reply at AMDServer's guest-network addresses. SSH over the tailnet is expected to work."

**6. The summaries omit some requirements, and nothing says which document wins.**
- **Where:** `06_plan_E_amdserver.md:189-213` and `:244-256`; `nobility_seed.md:300-301`.
- **Missing from all three folded documents:**
  - the test that `tailscale nc <AMDServer> 22` is refused (5.2). This matters because the traffic would leave through `tailscaled`, not `osmon`;
  - the tests that `run0`, `pkexec` and `machinectl shell` fail (5.1);
  - the SSH session rules: short `ControlPersist`, a private `ControlPath`, no agent forwarding, and handles kept out of backups `osmon` can read (5.5);
  - in 9c, unplugging the Titan before switching to the console, and comparing the tunnel ID with the dashboard (5.6).
- **Fix:** Add to the Plan E step 8 list and seed 2f: "This is a summary; rev 0.5 sections 3–8 apply in full and win where this is shorter." Put the two 9c actions directly into 9c, since it reads as a procedure.

**7. `gsstew` loopback access is both settled and open.**
- **Where:** `09_plan_E8_controls_v0.1.md:109-111`, `:326-328` and `:417-418`.
- **Weakness:** Rev 0.5 section 5.8 requires no outbound or loopback access. H3 repeats that, then says the steward's spec "settles loopback". H2 calls it undecided, and H1 rule 2 names only `gsmon`.
- **Fix:** State the 5.8 rule in all three places, mark the H1 change as not yet built, and send its drops to `drop_other`.

**8. Rev 0.5 contradicts the documents that now rely on it.**
- **Where:** `11_plan_E_rev_admin_seat.md:3-5` and `:185`.
- **Weakness:** The header still says "Not decided" and "Nothing here is built". Section 11 says the owner decided, and section 4 records two controls as done. Section 5.5 also requires `ed25519-sk`, which the seed records the Titans refusing (`nobility_seed.md:300`, `:565`).
- **Fix:** Update the header, and change the key type to `ecdsa-sk`.

## Notes

**9. `AllowUsers` wording.** `06_plan_E_amdserver.md:235-237` can be read as putting `osmonadmin` in `AllowUsers`. The AMDServer account is `amdserveradmin`. Name it, to avoid a lockout.

**10. Leftover wording in the seed.**
- `nobility_seed.md:319` says "changes the owner unlocks"; it should say "runs".
- `:300` and `:382` use `gs-svc stop/restart`, while rev 0.5 section 3 uses `gs-stop`/`gs-restart`. Pick one.
- `:479` says Generation 2 has "none produced yet"; update it when 0.10 is committed.

**11. Verifier key.** `nobility_seed.md:281-283` still offers a separate read-only verifier key. Neither the three-account `AllowUsers` list nor the outbound allowlist has a place for it. Say the owner runs spot checks through `gs-run`, or mark the key as needing its own review.

**12. Plan E status line.** `06_plan_E_amdserver.md:8` lists what was reviewed but not that rev 4 itself is still under review.

## Answers to the questions

**1. Is the fold complete and faithful?** Every row is present, but not every requirement in sections 3–8 survived.

| Section 9 row | Result |
|---|---|
| Plan E E-D4, E-D5 | Folded |
| Plan E step 2 | Folded; findings 4 and 5 |
| Plan E step 4 | Folded; findings 1 and 3 |
| Plan E step 8 | Folded as a summary; finding 6 |
| Plan E step 9a | Folded; note 9 |
| Plan E step 9c | Folded; finding 6 |
| Plan E section 5 | Folded, including the residual risk; finding 3 |
| Plan E section 6 | Folded |
| E8 H2 | Folded |
| E8 H3 | Folded; finding 7 |
| Seed 1, 2c, 2e, 2f step 1(c), 4 | Folded; finding 2 |
| Seed 2f step 1(b), 4, 7 Q5 | Folded |
| Seed 5 | Folded |

**2. Do contradictions remain?** Yes: findings 1, 2, 4, 7 and 8. None of the four examples you listed survives as a live rule:
- `gs-noble` appears only as "not with one castle" or in history.
- "Test phase only" and "from the admin device" remain only in E8's old review tables (`:502`, `:508`), which can stay.
- I found no "no aiserver key" at 9a, and no claim that only the watcher gets its own account.

`nobility/README.md:87-97` agrees with the fold.

**3. Are open gaps stated honestly?** The seed is honest on `su`, the shared socket, the missing firewall and password-free `sudo` (`:185-188`, `:272-280`, `:442-458`). E8 H3 is honest on password-free `sudo` and Cockpit. Plan E step 4 and section 5 need finding 3's fix.

**4. Is there a new authority-by-text path?** None found. Approvals still rest on the owner's own words or the root-owned manifest, and manifest hashes are checked against the reviewer's output, not an agent's summary (`nobility_seed.md:303`, `:459-466`).

## Already good enough

The `gs-run` design, the watcher and steward split, the tailnet move of the `gsmon` pull, the `gs-cf` drop-folder checks and the residual-risk statement are all carried over well.

This verdict does not authorize a commit or a rule change; only the owner does.
