All four review items checked against the mounted files. Report follows (read-only cell; nothing written to disk).

# W8a SPEC v0.13 fix — Hermes review round 2 (security-architect criteria)

## Verdict: LGTM

All three Round 1 should-fixes (S1, S2, S3) are resolved in W-R19 and covered by W-C15. No new findings; remaining items are optional notes only.

**Hash caveat (verified limitation):** this cell has exec-free tooling, so the brief's SHA-256 (`4dea896f…`) and commit `9a515c03` could not be verified. All findings below are against the mounted files as read.

## Item 1 — S1 fence trailing newline: FIXED (verified)

- W-R19 now matches `^[0-9a-f]{32}\n?\Z` "after allowing the producer's single trailing newline" (`nobility/watcher/SPEC.md:718-719`), against the producer `printf '%s\n' "$inv_after" >"$FENCE_MARK"` (`nobility/proving_ground/proving-ground:216`) — cross-file consistency restored.
- Regex is exactly right: `\Z` (not `$`) anchors to absolute end, `\n?` admits zero or one newline, so a 33-byte `printf` mark passes while `\n\n`, trailing garbage, and >64 B (cap at `SPEC.md:718`) still fail to `unverified`. Fail-safe direction preserved.
- W-C15 requires `fence` to distinguish `verified` "(with newline-terminated `fence.invocation`)" (`SPEC.md:838`). Fixture requirement present.

## Item 2 — S2 ip_filter_unsupported spoofing: FIXED (verified)

- Count is now strictly `_SYSTEMD_UNIT == "init.scope"` **AND** `_UID == "0"` plus the `MESSAGE` substring, with an explicit "never matching client-forgeable `SYSLOG_IDENTIFIER` or `comm=`" clause (`SPEC.md:739-742`). The OR branch is gone.
- `_UID` is in the `journalctl --output-fields` list (`SPEC.md:736`), so the filter has the field to work with — no silent-disabled bug.
- W-C15 hostile fixture list now includes "a forged user-session entry with `SYSLOG_IDENTIFIER=systemd`" (`SPEC.md:838`) and asserts such fixtures "never spoof counts."
- Both `init.scope` and `_UID` are journald-attached trusted fields, not client-supplied (believed from experience; unchanged from Round 1).

Informational only (fail-safe direction, no change requested): `_UID == "0"` confines the count to root's user-manager scope. If the intent is to catch the warning from any user manager, non-root occurrences would be undercounted — a miss, never a spoof. Read as deliberate given a root-probe context.

## Item 3 — S3 honest fence=verified trust boundary: FIXED (verified)

- W-R19 now carries an explicit "Trust boundary (S3)" note: `fence == "verified"` "confirms the mark written by `proving-ground` matches the running unit (informational; not proof against a compromised `osmon`)" (`SPEC.md:721-724`).
- The underlying claim checks out against the repo: `install -d ... -m 2770` of the base dir plus `usermod -aG` of the operator into `gs-proving` (`nobility/proving_ground/pg_host_setup.sh:61-63`), so the mark is osmon/group-writable exactly as documented.
- This is the minimum-fix option (honest documentation) rather than moving mark writing root-side; acceptable — W8a writes nothing to that path and the pre-existing tool trusts it identically, and the wording now stops the rehearsal gate from over-claiming.

## Item 4 — Notes & residual items: delivered, plus one optional leftover (verified)

- `StartLimitIntervalSec=60s`, `StartLimitBurst=12` on the oneshot (`SPEC.md:673`) — rate-limits polkit `start` spam by osmon as suggested.
- Extra sandboxing added: `PrivateDevices`, `ProtectKernelTunables`, `ProtectKernelModules`, `ProtectControlGroups`, `RestrictNamespaces`, `RestrictSUIDSGID`, `LockPersonality` (`SPEC.md:674-677`).
- Temp file now created `O_CREAT|O_EXCL|O_NOFOLLOW` at mode `0600` before `fchmod 0644` (`SPEC.md:686`) — pre-rename window is umask-independent.
- Overflow at 16384 B is explicit fail-closed: keep previous `status.json`, never truncated JSON (`SPEC.md:687-688`).

Not taken (both were optional in Round 1, non-blocking): `CapabilityBoundingSet=` / `SystemCallFilter=@system-service` on the unit, and the installer-`check` assertion that the PAM/audit USER_AUTH rule exists (guards the `auth_failures` silent-zero). Cheap wins the owner may fold in at build time; neither blocks the spec.

## Already good enough — don't re-spend effort

Unit sandbox, polkit start-only rule, root-only `state/` cursors, scontext/exe-only classification, cap/isolation model, and Contract v1.1 alignment (W-R8 / `fb_cred_mismatch` / `fb_counters_invalid`) all re-confirmed consistent with Round 1; nothing regressed in this revision. Bottom line: S1/S2/S3 are closed with matching W-C15 coverage — W8a SPEC v0.13 is ready to build.
