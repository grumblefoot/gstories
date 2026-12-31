# W8a security review, round 2 (`gs-aiserver-status`)

## Verdict: **Changes requested**

The privilege boundary is sound: sandbox, polkit scope, file modes, atomic writes and E-D4. Both round 1 fixes work as written.

The problem is that several signals look healthy or stay blank when they aren't working. The offline tests miss this because their fixtures invent the systemd and `ausearch` output.

**[V]** = verified in the repo files. **[E]** = from platform knowledge, not checked on this host.

## Blocking findings

### B1. `last_stop` can never become `graceful`, so the Proving Ground gate can't pass
**Where:** `gs-aiserver-status:359-360, 399-402, 571-577`; `SPEC.md:706-707`; `test_w8a.py:62-69`

- **Wrong property names:** the collector asks for `ActiveEnterTimestampUSec` and `InactiveEnterTimestampUSec` [V]. The systemd properties are `ActiveEnterTimestamp` and `InactiveEnterTimestamp`, and `systemctl show` silently omits unknown names [E].
- **Result:** every `last_start_at` and `last_stop_at` is `null`, and the graceful branch needs both [V]. `W8A_NOTES.md:37` requires `last_stop == "graceful"`.
- **Not caught:** missing properties don't raise `collector_errors`, so `check` still passes [V].
- **Renaming isn't enough:** `proving-ground.service` isn't enabled at boot [V]. systemd can unload an inactive, unreferenced unit, which loses its timestamps [E].

**Fix:**
1. Use the real names with `--timestamp=unix`, and parse `@<seconds>`.
2. Count a missing expected property on a loaded unit as a collector error.
3. Take the Proving Ground's last stop from systemd's own journal entries, as described in B2.

**Confirm on the host**, once while the VM runs and again after a stop:
```bash
systemctl show --timestamp=unix -p ActiveEnterTimestamp -p InactiveEnterTimestamp \
  -p ActiveEnterTimestampUSec -p InvocationID proving-ground.service
```

### B2. A forced stop can be overwritten as `graceful`
**Where:** `gs-aiserver-status:526-531, 569-581, 911-916`

This is hidden today by B1 and goes live once B1 is fixed. `SPEC.md:713-714` requires "no timeout warning in that invocation", but the code only checks the current journal window [V].

**Attack path:**
1. The stop script logs the timeout warning and exits 0 (`proving-ground-run:47-48`), while the unit is still `deactivating`.
2. A collector run lands there. It records `forced`, saves the *old* stop time and moves the cursor past the warning.
3. The next run sees a new stop time, `result=success` and no warning, so it writes `graceful`.

The window is short, but `osmon` can trigger up to 12 runs a minute through polkit.

**Related errors [V]:**
- A crash (`exit-code`, `oom-kill`, `core-dump`) keeps an earlier `graceful`. The spec says `unknown`.
- An old warning in the same window marks a later clean stop as `forced`. This is most likely on the first `-b` run.

**Fix:**
1. Add `_SYSTEMD_INVOCATION_ID`, `INVOCATION_ID`, `UNIT` and `MESSAGE_ID` to the journal fields.
2. Tie the warning and the stop result to one invocation ID, and save that ID with the verdict.
3. Accept systemd's stop entries only from `init.scope` with `_UID=0`.
4. Set `unknown` for any other new stop result.
5. Test a run that lands between the warning and the stop, and a crash after a graceful stop.

### B3. An unreadable audit log reports zero denials and `ok`
**Where:** `gs-aiserver-status:644-645, 722`; `w8a_install.sh:297-302`

- **Cause:** exit code 1 with empty output is treated as "no events" [V]. `ausearch` also exits 1 when it can't open the log [E], and stderr is discarded [V].
- **Impact:** an SELinux or permission problem gives zero AVCs, zero auth failures and `collector_health: ok`. The installer check passes too.
- **Precedent:** W1.1 round 2 raised the same flaw for `journalctl` (`watcher_w1_1_r2_claude.md:41-43`), and it was fixed there.

**Fix:**
1. Before accepting exit 1, open `/var/log/audit/audit.log` read-only and confirm it is a regular file. If that fails, count a collector error.
2. Better still, capture a small capped stderr and accept only the exact `<no matches>` text. Never write that stderr to the output.
3. Add a test for exit 1 with an unreadable log.

### B4. The "IP filtering unsupported" phrase looks like a paraphrase
**Where:** `gs-aiserver-status:98, 522`; `SPEC.md:741`

- **Source:** the earliest mention I found is a reviewer's own wording, "no systemd warning that IP address filtering is unsupported" (`proving_ground_r4_claude.md:62`) [V]. `ANSWERS.md:35` later put it in quotes as systemd's message.
- **Actual text:** I recall something like "configures an IP firewall, but the local system does not support BPF/cgroup firewalling" [E].
- **Impact:** if so, this counter is always 0. The gate reads 0 as proof that the VM's network fence works.

**Fix:** take the exact text from the installed systemd, then update the spec, code and fixture:
```bash
strings /usr/lib/systemd/libsystemd-core-*.so /usr/lib/systemd/libsystemd-shared-*.so | grep -i firewall
```

## Non-blocking findings

**Worth fixing in the same pass**
1. **The installer changes a system directory** (`w8a_install.sh:199`). `install -d -m 0755` resets owner and mode on the existing `/etc/polkit-1/rules.d`, and rollback doesn't restore them. Fedora normally ships it closed to ordinary users [E], so `osmon` could then read the rules. Create it only if missing; `pg_host_setup.sh:70` leaves it alone.
2. **An audit flood hides newer events until reboot** (`:628, 661, 715, 729`). Each run reads from boot, and the cap keeps the oldest records. Desktop `passt` runs have already caused denials, so `osmon` may be able to fill it. Health does show `degraded`, but new counts stay 0. Read from the last cursor and keep the since-boot total in `state/`.
3. **A failed `systemctl` call reports `fence: "stopped"`** (`:371-380, 412, 565`), even if the VM is running. Use `unverified`.
4. **An apostrophe inside `acct=` hides an auth failure** (`:122, 745-751`). The match ends early, `res=` is lost and no parse error is counted. Count a missing `res=` as a parse error.

**Minor**

5. `ReadOnlyPaths=/var/lib/proving-ground` has no `-` prefix, so a missing directory stops the whole collector from starting [E].
6. `apply` doesn't trap `PIPE` (`w8a_install.sh:188`), so a broken output pipe could end it without rollback.
7. A failed re-apply leaves the timer enabled even if it was disabled before.
8. The service keeps full root capabilities. Consider `CapabilityBoundingSet=CAP_DAC_READ_SEARCH` and `RestrictAddressFamilies=AF_UNIX`, tested on the host first.
9. Cursor field names differ between `SPEC.md:691` and the code (`avc_cursor`, `auth_cursor`).

## Already good enough

| Area | Result |
|---|---|
| Round 1 B1 (quoted-value spoofing) | Resolved, with a regression test |
| Round 1 B2 (reboot erases `forced`) | Resolved for the reported case, with a test; B2 above is a different path |
| Round 1 capped output, `since_at` and notes mismatch | Resolved |
| E-D4 | No path found for raw log text into `status.json` |
| Runner | Byte cap, timeout, clean environment and fixed paths are correct |
| File handling | `O_NOFOLLOW`, regular-file check, atomic write and the 16384 B fail-closed limit are correct |
| Fence check | Regex, newline handling and `InvocationID` match agree with the producer |
| Polkit | `osmon` gets `start` on this one unit only |
| Units | Match the spec's directives |
| Installer | Root gate, sourced-only overrides, snapshots and the timer/service rollback checks are sound |

## Verification basis

- **Read directly:** every file in the brief, plus the Proving Ground scripts, `ANSWERS.md` and earlier audits. I traced the logic by hand.
- **Not run:** the tests, the installer and the collector; this session has no shell.
- **Not confirmed:** that these files match commit `ca03304a`.
- **Not checked on the host:** systemd's property names and message text, `ausearch` exit codes, polkit directory modes, and SELinux behaviour with `NoNewPrivileges=yes`. File access is limited to the worktree.
- **Before go-live:** run the B1 and B4 commands. After the fixes, do one real graceful stop and one forced stop on aiserver.
