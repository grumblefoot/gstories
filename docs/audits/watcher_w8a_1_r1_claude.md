# W8a.1 Security & D6 Review: Round 1 (Claude Goldfish, final round)

## Verdict: LGTM with minor notes

I found no blocking issues. All five items are implemented as asked. The new filter doesn't drop any signal W8a collects, and I found no new way for an unprivileged user to forge one. N1 is the only note about wrong behaviour; it errs towards `"forced"`, never a false `"graceful"`.

## Blocking findings

None.

## The five items

| Item | Result | Basis |
|---|---|---|
| 1. ID-less warning persistence | **Met** (see N1) | `gs-aiserver-status:716-724` requires `units_ok`, a running state and a valid `pg_invocation`. It appends before the 16-entry trim, so the new ID is never the one evicted. |
| 2. Missing tests | **Met** | `test_w8a.py:983-1077`. By reading, removing the append at line 724 or the `is_new_stop` gate at line 782 would each fail an assertion. |
| 3. `SPEC.md` fallback sentence | **Met** | `SPEC.md:722-726` covers the fallback, its clean-journal condition and the ID-less rule. |
| 4. Journal filter | **Met** (see N2, N3) | `gs-aiserver-status:555-572` matches `SPEC.md:750-755`. |
| 5. `gufo-flash` dropped | **Met** | It is gone from `LISTED_UNITS`. The only mentions left are the explanatory comment (`:57-59`), the `SPEC.md:705` reason and the negative assertion (`test_w8a.py:342`). |

Dropping `gufo-flash` is the safer option: a root service should not depend on replies from `osmon`'s own D-Bus.

## Item 4: could the filter drop a signal?

- **Timeout warnings:** kept. Group 1 has no priority limit, so info-level lines pass.
- **`7ad2d189` / `d9b373ed` stop and fail events:** kept. Group 3 has no priority limit, which matters because "Deactivated successfully" is logged at info.
- **`warn_or_worse_since_last`:** unchanged. Groups 1 and 2 cover exactly what the counter at `:611-614` accepts.
- **IP-filter warning:** kept. From my knowledge of systemd, `bpf-firewall.c` logs "unit configures an IP firewall" at warning level (4), inside the `0..5` range. Groups 4 and 5 cover the normal and early-boot paths.
- **`-b` with the `+` groups:** `journalctl` ANDs the boot match with the whole disjunction, so it applies to every group, not just the first.
- **`--after-cursor`:** the cursor may now point at an entry the filter excludes, including the one left by the installed W8a. Current systemd skips the first result only if it is the cursor entry itself, so nothing is lost.
- **Quiet windows:** the cursor stays where it was and the next run rescans from there. Nothing is double-counted, because nothing had matched.
- **Spoofing:** the parser still checks `_SYSTEMD_UNIT`, `_UID` and `_TRANSPORT` itself, so the filter only reduces volume and is not the only guard.

## Non-blocking observations

**N1. An ID-less warning can be pinned on the wrong invocation** (`gs-aiserver-status:716-724`)
- **Cause:** one window contains an ID-less warning for run A, A's stop, and the start of run B. `pg_invocation` is then B, so B is saved as timed out.
- **Effect:** A is correctly `"forced"`, but B's later clean stop is also reported as `"forced"`.
- **Likelihood:** low, since the warning must lack its ID and a restart must fall in the same window. The first run after the upgrade is most exposed, because it reads the remaining backlog.
- **Fix:** in `collect_journal`, clear a "pending ID-less warning" flag when a later Proving Ground stop event appears, and save `pg_invocation` only if the flag is still set. Don't simply skip when any stop event exists, as that could lose a genuine warning for B.

**N2. The busy-host test doesn't prove groups 3 and 4** (`test_w8a.py:1104-1182`)
- **Group 3:** if it were removed, the timeout warning alone would still give `"forced"`, so the test would pass.
- **Group 4:** the only IP-filter entry in the fixture uses the kernel path (group 5).
- **Fix:** add a busy variant with a `7ad2d189` stop and no warning. Give `systemctl show` empty timestamps so the fallback can't supply the answer, and expect `"graceful"`. Also add one `init.scope` priority-4 IP-filter entry and expect it to be counted.

**N3. `lines_capped` can still be true, legitimately**
- Group 1 accepts every line from `proving-ground.service`. If guest console output reaches that unit's stdout, a noisy or hostile guest could fill the cap and delay the counts. I did not check whether it does.
- This fails safely: the flag is set, the cursor advances, and the fallback is disabled while capped.

**N4. The first window after the upgrade may look odd**
- It resumes from W8a's lagging cursor, so its "since last" counts may include events older than `window.since_at`. This corrects itself.
- **Before using it as the acceptance gate,** wait for two consecutive runs with `lines_capped == false` and `collector_health.status == "ok"`. That also confirms a window with few or no matches exits 0 as root.

**N5. Existing behaviour, unchanged here**
- `warn_or_worse_since_last` will always be 0 for `.timer` units, because timers have no process and so never appear in `_SYSTEMD_UNIT`.
- systemd's own messages about the other listed units are not counted there either. Failures still show in `units.*.result` and `failed_units_count`.

## Verification basis

- **Read directly:** the five files named in the brief. For `ANSWERS.md` I read the first 160 lines, and for `SPEC.md` lines 655-779 and 858-861. I also searched `SPEC.md`, `w8a/` and the test file for stale references.
- **From my knowledge of systemd, not checked here:** the `bpf-firewall.c` log level, `-b` matching, and `--after-cursor` behaviour with filters.
- **Taken from the brief, not re-checked:** the live `journalctl` exit code and OR semantics, the state of `gufo-flash` and `systemd-machined`, and the unit, timer, polkit rule and installer being byte-identical to `28ab3236`.
- **Not done:** I had no shell, so I did not run the tests or compute hashes. My statements about what the tests catch come from reading them. I did not open logs, `.env`, credentials or SillyTavern data, and I changed no files.
