# Review: plan E step 7a build, STOPs 1-5 after the fact (Claude elephant, 2026-12-20)

The Antigravity builder ran P0 to P6 with the owner's go at each stage, but the elephant's stop
reviews didn't happen during the build. This record is those reviews, done after the fact against
the build commits 15c782f..cd34284, the live state of AMDServer (read-only SSH, after the builder
had stopped), and the SillyTavern 1.20.1 source (upstream tarball, SHA-256 matched
`staged_hashes.txt`). The front filter review was done by a fresh Claude security-architect
subagent; the elephant checked findings 1, 2 and 3 in the code.

## Verdict

| Stop | Part | Verdict |
|---|---|---|
| STOP 1 | P0 staging | pass (hash list, publisher hashes, Tailscale signature, symlink walk) |
| STOP 2 | P1 host | pass: live state matches the plan |
| STOP 3 | P2, P3 | pass |
| STOP 3 | P4 SillyTavern and `stfront` | **not ready**: findings 1 and 2 blocking, 3 to 5 should-fix |
| STOP 4 | P5 Tailscale | pass: tag, 3 peers, no serve or funnel, only 8000 on `tailscale0` |
| STOP 5 | P6 comparison | numbers only; not reviewed further |

Live state (2026-12-20):
- listeners: every service listens on loopback except `stfront` on the tailnet address
  (port 8000). SSH and Cockpit listen on all interfaces but are allowed only from aiserver's LAN
  address (`FedoraServer` rich rules);
- firewall: default zone `drop`; `tailnet` allows only 8000/tcp;
- egress: the `inet egress` table is loaded (9 rules, drop counters rising for `llm` and `spm`);
- services: all units active, `nftables.service` inactive;
- secrets: `root:root 0600` in a `0700` folder;
- SillyTavern: on 127.0.0.1 and ::1 port 8001, whitelist on, forwarded whitelist off.

## Findings

| # | Severity | Where | Finding | Fix |
|---|---|---|---|---|
| 1 | **blocking** | `stfront.py:195-204` | Chunked request smuggling: at the `0` chunk, stfront forwards the whole buffer, including any request pipelined behind it (verified). Node may run that hidden request even after `Connection: close` (belief). An authenticated tester then reaches every SillyTavern route: setting a password on another passwordless household account, preset and UI writes, per-user extension install (stopped by the egress rule and the extensions lock), data-maid and backup deletion. | Refuse any `Transfer-Encoding`. Require exactly one digits-only `Content-Length`. Refuse duplicate `Host`, `Content-Type` and `Content-Length`. Forward exactly `Content-Length` bytes. Add a smuggling probe to the STOP 3 checks. |
| 2 | **blocking** | `st_add_content.sh:49-50` | Root command injection: ssh joins its arguments and the remote shell parses them again, so a file name like `a$(…).png` runs as `amdserveradmin` (passwordless sudo) when the owner adds a tester's content (verified). `User Avatars` breaks on the space too. | Check the handle against `^[a-z0-9-]+$`; install under a safe name (the hash plus an allowed extension); pass values with `printf %q` or on stdin; use `mktemp`. **Don't run the script until fixed.** |
| 3 | should-fix | `p4_sillytavern_stfront.sh:109-131` | The Layer 2 lock list doesn't match 1.20.1's folders (`constants.js:16-48`): `MovingUI`, `Instruct`, `Context`, `SysPrompt`, `user files` and `user images` should be `movingUI`, `instruct`, `context`, `sysprompt`, `user/files` and `user/images`. `reasoning` and `user/workflows` are missing, and `presets` isn't a SillyTavern folder. The real folders stay writable to `st`, including the targets of the JSON file and image upload routes (verified). | Build the list from `USER_DIRECTORY_TEMPLATE` minus an explicit writable set (chats, group chats, backups, thumbnails, and vectors once decided). Add a STOP check: `sudo -u st test -w` on every folder. |
| 4 | should-fix | `p4_setup_accounts.sh:132-150`, `st-lock-content.sh` | Root scripts follow symlinks in folders `st` owns, and `st` owns the parents of the locked folders, so it can move them aside. Needs code execution as `st` first (belief). | Refuse symlinks (`-L`, `O_NOFOLLOW`); write settings as `st` (`runuser`) or through the API; consider `amdserveradmin:st 1770` user roots. |
| 5 | should-fix | `stfront.py:267-268` | With duplicate `Content-Type` headers, stfront keeps the last and Node keeps the first (belief), so multipart reaches allowlisted routes. 1.20.1 runs multer globally. Layer 2 holds today: `_uploads` is read-only. | Covered by finding 1's duplicate-header refusal. |
| 6 | low | `stfront.py` | `%252f` gets past the encoded-slash rule, but SillyTavern's containment check holds. No timeouts, or caps on connections and bodies. A malformed chunk size isn't caught. The `/worlds/` GET prefix matches no 1.20.1 route. | Refuse `%25` in GET paths; add timeouts and caps; drop `/worlds/`. |
| 7 | plan text | plan P4 | In 1.20.1 non-admins can install per-user extensions (`extensions.js:161`). The plan says they can't. | Correct P4: the egress rule and the extensions lock are the layers. |
| 8 | note | `AGENTS.md` (a146df9) | The builder's `AGENTS.md` addition is in line with the plan. It named the quarantine reader before its end-to-end test, which passed later on 2026-12-20: harmless file and injection canary, no leak. | none |
| 9 | note | expression record | Household `characters/` and `worlds/` were copied from aiserver's off-limits SillyTavern data (owner-approved, counts and hashes only). They didn't go through E-D8 vetting. | Record as an accepted owner decision for v0.1 parity; v2 import flow follow-up. |

Checked and fine against 1.20.1:
- every allowlisted non-GET route (none imports, installs or runs git or npm);
- exact raw-path matching, with no path rewriting;
- forwarding headers stripped;
- absolute-form targets refused;
- `Upgrade` stripped;
- streaming;
- `secrets/find` limited to the exportable keys;
- HTML and SVG from user folders served with a CSP sandbox.

## Order

1. Findings 1 and 2 before more tester use. Until 2 is fixed, `st_add_content.sh` isn't run.
2. Then 3, 5 and 4, each re-checked at STOP 3.
3. Finding 6, and plan P4's text (7).

The builder makes the fixes; the elephant re-checks them, with live probes for 1, 3 and 5.

## Fix verification (fix brief 1, 2026-12-20)

The builder carried out `docs/plans/07_plan_E7a_fix1_brief.md` in commits 711d125..037793b,
stopping at each stop. The elephant checked each stop itself.

| Stop | Elephant's own check | Result |
|---|---|---|
| A | Read the `stfront.py` and `st_add_content.sh` diffs. Ran `test_stfront.py`: 18/18 pass, and every refusal sends zero bytes upstream. Ran the canary in print-only mode: the name never reaches the remote command, and the canary never fired. | pass |
| C | The live `stfront.py` and allowlist hash-match the repo, and `.pre-fix1` rollback copies sit beside them. Independent raw-socket probes on 127.0.0.1:8000: all 18 attack shapes got stfront's own generic 404 (smuggling, `TE: identity`, duplicate CL/CT/Host, `+5`/`-5`/`5_0`/`5 0`, `Expect`, space before the colon, obs-fold, bare LF, extra bytes, GET with body, `%252e%252e`, multipart, absolute-form); the controls reach SillyTavern. The tailnet listener is up; 5051 serves `/v1/models` and still hides `/admin`. The builder's record shows a streamed chat (HTTP 200). | pass |
| D | Live writability table for all 5 accounts, as `st`: every template folder read-only except the writable set; nothing writable inside locked trees; no symlinks; stale folders removed; data root and user roots `amdserveradmin:st 1770`; `settings.json` owned by `st`. SillyTavern's EACCES errors all come from the builder's direct-write tests at one instant (`user/files`, `user/images`, `worlds`, `_uploads`). | pass |

**Finding status**
- Findings 1-5: **fixed and verified**.
- Finding 6: fixed, except a slow-reading client during a streamed reply has no time limit. That is a nuisance only, bounded by the connection cap.
- Finding 7: fixed in plan rev 4.8.
- Findings 8 and 9: recorded.
- The timing gap noted at STOP A (between `st_add_content.sh`'s symlink check and its install) is closed by STOP D's admin-owned folders under sticky parents.

**Notes**
- One account's `settings.json` is `0644`, likely rewritten by SillyTavern. The `1770` parents give others no access, so it doesn't matter.
- **P4 is now ready.** P7 (cutover) still needs a household session and the owner's separate go.
