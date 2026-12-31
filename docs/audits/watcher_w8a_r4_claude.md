# W8a security review, round 4 (`gs-aiserver-status`)

## Verdict: **LGTM with minor notes**

All four Round 3 blockers are fixed, and I found no new blocking issues. The privilege boundary is still sound. Settle notes 1 and 2 before relying on the Proving Ground gate.

**[V]** = verified in the repo files. **[E]** = platform knowledge, not checked on this host.

## Blocking findings

None.

## Round 3 fix status

| Item | Status | Evidence [V] |
|---|---|---|
| B1 `NRestarts` | Fixed | `gs-aiserver-status:113-122, 490-497` requires it only for `.service` units. The timer fixture omits it (`test_w8a.py:67-73`). |
| B2 stop tracking | Fixed | The IDs at `:110-111` match the catalog output in the brief. A crash during stop gives `unknown` (`:698-706`), and the `9d1aaa27…` entry is ignored. The tests hard-code the IDs (`test_w8a.py:721, 751, 784, 797`). |
| B3 `ausearch` date | Fixed | `%m/%d/%y` at `:783`, with `LC_ALL=C` and `TZ=UTC` at `:149`. The test asserts the exact arguments (`test_w8a.py:378`), and the epoch conversion is correct. |
| B4 since-boot counter | Fixed as requested | It is saved, published, reset on reboot, documented and gated (`:1057-1060, 1126, 1141, 1167`; `SPEC.md:741-748`; `W8A_NOTES.md:38-39`). Note 1 covers a remaining gap. |
| NB1, NB2, NB4 | Fixed | `lines_capped` is in the gate, `--quiet` is at `:541`, and the spec is aligned (`SPEC.md:678, 712-721, 848`). |
| NB3 capabilities | Deferred | This is reasonable until it can be tested as root on aiserver. |

## Non-blocking observations

### 1. The IP-filter counter may miss the warning it looks for
**Where:** `gs-aiserver-status:595-608`

- **Cause [E]:** before journald is running, PID 1 logs through `/dev/kmsg`. Those entries have `_TRANSPORT=kernel` and `SYSLOG_IDENTIFIER=systemd`, but no `_UID` or `_SYSTEMD_UNIT`. The once-per-boot warning probably appears that early, because `systemd-journald` and `systemd-udevd` use IP rules themselves.
- **Impact:** on a host without BPF support, the counter could stay at 0 and the gate would pass.
- **Why it isn't blocking:** Fedora kernels normally support this filtering [E]. The guest probes also test it directly, provided at least one target is reachable from the host (`proving-ground:147-171`) [V].
- **Fix:** also accept entries with `_TRANSPORT == "kernel"` and `SYSLOG_IDENTIFIER == "systemd"`, and add both fields to `--output-fields`. Only root can write to `/dev/kmsg`, so `osmon` can't forge these.
- **Check (as root):** `journalctl -b _TRANSPORT=kernel SYSLOG_IDENTIFIER=systemd -n 3 -o verbose`
- **Until then:** require a `host reachable` probe line from `proving-ground start`, and don't treat 0 as proof.

### 2. A forced stop can briefly show as `graceful`
**Where:** `gs-aiserver-status:707-711, 724-746`

A forced stop can still end with `Result=success`: the stop script exits 0 after its warning (`proving-ground-run:47-48`) [V], and systemd treats SIGTERM as a clean exit [E]. The timeout warning may therefore be the only evidence. The code can still write `graceful` in these cases [V]:

- **Journal failed or was capped:** the `systemctl show` fallback runs even though the warning may be unread. This corrects itself once the backlog is read.
- **Warning has no invocation ID:** if the stop event does have one, line 711 writes `graceful`. This doesn't correct itself.
- **Reset after a crash:** `prev_last_stop == "unknown"` (`:731`) lets an already-handled stop be judged again. After `systemctl reset-failed`, a crash could become `graceful` if the unit stays loaded [E].

**Fix:**
- Use the fallback only when the journal read succeeded and wasn't capped.
- Treat any stop in a window with an ID-less warning as `forced`.
- Don't re-judge an invocation that was already handled.

### 3. Tighten the gate in `W8A_NOTES.md:35-39`
- Add `collector_health.status == "ok"`. It currently misses a failed journal read.
- Add one deliberate forced stop, and confirm that `last_stop` is `forced` on two consecutive runs.

### 4. Test gaps
- No test covers `since_last == 0` with `since_boot > 0`, or the counter resetting on reboot. The comment at `test_w8a.py:374` claims persistence, but the fixture replays the warning.
- No test covers `d9b373ed…` with `UNIT_RESULT=timeout` giving `forced`, or checks for `--quiet` and `UNIT_RESULT` in the command.
- The `USER_AUTH` fixtures lack the `\x1dUID="…"` suffix that Fedora's enriched audit format adds [E]. By my trace, the fallback parser still counts these correctly, but a fixture should lock that in.
- The docstring at `test_w8a.py:8` still quotes the old "IP address filtering not supported" text.

## Already good enough

These need no more work: polkit scope, file modes, atomic writes, the size limit, fence-file handling, quoted-value spoofing defences, and installer rollback. I found no path for raw log text into `status.json`.

## Verification basis

- **Read directly:** every file in the brief (for `SPEC.md`, the W8a parts), plus the Proving Ground unit and its two scripts. I traced the logic by hand.
- **Taken from the brief:** the four host check results. I didn't reproduce them.
- **Not run:** the tests, installer and collector, because I only have file-reading tools.
- **Not confirmed:** that these files match commit `fb57fb32`, because the worktree has no readable `.git`.
