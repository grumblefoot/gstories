# Verdict: LGTM (0 blocking, 2 non-blocking)

The change meets the owner's instruction in `ANSWERS.md:6-26`, and I found no regressions. `stage_stack.sh` can run as it is.

I read the scripts but ran nothing. This session couldn't open the two SPM repos, and I had no R3 copy of the script to diff, so "only `stage_stack.sh` changed" rests on the brief.

## Owner's instruction

| Requirement | Status | Evidence in `stage_stack.sh` |
|---|---|---|
| SPM from the local repo at `6586fa94…`; stop if `v0.6.0` differs | **Met** | Lines 73-76 check the tag first. A missing tag also stops the script. Lines 80-82 then read by full commit ID. |
| `SPM-Chat-ID` from that same SPM commit | **Met** | Lines 94-95 extract it, and line 234 installs that copy. |
| `SillyTavern-SPM` at a named commit, comparison only | **Met** | Line 32 pins it and lines 90-97 extract it to a temp directory. Only the comparison at line 100 uses it. |
| No working trees, logs, backups or secrets | **Met** | `git archive` and `git show <commit>:<path>` read committed content. Uncommitted and untracked files can't get in. |
| No fetch, pull or change in those repos | **Met** | They only see `rev-parse`, `archive`, `show` and `cat-file`. The one `git fetch` (line 217) runs in a temp repo. |
| SillyTavern unchanged, no credentials | **Met** | Lines 212-228 check the tarball hash, commit and tree, and the version. |
| No credential prompts | **Met** | Lines 44-46 are exported before any git call, and line 47 clears the credential helpers. |

**Regression checks:**
- **Pipeline failures:** `pipefail` stops the script if either `git archive` pipe fails.
- **Installer inputs:** the archive name and `spm/` prefix still match `p3_spm.sh:18,38`.
- **Old manifest:** it is deleted before staging starts (line 65), so the installer refuses a failed run.
- **Other sources:** the wheel and Postgres sections still enforce their pins.

## Non-blocking

### R4-N1. Local git replacement refs could change what the pinned ID returns
- **Weakness:** git honours `refs/replace/*` by default. A local replacement could make `6586fa94…` return different content while the ID check at line 75 still passes. A fresh GitHub clone wouldn't normally carry these refs.
- **Attack path:** someone who can already write to the SPM repo as `osmon` adds a replacement ref, and altered code reaches the guest. They could also edit this script, so the added risk is small.
- **Fix:** add this beside line 44:

```bash
export GIT_NO_REPLACE_OBJECTS=1
```

- **Cost:** one line, with no effect on normal use.

### R4-N2. Some text still names GitHub as the SPM source
- **Weakness:** the comment at `stage_stack.sh:232` says "from the GitHub SPM commit". `HANDOFF.md:85-91` still describes GitHub clones, and `HANDOFF.md:164-166` still lists the authentication blocker.
- **Failure path:** a later reader could record the wrong source or restore the GitHub clone.
- **Fix:** change the comment to "from the pinned local SPM commit" and update those `HANDOFF.md` entries.
- **Cost:** text edits only.

Neither fix needs another review round if applied exactly as written.

## Already good enough
- **Path overrides:** `SPM_REPO` and `SPM_EXT_REPO` can point elsewhere, but the commit pins still apply.
- **Extension mismatch:** a difference is recorded in `spm_extension_compare.txt` and doesn't stop staging. That fits the owner's comparison-only instruction.

## Verified and inferred
- **Verified by reading:** the full `stage_stack.sh`, the relevant `ANSWERS.md` entries, the R3 report, and the matching parts of `p0_stage.sh` and `p3_spm.sh`.
- **Inferred from experience:** git's handling of attributes, replacement refs and askpass.
- **Confirmed only at run time:** that `v0.6.0` resolves to the pinned commit locally, and that `882c3dc0…` exists in `SillyTavern-SPM`. The script stops if either is false.
