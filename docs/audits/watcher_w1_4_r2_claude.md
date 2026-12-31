# W1.4 Security & D6 Review: Round 2 (Claude Goldfish, final)

## Verdict: LGTM with minor notes

W1.4 fixes the cause of the rollback and fails to the safe side. It needs no new privilege, policy or unit setting. The Proving Ground rehearsal should still come before the window.

## Blocking findings

None.

## The five items

**1. cgroup2 reader: pass**
- **File safety:** `read_regular_bytes` (`gsmon-status:241-265`) uses `O_NOFOLLOW` and `S_ISREG`. It also caps the bytes actually read, so the 512 B limit holds when `st_size == 0`.
- **Parsing:** a symlinked unit directory is refused (`:573`). Decoding is strict ASCII, and a missing `populated` line raises an error.
- **Mapping:** every row matches `ANSWERS.md:28-30` (`:602-629`). `restarts: 0` is valid under `w2/schema.py:361`.
- **Child cgroups:** `populated` covers all descendants, so Podman's conmon and payload sub-cgroups count towards the unit.
- **Slice:** the Quadlet sets no `Slice=` (`p3_spm.sh:90-121`). If the slice were ever different, a running unit would read `inactive`. That is a false alarm, not a hidden outage, and `check` would catch it.

**2. Privilege and SELinux boundary: pass**
- `query_spm_postgres` only looks up the account and reads files. It starts no subprocess and makes no D-Bus call.
- `NoNewPrivileges=yes` is present (`gsmon-status.service:21`) and `ProtectControlGroups` is not set. `ProtectSystem=strict` leaves `/sys` readable.
- I could not confirm that the unit file is byte-identical, because I had no git or shell access.

**3. `w1_build.sh check`: pass**
- The gate at `:399-405` works as asked, and `cancel` inherits it through `do_check` (`:466`).
- Missing `units`, a missing key, or a null entry all exit non-zero.
- Hosts without a lingering `spm` skip the test.

**4. Tests: pass, with the gaps in note 4**
- All mapping rows are covered, along with malformed, oversize, symlinked-file and EACCES cases.
- The `Access denied` case, the absence of `--user` calls, and `--require-spm-active` are also covered.
- `Access denied` is tested on the system-unit batch query. That is reasonable, since the `spm` path no longer runs a command.

**5. `SPEC.md` §9: pass**
- The figures match `ANSWERS.md:8-12,44-45`, and there are no secrets or IPs.

## Non-blocking observations

1. **The spec still describes the old route; fix this before the window.**
   - `SPEC.md:149-153` still says the `spm-postgres` query MUST run under a 3-second timeout, to guard against a hostile `spm` D-Bus. W-C4 (`SPEC.md:854`) and `W1_NOTES.md:85-86` also describe the user-bus query.
   - §9 says the watcher is regrown from this repo, so someone following W-R4 could rebuild the broken version.
   - Replace the text with the cgroup rule and mapping, and add a changelog line.
2. **Crash loops are harder to see.**
   - `populated 1` means "has processes", not "healthy". A starting unit reads `active`, a failed one reads `inactive`, and `restarts` is always 0.
   - With `Restart=on-failure` and `RestartSec=5`, a looping Postgres could be sampled as `active`, and `check` could pass.
   - Document this limit, and don't build a restart-count alert on this field. In the window, also run `pg_isready` once by hand.
3. **Correction to Round 1:** it treats the whole path as root-owned.
   - systemd normally delegates the `user@<uid>.service` subtree to the user. A compromised `spm` could therefore create a matching cgroup and fake `active`.
   - This is acceptable, because `spm` already controlled what its own manager reported. It also cannot plant symlinks in cgroupfs or hang the reader the way a D-Bus peer could.
   - Treat this field as availability information, never as evidence that `spm` is intact.
4. **Test gaps:**
   - The comment at `test_w1.py:379` claims a symlinked `unit_dir` is tested, but only a symlinked `cgroup.events` is. The guard at `gsmon-status:573` is therefore untested.
   - A unit directory with no `cgroup.events` is untested.
   - The account and linger gate in `do_check` is untested.
5. **Silent skip:** if `spm` exists but its linger file is gone, `check` prints nothing. Print a `[SKIP]` line, because lost linger on AMDServer would itself be a fault.
6. **Leftovers:** the `_runner` parameter (`:589`) is unused, and `SPM_STDOUT_CAP_BYTES` (`:36`) appears only at its definition in that file.

**For the rehearsal:** `check` reads the last written `status.json`, which can be up to 10 minutes old and still pass. After stopping or starting `spm-postgres`, run `systemctl start gsmon-status.service` before reading the result. Confirm `active`, then `inactive` after a stop (`proving_ground/ANSWERS.md:68`), then `active` again.

## Verification basis

- **Verified by reading:** all the files in the brief, plus the rest of `w1_build.sh`, `W1_NOTES.md`, other parts of `SPEC.md` and `test_w1.py`, and targeted searches under `nobility/`.
- **Taken from the brief:** the `app.slice` location and cgroup readability. My attempt to look at the live cgroup tree was refused, as it is outside the working directory.
- **From experience, not checked here:** Podman's sub-cgroup layout, systemd's cgroup delegation, and the sandbox settings' effect on `/sys`.
- **Not done:** I did not run the tests, compare against commit `74f50016`, or contact any host. I changed no files, and I did not open `logs/`, `qa-logs/`, `.env`, credentials or SillyTavern data.
