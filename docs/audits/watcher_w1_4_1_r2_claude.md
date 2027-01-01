# W1.4.1 Security & D6 Review: Round 2 (Claude Goldfish, final)

## Verdict: LGTM with minor notes

All five items are done, and nothing needs to change before merge. Settle notes 1 and 2 before the window.

## Blocking findings

None.

## The five items

**1. Spec and notes catch-up: pass**
- The attacker table (`SPEC.md:67`), W-R4 (`:149-166`), W-C4 (`:867`) and changelog `0.14` (`:958-962`) all describe the cgroup2 rule.
- `W1_NOTES.md:53` adds the `pg_isready` check, and `:86-88` updates the discovery bullet.
- A search of `SPEC.md` and `W1_NOTES.md` found no instruction to use the old query. The remaining mentions prohibit it or record history.
- The W-R4 mapping matches the code (`gsmon-status:599-627`).

**2. Meaning and trust limits: pass**
- `SPEC.md:160-166` states all four limits: process presence only, crash loops can read `active`, `restarts` is always `0` with no alert allowed on it, and `spm` can spoof the field.
- In `w2/schema.py`, `restarts` is only range-checked (`:361`).

**3. Tests: pass**
- **Symlinked unit directory (`test_w1.py:391-402`):** this really tests the guard at `gsmon-status:572`. `O_NOFOLLOW` protects only the last path component, so without the guard the result would be `active` and the test would fail.
- **Other cases:** the missing `cgroup.events` case (`:404-412`), the constant's removal (`:415`) and the corrected comment (`:379`) are all in place.
- **Linger gate:** all four branches are tested for exit code and output (`:1236-1256`).

**4. No silent skip: pass**
- Every branch of `check_spm_linger_gate` prints a line (`w1_build.sh:152-166`), and a failure sets `fail=1` (`:428`). `cancel` inherits this through `do_check` (`:489`).
- The test overrides can't be reached in production, for two separate reasons:
  - `do_check` passes only one argument.
  - With `W1_BUILD_LIB_ONLY=1` set, the script exits at `:474-476` before running any command.

**5. Leftovers: pass**
- `_runner` and `SPM_STDOUT_CAP_BYTES` are gone from `gsmon-status`. The only production call (`:706`) and all the test calls match the new signature.

## Non-blocking observations

1. **Lost linger still ends in `CHECK: ALL PASS`.**
   - `w1_build.sh:157` calls lost linger a fault but returns 0, so `cancel` would go ahead. `ANSWERS.md:24-25` asked for a decision on whether it should fail, and I found none in the files I read.
   - **Recommendation:** keep the script as it is, because rolling back the watcher wouldn't restore linger. Add a line to `W1_NOTES.md` §2 saying that any `[SKIP]` from this gate on AMDServer means stop and investigate before `cancel`.
2. **The `pg_isready` command may fail for unrelated reasons.**
   - `W1_NOTES.md:53` uses plain `sudo -u spm podman exec ...`. The deployed script first changes to `/var/lib/spm` and sets `HOME` and `XDG_RUNTIME_DIR` (`p3_spm.sh:29-31`).
   - Rootless Podman can fail when started from a directory `spm` can't enter, which could look like a database fault mid-window.
   - Safer form, to try in the rehearsal:
     ```
     sudo sh -c 'cd /var/lib/spm && exec sudo -u spm -H env HOME=/var/lib/spm XDG_RUNTIME_DIR=/run/user/$(id -u spm) podman exec spm-postgres pg_isready -U spm_user -d spm'
     ```
   - One success doesn't rule out a crash loop. Running it twice, about 30 seconds apart, is a stronger check.
3. **The spec version is out of step.** `SPEC.md:3` still says `0.13`, dated 2026-12-30, while the changelog's top entry is `0.14`.
4. **Small test gap.** The gate is tested on its own, but no test covers its call from `do_check` (`w1_build.sh:428`). I checked that line by reading it, and the rehearsal will exercise it.

**For the rehearsal:** `check` accepts a `status.json` up to 10 minutes old. Run `systemctl start gsmon-status.service` after each stop and start of `spm-postgres`, and expect `active`, `inactive`, then `active`.

## Verification basis

- **Verified by reading:** every file and line range in the brief, plus the `w1_build.sh` entry point, `read_regular_bytes`, the earlier `spm-postgres` tests, and targeted searches of `nobility/watcher` and `amdserver/e7`.
- **From experience, not checked here:** Podman's working-directory behaviour, systemd's cgroup delegation, and live cgroupfs behaviour.
- **Not done:** I had no shell or git, so I did not run the tests, check hashes or compare commits. I contacted no hosts and changed no files. I did not open `logs/`, `qa-logs/`, `.env`, credentials or SillyTavern data.
- **Not saved:** this review exists only in this reply, so it still needs to be copied into `docs/audits/`.
