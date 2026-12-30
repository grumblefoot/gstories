### Findings

#### 1. `blocker` — Sections 4, 5.1, 5.6, and 10 (Unclosed Round 1 blocker: Cloudflare browser in `osmonadmin` + internal contradiction)
- **What is wrong:** Section 5.1 states `osmonadmin` is "terminal only" and Section 10 claims "Cloudflare off it (5.6)", yet Section 5.6 still allows "a separate SDDM session for `osmonadmin` with a browser profile used for nothing else", and Section 4 keeps "A separate SDDM login for `osmonadmin` (its own clipboard) covers the rare GUI need." Running a web browser inside `osmonadmin` (`wheel`, owns the AMDServer Titan SSH handles, `~/.ssh/config`, and `~/.bashrc`) does not close Gemini Round 1 finding 2: a browser exploit runs as `osmonadmin` and can tamper with `osmonadmin`'s shell/SSH config to hijack the next console login or `sudo` invocation.
- **Fix:** Remove the SDDM GUI/browser option from `osmonadmin` in Sections 4 and 5.6 so `osmonadmin` stays strictly text-console-only. Keep Cloudflare dashboard work on the phone (Titan/passkey login); if a desktop browser is ever required, put it in a separate non-`wheel` account that holds neither aiserver `sudo` nor AMDServer SSH keys.

#### 2. `should fix` — Sections 3 & 4 (`gs-run` privilege scope, log directory safety, and safe export ingestion)
- **What is wrong:**
  1. Sections 3 and 4 invoke `sudo gs-run <name>` as **root** on aiserver. If AMDServer deploy scripts execute as aiserver root, any bug or missed defect in a deploy script has full root write access to aiserver (manifest, export, PAM, firewall).
  2. Section 3 states the run's log "goes where agents can read it" without requiring a root-owned, `osmon`-read-only directory (writing as root into an `osmon`-writable directory risks file pre-creation/clobber attacks) or explicit filtering so neither secrets nor AMDServer attacker-written text (E-D4) enter the log.
  3. Section 4 forbids `osmonadmin` from running `git` or `jj` in `osmon`'s repos, while `gs-run` executes from "the root-owned export of the approved commit", without stating how that export is safely populated without invoking `git`/`jj` on `osmon`'s repo config.
- **Fix:** Specify in Section 4 (to be detailed in B1 steps 4–5):
  - `gs-run` validates the script hash against the root-owned manifest/export, then runs AMDServer scripts as `osmonadmin` (non-root), reserving aiserver root execution strictly for aiserver-root scripts.
  - `gs-run` writes logs into a root-owned, `osmon`-read-only directory (e.g., `/var/log/gs-run/`, `0755`, files `0644`), bounded to sanitized states/counts (no secrets, no raw AMDServer output).
  - State the safe ingestion boundary for the export (e.g., pulling from a clean root-owned clone/remote, or copying only plain reviewed script files into the export and diffing against the prior export, never running `git`/`jj` inside `osmon`'s tree).

#### 3. `should fix` — Sections 4 & 9 (Keeping `su` until go-live: bootstrap hazard, password rotation, and seed section 5 conflict)
- **What is wrong:** Keeping `su` from `osmon` until go-live conflicts with [nobility_seed.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/nobility_seed.md#L308-L315) section 5 (a rule already in force: "never `su` or `sudo -u` from the dev user's shell"). It also leaves two concrete risks:
  1. **Bootstrap hazard:** If the owner uses `su` from `osmon` (with `ptrace_scope=0`) to install the go-live walls (`pam_u2f`, `pam_wheel`, `gs-run`, manifest, nftables rules), a compromised `osmon` can intercept or tamper with those controls as they are installed.
  2. **Password persistence:** Any `osmonadmin` password typed into `su` from `osmon` before go-live could have been captured by `osmon` and would remain valid after go-live unless rotated.
- **Fix:** Record keeping `su` until go-live as an explicit temporary owner exception to [nobility_seed.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/nobility_seed.md) section 5 (add to Section 9), enable `kernel.yama.ptrace_scope=1` now (no usability cost), require using the text console (`Ctrl+Alt+F3`) — never `su` — when installing Section 5's go-live controls, and require rotating `osmonadmin`'s password at the console when `su` is disabled at go-live.

#### 4. `should fix` — Section 3 (Read-only diagnostics by name: output schema, rate limit, `detail` exclusion, and `gsmon` privileges)
- **What is wrong:** The optional diagnostics path validates the `osmon`-written request file, but leaves four controls unstated:
  1. **Output validation & E-D4:** It does not require `gs-watch` to schema-validate and size-cap the *response* (numbers and fixed words only — never raw log lines or unit status text that could carry attacker-written content under E-D4) and write it to a `gs-watch`-owned, `osmon`-read-only directory.
  2. **Rate limit:** Nothing stops a compromised `osmon` from requesting reports in a tight loop to DoS `gs-watch` or AMDServer.
  3. **`detail` exclusion:** In [09_plan_E8_controls_v0.1.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/09_plan_E8_controls_v0.1.md#L218-L229) H2, `gsmon-dump` also supports `detail <category>` (owner-only, never handed to an agent). The diagnostics request enum must explicitly exclude `detail`.
  4. **`gsmon` privileges:** `gsmon` on AMDServer has no `sudo` and no `systemd-journal` access; running on-demand `journalctl`/`nft`/`amd-smi` directly as `gsmon` would widen `gsmon`'s attack surface.
- **Fix:** Require that (a) `gs-watch` reads the request file with `O_NOFOLLOW`, a small size cap, and a per-report/global cooldown; (b) the request enum is strictly separate from H2's owner-only `detail <category>`; (c) `gsmon` stays unprivileged (reading pre-computed root-timer snapshots in `/var/lib/gsmon/` or calling a no-arg root helper that emits only counts/states); and (d) `gs-watch` schema-validates and size-caps every response before writing it to a `gs-watch`-owned, `osmon`-read-only folder.

#### 5. `should fix` — Section 5.2 (Wall check scoped only to `AMDServer:22` and missing watcher-to-steward state file check)
- **What is wrong:** Section 5.2 checks that `osmon` cannot reach `AMDServer:22` rather than **all ports** on AMDServer ([nobility_seed.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/nobility_seed.md#L254) 2f step 2: "any port, LAN or tailnet"). Once E8 H2's post-front-door-close check adds a tailnet grant from aiserver to `AMDServer:8000`, checking only port 22 would miss `osmon` reaching port 8000 (live chats, E-D4). Section 5.2 also omits verifying that `osmon` cannot **write** the watcher-to-steward state file (which would let `osmon` trigger `gs-stop-front` or unit restarts).
- **Fix:** Check `osmon` against **all ports** on AMDServer (including 22 and 8000) over LAN and tailnet, and verify `osmon` has no write access to the watcher-to-steward state file or `gs-watch`/`gs-steward` directories.

#### 6. `should fix` — Sections 3 & 5.8 (Steward's AMDServer-side privilege boundary and egress/hash inclusion)
- **What is wrong:** Sections 3 and 5.8 add a dedicated AMDServer account for the steward (`AllowUsers` names it, one `restrict` + forced-command key per job), but `gs-update`, `gs-stop-front`, `gs-stop`, and `gs-restart` require root on AMDServer. The draft does not state how the steward escalates safely or how its AMDServer account is contained.
- **Fix:** State in Section 5.8 (or require in the steward's spec before go-live) that the steward's AMDServer account has: root-owned `authorized_keys` (`/etc/ssh/authorized_keys/<user>`, `0640`, like `gsmon`), `sudoers.d` rules permitting `NOPASSWD` *only* for those exact root-owned wrapper scripts with fixed arguments (and never clearing `/var/lib/gs-update/unreviewed` or refreshing H2 baselines — owner-only), no outbound/loopback access in H1 `egress.nft` rule 2, and its `authorized_keys`/`sudoers.d` hashed in H2 bucket P.

#### 7. `nit` — Section 5.5 (Titan unplugging discipline, `ControlPath`, and PIN check consistency)
- **What is wrong:** Section 5.5 says "plug the Titan in only when the admin console is in front", but does not explicitly state to **unplug before switching back** to `osmon` (and if a Titan was plugged in during an `osmon` session, unplug before switching to the admin VT and re-plug there so no open `/dev/hidraw*` fd from `osmon` survives the VT switch). It also assumes `-O verify-required` unconditionally whereas Section 5.1 rightly notes checking `fido2-token -I` for FIDO2 PIN support, and omits stating that `ControlPath` lives under `~osmonadmin/.ssh/cm/%C` (`0700`), not `/tmp`.
- **Fix:** Add the explicit unplug-before-switching-back rule, the `ControlPath` location, and the `fido2-token -I` check to Section 5.5.

#### 8. `nit` — Sections 3, 5, and 9 (Minor completeness items)
- **What is wrong:**
  - Section 3 notes the watcher and steward each get their "own dedicated chat" to build them; since all chats run as `osmon`, separate chats provide context hygiene rather than OS isolation (D6 review + manifest + `gs-run` are the actual security gate).
  - Section 8 gap 3 (append-only off-site backup) is required before go-live and listed in Section 9, but omitted from Section 5's go-live checklist.
  - Section 9's seed row should explicitly note that [nobility_seed.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/nobility_seed.md#L243-L250) 2f step 1(b), section 4, and section 7 Q5 change from "steward account waits for several castles" to "steward gets its own account at go-live even with one castle".
- **Fix:** Add a one-line clarification in Section 3, add gap 3 to Section 5's checklist, and expand the seed row in Section 9.

---

### Answers to Section 11 Questions

1. **Are round 1's findings closed (section 10)?**
   - **Closed:** Sec S1 / Gemini Q1 (mini-PC + residual risk accepted on paper), Sec S2 / Gemini 6 (contradicted docs, aside from seed section 5's `su` rule), Sec S7 / Gemini 8 (laptop standby dropped), Sec S8 / Gemini Q5 (seed reconciled, minor nit on steward account row), Sec N1 / Gemini 5 (untagged aiserver + Tailnet Lock), Sec N2 / Gemini 4 (polkit always-refuse), Sec N3 (web research wording), Gemini 1 (`input` group verified gone), Gemini 9 (`AllowUsers` and `from=` families).
   - **Not fully closed:**
     - **Gemini 2 / Sec S3 / N4 (Cloudflare & one-account scope):** Still open due to the SDDM browser option in `osmonadmin` (Finding 1).
     - **Sec A0 / B1 / Gemini 7 (`gs-run` & entry route):** Mostly closed, but `sudo gs-run` privilege scope, log directory safety, export ingestion, and `su` bootstrap/rotation need tightening (Findings 2–3).
     - **Sec S4 (one-layer wall):** Needs all-ports check (including 8000) and steward state-file write protection (Finding 5).
     - **Sec S5 / S6 / Gemini 3 (hidraw & session hygiene):** Needs explicit unplug-before-switching-back and `ControlPath` location (Finding 7).
2. **Is the go-live entry route (section 4) and `gs-run` sound, and is keeping `su` until go-live acceptable?**
   - **Entry route & `gs-run`:** Sound in design, once `gs-run` runs AMDServer scripts non-root (as `osmonadmin`), writes logs to a root-owned `osmon`-read-only directory, and defines a safe export ingestion path without running `git`/`jj` in `osmon`'s repos (Finding 2).
   - **Keeping `su` until go-live:** Acceptable only as an explicit temporary exception to [nobility_seed.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/nobility_seed.md) section 5 during the LAN test phase, **provided** `ptrace_scope=1` is set now, the go-live controls themselves are installed from the text console (never via `su`), and `osmonadmin`'s password is rotated at the console when `su` is disabled (Finding 3).
3. **Is the read-only diagnostics option (section 3) safe as described?**
   - **Not yet as written.** Safe once `gs-watch` enforces `O_NOFOLLOW`, request rate limits/cooldowns, strict exclusion of H2's owner-only `detail <category>`, strict schema/size validation on *responses* (numbers and fixed words only, written to a `gs-watch`-owned `osmon`-read-only folder), and `gsmon` stays unprivileged on AMDServer (Finding 4).
4. **Anything the court model (section 3) or the cells' build in their own chats leaves open?**
   - Three items: (a) the steward's AMDServer-side privilege/containment boundary (`authorized_keys` ownership, narrow `sudoers.d`, H1 egress rule 2, H2 bucket P, and keeping baseline refresh / `unreviewed` clearing owner-only — Finding 6); (b) protecting the watcher-to-steward state file from `osmon` writes (Finding 5); and (c) noting that dedicated build chats give context hygiene, not OS isolation, since all chats run as `osmon` (Finding 8).

---

Not ready
