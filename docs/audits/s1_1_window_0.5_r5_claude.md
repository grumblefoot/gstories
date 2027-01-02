**Verdict: LGTM.** There are no blocking or should-fix findings. Two optional wording notes follow, and neither affects safety.

I read the three files in the brief, plus `amdserver/e8/h1/gs-update` to check claims about its behaviour. I ran nothing. Points marked **(belief)** come from experience, not the files.

## Question 1: were Round 4's items applied cleanly?

**Yes for both should-fix findings and three of the four notes. Note 6 is applied, but its wording is imprecise (see note 1 below).** I found no new code bug.

| R4 item | Status in 0.5 |
|---|---|
| 1: unconfirmed backstop | **Resolved.** An SSH exception, a nonzero exit code or an unknown last line all return `GUARD_UNCONFIRMED` (lines 471–477). The repeat rule accepts only `NO_INSTALL_DETECTED` (599–603). |
| 2: signals and timeouts | **Resolved.** A signal before `try` arrives before any update has started. A signal inside `try` reaches `finally`, which closes the client and runs the backstop. |
| 3: `sudo env` | **Resolved.** Python's `-I` doesn't hide this variable from `os.environ`. |
| 4: 25 s settle limit | **Resolved.** It is used at line 531 and matches P0. A slower result still fails safely. |
| 5: `pty` after a `no_tty` repeat | **Resolved.** Both pass lines are required before C3 (604–605). |
| 6: journal check before repeating | **Applied, with imprecise wording.** See note 1. |

**The timeout minimums hold up:**
- **C2.2:** I estimate a worst case of about 9 to 9.5 minutes for both modes, from the driver's own limits. That fits in 10 minutes, with little to spare.
- **C5:** 100 minutes covers the 50-minute download and 35-minute install, with room for the follow-up checks.

**Remaining limit:** `SIGKILL` can't be caught, so a runner that sends it still skips the backstop. The 10-minute minimum is the right control for that.

## Notes (optional)

**1. The journal check names words that never appear in the journal (lines 600–602).**
- **Weakness:** `gs-update` writes `REFUSED_LOCKED` and `REFUSED_UNREVIEWED` only to stdout. The journal instead says `another run is active; refused` (line 787) or `unreviewed or installing mark exists; refused` (line 806). B3 also creates these entries on purpose, so `-n 20` may show old, expected ones.
- **Effect:** The operator could miss a real refusal, or stop because of B3's entries. A mistaken repeat is still safe, because the pre-check rejects marks and `gs-update` takes its own lock.
- **Fix:** *"…shows no line ending in `; refused` after 8a's `download failed rc=` line (earlier ones come from B3 and C1)."*

**2. A repeat can be allowed by the rule but refused by the pre-check (lines 393–396, 599).**
- **Path:** If a very fast run finds no updates, it writes `ok_none`. The guard correctly says `NO_INSTALL_DETECTED`, but the next pre-check stops with only `remote script failed rc=1`.
- **Effect:** This is unlikely, and it fails safely.
- **Fix:** Add *"If the repeat's pre-check fails, stop and read `last-run.json`; don't delete it to get past the check."*

## Question 2: is 0.5 a clean LGTM?

**Yes, for the Proving Ground rehearsal and for the owner's go decision.** This satisfies P2's review requirement. The rehearsal (P0), the owner's hash check (P1) and the owner's go are still needed.

If you take the notes, edit the text before the rehearsal so that the rehearsed text is the text that runs. Those two wording changes don't need another review round.

The rehearsal should confirm two things I can't verify from the files:
- The exact systemd SIGKILL wording that C2.2 searches for.
- That the backstop fires over a multiplexed connection with the disconnect-ignoring stub.

This LGTM doesn't authorize a deploy; only the owner does.
