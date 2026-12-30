# D6 Security Review: Watcher W2 (Round 5, Claude)

## Verdict: **LGTM**

**There are no blocking findings and no required changes.** Round 4's S1, N1, N2 and N5 are resolved, and N3 is resolved except for a small leftover. I found no functional regressions. The notes below are optional hardening for the next time this file is edited, and none needs another review round.

I had no shell, so I did **not** check the SHA-256 values, commit `6b961d05`, the "byte-identical" claim, the 60/60 pytest result or `bash -n`.

## Round 4 items

| Item | Status | Basis |
|---|---|---|
| S1 | **Resolved** | `gs-watch` only reads the key; root validates and prints it (`w2_install.sh:221-268`). `do_apply` (`:551`) and the tests call the same helper. N1 below covers what remains. |
| N1 | **Resolved** | Signals are ignored before the first `echo` in both the error trap (`:434`) and `do_rollback` (`:328-333`). `PIPE` is not in the outer trap list, but the only `echo` reachable there is the symlink refusal. That runs before any code, config or unit file is replaced. |
| N2 | **Resolved** | `check` prints the pull result and warns unless it starts with `EVENT=pull_ok` (`:671-677`). On success the puller always logs that line last. |
| N3 | **Mostly resolved** | Both `is-active` and `is-enabled` are checked (`:347-354`). N3 below covers what remains. |
| N5 | **Resolved as listed** | All five listed test changes are present and test what they claim. N4 below lists the remaining gaps. |

Round 4's N4 (addresses such as `::1` pass the installer but fail in the puller) is unchanged. It fails closed, so that is acceptable.

## Notes (optional)

### N1. `gs-watch` helper processes still share root's terminal
- **Weakness:** only the key reader's stdout is captured (`:263`). Its stdin, stderr and controlling terminal are still root's. The 1025-byte limit is also applied only on the `gs-watch` side. The other `runuser` calls share the terminal too, so this is not new.
- **Attack path:** a hijacked pull job attaches to one of these short-lived processes during a re-apply or `check`. It then writes escape codes to stderr, or floods root's capture. If the kernel still allows `TIOCSTI`, it could try to inject keystrokes into the terminal.
- **Why it doesn't block:**
  - The attacker must already control `gs-watch` and win a very short race.
  - systemd limits each pull job to 60 seconds.
  - A first install is not exposed, because the account doesn't exist beforehand.
- **Fix:** run these calls through one small wrapper using `setsid --wait` and `</dev/null`. For the key read, also add `2>/dev/null` and pipe the output through `head -c 1025`.
- **Cost:** a few lines. You would lose the reader's specific error message.

### N2. `check` now prints a journal line without cleaning it
- **Weakness:** `last_pull_line` goes straight to root's terminal (`:674`). The accepted pattern has no end anchor (`:296`), so `EVENT=pull_ok` followed by escape codes would pass. The "forbidden journal line" message (`:289`) already had this problem.
- **Attack path:** only a hijacked pull process could do this, because the real puller logs fixed words and numbers.
- **Fix:** pass the line through `tr -cd '[:print:]' | cut -c1-200`, and use `{ln!a}` at `:289`.
- **Related usability gap:** this is the *last* event line, not the matched one. After an hour of failures it shows `pull_missed` and hides the cause, such as `ssh_failed`. Printing all the event lines would fix that.

### N3. Small rollback leftovers
- If `systemctl` itself can't reach systemd, `is-active` and `is-enabled` also return non-zero. The rollback then treats the timers as stopped and disabled.
- If the owner had disabled the timers before a failed re-apply, they could still end up enabled. This needs `enable --now` itself to fail partway.

### N4. Remaining test gaps
- **"Still enabled" branch:** the fake `systemctl` returns success for everything, and the test only asserts "still active". Removing the `is-enabled` check would not fail any test.
- **Other untested paths:** the `runuser` branch of the key reader, the new `WARN (N2)` output, and `do_apply` with its error trap. The re-apply test calls `do_rollback` directly.

## Already good enough
- **Key output:** the printed line must match a strict single-line pattern, so escape codes and extra keys are rejected.
- **Exit status:** a failed manual rollback still exits non-zero, even with `set +e`.
- **Late key failure:** if the key check fails after install, `apply` exits non-zero but correctly leaves the working install in place.

## What I verified and what I believe

**Verified by reading the files:** all cited installer and test logic. I also read the puller, liveness check, unit files and `W2_NOTES.md` to compare log lines and sandbox settings. The units have no system-call filter or process isolation that would clearly block the N1 attack.

**Believed from experience, not run here:**
- Fedora usually lets processes with the same user ID attach to each other.
- Recent Fedora kernels probably disable `TIOCSTI`, and recent `sudo` versions run commands in a separate terminal. You can check the first on aiserver with `sysctl dev.tty.legacy_tiocsti`, where `0` is the safe value.
- `journalctl -o cat` passes escape codes through unchanged.

## Next step
Confirm the hashes, `bash -n` and pytest independently, then W2 is ready for the owner's deploy decision. After deploying, treat `EVENT=pull_ok` as the real pass signal, because `check` can exit 0 with only a warning. This report does not authorize a merge or deploy.
