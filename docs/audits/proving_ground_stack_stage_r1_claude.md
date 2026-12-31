# Verdict: Changes required (1 blocking, in the guest installer)

- **`stage_stack.sh`: LGTM.** I found nothing that makes it unsafe to run on aiserver.
- **`llm_stub.py`: LGTM.** It has non-blocking robustness fixes.
- **`install_stack_guest.sh`: Changes required.** It can report success when services are down.

`stage_stack.sh` copies and hashes the installer and stub, so fix those first or you will have to re-stage.

## Blocking

### B1. The installer can print "install complete" with services down
**Where:** `install_stack_guest.sh:198-204`, `399`, `405`, `408-410`

**Weakness:**
- `systemctl is-active a b c…` exits 0 if at least one unit is active, so one healthy unit hides six failed ones.
- The readiness loops never fail on timeout.
- At line 203, a failed `curl` inside `echo "$(…)"` does not trigger `set -e`.

**Failure path:** `llm-embed` crashes at start. Line 203 prints an empty result and the install continues.
- `p3_spm.sh` only checks ports 4005 and 5050. `probe_stfront_live.py` never tests embeddings.
- The install notes (item 4) say SPM's `/health` already reports embeddings as failed when keys are on, so that signal is no help.
- A broken stack could then be saved as `castle`.

**Fix:** Fail when any readiness loop times out, as `p3_spm.sh:296-312` does, and check each unit separately:
```bash
for u in egress-rules llm-chat@hauhau llm-embed spm-engine spm-proxy sillytavern stfront; do
  systemctl is-active --quiet "$u.service" || { echo "ERROR: $u not active" >&2; exit 1; }
done
```
Also check `spm-postgres` through `spm`'s user manager. It is missing from the summary, and it is the unit W1.4 needs.

## Non-blocking: `install_stack_guest.sh`

**N1. New egress rules may not load (`:116`). Fix this one with B1.**
- **Weakness:** `enable --now` does nothing if `egress-rules` is already active, and nothing checks the live table.
- **Failure path:** The existing `castle` has an active stand-in `egress-rules` with only a `gsmon` drop (HANDOFF "Castle contents"). Installing there would run the stack without the `st`/`spm`/`llm`/`stfront` rules until a reboot. The planned build from `clean` avoids this.
- **Fix:** Run `systemctl enable egress-rules.service`, then `systemctl reload-or-restart egress-rules.service`. Then fail unless `nft list table inet egress` shows all five account drops and the `forward` drop policy.

**N2. A failed `sshd -t` is ignored (`:58`).**
- **Weakness:** In `sshd -t && systemctl reload sshd`, a failure on the left does not trigger `set -e`. `p1_host_prep.sh:80-81` uses two lines.
- **Failure path:** A bad config is left in place and SSH fails at the next boot.
- **Fix:** Use two separate lines.

**N3. An interrupted key generation leaves an empty key (`:24`, `:120-127`).**
- **Weakness:** `openssl` is used but not in the `dnf` list.
- **Failure path:** If it is missing, the redirect still creates an empty key file. The rerun sees the file, skips generation, and the stub exits with "empty credential".
- **Fix:** Add `openssl` to the package list, test with `-s` instead of `-f`, and write to a temp file before `mv`.

**N4. The "verbatim" comment is wrong (`:271`).**
- **Weakness:** The lock script is a condensed rewrite. I compared it with `p4_sillytavern_stfront.sh:97-212`: the logic, modes, exclusions and all 23 folders match. Only messages and formatting differ.
- **Failure path:** The two copies can drift apart unnoticed.
- **Fix:** Stage the original and extract the block from it, or correct the comment and record the delta.

**N5. The guard and manifest are thin (`:14`, `:21`).**
- **Weakness:** The hostname is the only check that this is the guest. `SHA256SUMS` travels with the files, so it detects copy damage but not tampering.
- **Fix:** Also require `systemd-detect-virt --quiet --vm`, and compare the manifest's own hash with aiserver's copy before running.

## Non-blocking: `stage_stack.sh`

**N6. `npm ci` runs install scripts as `osmon` (`:228`).**
- **Attack path:** A malicious dependency script could read anything `osmon` can, including SSH keys.
- **Why it doesn't block:** The commit and tarball hash pin the lockfile. The same recipe and pins were already used on aiserver for the deployed 1.20.2 build, whose lockfile matched 1.20.1's apart from the version.
- **Fix:** Run this step in a sandbox that hides `$HOME` and exposes only the build directory. At minimum, set `npm_config_userconfig=/dev/null`.

**N7. The SPM comparison can be skipped silently (`:23`, `:67-76`).**
- **Weakness:** The default path works from this worktree. From the main `gstories` checkout it resolves one directory too high, and the script only prints a NOTE. The owner asked for this result to be recorded, but it only goes to stdout.
- **Fix:** Fail if the checkout is missing unless an explicit skip is set. Write both commit IDs to a file listed in `SHA256SUMS`.

**N8. Node 26 is assumed (`:209`, `:251`).**
- **Weakness:** The archive is named `built-node26`, but the version is only printed.
- **Fix:** Fail unless the major version is 26.

**N9. A failed rerun leaves the old manifest (`:56`, `:270-287`).**
- **Weakness:** New files can sit beside an old `SHA256SUMS`. The guest check would normally catch the mismatch, but late.
- **Fix:** Delete `SHA256SUMS` at the start and write the new one through a temp file. Also require `STAGE_DIR` to be absolute, because `git -C … archive -o` resolves a relative path inside the temp clone.

**N10. The extension's symlinks are not checked (`:231-248`).**
- **Weakness:** The symlink check runs before `SPM-Chat-ID` is copied in. The guest repeats the check, so this is caught later.
- **Fix:** Move the check after the copy.

## Non-blocking: `llm_stub.py`

**N11. Rejected requests can corrupt the connection (`:55-74`).**
- **Weakness:** The 401 and 413 replies leave the body unread on a keep-alive connection, so those bytes are parsed as the next request. `Transfer-Encoding: chunked` has the same problem.
- **Fix:** Set `self.close_connection = True` and send `Connection: close` on every error. Reject `Transfer-Encoding`.

**N12. Logging does not match its comment (`:43-45`).**
- **Weakness:** It logs the raw path and request line, without the standard library's control-character escaping. Agents may read these logs, so a local process could plant text there. An early malformed request can also raise `AttributeError`, because `self.path` is not set yet.
- **Fix:** Log only the mode and numeric status.

**N13. Unusual input causes exceptions (`:61`, `:77`, `:110`, `:163-165`).**
- **Weakness:**
  - A non-ASCII token makes `compare_digest` raise `TypeError`. Access is still denied.
  - A JSON list crashes `.get`, and JSON `null` gets no reply.
  - More than 64 embedding inputs silently return only 64 vectors.
- **Fix:** Compare bytes, return 400 for anything but a JSON object, and return 400 above 64 inputs.

## Non-blocking: HANDOFF Job 4 Plan

**N14. The SPM test suite may not run offline (§5, check 1).**
- **Weakness:** None of the 24 wheels is `pytest`. If the suite needs it, the check fails or invites an unpinned install.
- **Fix:** Confirm the test runner. If needed, stage a separate hashed test lock in a separate venv.

**N15. The H1 rehearsal steps need correcting (§3, delta 3).**
- **Weakness:** H1's `egress.nft` includes `/etc/nftables/egress.local.nft`, which nothing here creates, so even `nft -c -f` will fail. Before the new save, `reset --castle` returns to the old castle and loses the new stack.
- **Fix:** Create a synthetic `ROUTER4` file for the test. Recover with `systemctl reload egress-rules`, which reloads the P1 table.

## Hermes R1 compliance

| Finding | Status |
|---|---|
| B1 wheel pins | Met: exact names, versions and hashes, with a count of 24 |
| B2 `admin` handle | Met |
| B3 review gate | Met by this round; the fixes need a re-check |
| N1 re-lock after accounts | Met: `p4_setup_accounts.sh:206` |
| N2 build checks | Met: the 1.20.1 comparison is dropped and documented |
| N3 temporary H1 rules | Partly met: see N15 |
| N4 save only on full pass | Met in the plan, but weakened by B1 |
| N5 `sudo` | Met |
| N6 stub limits, N7 naming | Met |

## Already good enough
- **Fetches:** Git runs with no prompts, credential helpers or hooks. SPM, SillyTavern, the wheels and the Postgres image are all pinned, and mismatches stop the script.
- **Separate extension repo:** It is only hashed and never installed. Nothing is copied from the household SillyTavern install or logs.
- **Host handling:** The non-root check, quoting, umask and temp cleanup are sound.
- **Guest confinement:** The per-account rules match P1, plus the `gsmon` and `forward` drops. The fail-closed `user@` drop-in matches P1, and the SillyTavern and `stfront` unit hardening matches P4.
- **Secrets and scripts:** Keys are random, root-only and passed with `LoadCredential=`. `p3_spm.sh` and `p4_setup_accounts.sh` are called unchanged.

## Verified and inferred

**Verified from files:** line references, pins against `staged_hashes.txt` and `st_stage.sh`, P1/P3/P4 parity, the 24-wheel list, the default path calculation and the castle's stand-in rules.

**Inferred from experience:** `systemctl`, Bash, `sshd`, npm and Python `http.server` behaviour. I ran nothing.

**Could not check:** My file access was limited to this worktree.
- **aiserver:** its installed tools and the state of its SPM checkout.
- **SPM source:** its test runner and embedding batch size.
- **Guest image:** whether it already includes `openssl`.
- **Upstream:** whether the pins still match what is published.
