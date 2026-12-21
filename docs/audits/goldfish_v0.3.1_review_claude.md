# Goldfish v0.3.1 re-audit (Claude security-architect, read-only)

I checked everything by reading the code. I ran nothing, so the live-test results in the expression record (GC-C10 to C13) are not re-checked here.

## 1. Updated verdicts

| Tool | Verdict |
|---|---|
| `goldfish-research --profile quarantine` (E-D4 reader) | **Ready**, with rules: Hermes cell, `--strict-metrics` with small enum/bool/int schemas and no `int_list`, never `--prose-report` or `--allow-external-target` |
| `goldfish-research --profile web` | **Ready with changes.** F4 is still partly open: LAN and tailnet egress are not blocked |
| `goldfish-build` + `goldfish-worktree` + `goldfish-test` | **Ready with changes.** G1 to G4 below. Until they're fixed: if `diff` prints any NOTICE flags, don't apply. Run `goldfish-test` before reviewing the diff, never between review and `apply` |

## 2. Prior findings: closure

| # | Status | Evidence |
|---|---|---|
| F1 | CLOSED | `goldfish-sanitize.py:88-94` fixed-code error; `:237-240` key reported by position only; `:334-343` |
| F2 | CLOSED (low residual, G5) | `goldfish-sanitize.py:157-199,229-280,297-306`; `goldfish-research:259-285,528-530` |
| F3 | CLOSED (low residual, G6) | `goldfish-research:54-74` realpath equals normpath and must be under `~/quarantine`; `:120-141,248` O_NOFOLLOW read with truncation flag; `:531-533`. The `rsync --no-links` copy-in is a procedure, not code |
| F4 | PARTIAL | `goldfish-research:473-480` pasta wrapper is in place. LAN/tailnet blocking is deferred (spec `:105-107`). G7 |
| F5 | CLOSED | `goldfish-research:213-214` |
| B1 | CLOSED | `goldfish-lib.sh:361` `--tmpfs /run`; `:379-383` binds back only `resolve`; not called for the Hermes builder (`goldfish-build:289-333`) or for `goldfish-test:98`. Record line 31 corrected |
| B2 | CLOSED (tool exists); new issues G2, G3 | `goldfish-test:121-129` |
| B3 | CLOSED | `goldfish-worktree:144-180` reads paths from numstat `-z`; `:45-55` extended list; `:226-230` |
| B4 | CLOSED for git; jj gap (G4) | `goldfish-worktree:89-98,117,128`; `goldfish-build:415-436`. The jj path (`goldfish-worktree:106-115`) has no nested-`.git` check |
| B5 | PARTIAL | Sanitized at `goldfish-build:446-448` and `goldfish-worktree:289-293`, but it falls back to raw output (G2) and strips content without showing it (G1) |
| N1 | CLOSED | `goldfish-research:480` `--query-file`. Minor: `--question` is still in the wrapper's own argv (`:168`), so prefer `--brief` |

## 3. New findings and residual risks

| # | Severity | Where | Finding | Fix |
|---|---|---|---|---|
| G1 | should-fix, high (verified) | `goldfish-worktree:289-293`, `goldfish-sanitize.py:113-128` | The `diff` display hides things that `apply` still applies. HTML comments become a space, and bidi, zero-width and Unicode Tag characters are deleted. A Trojan Source edit, or a hidden comment in a `.md` file, passes review invisibly. The only sign is one NOTICE line on stderr. | In display mode, show visible markers (`⟦U+202E⟧`, `⟦comment N bytes⟧`). `apply` refuses when the patch has any sanitize flags, unless `--allow-flagged` is passed. |
| G2 | should-fix (verified) | `goldfish-build:448`, `goldfish-test:139` | If the sanitizer fails, the raw output is copied out. Output made only of tag, ANSI or zero-width characters strips to empty, the sanitizer exits with `E_EMPTY_OUTPUT`, and the raw smuggled bytes reach the Elephant. | On failure, print a fixed `[sanitizer-failed rc=N]` and never the raw text. |
| G3 | should-fix (verified) | `goldfish-test:77,100` | Worktrees are mounted read-write by default, so test code can rewrite the worktree after the diff was reviewed. `apply` then ships content nobody reviewed; the validator still runs, but it only checks policy. `--cwd --rw` (`:44,84`) also lets tests write `.envrc`, `.vscode/` or `CLAUDE.md` into a real repo. | Default to read-only with a tmpfs or overlay for writes. `diff` prints the patch sha256 and `apply --expect-sha` checks it. Drop `--rw` for `--cwd`, or mask the protected paths. |
| G4 | should-fix (belief, needs a test) | `goldfish-worktree:214` | The VCS-path check misses `.git` below the root (`sub/.git`); only the git-mode pre-check catches it, not jj mode. Nothing rejects an embedded bare repo (`sub/HEAD`, `sub/config` with `core.fsmonitor=…`, `sub/refs/x`, `sub/objects/x`). Once applied, any git command run from inside `sub/` (the IDE's git integration, a shell prompt) runs on the host. | Reject `.git`/`.jj` as a path component at any depth. Reject patches that create `HEAD` and `config` next to `refs/` or `objects/`. The owner sets `safe.bareRepository=explicit` in global git config. |
| G5 | low | `goldfish-sanitize.py:83-84,193-197` | `int_list` (64 × values up to 1e15) and floats can still carry a few KB of ASCII-coded text, which an LLM caller can decode. | Quarantine schemas avoid `int_list`. Add optional `min`/`max` to schema fields. |
| G6 | low | `goldfish-research:62` then `:248` | Time-of-check/time-of-use gap: `O_NOFOLLOW` protects only the last path component. If a folder in the path is swapped for a symlink after the check, the read goes elsewhere. | After opening, check that `readlink /proc/self/fd/N` equals the resolved path. |
| G7 | low to medium | `goldfish-research:502` | The Claude web SSRF deny list matches names only. It misses 172.17–31.x, IPv6 `::1` and ULA addresses, decimal IPs, and hostnames that resolve to the LAN. With pasta not blocking the LAN, this list is the only LAN guard. | The planned root-managed nftables rule; until then, only the owner may approve fetches to suggested URLs. |

The prior audit's rules for the calling session still apply. One rule changes: stderr is now safe to read (F1 closed).
