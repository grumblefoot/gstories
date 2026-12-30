# D6 review: Watcher W1.1, round 1

## 1. Verdict: **Ready with changes**

There are no blocking findings. B1 and B2 are fixed, and I found no way for this deploy to lock the admin out. Three should-fix items remain, so this is not an LGTM. All three concern the kernel error counts or the shared memory limit, so S2 is only partly resolved.

**What I could not check:** this session had only file reading and search, so I ran no tests, `sshd -T` or hash checks.
- `[V]` means verified by reading the repo.
- `[E]` means kernel, systemd or tool behaviour I know from experience.

## 2. Prior review disposition

Paths are under `nobility/watcher/`. "build" is `w1/w1_build.sh`, "status" is `w1/gsmon-status`, "tests" is `tests/test_w1.py`.

| Item | State | Evidence |
|---|---|---|
| **B1** | Resolved | Keywords are lowercased (build:48-52) and the gsmon address is matched whole (79-80). Empty `sshd -T` output still fails overall through the positive checks (67-71, 90-105). |
| **B2** | Resolved | ASCII uint32 only (status:67, 377-387), 4096-byte capped reader (316-371), everything inside `try` (496-543). |
| **S1** | Resolved for exceptions | Each collector is isolated (status:1340-1431). A memory kill bypasses this; see NS3. |
| **S2** | **Partly resolved** | Patterns are anchored (status:164-176), but see NS1 and NS2. |
| **S3** | Resolved | `size 50M`, no `daily` (`gs-app-logs.logrotate`:8). The manual run and AVC check are in `W1_NOTES.md`:46-47. |
| **S4** | Resolved | `.absent` markers (build:110-124), `ERR` trap (205, cleared at 261 after arming), leftovers listed. See notes 1-2. |
| **S5** | Resolved | `cancel` runs `check` first (build:409-411), 10 minutes (260), `reset-failed` (259). See note 3. |
| **S6** | Resolved as asked | `gsmon-status.service`:10-22. The memory limit creates NS3. |
| **N1** | Resolved | status:45-50 |
| **N2** | Resolved | build:275, 311-334, 361-383; the W2 statement is in `W1_NOTES.md`:42-43. See notes 4-7. |
| **N3** | Resolved | status:437-472 |
| **N4** | Resolved | status:87-115, 1283-1292 |
| **N5** | Resolved | status:1210-1216 |
| **N6** | **Unresolved** | `W1_NOTES.md` claims N1-N10 are done, but this is recorded nowhere. See note 8. |
| **N7** | Accepted | No change was needed. |
| **N8** | Resolved | `gsmon-dump`:64-74, 170 |
| **N9** | Resolved | Timer and service are handled separately (build:144-145). |
| **N10** | Resolved | Recorded for discovery (`W1_NOTES.md`:73-74). |
| **Gap: `sshd -T` parsing** | Partly resolved | Good negative cases (tests:669-705), but the text is hand-written, not captured from a scratch config. |
| **Gap: `NRestarts`** | Resolved | tests:314-380. The capped reader's timeout path is untested. |
| **Gap: spoofed kernel lines** | Partly resolved | tests:472-477 miss the NS1 and NS2 cases. |
| **Gap: second `apply`** | Resolved at helper level | tests:708-725. The `ERR` trap and the `cancel` refusal are untested. |
| **Gap: `kernel: ` prefix** | Resolved | tests:464-471 |

## 3. New findings

### Blocking
None.

### Should fix

**NS1: the AER pattern matches a normal boot line** (status:169)
- **Weakness:** `^pcieport <addr>: AER:` accepts any AER message `[V]`. At boot the kernel prints `pcieport <addr>: AER: enabled with IRQ <n>` for each port where it controls AER `[E]`.
- **Failure mode:** `kernel_errors.aer` is non-zero after a clean boot. W-R9 alerts on non-zero after a reboot, so every reboot would raise a false hardware alert. The "harmless" test line (tests:477) doesn't start with `pcieport`, so it misses this.
- **Fix:** require an error word: `AER:\s+(?:Multiple\s+)?(?:Correct|Uncorrect)`. Add the real boot line as a test that must not match.
- **Cost to owner:** none.

**NS2: a service account can still forge or blank the kernel counts** (status:301-307, 1032-1046)
- **Weakness:** the code reads `journalctl -o cat` as strict UTF-8 text and splits it into lines `[V]`. Segfault messages include the crashing file's name, which the attacker chooses. The journal keeps newlines and raw bytes from it `[E]`.
- **Attack paths**, for a taken-over `st`, `spm` or similar:
  - **Forge:** crash a program whose file name contains a newline followed by `mce: [Hardware Error]: x`. The second line matches the anchored pattern. This raises false alerts and blocks `update_gate`, which W-R4 is meant to prevent.
  - **Blank:** crash a program with a non-UTF-8 byte in its name. Decoding fails, the `except` returns all zeros, and real hardware errors stay hidden until reboot.
- **Fix:**
  - Read `-o json --output-fields=MESSAGE`, split on `"\n"` only, and parse each record.
  - Skip any `MESSAGE` that isn't a string, and match only at the start of the whole message.
  - On failure, carry forward the last counts for the same `boot_id` instead of reporting zero.
  - Test both cases.
- **Cost to owner:** none.

**NS3: one oversized child can stop the whole status** (`gsmon-status.service`:13; status:1035-1038)
- **Weakness:** the kernel journal is read into memory with no cap, and every child shares `MemoryMax=256M` `[V]`. By default systemd stops the whole service after a memory kill (`OOMPolicy=stop`) `[E]`. That bypasses the S1 isolation.
- **Attack paths:**
  - **Journal:** a service account crashes a program in a loop. The kernel's rate limit still allows several lines a second `[E]`, so the log can outgrow the limit within days. Before that, the 10-second timeout returns zeros.
  - **`spm`:** a hostile user bus sends `systemctl` very large replies. The 4096-byte cap covers its output, not its memory.
  - **Result:** no new `status.json`. `status_stale` and `pull_missed` would show it, but the watcher stays blind.
- **Fix:**
  - Filter in `journalctl` with `-g '<combined pattern>'`, and use the capped reader (for example 4 MiB).
  - Treat exit code 1 with empty output as "no matches", and keep the counts already read if the cap is hit.
  - Add `OOMPolicy=continue` to the service.
  - Optionally run the `spm` query under `/usr/bin/prlimit --as=`.
- **Cost to owner:** none beyond the next review round.

### Notes

1. **Rollback can stop halfway** `[V]`. `do_rollback` still runs under `set -e`, with unguarded `cp`, `rm` and `daemon-reload` (build:129-137, 168). Start it with `set +e`. sshd is restored first, so this isn't a lockout risk.
2. **Smaller rollback gaps** `[V]`.
   - With no backup and no marker, `restore_or_remove` deletes the file (135-137). It should warn and leave it.
   - The trap covers `ERR` only. Add `INT TERM HUP` for a dropped SSH session.
3. **`cancel` can report the wrong result** `[V]`. If the timer fires while `check` runs, it still prints "W1.1 kept" (412-414). Confirm the timer is active before stopping it and that the rollback service hasn't run.
4. **`check` passes on degraded data** `[V]`. It tests only `schema_version`, size and mode (336-353), so an old file or sandbox-broken collectors still pass.
   - Require a fresh `generated_at` and `egress_rules_active == true`.
   - Print the `spm-postgres` and `time_sync` values.
5. **The egress check is loose and may be flaky** (311).
   - `983` can match inside a packet count on another account's drop rule `[V]`.
   - `pipefail` with `grep -q` can turn an early match into a false FAIL `[E]`.
   - Capture the output first, then match `skuid ("gsmon"|<uid>) counter .* drop`.
6. **The AVC check may pass without testing anything** `[E]` (381). `ausearch` reads stdin when stdin is a pipe. Add `--input-logs`.
7. **Other `check` gaps** `[V]`.
   - Line 303 prints the shadow field on failure, which could log a password hash. Print only "not '*'".
   - Only a bare `gsmon` is rejected (85), so `gsmon@*` would pass. Require exactly one gsmon entry.
8. **N6 is a real W2 trap** `[V]`. The writer always emits `gatehouse-*` keys (status:154-156), but W-R5 lists them only "when Gatehouse is installed". A strict W2 validator would refuse every status and latch the front door closed. Record this in `W1_NOTES.md` and W-R5.
9. **Re-applying W1 after W2 will fail** `[V]`. `check` requires an empty key file (324), so `cancel` would refuse and the rollback would remove W1 and the key. Also accept lines with the right `restrict,from=` prefix.
10. **The first documented command can't work** `[V]`. `W1_NOTES.md`:27 runs `/root/w1_build.sh apply`, but `apply` creates that copy and needs its sibling files. Use the staged folder's path. It fails before changing anything.
11. **Worst-case timeouts total about 133 s**, over the 120 s limit `[V]`. Querying all system units in one `systemctl show` call fixes it.
12. **GPU message wording may differ** on the patched module `[E]`. Confirm both strings against the installed `amdgpu` module during discovery, because a mismatch silently counts zero.
13. **SPEC W-R2 still says a 5-minute rollback timer** (`SPEC.md`:115). Update it to 10 `[V]`.

## 4. Already good enough

- **sshd safety:** `sshd -t` runs before the reload, the dead-man is armed before the reload from a root copy, and rollback restores sshd first.
- **`gsmon-dump`:** exact allowlist, argv ignored, safe opens, enforced caps, and fd 2 silenced before any input is read.
- **`spm-postgres` handling:** the reader handles overflow, timeout, early close and non-zero exit correctly, and falls back to the failed triple.
- **Sandbox:** `NoNewPrivileges=yes` doesn't stop root dropping to `spm`, and the read-only `/run/user` view still allows the bus connection `[E]`. Confirming it live is already on the discovery list.
- **Egress check:** the parser fits H1's actual `egress.nft` and fails closed on a missing hook or an unexpected cgroup.
- **File writes, hash-category allowlist and logrotate:** no further work needed.

**Next step:** fix NS1-NS3 with their tests and record N6, then send the diff for round 2. Notes 3, 4 and 10 are also worth fixing before the deploy.
