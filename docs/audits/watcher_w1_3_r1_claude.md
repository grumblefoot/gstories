# W1.3 security review, round 1

## Verdict: LGTM with minor notes

The code can merge as is. Do pre-deploy checks 1 and 2 before the Titan window, because the evidence in the brief doesn't cover them.

## Blocking findings

None.

## The five items

**1. `adjtimex(2)`: sound**
- `NoNewPrivileges=yes` is kept (`gsmon-status.service:21`), and `BIN_CHRONYC` is gone.
- By hand calculation, the `_Timex` layout (`gsmon-status:1264-1289`) comes to 208 bytes with the right padding.
- The size guard runs before the call, `argtypes` and `restype` are set, and `modes = 0` makes it read-only.
- The output shape and clamp match `w2/schema.py:431-436`.
- **Estimate:** `max(abs(offset_us), esterror)` is reasonable, but it is an error estimate, not a measured offset.
    - chronyd doesn't use the kernel PLL, so `offset` normally stays 0 and `esterror` supplies the number.
    - `esterror` is chronyd's statistical uncertainty. A large correction still being slewed could therefore read as synced with a small `offset_ms`.
- **If chronyd stops:** the kernel sets `STA_UNSYNC` only once `maxerror` reaches 16 s, about 9 hours at 500 ppm. The default W2 config covers this gap by requiring `chronyd` to be active (`w2_install.sh:185`).
- **`maxerror`:** leaving it out of `offset_ms` is right, since its normal growth could cross the 1000 ms alert between polls.

**2. Other commands: none missed, but `tailscale` is unproven**
- All subprocesses go through `runner`, and only `systemctl`, `journalctl`, `nft` and `tailscale` remain.
- See pre-deploy check 1 for `tailscale`.

**3. Single start: correct**

| Timer-triggered run | What `systemctl start` does |
|---|---|
| Still running | Joins the same job and waits |
| Already finished | Runs once more, harmlessly |
| Not yet triggered | Starts it; a later timer trigger doesn't kill it |

If the run fails, `start` returns non-zero and `apply` exits with the dead-man switch still armed. A successful `start` means `status.json` was written.

**4. Privileges and E-D4: no regression**
- There are no new privileges, root writes, external input or log text. The change removes one root subprocess and its output parsing.

**5. Tests: the listed cases are there, but two guards are weak**
- See notes 1 and 2.

## Before the Titan window

1. **`tailscale` was probably never exercised in the rehearsal.**
   - `runbook_w1_s1.md` never installs it, and its package table (lines 11-18) doesn't list it. If the binary was absent, "0 AVCs" proves nothing.
   - I expect it to be `bin_t` with no transition, but that is unverified. If it does transition, `check` fails and the dead-man switch rolls W1 back, so it fails safe.
   - **Fix:** install it in the guest for the re-run, or check `ls -Z /usr/bin/tailscale` and the policy's transitions on AMDServer.
2. **`synced` depends on `rtcsync` in AMDServer's `chrony.conf`.**
   - Without it, chronyd leaves `STA_UNSYNC` set and the watcher alerts permanently. Fedora's default config includes it, but nothing in the repo confirms it for this host.
   - **Fix:** confirm the setting, then compare `chronyc tracking` (run by hand) with `time_sync` in the re-run and on AMDServer. `w1_build.sh check` prints `time_sync` but never fails on it.

## Non-blocking observations

1. **The "never execute chronyc" assertion can't fail the test** (`test_w1.py:792`). `AssertionError` is an `Exception`, so the collectors' `except Exception` blocks swallow it. Record the commands and assert after `build_status` returns.
2. **The live smoke test passes even if the ABI is broken** (`test_w1.py:923-928`). A failed size guard returns a valid-looking `synced: false`. Assert `ctypes.sizeof(_Timex) == 208`, and call `_read_kernel_timex()` directly to check `ret >= 0`.
3. **The docs don't mention the change.** `SPEC.md:207` should say `offset_ms` is now a non-negative error estimate from the kernel. ANSWERS also asked for the reason `adjtimex` was chosen over `timedatectl`; I found only the code comment.
4. **Don't add `ProtectClock=yes` to this unit later.** Its syscall filter blocks `adjtimex`, so `time_sync` would always read unsynced. A comment in the unit would prevent that.

## Verification basis

- **Read directly:** the charter, the W1.3 ANSWERS entry, all of `gsmon-status`, its service and timer, `w1_build.sh`, the relevant parts of `schema.py`, `test_w1.py`, `SPEC.md` and `w2_install.sh`, `W1_NOTES.md`, and the Proving Ground handoff and runbook.
- **Taken from the brief:** the header constants, `sizeof` values, live `adjtimex` reading and AVC results. `/usr/include` was outside my allowed paths.
- **From experience, not checked here:** chronyd, kernel, systemd and SELinux behaviour.
- **Not done:** I had no way to run commands, so I ran no tests and computed no hashes.
