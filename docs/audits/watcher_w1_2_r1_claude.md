# D6 review: W1.2 `llm-chat@*` discovery, round 1

## Verdict: Not ready
There is one blocker. It rests on systemd behaviour I'm confident about but couldn't run here, and one command on AMDServer settles it. If that command does list the enabled instance, B1 goes away and this becomes **LGTM with changes** (S1 and S2).

The `hauhau` guess is gone, and I found no injection or data-leak path.

## Blocking

### B1. The "single enabled instance" step probably never finds anything on a real host
`nobility/watcher/w1/gsmon-status:532-554`

**Weakness**
- `systemctl list-unit-files` lists files at the top level of the unit directories. It does not look inside `*.wants/`.
- `llm-switch.sh` runs `systemctl enable --now "llm-chat@${PROFILE}.service"` (`amdserver/e7/p2_model_server.sh:205`). The template has only `WantedBy=multi-user.target` (`:140-141`), so the instance exists only as a link in `multi-user.target.wants/`.
- The command should therefore return at most `llm-chat@.service`, which the regex correctly rejects. The count is 0 and the function returns `None`.

**Failure path**
1. The model crashes until systemd gives up, or it is stopped. Its state is now `failed` or `inactive`.
2. Contract §1.3 says to inspect the single enabled instance and report that state. The code reports `not-found` instead.
3. `not-found` never leads to `"restart"`, so automatic recovery of `llm-chat` never works. The owner also gets a misleading alert.

This fails in the safe direction, but half of the rule W1.2 was meant to add doesn't work.

**Why the tests pass:** the fixtures at `test_w1.py:668` and `:693` contain lines like `llm-chat@other.service enabled`. Nothing in the files I read shows these were captured from a real host.

**Check on AMDServer (read-only)**
```
systemctl list-unit-files --no-legend --no-pager --plain 'llm-chat@*.service'
systemctl is-enabled llm-chat@hauhau.service
ls -l /etc/systemd/system/multi-user.target.wants/ | grep llm-chat@
```
B1 is confirmed if the first command omits the instance while the other two show it enabled.

**Recommended control**
- List `/etc/systemd/system/multi-user.target.wants/` and keep symlinks whose names match `LLM_CHAT_INSTANCE_RE`.
- Require exactly one match, and return `None` on any error.
- Make the directory a parameter so tests can use a real temporary directory with real links.

**Cost:** a small code change and no added work for the owner. §1.3 doesn't name a command, so the frozen contract text can stay as it is.

**The same command is used elsewhere:**
- `amdserver/e8/h1/gs-update:499-515`: a stopped instance would not be found.
- `nobility/steward/SPEC.md:203-209`: `restart llm-chat` would always refuse with exit `83`.

Tell the steward chat, because fixing only `gsmon-status` won't restore automatic restarts.

## Should-fix

### S1. If the "what is running" query fails, the code carries on as if nothing is running
`gsmon-status:508`, `:529-530`

- **Weakness:** a timeout, exception or non-zero exit from `systemctl show` falls through to the enabled step. The contract allows that step only when no instance is in the four running states, and a failed query doesn't show that.
- **Failure path (once B1 is fixed):** instance `b` was started by hand while `a` is enabled. If the query fails, `a` is reported as `inactive`. If that is what two consecutive pulls see, the watcher can request a restart of `a` while `b` holds the port and GPUs.
- **Control:** return `None` if the first query raises or exits non-zero. Continue only after a successful query with no running candidates.
- **Cost:** a brief `systemctl` failure may raise a `not-found` alert, which is the safer error.

### S2. The tests miss the error paths and the real output format
`test_w1.py:622-709`

Add tests for:
- the first query timing out, raising, or exiting non-zero, with one instance enabled
- the enabled lookup failing
- only the template being present
- a `deactivating` instance
- names that fail the regex
- `collect_units` end to end, with one enabled instance that is `inactive` or `failed`, checking the reported state (today only the `None` and `active` results are covered)
- output captured from AMDServer in place of the invented fixtures

## Notes
- **N1. Unusual instance names:** systemd allows `:` and `\` in instance names, but the regex doesn't. A running instance with such a name is skipped silently. Restricting profile names in `llm-switch.sh` would be enough.
- **N2. Tie-break order:** sorting uses the full unit name, not the instance name. `a-b` therefore sorts before `a`, because `-` comes before `.`. `gs-update` sorts the same way, so the two agree. It matters only if two instances tie.
- **N3. Existing behaviour, not from W1.2:** `_query_system_unit` returns `failed` on a timeout (`:483-484`). If two consecutive pulls see that, a healthy unit could qualify for a restart. Consider this when the restart logic is built.

## Contract §1.3 alignment

| Rule | Result |
|---|---|
| Four running states | Matches (`:69`, `:516`) |
| `active` first, then by name | Matches, apart from N2 |
| Ignore the template `llm-chat@.service` | Matches; the regex needs at least one instance character |
| Otherwise use the single enabled instance | Logic is right, but **the data source probably doesn't supply it (B1)** |
| 0 or 2+ enabled gives `None` | Matches (`:551-556`) |
| Command error gives `None` | Enabled lookup: yes. Running query: **no (S1)** |
| `None` gives `not-found` / `dead` / `0` | Matches (`:697-698`) |
| Never guess `hauhau` | Matches; no fallback remains in the script |

## Already good enough
- **Command safety:** commands use argument lists, absolute paths and a fixed environment, with no shell. A discovered name must start with `llm-chat@`, so it can't be read as an option.
- **Regex anchoring:** `\Z` blocks the trailing-newline trick.
- **Data exposure:** the instance name never reaches `status.json`; only clamped states and numbers do.
- **Timeouts:** each new call is capped at 5 seconds, and discovery errors can't stop the status file from being written.

## Basis for these findings

**Verified from files**
- The code, test, contract and `llm-switch.sh` behaviour cited above.
- The owner's go for W1.2 (`nobility/watcher/ANSWERS.md:11-14`).

**Believed from experience**
- `list-unit-files` leaves out instances that are enabled only through `.wants/` links (B1).
- systemd's allowed instance-name characters (N1).

**Not checked** (I had no shell)
- The two SHA-256 values.
- That the files match commit `5d8d8b47`.
- The 61/61 test result.
- Anything on AMDServer.
