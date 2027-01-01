# Review Brief — Watcher W2.1 (Round 1, Hermes) — completed

Scope honored: read-only inspection of the six listed file groups plus the two `.timer` units (referenced by the units) and targeted SPEC sections. `.env`, `logs/`, `qa-logs/`, credentials, and SillyTavern data untouched. All file contents treated as data. No commands executed against the filesystem beyond reading (read-only mount); the pytest suite was read, not run.

## 1. Executable placement & fixed import path — PASS

- Both executables install to `/usr/local/sbin` as `root:root 0755`: `w2_install.sh:53-56` (`SBIN_FILES`), `w2_install.sh:607-611` (`install -o root -g root -m 0755`); `check` verifies `w2_install.sh:759-760`.
- `schema.py` stays `/usr/local/lib/gs-watch/` at `root:root 0644`: `w2_install.sh:49-51, 602-606`; verified at `w2_install.sh:757-758`.
- Fixed import path: `gs-watch-pull:29-41` — with `#!/usr/bin/python3 -IB` (isolated mode: no script dir, no `PYTHONPATH`, no cwd, no `.pyc`), `_resolve_schema_dir` maps `/usr/local/sbin` → `/usr/local/lib/gs-watch` and inserts only that at `sys.path[0]`; repo fallback is the script's own directory. `gs-watch-liveness:18-38` uses the same resolver and loads `gs-watch-pull` strictly from `_SCRIPT_DIR` (`/usr/local/sbin` when installed), whose own module-level code then re-derives `FIXED_LIB_DIR`. No writable path is ever searched.
- Units: `ExecStart=/usr/local/sbin/...` (`gs-watch-pull.service:10`, `gs-watch-liveness.service:8`), tight `ReadOnlyPaths=` including the fixed lib dir and the exact sbin binaries (`gs-watch-pull.service:22-23`, `gs-watch-liveness.service:19-22`), on top of `ProtectSystem=strict`, `NoNewPrivileges`, empty `CapabilityBoundingSet=`, liveness additionally `PrivateNetwork=yes` + `InaccessiblePaths=/var/lib/gs-watch/ssh`.

## 2. apply / rollback migration & backward compatibility — PASS

- Pre-mutation backups: `w2_install.sh:540-564` snapshots `LIB_DIR` (`schema.py` + both legacy `gs-watch-{pull,liveness}` via `LEGACY_LIB_PROGS`, lines 58-61), `SBIN_DIR`, units, config, and known_hosts into `initial/` (once) and `last-apply/` (every run) before the first mutating step (`useradd` at line 570); source-file and symlink pre-checks run even earlier (513-525).
- Legacy removal: `w2_install.sh:612-614` (`rm -f ${LIB_DIR}/gs-watch-{pull,liveness}`).
- `restorecon` on the new sbin files individually (plus `-R` on root-owned lib/etc, non-recursive on state dirs): `w2_install.sh:678-688`.
- `rollback`: `restore_snapshot` (`w2_install.sh:406-447`) restores sbin/lib/legacy by tag, falls back `lib_schema.py → code_schema.py` (421) and `legacy_* → code_*` (438-439) for pre-W2.1 backups, and for a pre-W2.1 `initial/` backup with only `code_*` tags removes the new sbin binaries outright (428-430) and removes legacy lib programs when neither tag exists (441). Timer disable-and-confirm (`do_rollback:463-479`), signal-immunity (`450-452`), loud failure aggregation (`498-501`), and mid-apply ERR trap to `last-apply/` (`567`) are all present.

## 3. check SELinux proofs — PASS

- (a) `check_bin_label` (`w2_install.sh:319-350`): regular-file/no-symlink gate, `stat -c '%C'` type must equal `bin_t` (fails on empty context, e.g. SELinux off), plus `matchpathcon -V` when the binary exists; used at `769-770`.
- (b) Legacy lib programs must be absent (incl. symlink check): `761-768`.
- (c) `check_selinux_domain` (`352-396`): consumes `journalctl -o json --output-fields=_SELINUX_CONTEXT,_SYSTEMD_UNIT` and keeps only records with `_SYSTEMD_UNIT == <unit>` — `init.scope` systemd lifecycle records (which carry `init_t` as PID 1's context and reach `journalctl -u` only via the untrusted `UNIT=` match) are skipped, so it is not fooled; missing/malformed `_SELINUX_CONTEXT` fails, `init_t` fails, any domain other than `unconfined_service_t` fails, and zero matched records fails (391-393). Wired in at `826-827, 844-845`.
- (d) AVC gate `845-871`: `LC_ALL=C ausearch --input-logs -m avc,user_avc -ts <start>`; rc=1 with `<no matches>` → OK; rc=0 → `count_avc_lines` (`^type=(AVC|USER_AVC)`), any count > 0 → FAIL; any other rc → FAIL; `ausearch` missing → FAIL. Fails closed in every error direction.
- (e) `reason=spawn_error` is in the forbidden-journal list (`w2_install.sh:290-302`) and a positive expected line is additionally required per unit kind (`304-315`).

## 4. Tests — PASS

`test_w2.py:863-963` covers: `_resolve_schema_dir` sbin→fixed-lib and repo fallback for both scripts (865-868); unit `ExecStart` + ReadOnly path strings (870-879); `check_bin_label` bin_t/lib_t/usr_t/symlink (897-910); `check_selinux_domain` init.scope-mixed pass, `init_t` fail, unexpected domain fail, only-init.scope fail, empty fail (912-949); `count_avc_lines` (951-963). Migration coverage: per-run rollback restores legacy lib programs and removes sbin binaries (`640-832`), and pre-W2.1 `initial/` with `code_*.absent` only removes sbin binaries, schema, and legacy programs (`834-857`). Plus S5 direct-execution root gate (677-687) and bash syntax check (583-590).

## 5. Docs consistency — PASS

- SPEC header v0.16 (`SPEC.md:3-7`), `W-R1` at `96-100` matches implementation exactly (`/usr/local/sbin` executables `root:root 0755 bin_t` → `unconfined_service_t`; modules `/usr/local/lib/gs-watch/` dir 0755/files 0644); §9 entry `1237-1244` records the first-try rollback with matching root cause (`lib_t`, `init_t`, `ssh_exec_t { execute }` denial, `spawn_error`); Changelog `0.16` at `1248-1251`.
- `W2_NOTES.md:6-34` matches the installed layout, SELinux lesson, migration, and the three check proofs; numbers/placeholders only, no secrets, no real IPs (only `192.0.2.x` TEST-NET in tests and `<lan_ip>` placeholders in docs).

## Findings

Blocking: none.

Significant: none.

Minor notes (no change required):

1. `w2_install.sh:343-348` — the `matchpathcon -V` proof is silently skipped when the (deprecated) `matchpathcon` binary is absent; only a WARN/W2_NOTES:32 claim with no output line. The `stat %C == bin_t` proof remains, so fail-closed integrity is intact; consider emitting an explicit `WARN: matchpathcon unavailable` or a `semanage fcontext -l` comparison if the tool is being retired on the distro.
2. `w2_install.sh:578` — `install -d -o root -g root -m 0755 "$SBIN_DIR"` normalizes the mode/ownership of the shared system `/usr/local/sbin` on every apply. Benign on a stock Fedora box (already `root:root 755`) but it is a drive-by change to a directory that can hold unrelated content.
3. `gs-watch-liveness:28-29` — inserts the schema dir into `sys.path` but never imports `schema` directly (only via the loaded `gs-watch-pull` module, which does its own insertion). Harmless redundancy.
4. `test_w2.py` — no offline test exercises the `do_check` ausearch rc-branch logic (`845-871`); only `count_avc_lines` is unit-tested. Understandable (needs `ausearch`), noted for completeness.
5. `W2_NOTES.md:13` — the pull-unit row lists `ReadWritePaths` but does not enumerate the new `ReadOnlyPaths=` sbin/lib entries (the liveness row mentions its read-only data path). Docs-completeness nit only.

Belief vs. verified: everything above was verified from the listed files with line cites. The distro claims (`/usr/local/lib` → `lib_t`, `/usr/local/sbin` → `bin_t`, `lib_t` → no `init_t` transition) cannot be verified read-only here; they are recorded consistently in `SPEC.md:1237-1244` as a live-box finding, and I accept them on that basis.

## Verdict

LGTM with minor notes
