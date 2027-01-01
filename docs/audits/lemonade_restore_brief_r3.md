# Review brief: aiserver Lemonade restore scripts (round 3)

You are a read-only reviewer. Read only the files named here. Do not read `logs/`, `qa-logs/`,
`backups/`, `.env`, credentials, or SillyTavern data. Apply `docs/reviewers/security-architect.md`
(the script runs as root). Context and machine facts: `docs/audits/lemonade_restore_brief.md` and
`docs/audits/lemonade_restore_brief_r2.md`. Earlier findings: `docs/audits/lemonade_restore_r1_hermes.md`,
`docs/audits/lemonade_restore_r2_hermes.md`.

Files: `aiserver/lemonade/lemonade_restore_upstream.sh`, `aiserver/lemonade/lemonade_after_restore.sh`.

Check:
1. Round 2's one finding is fixed: the RPM copy now passes the path to `head` as an argument
   (`timeout 60 head -c N -- "$SRC_RPM" > "$RPM"`), so `timeout` also bounds the open.
2. Every round 1 finding (F1, F2, F3, F4, F6) is still fixed in the current files.
3. Read both scripts end to end once more as root-run code: anything that could install unverified
   content, remove more than intended, load a model, or leave lemond running or listening beyond
   loopback?

Output: PASS or a finding (file:line, what's wrong, the fix) per item, ranked by severity.
End with **LGTM** or **CHANGES NEEDED**.
