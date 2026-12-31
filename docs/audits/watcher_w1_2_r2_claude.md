# D6 review: W1.2 `llm-chat@*` discovery, round 2

## Verdict: LGTM
B1, S1 and S2 are fixed in the code, and I found no new defects that need a change. Nothing blocks W1.2. Automatic `llm-chat` restarts still won't work until the steward's lookup is fixed too (F1).

I had no shell, so I couldn't confirm the SHA-256 values, the commit or the 61/61 test result.

## Round 1 findings

| Finding | Status | Evidence |
|---|---|---|
| **B1**: enabled instance never found | **Closed** | `gsmon-status:541-552` scans `multi-user.target.wants/` and accepts only symlinks matching the anchored regex. It needs exactly one, and returns `None` on 0, 2 or more, or `OSError`. The path matches the template's only `WantedBy=` (`amdserver/e7/p2_model_server.sh:140-141`). |
| **S1**: failed query treated as "nothing running" | **Closed** | `gsmon-status:515-518` returns `None` on any exception or non-zero exit, before the directory is read. |
| **S2**: missing tests | **Closed, one leftover** | `test_w1.py:622-726` covers every case listed in the brief, using real symlinks. The `systemctl show` output is still invented, not captured from AMDServer (see N1). |

The S1 tests run with one valid enabled symlink in place (`test_w1.py:674`, `:696-698`), so they would fail if the old fall-through came back.

## New defects or regressions
None found. I checked these in particular:
- **Service sandbox:** `ProtectSystem=strict` makes `/etc` read-only but still readable, so the scan isn't blocked (`gsmon-status.service:16`).
- **Planted links:** adding a link to that directory needs root. The `p_units` hash category is also specified to cover `*.wants/<project unit>` (`nobility/watcher/SPEC.md:455`).
- **Odd entries:** links are never followed. A dangling link can only lead to a state query on a name that passed the regex.
- **Test isolation:** tests that use the default directory return before scanning, so they never read the host's `/etc`.
- **Data exposure:** the instance name still never reaches `status.json`.

## Follow-up outside W1.2

### F1. The steward's restart still uses the old lookup
- **Weakness:** `nobility/steward/SPEC.md:203-209` finds the enabled instance with `systemctl list-unit-files`, the command behind B1.
- **Failure path:** the watcher now correctly reports a crashed `llm-chat` as `failed`. Once the restart logic exists, it will ask for a restart. `gs-svc` will count 0 enabled instances and refuse with exit `83`, so the model stays down.
- **Control:** use the same `.wants/` scan and "exactly one" rule in `gs-svc`. Do this before the steward's restart path is built or deployed.
- **Cost:** a small spec and code change, with no extra work for the owner. It fails safe in the meantime.

`amdserver/e8/h1/gs-update:499-515` has the same lookup. The impact there is low, because it scans running processes and a stopped instance has none.

## Notes (no change required)
- **N1. Check once on AMDServer before deploying:** run `ls -l /etc/systemd/system/multi-user.target.wants/ | grep llm-chat@` and expect exactly one link. Also save real `systemctl show -p Id -p ActiveState 'llm-chat@*.service'` output for the fixtures.
- **N2. Other ways of enabling:** an instance enabled under another target, or with `--runtime`, isn't counted. `llm-switch.sh` does neither.
- **N3. Carried over, timeouts:** `_query_system_unit` still reports `failed` on a timeout (`gsmon-status:484-485`). Two in a row could make a healthy `llm-chat` qualify for a restart. I found no restart logic in `w2/` yet, so handle this when it is built.
- **N4. Carried over, sort order:** ties sort by full unit name, so `a-b` comes before `a`. This matches `gs-update` and matters only if two instances tie.
- **N5. Docs:** `W1_NOTES.md:85` still describes discovery as `systemctl show` only. Add the `.wants/` scan.

## Basis for these findings

**Verified from files**
- The code, tests, service unit, `llm-switch.sh`, contract §1.3 (`nobility/CONTRACT_state_file.md:190-195`), steward spec and `gs-update` behaviour cited above.

**Believed from experience**
- `list-unit-files` leaves out instances enabled only through `.wants/` links. F1 depends on this, but the W1.2 fix doesn't.
- `systemctl show` with a pattern that matches nothing exits 0 with empty output. If it exited non-zero, the result would be `not-found`, which is safe.
- SELinux won't block root's read of this directory from the service.

**Not checked**
- The two SHA-256 values, whether the files match commit `6524a760`, and the 61/61 result.
- Anything on AMDServer.
