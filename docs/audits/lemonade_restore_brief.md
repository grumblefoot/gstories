# Review brief: aiserver Lemonade restore scripts (round 1)

You are a read-only reviewer. Read only the files named here. Do not read `logs/`, `qa-logs/`,
`backups/`, `.env`, credentials, or SillyTavern data. Apply `docs/reviewers/security-architect.md`
(the script runs as root).

## Context

`castle/spm/HANDOFF.md`, section "2026-12-31: aiserver Lemonade 11.5.2 diagnosis", explains the
problem: Fedora 45 replaced the upstream Lemonade RPM v2026.48.3 with Fedora's older lemonade-server
11.5.2, and moved to OpenSSL 4, which breaks Lemonade's downloaded engines that need
`libssl.so.3`. The fix: reinstall the upstream RPM (already on disk; its sha256 and size were
checked against GitHub's release digest), install Fedora's `openssl3-libs`, and pin Fedora's build
out with a dnf5 drop-in.

Facts checked on the machine (take them as given):
- dnf5 5.4.10, with no other excludes set;
- the upstream RPM's user unit is a symlink `/usr/lib/systemd/user/lemond.service` ->
  `/opt/lib/systemd/user/lemond.service`, and its binary is `/opt/bin/lemond`;
- the `lemonade` system account already has the groups and subuids the upstream postinstall adds;
- nothing depends on lemonade-server; version 2026.48.3 sorts above 11.5.2.

The root script runs on a dev box through the "root route": the owner copies it into `/root/run`
(root 0700), hashes the copy, and runs it from osmonadmin. The source RPM sits in the unprivileged
user osmon's home.

## Files

1. `aiserver/lemonade/lemonade_restore_upstream.sh` (root; modes `apply` and `undo`)
2. `aiserver/lemonade/lemonade_after_restore.sh` (runs as osmon afterwards)

## Check these five items

1. **TOCTOU and trust:** the root script reads an RPM from osmon's home. Is the copy-then-hash
   step sound (symlinks, races, the check on the copy, not the source)? Is anything else read from
   a path osmon controls, or run as root from such a path?
2. **Order and failure safety:** `set -euo pipefail`, the `tee` logging, the checks before any
   change, the pin being written only after the install, and the state left behind if any single
   step fails midway. Can a failure leave the box worse off than 11.5.2 with no undo?
3. **Undo:** does `undo` really restore Fedora's 11.5.2 and remove `openssl3-libs` only when
   nothing needs it? Any case where undo fails or removes too much?
4. **The checks:** are the `chk` expressions right (the rpm -V filter, the ldconfig pattern, the
   repoquery pin checks)? Any check that passes when it should fail?
5. **User script:** it must never load a model (gufo-flash runs on the same GPU), must stop lemond
   again, and must only move `~/.cache/lemonade/config.json` aside, never delete or touch
   `~/.config/lemonade/`. Also check the loopback-only listen check.

## Output

For each item: PASS or a finding (file:line, what's wrong, the fix). Rank findings by severity.
End with a clear verdict: **LGTM** (no findings that need a change) or **CHANGES NEEDED**.
