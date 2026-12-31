# W8a security review, round 3 (`gs-aiserver-status`)

## Verdict: **Changes requested**

The privilege boundary is sound, and most Round 2 fixes hold. However, four signals still won't work on a real host. The tests pass because their fixtures use invented or self-referencing systemd and `ausearch` data.

**[V]** = verified in the repo files. **[E]** = platform knowledge, not checked on this host. Each [E] claim has a check command below.

## Blocking findings

### B1. Health is permanently `degraded`, and the fence never shows `verified`
**Where:** `gs-aiserver-status:110-119, 487-489, 656-657`; `test_w8a.py:67-72`

- **Cause:** the new check requires `NRestarts` on every loaded unit [V]. Timers don't have that property [E]. This spec already says so for W1: "Missing `NRestarts` on `.timer` units defaults to `0`" (`SPEC.md:154`) [V].
- **Impact:** the installer always loads `gs-aiserver-status.timer`, so every run fails the check.
    - `units_ok` is false and `collector_errors` is at least 1.
    - `fence` stays `unverified`, even with a healthy VM.
    - `w8a_install.sh check` always fails.
- **Not caught:** the fixture gives timers `NRestarts=0`.

**Fix:** require `NRestarts` only for `.service` units, and remove it from the timer fixtures.

### B2. Stop tracking uses the wrong message IDs and can call a failed stop `graceful`
**Where:** `gs-aiserver-status:107-108, 535-536, 623-626, 683-700`; `test_w8a.py:710, 761-776`

1. **Wrong "stopped" ID.** The code has `9d1aaa27d60140bd96365443afd25d50`. The systemd value is `9d1aaa27d60140bd96365438aad20286` [E].
    - No real stop entry will match, so tracking falls back to `systemctl show`. That data disappears when systemd unloads the stopped unit [E].
    - `last_stop` then stays at its old value, and the gate can't reliably see `graceful`.
    - The tests import the constant from the code, so they can't catch this.
2. **Wrong "failed" ID for crashes.** `be02cf68…` marks a failed *start job*. "Failed with result …" uses `d9b373ed55a64feb8242e02dbe79a49c` [E]. The run 4 fixture pairs the wrong ID with that message.
3. **False `graceful` once the ID is corrected [V].** If qemu crashes during powerdown, the unit result is `exit-code`, `core-dump` or `oom-kill`, but the stop job still logs "Stopped". Line 689 checks only for `timeout` and `signal`, so line 697 writes `graceful`. The spec requires `result == "success"` (`SPEC.md:714-715`).

**Fix:** use systemd's per-invocation result entries instead of the stop-job entry:
- `7ad2d189f7e94e70a38c781354912448` ("Deactivated successfully") means `graceful`, unless that invocation is in the timeout set.
- `d9b373ed…` means `forced` when `UNIT_RESULT` is `timeout` or `signal`, otherwise `unknown`. Add `UNIT_RESULT` to `--output-fields`.
- Hard-code the IDs in the tests, and add a crash-during-stop case.

### B3. Incremental `ausearch` fails once a cursor exists
**Where:** `gs-aiserver-status:146, 769`; `test_w8a.py:366-367`

- **Cause:** `ausearch` parses dates with the locale's `%x`. Under `LC_ALL=C` that is `%m/%d/%y`, a two-digit year [E]. The code sends `%m/%d/%Y` [V], so `12/30/2026` is read as year `20` with `26` left over, and is rejected.
- **Impact:** after the first recorded AVC or auth event, that collector fails on every later run until reboot. New events are never counted. It does show as `degraded`.
- **Not caught:** the test only checks that `boot` is absent from the command.

**Fix:** use `%m/%d/%y`, and assert the exact arguments in the test.

### B4. The IP-filter counter can read 0 when filtering is unsupported
**Where:** `gs-aiserver-status:592-598`; `SPEC.md:740-744`; `W8A_NOTES.md:35-38`

- **Phrases:** they now match the host strings in the brief, and the `init.scope` + `_UID=0` anchor is correct.
- **Remaining problem:** systemd prints the "unit configures an IP firewall" warning only once per boot, for the first unit that uses IP rules [E]. Units such as `systemd-udevd` normally trigger it at boot, before the VM starts.
- **Impact:** one early run counts the warning, then `since_last` returns to 0. The gate reads that 0 after the VM cycle as proof that filtering works. The guest probes in `proving-ground` are a real second layer, but this signal adds false assurance.

**Fix:** keep `ip_filter_unsupported_since_boot` in `state/`, publish it, and gate on that value.

## Host checks (read-only, no root needed)

```bash
# B1: expect no NRestarts line
systemctl show -p Id -p Result -p NRestarts systemd-tmpfiles-clean.timer
# B2: compare the IDs
journalctl --list-catalog | grep -E '^(9d1aaa27|be02cf68|d9b373ed|7ad2d189)'
# B3: the first should give a date error; the second should not
LC_ALL=C TZ=UTC ausearch -m avc --raw --start 12/30/2026 00:00:00
LC_ALL=C TZ=UTC ausearch -m avc --raw --start 12/30/26 00:00:00
# B4: look for "only shown for the first unit"
strings /usr/lib64/systemd/libsystemd-core-*.so | grep -i 'first unit using IP'
```

## Non-blocking findings

1. **A journal backlog looks healthy** (`:555-557, 1106`). The cap keeps the oldest lines and doesn't affect health. A long uptime at install, or a log flood by `osmon`, delays newer events while health stays `ok`. The gate should also require `lines_capped == false`.
2. **Spec drift:**
    - `SPEC.md:678` lacks the `-` before `/var/lib/proving-ground`.
    - `SPEC.md:840` still quotes the old "IP address filtering not supported" text.
    - `SPEC.md:711-716` doesn't describe tracking by invocation.
3. **Capabilities are still unrestricted** (Round 2 NB8). `CapabilityBoundingSet=` and `RestrictAddressFamilies=AF_UNIX` remain good hardening, tested on the host first.
4. **Add `--quiet` to `journalctl`** (`:530-537`), so a "No entries" line can't count as a parse error [E].

## Round 2 fix status

| Item | Status |
|---|---|
| B1 timestamps | Names and `_parse_unix_ts_to_utc` are correct; the property check causes new B1 |
| B2 stop tracking | Split-window logic and `pg_timeout_invocations` are correct; event IDs and result handling are not (new B2) |
| B3 unreadable audit log | Resolved: stderr is capped, drained and never emitted; exact `<no matches>` line and readable log required |
| B4 phrases | Text resolved; the gate logic is not (new B4) |
| NB1 polkit directory | Resolved |
| NB2 incremental audit | Accumulation is correct; the date format is not (new B3) |
| NB3 failed `systemctl` | Resolved: `unverified` |
| NB4 apostrophe and missing `res=` | Resolved |
| NB5 optional path | Resolved in the unit, not in the spec |
| NB6 `PIPE` trap, NB7 timer marker | Resolved |
| NB8 capabilities | Open |
| NB9 cursor names | Resolved |

**Already good enough:** polkit scope, file modes, atomic writes, the 16384 B limit, fence-file handling, quoted-value spoofing defences, and installer rollback. I found no path for raw log text into `status.json` (E-D4).

## Verification basis

- **Read directly:** every file in the brief (for `SPEC.md`, the W8a parts), plus the Proving Ground unit and scripts. I traced the logic by hand.
- **Taken from the brief:** its four host facts. They don't cover timer properties, message IDs, date parsing or the once-per-boot warning.
- **Not run:** the tests, installer, collector and host checks. I only have file-reading tools, limited to the worktree.
- **Not confirmed:** that these files match commit `ae72b6e1`.
- **Before go-live:** run the host checks, fix the four blockers, then do one real graceful stop and one forced stop. Run the collector at least twice after each, with an AVC or auth cursor already saved.
