# Review brief: aiserver Lemonade restore scripts (round 2)

You are a read-only reviewer. Read only the files named here. Do not read `logs/`, `qa-logs/`,
`backups/`, `.env`, credentials, or SillyTavern data. Apply `docs/reviewers/security-architect.md`
(the script runs as root). Context and the machine facts are in `docs/audits/lemonade_restore_brief.md`;
round 1's findings are in `docs/audits/lemonade_restore_r1_hermes.md`.

Files: `aiserver/lemonade/lemonade_restore_upstream.sh`, `aiserver/lemonade/lemonade_after_restore.sh`.

Facts checked on the machine since round 1 (take them as given):
- dnf5's `disable_excludes` accepts `*` ("no excludes filtering is applied at all", man dnf5.conf);
  with `--setopt=excludepkgs=lemonade-server`, `repoquery --available lemonade-server` returns
  nothing, and adding `'--setopt=disable_excludes=*'` returns 11.5.2;
- `dnf -q repoquery --installed --whatrequires <pkg>` resolves the package's provides (sonames
  included) and exits 0 with empty output when nothing requires it.

Check these five items:
1. F1 fixed: the undo's openssl3-libs check is fail-closed and covers name and soname requires.
2. F2 fixed: undo downgrades first (bypassing the pin for that call) and removes the pin only after
   the installed version is confirmed as Fedora's; a failed downgrade leaves the pin.
3. F4 fixed: the RPM copy is a bounded, timed read, and the copy is deleted on any mismatch.
   Does `head -c` with `< "$SRC_RPM"` under `set -e` behave right, including on a FIFO or a missing file?
4. F6 fixed: the user script's trap is set before `systemctl --user start`, with INT/TERM.
5. Did any fix introduce a new problem anywhere in either script (quoting, `set -e` traps, order)?

Output: for each item PASS or a finding (file:line, what's wrong, the fix), ranked by severity.
End with **LGTM** or **CHANGES NEEDED**.
