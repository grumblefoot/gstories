Review complete. Files read: the two scripts, this brief (r3), both earlier briefs, both earlier findings, and docs/reviewers/security-architect.md. Line refs are to the files on disk. Machine facts stated in the r2 brief (disable_excludes=`*` verified on dnf5 5.4.10; repoquery --installed --whatrequires covers name+soname) taken as given.

Item 1 — Round 2's finding (timeout bounding the RPM copy): PASS

lemonade_restore_upstream.sh:79 is now `timeout 60 head -c "$((RPM_SIZE + 1))" -- "$SRC_RPM" > "$RPM"` — exactly the requested fix, plus a `--`:

- The path is a `head` argument, so the `open()` of the osmon-controlled source happens inside `head`, after `timeout` has armed. A swapped-in FIFO now takes SIGTERM at 60 s, `timeout` exits 124, and the existing `|| { rm -f "$RPM"; die "copy failed"; }` cleans up and aborts. The hang window from round 2 is closed.
- Large/slow regular files stay bounded at RPM_SIZE+1 bytes, with the timer covering slow-drip reads too.
- Missing file: `head` exits non-zero at its own open, the `> "$RPM"` output (created in root-only 0700 `$WORK`) is `rm -f`'d by the same branch, and the script dies — correct under `set -e`.
- `--` is belt-and-braces here (SRC_RPM is a hardcoded absolute path) and harmless.
- Post-copy chain unchanged and right: chmod 0600 before hashing (80), sha256 (83), size (84), header name/EVR on the copy (86-87), `rm -f` on every mismatch. Residual TOCTOU posture: worst case a root-readable regular file is copied into 0600 storage and dies on digest — no unverified content reaches dnf, no unbounded read, no hang.

Item 2 — Round 1 findings still fixed: PASS

- F1 (undo guard, upstream:156-167): fail-closed — query captured as an `if` condition (set -e-immune), stderr kept, query failure keeps the package (165); repoquery-by-package covers name and soname requires per the verified fact; the `grep -v '^openssl3-libs'` self-exclusion can only bias toward keep; non-package limitation stated in the comment (153-155) and echoed in the undo summary (169).
- F2 (undo order, upstream:142-151): downgrade/install first with the pin bypassed via quoted `'--setopt=disable_excludes=*'`; pin removed (150) only after line 149 confirms the installed EVR is Fedora's; any failure path dies with the pin intact; unexpected-EVR falls into the same die; idempotent in all three CUR states.
- F3 (`disable_excludes=*`): verified on the machine per the r2 brief; the pin comment (109), control check (132), and undo bypasses (143, 145) are consistent, all `*` quoted/eval-safe.
- F4 (bounded copy): fully fixed — see item 1.
- F6 (trap, after_restore:60-62): EXIT trap stops lemond and is registered before `systemctl --user start` (62); INT/TERM exit 130 route through it; nothing before line 60 can start lemond.

Item 3 — Fresh end-to-end pass as root-run code: PASS

Installs only verified content: packages come only from Fedora's signed repos or the digest-verified copy (sha256 + size + header name/EVR checked on the root-owned copy, installed from `$WORK`, never from osmon's path). Nothing is executed or eval'd from osmon-controlled data — all `chk` eval strings are script-literal constants. A hardlink swap can't smuggle a device/socket/dir (hardlinking devices needs privilege; `-f` rejects sockets/dirs); a regular-file swap is digest-gated.

Removes no more than intended: deletes are `$RPM` (fixed path under `$WORK`), the pin file, and `dnf -y remove openssl3-libs.x86_64` gated by the fail-closed dependents check. Undo downgrades lemonade-server rather than removing it. The user script's only mutation is `mv -n` of `~/.cache/lemonade/config.json` to a fixed aside name, with an explicit bail if the aside exists (38-41); nothing is deleted there and `~/.config/lemonade/` is never touched (the ldd loop only reads).

No model load; lemond stays loopback and stopped: only `/api/v1/health` and `/api/v1/models?show_all=true` are called; the run fails unless `all_models_loaded` is 0 (71); lemond runs only between lines 62 and 95 and the EXIT trap covers every exit path, including the FAIL=1 path. The listen check (85-91) requires at least one socket and fails on `0.0.0.0:` or `[::]:`; `pid=$PID,` with the trailing comma can't match a longer pid. Known and accepted since round 1: the listen check is a post-hoc tripwire — the config pinning 127.0.0.1 is the control.

Order/failure safety: root check, version gate (65-68), lemond-stopped check (55-57) all precede mutation; before-state captured (71-72); pin written only after a successful install with the existing-pin guard (100); re-apply self-heals a crash between install and pin; no reachable state worse than 11.5.2 + undo.

Severity ranking
No findings requiring change. Two previously-accepted nits remain, restated for completeness only: F5 (`exec > >(tee -a "$LOG")`, upstream:49 — last lines can truncate, tee's status unchecked) and the post-hoc nature of the listen check. Neither can cause an unverified install, over-removal, a loaded model, or a lingering/non-loopback lemond.

Verdict: LGTM

The one-token FIFO fix landed exactly as specified (with a welcome `--`), all five round-1 fixes are intact in the current files, and a fresh full read surfaces nothing new. The scripts are good to run as documented: root step via the root route (install to /root/run, hash, `sudo bash`), then the user step as osmon; undo keeps the pin unless Fedora's EVR is confirmed back, which the script enforces.
