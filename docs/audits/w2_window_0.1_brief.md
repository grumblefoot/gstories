# Review brief: W2 window runbook, draft 0.1

You are a read-only reviewer (non-Claude second family; the royal chat, Claude, wrote this). Apply
`docs/reviewers/security-architect.md`. Read only these files; do not read `logs/`, `qa-logs/`, `backups/`, `.env`,
credentials or SillyTavern data.

- `docs/plans/drafts/18_plan_E8_W2_window.md` (the runbook under review)
- `nobility/watcher/W2_NOTES.md`, `nobility/watcher/w2/w2_install.sh` (what it installs and how)
- `nobility/watcher/w1/w1_build.sh` lines 380–400 (W1's check of `authorized_keys/gsmon`)
- `docs/plans/drafts/17_plan_E8_W1_window.md` (the W1 runbook this follows, for consistency)

Context: W1 went live on AMDServer on 2027-01-01 (`gsmon` allowed only from aiserver's LAN address, empty key
file). aiserver's root commands run only through the owner's root route (copy to `/root/run`, hash, run as
`osmonadmin`). LAN addresses must never reach git or a transcript.

Check, at most five items:
1. Order and safety: can any step lock the owner out of AMDServer or aiserver, or leave `gsmon` wider open than
   intended (the `from=` line, `restrict`, W1's `check`)?
2. Address handling: does any command or pasted output expose a LAN address? Is the host key's trust path sound
   (aiserver `known_hosts`, compared on AMDServer in C1)?
3. Rollback rules in D and section 5: complete, decided in advance, and do they leave both machines consistent?
4. Root-route commands in B: quoting, `pipefail`, globs under `sudo`, anything that fails silently.
5. Anything missing compared with runbook 17's discipline (hash checks by the owner, records, a fresh check).

Output: for each item PASS or a finding (file:line, what's wrong, the fix), ranked by severity; end with a verdict:
**LGTM**, **LGTM with changes**, or **not ready**.
