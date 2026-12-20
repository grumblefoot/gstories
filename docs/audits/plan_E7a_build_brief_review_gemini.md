# Build brief for plan E step 7a: review (Gemini via agy-goldfish, read-only, 2026-12-20)

Brief: `docs/audits/plan_E7a_build_brief_review_brief.md`. Outcome: all seven findings were checked by the elephant against the files and folded into `docs/plans/07_plan_E7a_build_brief.md`. Finding 4: `FreeBind=yes` would let `stfront` bind before Tailscale is up, but the address is only known after `tailscale up`, so the tailnet listener is added in P5.

### Verdict

**Ready with changes.** The brief is well-structured and carries most of the plan's safety boundaries and build-time checks, but has four MUST-FIX gaps around non-secret sensitive data in git, forbidden-data completeness, P1 lockout stop ordering, and missing owner-supplied inputs.

---

### Findings

1. **MUST-FIX — Non-secret sensitive data in git scripts/records, and secrets on command lines**
   - **Where:** "Rules you inherit: Secrets" (lines 43–45), "Version control" (lines 65–66), "What to produce" (lines 126–127, 136–141, 156).
   - **Problem:** `00_context.md` §5 and `docs/specs/README.md` forbid committing IPs, MACs, serials, household hostnames, or user emails/details to git or expression records, and forbid secrets on command lines (**verified**). The brief only bans secrets in `amdserver/e7/` scripts and only bans IPs in `amdserver/AGENT.md` and stop reports, while allowing scripts/records to be committed without diff review (**verified**). P1, P4, and P5 require aiserver's LAN IP, AMDServer's tailnet IP, and household/tester usernames, which a builder could hardcode and commit (**belief**).
   - **Replacement (lines 43–45):**
     > **Secrets and private host data:**
     > - Make secrets fresh on AMDServer; never print them, pass them on command lines (use `--api-key-file`, `LoadCredential=`, Podman secrets, or a `0600` `--env-file`), commit them, or copy them off the box.
     > - The Tailscale auth key and wifi passphrase never enter your session.
     > - Never commit IPs, MACs, serials, household hostnames, or user emails/names to git, `amdserver/e7/` scripts, or `expression_record.md`. Pass IPs and account lists via arguments or untracked local config.

2. **MUST-FIX — Incomplete forbidden-data and one-way transfer rules**
   - **Where:** "Rules you inherit: Data you must not read" (lines 29–35).
   - **Problem:** Plan E-D4 (`07_plan_E7a_stack_v0.1.md:55,88–89`), `AGENTS.md`, and `00_context.md` §5 also forbid tool-using agents from reading `~/quarantine/amdserver/`, user/tester messages, bug reports, and frontend captures, and forbid copying files from AMDServer back to aiserver except numbers-only results and quarantine copies (**verified**). All are omitted from the brief's checklist (**verified**).
   - **Replacement (lines 30–35):**
     > - on aiserver: the SillyTavern checkout and its data (`../SillyTavern/SillyTavern`), SPM's `logs/` and `qa-logs/`, every `.env` file, `~/quarantine/amdserver/`, and any user/tester messages, bug reports, or frontend captures;
     > - on AMDServer, once anyone has used it: chats, cards, and SPM logs. Under E-D4 these are read only in tool-free sessions. You may copy, count, hash, and restart, but their content must never come back into your session. Files move one way (aiserver → AMDServer), except numbers-only results and E-D4 quarantine copies.

3. **MUST-FIX — P1 lockout safeguard is placed in STOP 2 instead of STOP 1, and P1 check ordering is unspecified**
   - **Where:** "Order and stops" table, rows 1–2 (lines 96–97).
   - **Problem:** The column header is "Stop after it?", yet *"Before it, confirm the owner is near AMDServer's console"* sits in row 2 (after P1) (**verified**). Also, P1's Postgres-container egress check and full fail-closed check require P2–P4 units that do not exist yet (**verified**, `07_plan_E7a_stack_v0.1.md:190–191`).
   - **Replacement (rows 1–2):**
     > | 1 | P0, staging on aiserver | **STOP 1:** hash list, pinned inputs, owner approvals, SillyTavern account list and test-card path, and confirm the owner is near AMDServer's console before P1 starts. |
     > | 2 | P1, host preparation | **STOP 2.** Keep one SSH session open while changing SSH/firewalld and test a new session before closing it. Run P1's host/egress checks now; re-run the Postgres-container and full fail-closed checks at STOP 3 once P2–P4 units exist. |

4. **MUST-FIX — Missing owner inputs and P4→P5 `stfront` tailnet-IP sequencing**
   - **Where:** "Pinned inputs" (lines 70–86) and "Order and stops" row 6 (line 101).
   - **Problem:** Because `../SillyTavern/SillyTavern` is off limits (**verified**), the builder cannot know the household/tester SillyTavern account names (P4) or the owner's test cards/flow (P3, P6) unless the owner provides them; omitting this risks the builder probing forbidden paths (**belief**). Also, "Pinned inputs" omits the pgvector Postgres image digest and Tailscale RPM (**verified**), and `stfront` cannot bind `<tailnet-ip>:8000` in P4 before `tailscale up` assigns the IP in P5 (**verified**, `07_plan_E7a_stack_v0.1.md:260–261,306–317`).
   - **Replacement:** Add to **Pinned inputs**:
     > - **Postgres (pgvector):** image from SPM's compose file, pulled by digest; record image ID on both hosts.
     > - **Tailscale RPM:** version, source URL, SHA-256, and verified publisher signature.
     > - **Owner inputs (at STOP 1):** household/tester SillyTavern account names (not committed) and path to owner-authored test card/flow.
     
     In row 6 (P5), add: `After tailscale up, add <tailnet-ip>:8000 (FreeBind=yes) to stfront, restart it, and run P5 checks. **STOP 4.**`

5. **SHOULD-FIX — Contradiction with Plan P8 on S4 vs S8**
   - **Where:** "Read first" (line 21) and "What to produce" (line 137).
   - **Problem:** The brief lists `S1, S2, S5, S6, S8`, whereas Plan P8 (`07_plan_E7a_stack_v0.1.md:346`) lists `S1, S2, S4, S5 and S6` (**verified**), even though the plan defers S4 (line 380, **verified**).
   - **Replacement (line 137):**
     > - the requirements met or deferred, per spec (`S1, S2, S5, S6, S8`; `S4` is deferred in v0.1 despite Plan P8's list—record it as deferred if referenced);

6. **SHOULD-FIX — Unmarked stop before P7, and missing commit IDs in stop reports**
   - **Where:** "Order and stops" row 7 (line 102) and "What to produce: Your report at each stop" (lines 149–156).
   - **Problem:** Row 7 says `no` stop even though P7 cannot start without a household session and separate owner go (**verified**). Stop reports also omit jj/git change IDs and the `stfront` allowlist, which the elephant needs to verify each phase (**belief**).
   - **Replacement (row 7):** `**STOP 5:** write numbers to amdserver/results/ and wait for a household session plus the owner's separate go before P7.`
   - **Replacement (add bullet at line 150):** `- jj/git change IDs committed in this phase (and at STOP 3, the stfront allowlist and any read-only folder write failures);`

7. **WORDING — `LoadCredential=` scope for Postgres, and `dnf` limit for `stfront`**
   - **Where:** "Rules you inherit: AMDServer has no internet" (line 39) and "Confirm these at build time" item 1 (lines 108–112).
   - **Problem:** Item 1 implies `LoadCredential=` for all SPM secrets, whereas rootless Postgres (a user unit) uses Podman secrets or a `0600 --env-file` (**verified**, `07_plan_E7a_stack_v0.1.md:247`). Line 39 restricts `dnf` to plan-named packages (only `Node.js` is named, **verified**, line 138), so `stfront` must use Python/Node unless the owner approves a proxy package (**belief**).
   - **Replacement (line 39):** `` `dnf` from Fedora's repositories is the only exception, and only for packages the plan names (currently Node.js; build `stfront` with Python/Node or ask before adding packages). ``
   - **Replacement (line 111):** `...pick the narrowest non-world-readable owner and mode that work. (For rootless Postgres, use Podman secrets or a 0600 --env-file.)`
