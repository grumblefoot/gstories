# Verdict: Changes required (1 blocking)

- **`stage_stack.sh`: LGTM.**
- **`llm_stub.py`: LGTM**, with one non-blocking gap: N12 is only partly fixed.
- **`install_stack_guest.sh`: Changes required.** B1 is fixed, but the new N1 check should stop every install at step 2.

Fix the installer and stub before staging, because `stage_stack.sh` copies and hashes both.

## Blocking

### R2-B1. The egress check looks for names, but `nft` prints numeric UIDs
**Where:** `install_stack_guest.sh:119-123`

- **Weakness:** By default, `nft list` prints `meta skuid 990 counter packets …`. It prints account names only with `-u`/`--guid`. The grep accepts only `skuid "stfront"`.
- **Failure path:** The rules load correctly, but the first loop iteration prints `egress table missing drop rule for stfront` and exits. This fails closed, so it isn't a security hole, but the install can't complete. The likely workaround under pressure is to delete the check.
- **My R1 advice contributed:** I recommended this `nft list` command without mentioning numeric output.
- **Repo precedent:** `gatehouse/deploy/check-egress.sh:20` and `nobility/watcher/w1/w1_build.sh:339` both accept either form.
- **Fix:** This also rejects drops that apply only to some destinations:

```bash
for acct in stfront st spm llm gsmon; do
  uid="$(id -u "${acct}")"
  grep -qE "^[[:space:]]*meta skuid (\"${acct}\"|${uid}) counter packets [0-9]+ bytes [0-9]+ drop" <<<"${nft_live}" \
    || { echo "ERROR: egress table missing drop rule for ${acct}" >&2; exit 1; }
done
```

- **Cost:** a two-line change. Confirm it in the guest with `nft list table inet egress`.

## Non-blocking

**R2-N1. Request text can still reach the stub's log (`llm_stub.py:43-46`).**
- **Weakness:** `args[1]` is the status for normal requests. For malformed ones, `send_error()` calls `log_error("code %d, message %s", code, message)`, so `args[1]` is the message, which can quote the client's request.
- **Attack path:** A local process sends a malformed request line containing instructions, and an agent later reads them in the journal. Control characters are escaped, but the words survive.
- **Fix:** Log the status only if it is numeric:
```python
code = str(args[1]) if len(args) > 1 else "-"
if not (code.isascii() and code.isdigit()):
    code = "-"
```

**R2-N2. A rerun doesn't restart running services (`install_stack_guest.sh:208`, `413`, `424`).**
- **Weakness:** `enable --now` leaves active units alone.
- **Failure path:** After a rerun with a fixed stub or changed unit, the old process can pass every check. A build from `clean` is unaffected.
- **Fix:** Use `enable`, then `restart`, for the stubs, `sillytavern` and `stfront`.

**R2-N3. The manifest move isn't atomic across filesystems (`stage_stack.sh:300-301`).**
- **Weakness:** `TMP` is normally under `/tmp`, so `mv` to a home directory may be a copy.
- **Impact:** Low. The old manifest is already deleted, and a rerun replaces a partial one.
- **Fix:** Write to `${STAGE_DIR}/.SHA256SUMS.tmp`, then `mv`.

## Round 1 status

| Finding | Status |
|---|---|
| B1 readiness and summary | **Resolved.** All four ports fail on timeout. Units are checked individually, and the Postgres check matches the user-manager call in `p3_spm.sh`. |
| N1 egress reload and check | **Reload resolved; check regressed** (R2-B1). The `forward` check is sound. |
| N2 `sshd -t` | Resolved |
| N3 key generation | Resolved. An empty key file is now regenerated. |
| N4 lock script comment | Resolved |
| N5 guest guard | Resolved in the script. Comparing the manifest's own hash with aiserver's copy remains a manual step. |
| N6 `npm ci` | Resolved to the minimum I suggested. Install scripts can still read `$HOME`, an accepted residual risk given the pins. |
| N7 SPM comparison | Resolved. The result is recorded and in the manifest. |
| N8 Node 26 | Resolved |
| N9 stale manifest | Resolved, apart from the minor R2-N3 |
| N10 symlink check | Resolved. It now runs after the extension is copied. |
| N11 connection handling | Resolved for error replies and `Transfer-Encoding` |
| N12 logging | **Partly resolved** (R2-N1). The `self.path` crash is gone. |
| N13 unusual input | Resolved |

I found no other regressions. The newly fatal `stfront` probe is safe because `/csrf-token` is in its allowlist.

## Verified and inferred

- **Verified by reading:** the three scripts, `p3_spm.sh`, the end of `p4_setup_accounts.sh`, the allowlist entry and the two precedent checks.
- **Inferred from experience:** `nft`'s default UID output, Python's `http.server` logging, and `systemctl` and `mv` behaviour. My file access was limited to this worktree, so I couldn't check the installed man page or library source.
- **Not run:** I executed nothing, so neither script has been tested in this review.

N14 and N15 from Round 1 concern the HANDOFF plan. They are outside this brief, and I did not recheck them.
