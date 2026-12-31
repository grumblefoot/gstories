# Verdict: LGTM (0 blocking)

All four Round 2 findings are resolved, and I found no regressions. `stage_stack.sh` can go ahead from this review's side. I read the scripts but ran nothing, so the first guest install is still the real test.

## Round 2 status

| Finding | Status | Evidence |
|---|---|---|
| **R2-B1** egress check | **Resolved** | `install_stack_guest.sh:119-124` accepts the account name or numeric UID. The pattern requires `counter` straight after the UID, so an accept rule or a drop limited to some destinations can't satisfy it. A missing account or rule stops the install. |
| **R2-N1** stub log | **Resolved** | `llm_stub.py:45-48` logs only ASCII digits. Text quoted from a malformed request becomes `-`, and normal status codes still appear. |
| **R2-N2** restarts | **Resolved for the four named units** | `install_stack_guest.sh:209-210`, `415-416` and `427-428` run `enable`, then `restart`, after `daemon-reload`. The stub, SillyTavern and `stfront` health checks follow their restarts. |
| **R2-N3** manifest | **Resolved** | `stage_stack.sh:300-301` writes the temporary file in `STAGE_DIR` and renames it there. If hashing fails, `set -e` stops before the rename. The old manifest is already gone (line 61), so the installer refuses to run. |

The new egress pattern is stricter than the one in `w1_build.sh:339`, which allows any text between `counter` and `drop`. That difference is an improvement.

## Non-blocking

### R3-N1. Reruns can still keep old SillyTavern and SPM code
This was there before Round 3 and doesn't affect a build from `clean`.

- **Weakness:**
  - `install_stack_guest.sh:228` skips extraction if `server.js` exists, and `p3_spm.sh:37` does the same for `VERSION`.
  - `p3_spm.sh:294` uses `enable --now`, so running SPM services aren't restarted.
- **Failure path:** After an interrupted extraction or a changed archive, a rerun can keep partial or old files. The new manifest still passes, because it checks the archives and not the installed files. This is a reliability and evidence problem, not a new way in for an attacker.
- **Recommendation:** Treat only a build from `clean` as valid evidence, and use reruns for debugging. Add this to the installer header:

```bash
# Reruns are for debugging only: existing /opt/sillytavern and /opt/spm trees are not
# re-extracted. Acceptance evidence must come from a build started from `clean`.
```

- **Cost:** a two-line comment. `p3_spm.sh` stays unchanged. If you add it before staging, the manifest will pick it up.

## Already good enough
- **Wheels:** they aren't listed in `SHA256SUMS`, but the hashed lock file is, and `p3_spm.sh:52-53` installs them with `--require-hashes`.
- **Upstream sources:** the SPM and SillyTavern commits, the SillyTavern tarball and the Postgres image are all checked against pinned values.

## Verified and inferred
- **Verified by reading:** the three scripts in scope, the Round 2 report, `p3_spm.sh`, `p4_setup_accounts.sh`, and the matching lines from the precedent egress checks.
- **Inferred from experience:** `nft`'s output format, Python's `http.server` logging, and `systemctl` and `mv` behaviour.
- **Check in the guest:** step 2 should pass without an `egress table missing drop rule` error. If it fails, compare `nft list table inet egress` with the pattern on line 122, and don't remove the check.
