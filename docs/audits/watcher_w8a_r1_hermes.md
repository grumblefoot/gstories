Review complete. I read all nine brief-listed files (reviewer charter, SPEC.md v0.13 W-R19/W-C15, the collector, unit files, polkit rule, installer, notes, tests). Verdict and findings below.

## Verdict: Changes requested

Two blocking findings (both in the collector's hostile-input handling), plus non-blocking notes. The unit files, polkit rule, installer, and atomic-write discipline are solid and match the spec.

---

## Blocking

**B1. AVC audit parsing matches inside quoted values — local unprivileged attacker can spoof bucket counts**
`nobility/watcher/w8a/gs-aiserver-status:111-118, 644-670`

The kernel audit log quotes untrusted strings: `name="/tmp/a b type=AVC x"`. The regexes `AUDIT_TYPE_AVC_RE` and `AUDIT_SCONTEXT_RE` use `(?:^|\s)` boundaries, which also match *inside* quoted `name=`/`path=` values, and `.search()` returns the **first** occurrence. In an AVC record, `name=`/`path=` appear **before** the real `scontext=`. Attack path: an attacker in any confined context (the spec's "foothold" position, e.g. a service account) creates a file literally named `x scontext=system_u:system_r:passt_t:s0 y`, triggers an ordinary denial on it, and the line is classified into `proving_ground` instead of the real bucket. This violates the spec's explicit "NEVER `comm=` or `path=`" matching rule (SPEC.md:729-733) and W-C15's "never spoof counts" (SPEC.md:838). The `res=`/`exe=` regexes in `collect_auth_failures` (lines 117-118, 711-732) share the same quote-blindness; USER_AUTH is kernel-generated so exploitation is limited there (comm ≤ 15 chars can't carry `exe="/usr/bin/sudo"`), but the same fix should apply.
Fix: strip quoted spans before scanning, e.g. `line = re.sub(r'"[^"\n]*"', '""', line)` (and handle the `msg='...'` single-quoted section) before applying all four audit regexes. Add a hostile fixture with a crafted `name="… scontext=system_u:system_r:passt_t:s0 …"`.
Verified: regex/parse logic from source; audit quoting behavior from kernel audit format (believed from experience, consistent with the spec's own "never path=" rule).

**B2. Reboot silently reclassifies a persisted `forced` PG stop as spurious `graceful`**
`nobility/watcher/w8a/gs-aiserver-status:303-308` + `:556-568`

`_load_cursors` preserves `last_pg_stop` across a boot-id change but **drops** `last_pg_stop_at`, so after reboot `prev_stop_at=None`. Systemd reports `InactiveEnterTimestampUSec` = boot time (non-null "inactive since boot") with `Result=success` for a unit inactive since startup, so the graceful branch (`cur_stop_at != prev_stop_at or prev_last_stop == "unknown"`) fires and overwrites a persisted `"forced"` with `"graceful"` — reporting a stop that never happened this boot and erasing forced-stop evidence, which is W8a's core Proving Ground signal. Spec (SPEC.md:710-715) requires graceful to be grounded in *that invocation* (result==success, no timeout warning); post-reboot there is no invocation to ground it in.
Fix: persist `last_pg_stop_at` in the preserved dict as well, and on a boot-change `cursor_reset` keep the previous `last_pg_stop` unless the stop timestamp provably belongs to the current boot (e.g. gate against boot start via `stat /proc/1` or journal evidence). Add a boot-id-change fixture test.
Verified: logic traced end-to-end; systemd boot-time InactiveEnterTimestamp behavior believed from experience (test fixture `pg_stop_usec=0` masks this — real systemd rarely emits 0 for inactive units).

---

## Non-blocking

1. **Capped runs return rc=0 and callers ignore `_capped`** (`gs-aiserver-status:192-199, 375, 614-618, 696-700`): a byte-capped `systemctl show` silently leaves later units at `not-found` default and `pg_inv=None` instead of degrading `collector_health`. Journal path handles it; units/audit paths should too.
2. **Truncated journal tail line counts as `parse_errors`** (`:478-485`): a 4 MiB burst flips `status=degraded`, which also makes `w8a_install.sh check` fail via `validate_status_file` (`w8a_install.sh:112-115`) — transient, cosmetic.
3. **`window.since_at` echoed without format validation** (`:784-786`): only `isinstance(str)`. Root-only state file, so low risk, but a corrupt 4 KiB state could echo arbitrary ASCII into world-readable `status.json`, and non-ASCII crashes `encode("ascii")` at `:913`. Validate against `^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$`.
4. **Silent audit line caps** (`:644, :707`): `[:AUDIT_MAX_LINES]` truncates `avc_since_boot`/auth scans with no capped flag (journal has `lines_capped`). since-last recovers via the cursor; since-boot undercounts.
5. **Polkit rule has no session check** (`50-gs-aiserver-status.rules`): `verb == "start"` + `user == "osmon"` is exactly per spec, but consider `subject.active && subject.local`. Note `osmon` can spam starts up to `StartLimitBurst=12/60s` and starve timer runs (accepted design, informational).
6. **Installer nits**: `trap '' … PIPE` set at `w8a_install.sh:184` is never cleared on the success path (`:210` clears only ERR/INT/TERM/HUP — harmless); `do_check` requiring `collector_health=ok` is flaky under transient ausearch timeouts (see note 2).
7. **`W8A_NOTES.md:43` mismatch**: claims rollback verifies `is-active`/`is-enabled` for both timer and service; `w8a_install.sh:132-143` only checks the timer.
8. **Test docstring overstates coverage** (`tests/test_w8a.py:13-16`): claims a `validate_status_file` helper test and a "failed re-apply restoring prior version" test — neither exists (file ends at line 426 with the stuck-timer case); claims reboot-reset cursor coverage — also absent. Also missing: second-run assertion that `--after-cursor` is reused, any exercise of the real `_default_capped_runner` streaming cap/timeout (all fixtures are fake runners), the B1 injection fixture, and the B2 boot-change fixture. Coverage that *does* exist (hostile journal/audit fixtures, fence verified/unverified/stopped incl. symlink and double-newline, graceful/forced/unknown, since-last vs since-boot cursors, monkeypatched overflow fail-closed, sourced-mode rollback with fake systemctl) is genuinely good.

---

## Per-item confirmations (what checks out)

1. **Spec invariants in `gs-aiserver-status`**: `#!/usr/bin/python3 -IB` (`:1`), stdlib-only imports, fixed binary paths (`:50-52`), caps 4 MiB/10000/15 s (`:36-42`), `stderr=DEVNULL` + sanitized env (`:138-145`), `ip_filter` anchored on `_SYSTEMD_UNIT=="init.scope"` AND `_UID=="0"` (`:504-513`), fence `O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC` + `S_ISREG` + 64-byte cap + `^[0-9a-f]{32}\n?\Z` + InvocationID compare (`:107, 222-234, 543-554`), 16384-byte fail-closed keeping previous file (`:914-916`), random-suffix `O_EXCL|O_NOFOLLOW` 0600 → `fchmod` → `fsync` → rename → dir `fsync` (`:241-280`). Cursor behavior: no advancement on rc!=0/timeout; capped reads advance only to the last fully-parsed line, so the truncated tail is re-read next run — acceptable, though see note 1/2.
2. **Units/polkit**: service has every W-R19 item incl. `StartLimit*=12/60s` in `[Unit]` (correct placement), `PrivateNetwork=yes`, `ProtectSystem=strict`, minimal `ReadWritePaths`/`ReadOnlyPaths`; timer matches spec exactly. Nothing breaks the three tools: systemctl's bus socket is a filesystem AF_UNIX (unaffected by netns isolation), journalctl reads `/run/log/journal`/`/var/log/journal` read-only under `ProtectSystem=strict`, and `ausearch` reads files under `ReadOnlyPaths=/var/log/audit` (no netlink needed). Polkit grants `start`-only on the exact unit name for `osmon`.
3. **Installer**: root-gate on direct run, `W8A_*` overrides honored only when sourced (`:16-30`); ERR/signal trap set *after* backups, mid-apply rolls back to `last-apply/`; `initial/` written once, `last-apply/` each run, with `.absent` markers; rollback disables timer and verifies `is-active`+`is-enabled`; `PURGE_DATA` gated to initial rollback; `validate_status_file` uses `O_NOFOLLOW`+`S_ISREG`+16385 probe+exact key set; `do_check` verifies modes, symlinks, timer state, and osmon read/no-read/write matrix via `runuser`.
4. **E-D4**: no path leaks raw attacker strings into `status.json` (all values clamped enums/ints/validated timestamps, ASCII-encoded); hostile fixtures (ANSI, binary-array MESSAGE, malformed JSON, forged SYSLOG_IDENTIFIER, `_UID=1000` init.scope) provably don't spoof or crash. The one spoofing hole is B1; the one evidence-loss hole is B2.
5. **Tests/notes**: see item 8 and 7 above.
