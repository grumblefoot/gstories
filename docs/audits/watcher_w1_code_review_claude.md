# D6 code review: watcher W1 (commit 1c48fae), Claude, cross-family

Reviewer: Claude security-architect subagent, run by the royal chat, 2026-12-30, as the optional extra
review for a root-level AMDServer step (AGENTS.md, build-chat flow). Reviewed an exact export of
`1c48fae`. The royal chat re-checked B1 (`sshd -T` on aiserver's OpenSSH 10.6p1 prints `AllowUsers`,
`PermitTTY` in CamelCase; the script greps lowercase) and B2 (`'²'.isdigit()` is True and `int('²')`
raises): both confirmed.

## 1. Hash check

All seven files match HANDOFF.md:
- `gsmon-dump` `3136e8af…28d3`
- `gsmon-status` `ce6ed772…20ac`
- `gsmon-status.service` `e68876c2…ab43`
- `gsmon-status.timer` `bdde469d…9e79`
- `50-gs-caps.conf` `99390e7f…0e82`
- `gs-app-logs.logrotate` `b8e1cb85…a596`
- `w1_build.sh` `b3aea732…3caf`

SPEC.md is identical to the branch (`59741060…089f`). All 24 tests pass.

## 2. Verdict: Not ready

Two small blocking fixes, then a short re-review of the diff. The design is sound, and the lockout risk
is low.

## 3. Findings

**B1 (blocking): `check` greps lowercase keywords, but OpenSSH 10.6p1 prints CamelCase**
(`w1_build.sh` 217–256).
- Run against a scratch copy of the real sshd layout, the script's greps give these results:
  - "amdserveradmin in AllowUsers", "gsmon@IP" and all 9 gsmon restrictions FAIL;
  - the two negative checks PASS without testing anything.
- Deploy fails safe (the dead-man rolls back). The danger is someone "fixing" it by deleting the
  failing checks, which would leave the vacuous ones in place.
- **Fix:**
  - lowercase the keyword column (`awk '{ $1 = tolower($1); print }'`);
  - match the gsmon line whole (`grep -qx "allowusers gsmon@${ip}"`, so `10.0.0.10` can't pass for
    `10.0.0.1`);
  - add a test that parses `sshd -T` output captured from a scratch config;
  - record AMDServer's `rpm -q openssh-server` before deploy.

**B2 (blocking): `spm-postgres` parsing lets a taken-over `spm` crash the writer or poison
`status.json`** (`gsmon-status` 274–278, 395–409).
- `isdigit()` accepts Unicode digits and any length, and `int()` sits outside the `try`:
  - `²` or a 5000-digit value crashes the run, so no status is written;
  - a 400-digit value is written into `status.json`.
- Output is read without a limit.
- W-R4 and W-C4 forbid this.
- **Fix:**
  - wrap all parsing and return the failed triple on any error;
  - accept only `^[0-9]{1,10}\Z` ASCII up to 4294967295 (same rule for system units);
  - cap the child's stdout at 4096 bytes via Popen, then kill it;
  - add tests for `²`, a 5000-digit value, a 400-digit value and oversized output.

**S1 (should-fix): one failing collector loses the whole status.** Isolate each section with its safe
default:
- units: failed
- `gpus`: `[]`
- drops: `egress_rules_active=false`
- `time_sync`: unsynced

**S2 (should-fix): kernel error counts can be spoofed through process names.**
- The kernel prints `comm` in segfault lines, so processes named `mce`, `aer:` or `amdgpugpu reset`
  bump the counts. They also probably match normal boot lines.
- **Fix:**
  - anchor to the kernel's own message prefixes: `^mce: \[Hardware Error\]`, the PCI-address AER
    pattern, and the amdgpu PCI-address patterns (or use `_KERNEL_SUBSYSTEM=pci`);
  - add tests with spoofed lines;
  - record fresh-boot counts at discovery.

**S3 (should-fix): logrotate runs daily, not only as a safety net.** SPM rotates itself at
10 MB × 5. Use `size 50M` instead of `daily` plus `maxsize`. After deploy, run `logrotate.service`
once and check for AVCs (`var_lib_t`).

**S4 (should-fix): rollback is wrong after a second `apply`, and a failed `apply` leaves partial
changes.**
- Add `.absent` markers.
- Add `trap do_rollback ERR` until the dead-man is armed, or call rollback from the `sshd -t` failure
  path.
- Remove or list the leftover state files.

**S5 (should-fix): `cancel` doesn't require `check`, and 5 minutes is tight.**
- `cancel` runs `do_check` first and refuses if it fails.
- Consider `--on-active=10m`.
- `reset-failed` the dead-man units first.

**S6 (should-fix): the root service has few limits.**
- Add `MemoryMax=256M`, `TasksMax=32`, `ProtectSystem=strict` with `ReadWritePaths=/var/lib/gsmon`,
  `ProtectKernelModules`, `RestrictSUIDSGID` and `LockPersonality`. Try `NoNewPrivileges=yes`, or
  document why not.
- Don't use `PrivateNetwork` (nft would see an empty namespace) or `ProtectHome=yes` (hides
  `/run/user/986`).
- Timeouts: either lower the per-call timeouts or raise `TimeoutStartSec` to 120 s.

**Notes:**
- **N1:** use absolute command paths.
- **N2:** gaps in `check`:
  - the modes of `20-gsmon.conf` and `authorized_keys`;
  - SELinux labels and AVCs;
  - H1's gsmon drop rule (W-C5);
  - effective journald values;
  - `set -e` aborting `check` early.

  Also say that "gsmon refused elsewhere" is proven at W2.
- **N3:** avoid the DESCRIPTION column (`systemctl show -p Id -p ActiveState`).
- **N4:** limit hash category keys at W4.
- **N5:** remove a stale `update_packages.txt`.
- **N6:** W2's validator must accept `gatehouse-*` keys as `not-found`.
- **N7:** a recreated `detail/` fails closed. Acceptable.
- **N8:** send `gsmon-dump`'s fd 2 to `/dev/null`.
- **N9:** split `disable --now` in rollback.
- **N10:** the JSON form of cgroupsv2 set elements is a discovery item (fails safe).

**Test gaps:**
- `sshd -T` parsing
- Unicode, huge and oversized `NRestarts`
- spoofed kernel lines
- a second `apply`
- the kernel fixture's `kernel: ` prefix (`-o cat` never prints it)

## 4. Checked and sound

- **`AllowUsers` lines add up**, verified by the man page and `sshd -T`, so the admin can't be locked
  out by it. `Match` doesn't carry into later files, and `Match all` is present.
- **Lockout ordering:**
  - `sshd -t` before the reload;
  - the dead-man armed before the reload, from a root copy;
  - rollback restores sshd first.
- **`gsmon-dump`:**
  - ignores argv and reads only `SSH_ORIGINAL_COMMAND`;
  - exact allowlist, no traversal;
  - opens with `O_NOFOLLOW|O_NONBLOCK`, checks `S_ISREG`, and enforces the caps;
  - any other input gets silence and a non-zero exit.
- **`gsmon-status` I/O:**
  - atomic writes with `fchmod 0640`, `fchown root:gsmon` and `fsync`;
  - no `shell=True`; every call has a timeout and a clean environment;
  - the spm child drops privileges and has a 3 s timeout;
  - the nft check meets W-R4.
- **Schema** matches W-R5.
- **E-D4, E-D8 and no IPs in git:** all clean.
- **SELinux default labels, journald values, logrotate `su`, and unit ordering:** all sound.
