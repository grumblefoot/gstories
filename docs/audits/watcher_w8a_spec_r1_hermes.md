Review complete. Report follows (delivered in chat; this cell is read-only so nothing was written to disk).

---

# W8a SPEC v0.13 + Contract v1.1 fix — Hermes review round 1 (security-architect criteria)

## Verdict: LGTM with changes

No architectural blockers. Three should-fix items (one verified cross-file inconsistency, two spoofing-boundary tightenings) before build; the rest are notes. Verified-from-files vs believed-from-experience is marked per finding.

**Hash caveat (verified limitation):** this cell has no exec capability, so the three SHA-256 values in the brief (`e452edd2…`, `11ee9d21…`, `3fb46b52…`) and commit `a268f9fd` could not be checked. All content findings below are against the mounted files as read; the royal inspector should confirm hashes.

## Item 1 — W8a privilege boundary: PASS (verified)

`SPEC.md:664-741` (W-R19) delivers everything the brief lists:
- Unit hardening `PrivateNetwork=yes`, `PrivateTmp=yes`, `ProtectSystem=strict`, `ProtectHome=yes`, `ReadWritePaths=/var/lib/gs-aiserver-status`, `ReadOnlyPaths=/var/log/audit /var/lib/proving-ground`, `NoNewPrivileges=yes`, `TimeoutStartSec=60`, `MemoryMax=128M`, `TasksMax=16` (`SPEC.md:671-675`). `journalctl`/`systemctl` work fine under `PrivateNetwork=yes` because they use filesystem UNIX sockets (`/run/systemd/...`) — believed from experience.
- Polkit `50-gs-aiserver-status.rules` permits `verb == "start"` on `gs-aiserver-status.service` only, never `stop`/`restart` (`SPEC.md:677-679`). Strictly tighter than the existing `nobility/proving_ground/50-proving-ground.rules:7`, which grants start/stop/restart — good direction, say it plainly: already good enough.
- Atomic `0644` write: random-suffix `O_CREAT|O_EXCL|O_NOFOLLOW`, `fchmod 0644`, `fsync`, `rename`, parent-dir `fsync`, hard `16384` B cap (`SPEC.md:682-684`). Parent dir `0755 root:root` means `osmon` cannot replace or unlink `status.json` (rename needs dir write) — verified reasoning from modes.
- `state/` `0700` root-only with `cursors.json` `0600` (`SPEC.md:685-687`) — osmon can neither read nor tamper cursors.
- E-D4 strict: fixed enums only, everything else `other`, never paths/comm/usernames/free text (`SPEC.md:688-689`).
- W-C15 (`SPEC.md:829`) tests the boundary end-to-end incl. polkit refusal of stop/restart and `w8a_install.sh apply/check/rollback`.

## Item 2 — Hostile-input safety & spoofing: 2 Should-fix, rest PASS

Verified-good:
- `fence` read path: `O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC`, `S_ISREG`, 64 B cap, 32-hex regex; `O_NOFOLLOW` closes the symlink-swap; path components are root-only dirs (`SPEC.md:711-715`).
- AVC split strictly by `type=AVC` + `scontext` label, never `comm=`/`path=` (`SPEC.md:720-724`). SELinux labels are not attacker-writable, so classification is sound; a PG-adjacent qemu type outside the listed set just lands in `system_other` (miscount only, fail-safe).
- `USER_AUTH res=failed` by exact `exe=` (`SPEC.md:737-738`): `exe=` is kernel-written in audit records — not spoofable by the process (believed from experience, standard audit behavior).
- Caps 10000 lines / 4 MiB / 15 s and per-collector isolation with `parse_errors`/`collector_errors`, degrade-never-echo (`SPEC.md:726-741`).
- `last_stop` forced prefix `proving-ground-run: warning: graceful powerdown timed out` matches the producer line `nobility/proving_ground/proving-ground-run:47` exactly, and journal `_SYSTEMD_UNIT` is not client-forgeable (journald rejects client-supplied `_`-prefixed fields — believed from experience).

**Should-fix S1 (verified cross-file bug): `fence` regex rejects every legitimate fence file.** The producer writes the mark with a trailing newline — `proving-ground:216`: `printf '%s\n' "$inv_after" >"$FENCE_MARK"` (33 bytes). W-R19's match is `^[0-9a-f]{32}\Z` (`SPEC.md:713`); Python `\Z` does not allow a trailing newline, so a valid fence always fails the regex and `fence` reports `unverified` forever. Fail-safe, but it permanently kills the only fence-integrity signal the gate depends on ("status.json shows a clean Proving Ground start/stop cycle", ANSWERS.md:49-50) and trains the owner to ignore it — detection erosion is a security cost. Fix in the spec: strip exactly one trailing `\n` after the 64 B read, or require `^[0-9a-f]{32}\n?\Z`, and add a newline-terminated fixture to W-C15.

**Should-fix S2: `ip_filter_unsupported` OR-branch is spoofable by any local process.** Condition is `_SYSTEMD_UNIT == "init.scope"` **or** `SYSLOG_IDENTIFIER == "systemd"` (`SPEC.md:731`). `SYSLOG_IDENTIFIER` is client-controlled in the native journal protocol (believed from experience); a prompt-injected agent running as osmon — explicitly in this plan's threat model — can emit entries tagged `systemd` containing "IP address filtering not supported" and inflate the counter at up to the 10000-line/run cap. Impact is noise/false alerts (when W3 later alerts on it), not a boundary break. Fix: anchor on the unforgeable field — require `_SYSTEMD_UNIT == "init.scope"` (AND, not OR; optionally also `_UID == "0"`) — and add "forged user-session entry with `SYSLOG_IDENTIFIER=systemd`" to the W-C15 hostile fixture list (ANSWERS.md:45 fixtures cover `comm=` fakes but not this).

**Should-fix S3 (document or re-architect): `fence=verified` is forgeable at osmon privilege.** `/var/lib/proving-ground` is `gs-proving:gs-proving 2770` setgid with osmon added to the group (`pg_host_setup.sh:61-63`), and the mark is written by the osmon-run tool under `umask 007` (`proving-ground:15,216`) → the file is osmon/group-writable. An osmon-level attacker can write the current `InvocationID` (public via `systemctl show`) into `fence.invocation` and W8a will report `verified` without any fence check having run. The pre-existing tool trusts the same file the same way, so W8a doesn't weaken anything — but the spec claims spoofing resistance and the rehearsal gate leans on this field. Minimum fix: state the boundary in W-R19 ("`verified` means the osmon-writable mark matches; treat as informational vs an osmon-level attacker"); better: move mark writing to a root-side step.

## Item 3 — Contract v1.1 fix: PASS (verified)

- `CONTRACT_state_file.md:93`: `fb_cred_mismatch` and `fb_counters_invalid` are on §1.3's non-blocking `update_gate` list with close rules (`fb_cred_mismatch` closes on next pull with zero delta; `fb_counters_invalid` closes when `counters.json` is valid again).
- SPEC W-R8 matches: `SPEC.md:315-318` lists both as non-latching/non-blocking; `SPEC.md:332-336` gives the same close rules (plus same-boot-decrease baseline reset) and correctly labels `cred_mismatch_total` self-reported, not proof against a compromised forebuilding account (F-3) — right call; blocking on a self-reported counter buys nothing, as the royal chat said.
- Freeze record delta (`CONTRACT_state_file.md:604-608`) lists both new vectors by name and states 32 total.
- `CONTRACT_state_file_examples.json`: `contract_version "1.1"`; exactly 32 named vectors = 25 `state_json_cases` + 7 `file_predicate_cases`. Both requested vectors present and internally consistent: `valid_forebuilding_stop_with_close_and_other_stop` (line 182 — forebuilding+llm-chat both allowed keys per `CONTRACT_state_file.md:174-175`, close with non-null `bucket_p_mismatch` reason, gate blocked, N4 invariants hold) and `invalid_unknown_unit_key` (line 219, `unknown-unit: "restart"` rejected).

## Notes (non-blocking)

- Cheap hardening add-ons for the oneshot: `ProtectKernelTunables=yes ProtectKernelModules=yes ProtectControlGroups=yes RestrictNamespaces=yes RestrictSUIDSGID=yes LockPersonality=yes` and `CapabilityBoundingSet=` / `SystemCallFilter=@system-service`; plus a unit-level `StartLimitIntervalSec/Burst` to rate-limit polkit `start` spam by osmon (low cost, small win).
- Pin the temp file's `O_CREAT` mode to `0600` before `fchmod 0644` so the pre-rename window is umask-independent.
- Specify overflow behavior at the 16384 B cap: fail closed (keep previous `status.json`, bump `collector_errors`) — never a truncated JSON.
- `auth_failures` "silent zero": if the PAM/audit USER_AUTH rule is missing, sudo/su counts are indistinguishably 0. Have the installer `check` phase assert the audit rule exists.
- `collector_health` counters are global; per-collector counters would ease attribution. Isolation-as-specified (no crash cascade, no echo) is fine.

Summary: the design's core instincts are right and much of it is already good enough — don't spend more effort on the sandbox, cursor protection, scontext/exe classification, or the Contract/W-R8 alignment, all of which check out. Spend it on S1 (fence newline — a verified spec bug), S2 (one-character logic fix), and S3 (honest boundary doc).
