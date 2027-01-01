Review complete. Files read: the two scripts, the brief, docs/reviewers/security-architect.md, and the 2026-12-31 HANDOFF section. All line refs below are to the files as they sit on disk.

Item 1 — TOCTOU and trust: PASS (one low note)

The core design is right: the digest and size are checked on the root-owned copy ($WORK, 0700, mode 0600 file), not on the source, so a swap between check and copy cannot get unverified content installed. The copy can never be modified after the check (root-only dir). The RPM header check (line 83) runs on the copy too. The only root consumption of an osmon-controlled path is the RPM itself; nothing is executed from osmon's home, and the package scriptlets run from digest-verified content. The trust chain (script hash-pasted via root route → hardcoded digest → copy check) is sound.

F4 (Low) lemonade_restore_upstream.sh:76-77 — the `[ ! -L ]` test covers only the final path component and is itself racy against `install`. If osmon flips the path to a symlink (or a FIFO) between test and copy, root will copy any root-readable target into $WORK: content stays protected by the digest, but a FIFO or huge-file target hangs the script or fills /root (DoS), and the failed copy's contents linger (root-only 0600, so not a leak). Fix: copy through a bounded read (`dd ... count=$((RPM_SIZE+1))`) or open the source fd and fstat it, and delete $RPM on any failure path.

Item 2 — Order and failure safety: PASS

`set -euo pipefail` plus `umask 077` are present; root check and the lemond-stopped check precede any mutation; the version gate (lines 65-68) refuses unexpected states before touching anything; the pin is written only after the install (line 101 after 98), and the "PIN already exists" guard (line 97) prevents clobbering an unknown pin. Failure analysis: openssl3-libs failing leaves stock 11.5.2 (unchanged); the RPM install failing after openssl3-libs adds a harmless package, no pin, undo handles it; a crash between install and pin leaves upstream installed and unpinned, but re-running apply takes the `CUR = UP_EVR` path and writes the pin, so it self-heals. No reachable state worse than 11.5.2-with-undo. `pgrep -x lemond` runs as root and sees all users.
F5 (nit) line 49: `exec > >(tee -a "$LOG")` — tee's exit status is never checked and the last lines can be truncated when the script exits; a wrapper that re-execs through tee would be more reliable. Acceptable on a dev box.

Item 3 — Undo: findings

F1 (Medium — fail-open guard, this is the one that needs a change) lemonade_restore_upstream.sh:147-151 — two problems in the "remove only when nothing needs it" check:
  a. It queries only the soname capabilities. A package that requires openssl3-libs by name (`Requires: openssl3-libs`, e.g. an openssl3 CLI or any compat/meta package installed later) is invisible to `--whatrequires libssl.so.3()(64bit)`, and `dnf -y remove` then cascades and removes those dependents too — removing more than intended.
  b. The trailing `|| true` and `2>/dev/null` make an rpm error (including the case where two positional capability args to `--whatrequires` are not accepted by the installed rpm) indistinguishable from "no dependents", so the guard silently falls through to removal. A guard whose only failure mode is "proceed with removal" is fail-open.
  Fix: include the package names in the query (`rpm -q --whatrequires openssl3-libs libssl.so.3'()(64bit)' libcrypto.so.3'()(64bit)'`), keep rpm's stderr and exit code: on rpm failure, keep the package and report. (I could not execute rpm in this read-only cell to confirm multi-capability `--whatrequires` argument handling — verify on the machine before the run.)
Also note, by design, non-package consumers (the cached engines under ~/.cache/lemonade/bin) are not detected — that matches the pre-apply state, but the undo summary line should say so.

F2 (Low-Medium) lines 137-145 vs 127-129 — undo removes the pin before the downgrade succeeds. If `dnf downgrade` fails (offline, repo hiccup), you are left with upstream installed and unpinned — exactly the silent-downgrade window the pin exists to close, with no signal beyond scrolled-by output. Fix: downgrade/install first, remove the pin only on success.

Otherwise undo is right: it handles CUR=upstream (downgrade), CUR=none (fresh install of the Fedora EVR), and any other EVR (leave), and only touches openssl3-libs when present.

Item 4 — The checks: PASS (one verify-then-possible-change)

- rpm -V filter (line 118): correct. `^.{9}  c ` matches exactly rpm -V's 9-char status field + attribute column, so only config-file mismatches are tolerated; a modified binary (`S.5....T.  /opt/bin/lemond`) is not filtered. Missing configs print `missing ... c path`, which does not match the pattern, so those still fail — conservative, fine. An rpm -V execution error would pass vacuously (no stdout → `! ... grep -q .` is true), but check 116 already proves the package is installed, so the hole is closed by its neighbor.
- ldconfig pattern (line 124): `libssl.so.3 (libc6,x86-64)` cannot match libssl.so.30-style names (the space+paren is required) and pairs correctly with the rpm -q existence check. Good.
- Pin checks (lines 126-129): the `-z` positive check could pass vacuously on a network/metadata error, but the negative control at 128-129 (without the pin, dnf must see 11.5.2) catches exactly that — nice design.
F3 (Low, verify on machine) lines 129 and 106: `disable_excludes="*"`. dnf5 documents `disable_excludes` values as all|main|repos|cache; if `*` is not accepted (it was dnf4 magic), the control check false-alarms and, worse, the documented future-upgrade command in the pin's own comment doesn't disable the pin. Use `disable_excludes=all` unless you confirm `*` works on dnf5 5.4.10 first.
- No check passes when it should fail, given check 116 runs first.

Item 5 — User script: PASS (one nit)

Verified against the brief's constraints: it never loads a model (no /load call; health `all_models_loaded` must be 0 or the run fails); lemond is stopped on every exit via the EXIT trap at line 61, covering all failure paths after start; the only filesystem mutation is `mv -n` of ~/.cache/lemonade/config.json to a fixed .pre-upstream name (line 41), with an explicit bail if the destination exists, and it never deletes anything or touches ~/.config/lemonade/ (the engine ldd calls only read ~/.cache/lemonade/bin); it refuses to run as non-osmon and refuses if lemond is already active. The listen check (lines 83-90) is correct: `[ -n "$LISTEN" ] && ! ... grep -vqE '^(127\.0\.0\.1|\[::1\]):'` passes only when at least one socket exists and every socket is loopback; `[::]:13305` and `0.0.0.0:13305` correctly fail it; `pid=$PID,` with the trailing comma cannot match a longer pid.
F6 (nit) lemonade_after_restore.sh:60-61 — the trap is registered after `systemctl --user start`, and an untrapped SIGINT kills bash without running the EXIT trap, leaving lemond up. Register the trap before line 59 and add INT/TERM. Exposure is bounded (config pins host 127.0.0.1) so this is polish. Also note the listen check is post-hoc: if lemond ever bound broadly, exposure precedes detection; the hardened config is the real control here, the check is the tripwire.

Severity ranking

1. F1 (Medium) — undo's openssl3-libs dependent guard is fail-open (misses name-requires; errors read as "nothing needs it"; dnf -y cascades). lemonade_restore_upstream.sh:147-151.
2. F2 (Low-Medium) — undo deletes the pin before the downgrade can succeed. :137.
3. F3 (Low, verify) — `disable_excludes="*"` may be a no-op on dnf5; breaks the control check and the documented escape hatch. :129, :106.
4. F4 (Low) — source-symlink window lets root copy arbitrary root-readable files (DoS/hang only; digest protects content). :76-77.
5. F5, F6 (nits) — tee truncation; late/untrapped-signal EXIT handler in the user script.

Verdict: CHANGES NEEDED

The apply path is in good shape — the copy-then-hash-on-copy design, install-before-pin ordering, idempotent re-apply, and the pin's negative control are all done right. What must change before a run is the undo path: make the openssl3-libs guard fail-closed and include package-name requires (F1), and move the pin removal after a successful downgrade (F2). F3 needs a five-second live check on aiserver (`dnf -q repoquery --available --setopt=disable_excludes=all lemonade-server` vs `=*`) before the script and its pin comment can be trusted.
