**LGTM with changes**

The three hand-offs are well-structured and mostly faithful to revision 0.5, E8 rev 0.12, and seed 0.8, but four blocking issues would cause mismatched cross-cell interfaces, dropped H2 controls, or understated interim risks.

1. **Undocumented second cross-cell interface (AMDServer `gs-update` state and baseline refresh) — Blocking**
   - **Where:** [cells/README.md](file:///home/osmon/Desktop/Experiments/gstories/cells/README.md) ("The one interface between them"), [cells/watcher/HANDOFF.md](file:///home/osmon/Desktop/Experiments/gstories/cells/watcher/HANDOFF.md) (Settle #6, W1/W4), [cells/steward/HANDOFF.md](file:///home/osmon/Desktop/Experiments/gstories/cells/steward/HANDOFF.md) (Settle #5, S1).
   - **What is wrong:** `README.md` calls the state file "the one interface," but the cells share a second interface: S1 writes `/var/lib/gs-update/unreviewed`, the last-run result, `needs-restarting`, and the package list (which `steward/HANDOFF.md` Settle #5 proposes serving via the watcher's `detail` pull), while W1/W4 must read them for `status.json` and `update_drift`. Also, `watcher/HANDOFF.md` Settle #6 omits that baseline refresh must clear **both** `/var/lib/gs-update/unreviewed` and the steward's aiserver-side mark, and neither hand-off tells its chat to read the other's.
   - **Source:** [09_plan_E8_controls_v0.1.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/09_plan_E8_controls_v0.1.md) H1 ("The update download" items 4–5) and H2 ("Status file", "Update drift vs a trigger"); [nobility_seed.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/nobility_seed.md) section 4.
   - **Fix:** Document this AMDServer-side and baseline-refresh contract in `README.md` (or alongside `cells/CONTRACT_state_file.md`), state in `watcher/HANDOFF.md` that W4/Settle #6 depends on S1 and clears both marks, and add each hand-off to the other's "Read" list.

2. **`gsstew` missing from the watcher's bucket P and drop-counter split — Blocking**
   - **Where:** [cells/watcher/HANDOFF.md](file:///home/osmon/Desktop/Experiments/gstories/cells/watcher/HANDOFF.md) (W4, W6); [cells/steward/HANDOFF.md](file:///home/osmon/Desktop/Experiments/gstories/cells/steward/HANDOFF.md) (S2).
   - **What is wrong:** `watcher/HANDOFF.md` never mentions `gsstew`. Because E8 H2 predates revision 0.5's `gsstew`, a fresh watcher chat will omit `/etc/ssh/authorized_keys/gsstew`, its `sudoers.d` file, and its wrappers from bucket P (W4), and omit `gsstew` from `drop_other` (W6). S2's H1 rule-2 entry also needs to jump to `drop_other` once W6 lands.
   - **Source:** [11_plan_E_rev_admin_seat.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/11_plan_E_rev_admin_seat.md) section 5.8; [09_plan_E8_controls_v0.1.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/09_plan_E8_controls_v0.1.md) H2 ("Update drift vs a trigger", "Named drop counters").
   - **Fix:** Explicitly include `gsstew`'s keys, `sudoers.d` entry, and wrappers in W4 (bucket P), and route `gsstew` drops to `drop_other` in both W6 and S2.

3. **H2 disk/log caps dropped from watcher increments — Blocking**
   - **Where:** [cells/watcher/HANDOFF.md](file:///home/osmon/Desktop/Experiments/gstories/cells/watcher/HANDOFF.md) ("Where things stand" vs. "Proposed increments").
   - **What is wrong:** "Where things stand" notes "no journald caps," but journald caps (`SystemMaxUse=2G`, `SystemKeepFree=10G`) and SPM/SillyTavern log rotation disappear from "Decided," "Settle in the spec," and W1–W9.
   - **Source:** [09_plan_E8_controls_v0.1.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/09_plan_E8_controls_v0.1.md) H2 ("Disk" and bucket P's `journald.conf.d/` drop-in).
   - **Fix:** Add journald caps and log rotation to "Decided" and assign them to an increment (e.g., W1 or W4).

4. **Interim phase safety gaps understated — Blocking**
   - **Where:** [cells/README.md](file:///home/osmon/Desktop/Experiments/gstories/cells/README.md) ("When" → "Known gaps until go-live").
   - **What is wrong:** No direct `osmon` escalation is introduced if key/state/code permissions hold, but the stated gaps are incomplete:
     - Without B1 step 2, `osmon` (and the web goldfish cell, G7) can reach **all** LAN-exposed ports on AMDServer—including Cockpit (open to aiserver's LAN IP until 9a)—not just port 22.
     - Deploying the cells places **touchless SSH keys** (including `gsstew`'s `NOPASSWD` `sudo` wrappers) on aiserver while `su` from `osmon` is still open and before `pam_u2f`, `gs-run`/manifest, and W8 exist; hijacking an owner `su` session would now yield persistent touchless access that B1a prevents today.
     - Without `gs-run`/manifest, installs, key generation, and baseline refreshes rely on the owner checking hashes against independent reviewer output (not the authoring chat's summary); and front-door close has no outside port-8000 verification until B1 step 2.
   - **Source:** [11_plan_E_rev_admin_seat.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/11_plan_E_rev_admin_seat.md) sections 4, 5.2, 5.4, 8 gap 2; [09_plan_E8_controls_v0.1.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/09_plan_E8_controls_v0.1.md) H2 & H3; [nobility_seed.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/nobility_seed.md) section 2c.
   - **Fix:** List all four interim gaps in `README.md` and name the go-live check that closes each.

5. **`gs-update` streams raw `dnf` output over SSH (E-D4) and misattributes alert check — Non-blocking**
   - **Where:** [cells/steward/HANDOFF.md](file:///home/osmon/Desktop/Experiments/gstories/cells/steward/HANDOFF.md) ("Where things stand", S1).
   - **What is wrong:** [amdserver/e8/h1/gs-update](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e8/h1/gs-update#L40) pipes `dnf upgrade` through `logger -t gs-update -s 2>&1 | tail -40`, sending raw package/scriptlet text back over SSH. Also, "Where things stand" lists "no check for open alerts" as missing from `gs-update`, whereas the steward on aiserver checks open alerts from the state file (Settle #7).
   - **Source:** [amdserver/e8/h1/gs-update](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e8/h1/gs-update#L40); `AGENTS.md` (E-D4).
   - **Fix:** Require S1/S2 to suppress raw `dnf` output on the SSH channel (fixed words/exit code only), and remove "no check for open alerts" from `gs-update`'s gap list.

6. **Proposed vs. settled items inaccurate in `watcher/HANDOFF.md` — Non-blocking**
   - **Where:** [cells/watcher/HANDOFF.md](file:///home/osmon/Desktop/Experiments/gstories/cells/watcher/HANDOFF.md) ("Settle in the spec" #3, #9).
   - **What is wrong:** #3 says "Memory junction" (E8 specifies GPU memory, label `mem`) and omits **CPU 90 °C for 60 s (alert only)**, also proposed in E8. #9 treats self-watch paths as open while listing only rev 5.9's additions, dropping seed 2f step 6's settled list (manifest files, `osmon`'s shell start files and `~/bin`, repos' `.git/hooks` and `.claude/`, SSH/sudo settings, ntfy config) and rev 5.9's `empower` group.
   - **Source:** [09_plan_E8_controls_v0.1.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/09_plan_E8_controls_v0.1.md) H2 & section 6 Q2; [nobility_seed.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/nobility_seed.md) section 2f step 6; [11_plan_E_rev_admin_seat.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/11_plan_E_rev_admin_seat.md) section 5.9.
   - **Fix:** Fix #3 to cover GPU memory (`mem`) 100 °C and CPU 90 °C (alert only); move the settled seed 2f step 6 + rev 5.9 paths into "Decided."

7. **Minor cross-file polish — Non-blocking**
   - **Where:** [cells/steward/HANDOFF.md](file:///home/osmon/Desktop/Experiments/gstories/cells/steward/HANDOFF.md) (S3–S4), [cells/README.md](file:///home/osmon/Desktop/Experiments/gstories/cells/README.md) ("Which document governs", "Rules for both chats"), [cells/watcher/HANDOFF.md](file:///home/osmon/Desktop/Experiments/gstories/cells/watcher/HANDOFF.md) (Settle #10).
   - **What is wrong:** S3 creates the weekly timer while S4 adds the state-file reader (clarify S4 wires the alerts-open gate into the weekly update); `README.md` omits rev 5.9 from "Which document governs" and writes "one review (…security architect… **and** Gemini…)" (reads as two); `watcher/HANDOFF.md` #10 omits pre-`gs-run` key generation (unlike `steward/HANDOFF.md` #8).
   - **Source:** [11_plan_E_rev_admin_seat.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/11_plan_E_rev_admin_seat.md) sections 3, 5.9.
   - **Fix:** Clarify S3→S4 wiring, add 5.9, change "and" to "or" for single-review steps, and note root-route key generation in `watcher/HANDOFF.md` #10.
