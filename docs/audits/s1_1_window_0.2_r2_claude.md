**Verdict: not ready.** There are two blocking findings, both with small fixes. The design is sound and most of Round 1 is properly closed. What remains is one safety assertion that can never fail, and the riskiest test (C2.8b/8c), which exists only as prose.

I read only the files the brief names, and grepped `w1_build.sh` and `amdserver/AGENT.md` to check the W1 claims. I ran nothing. Points marked **(belief)** rest on tool behaviour I know from experience.

## Blocking

**1. C2.8a and C3: the "`update_cg` is empty" assertion cannot fail (runbook lines 259 and 306)**
- **Weakness:** Both use `! nft list set … | grep 'elements = {' >/dev/null` as a bare statement under `set -e`. Bash exempts a pipeline inverted with `!` from `set -e`, so a populated set doesn't stop the script. If `nft` itself errors, `!` also turns that into success.
- **Failure path:** The set stays populated, 8a still prints `PASS`, and S2 is unblocked on false evidence. In 8a this is the only check, because `gs-update` ignores the result of `wait_for_update_cg_empty` on a failed download (line 893).
- **Fix:** Use this in both places:
  ```bash
  SET=$(nft list set inet egress update_cg)
  [[ "$SET" != *"elements = {"* ]]
  ```
- **Rehearsal:** Include a negative case showing the assertion fails on a populated set.

**2. C2.8b/8c: there is no executable text to review or rehearse**
- **Weakness:** The right design is described, but 8b is a list of fragments and 8c is one paragraph. This is the only test that deliberately races a real install, and the operator would have to write its code during the window.
- **Undefined case:** 8b step 3 doesn't say what to do if `active` is never seen within 15 s. The download may have finished already, or never started.
- **Fix:**
  - Commit one small script covering 8b and 8c, list its hash in section 2, and rehearse that exact file.
  - If `active` is never seen, kill the client at once, run the accidental-install guard, and record the test as inconclusive, not as a pass.

## Should-fix

**3. Guard tests can become real installs, and cleanup can then delete the evidence**
- **B3:** It calls `gs-update` in full mode. If a mark guard failed open, a real update could install, and the `EXIT` trap would then delete the real `unreviewed` and `installing` marks. **Fix:** call `gs-update download` in B3. It applies the same lock and mark checks (lines 755–808) but can never install.
- **C1.2:** The result of `systemctl stop egress-rules` is never checked. If the stop fails and the rules stay active, `gs-update` does a full live run. **Fix:** run it only if the unit is inactive and the table is absent. Otherwise skip to the restore.
- **C2.8a:** The trap deletes `last-run.json` whatever it says. **Fix:** delete it only if the result is `failed_download` and neither mark exists.

**4. C1.2: the inner `sudo` may swallow the rest of the script (belief)**
- **Weakness:** The script arrives on stdin, and line 218 runs `sudo -u spm …` with that same stdin. If a terminal is present and sudo's `use_pty` is on, sudo can read the remaining lines.
- **Failure path:** The stack start and the `OUT=` line never run. The stack stays down until the dead-man's switch fires.
- **Fix:** Add `</dev/null` to that command.

**5. C5: the locked-package comparisons fail with "Permission denied" (lines 455–456)**
- **Weakness:** `diff` runs as the admin user, but the `.before` files are `0600` inside a `0700` root directory. In the second command, `sudo` covers only `dnf`.
- **Failure path:** Both return 2 straight after a real install, which looks like a lock violation.
- **Fix:** Run both inside a `sudo bash -s` block.

**6. C4.1: nothing checks that `forebuilding.service` is free**
- **Weakness:** If a real unit has that name, `systemd-run` refuses to start the test one **(belief)**, and the cleanup trap then stops the real service.
- **Fix:** Before setting the trap, require `LoadState=not-found` for it. Do the same for `gsmon-hash.service` in C4.2, because a real unit in `/etc` would override the `/run` copy.

## Notes

7. **C5 disconnect guard:** `OUT=$(…)` makes stdout a local pipe, so a lost SSH session no longer aborts the download. That is acceptable, but say so. If the session drops, read `last-run.json`, the marks and the journal, and don't re-run.
8. **Missing outcomes:** Say what to do after C1.2's `FATAL` (leave services down, keep the SSH session, report). Also say what to do if E2's fresh login fails (don't run `ssh -O exit`).
9. **C4.2 journal check:** The log line may not be readable immediately **(belief)**. Run `journalctl --sync` first.
10. **Locked-package patterns:** `kernel*`, `roc*` and `hip*` may match packages that aren't locked. Check any difference against the versionlock list before calling it a violation.
11. **Indented blocks:** Copied raw from the Markdown, the indented `EOF` and `PY` markers won't end their heredocs, and the Python will fail. Extract them without the indent, and rehearse the extracted text.

## Answers to the questions

| # | Answer |
|---|---|
| 1 | **Findings 1 and 2 are resolved as raised**, but the rewrite introduced the `!` problem (1 above). **Finding 3 is resolved in design only** (2 above). |
| 2 | **Mostly.** 4–8 and 10 are resolved. 9 is resolved apart from the gaps in note 8. For 11–16, the comparison added for 11 is broken as written (5 above); the rest are handled, with 12 depending on the 8b/8c script. |
| 3 | **No.** C1.2 may lose its tail (4), and 8a and C3 can pass falsely (1). Traps are present where needed, but B3, 8a and C4.1 can remove too much (3, 6). A, C4.2 and the C5 run block look correct. |
| 4 | **Yes:** findings 3, 5 and 6. I found no new gap in the S1.1 → S1 revert itself. |

## Verified and good enough

- **Loader and API use:** `sys.modules` is set in both C4 blocks. The `Config(run_cmd=…)` test does reach the `.wants/` fallback, and the `refresh_gsmon_units` calls match the code.
- **W1 check:** `do_check` reads the saved address when `AISERVER_IP` is unset, and `AGENT.md` records 32 `[PASS]` lines.
- **`user@` drop-in:** It uses `Requires=egress-rules.service`, as the runbook says. I saw no `NFTSet=` in the lines I read.
- **Dead-man's switch:** The quoting, the gate on the rules, and the start order are right.
- **Deploy and revert:** Commands and expected output match the deploy script, and `apply` leaves the marks alone.
- **`FAILED_INSTALL` handling:** Keeping both marks, with no re-run or reboot, is correct.

Fix 1–6, have the new 8b/8c script and the changed blocks reviewed, then rehearse the exact text. This review doesn't authorize a deploy; only the owner does.
