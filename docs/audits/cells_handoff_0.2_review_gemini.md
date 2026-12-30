**LGTM**

All seven round-1 findings are resolved, and nothing blocks a fresh watcher or steward chat from starting its spec. Two minor non-blocking notes follow.

### Round-1 findings

| # | Status | Check |
|---|---|---|
| 1 | Resolved | [cells/README.md](file:///home/osmon/Desktop/Experiments/gstories/cells/README.md) documents interfaces 2 and 3; [cells/watcher/HANDOFF.md](file:///home/osmon/Desktop/Experiments/gstories/cells/watcher/HANDOFF.md) (W4, Settle #6) and [cells/steward/HANDOFF.md](file:///home/osmon/Desktop/Experiments/gstories/cells/steward/HANDOFF.md) (Settle #6) cross-link them, clear both marks, and include each other in "Read". |
| 2 | Resolved | [cells/watcher/HANDOFF.md](file:///home/osmon/Desktop/Experiments/gstories/cells/watcher/HANDOFF.md) ("Decided", W4, W6) puts `gsstew`'s keys, `sudoers.d`, and wrappers in bucket P and routes its drops to `drop_other`; [cells/steward/HANDOFF.md](file:///home/osmon/Desktop/Experiments/gstories/cells/steward/HANDOFF.md) (S2) matches. |
| 3 | Resolved | [cells/watcher/HANDOFF.md](file:///home/osmon/Desktop/Experiments/gstories/cells/watcher/HANDOFF.md) ("Decided" → Disk, W1) restores journald caps (`SystemMaxUse=2G`, `SystemKeepFree=10G`, bucket P drop-in) and log rotation. |
| 4 | Resolved | [cells/README.md](file:///home/osmon/Desktop/Experiments/gstories/cells/README.md) ("When" → "Known gaps until go-live") honestly states all four interim gaps (including Cockpit/9090, G7, touchless keys under `su`, reviewer-hash check, and SSH-only front-door check) and names each go-live closure. |
| 5 | Resolved | [cells/steward/HANDOFF.md](file:///home/osmon/Desktop/Experiments/gstories/cells/steward/HANDOFF.md) ("Where things stand", Settle #6) removes the misattributed alert check from `gs-update` and restricts its SSH output to fixed words and an exit code. |
| 6 | Resolved | [cells/watcher/HANDOFF.md](file:///home/osmon/Desktop/Experiments/gstories/cells/watcher/HANDOFF.md) (Settle #3, "Decided", Settle #9) corrects GPU `mem` 100 °C and CPU 90 °C (alert only), and moves the settled seed 2f step 6 + rev 5.9 self-watch paths (including `empower`) into "Decided". |
| 7 | Resolved | S3→S4 timer/gate wiring clarified in [cells/steward/HANDOFF.md](file:///home/osmon/Desktop/Experiments/gstories/cells/steward/HANDOFF.md); rev 5.9 added and single-review "or" fixed in [cells/README.md](file:///home/osmon/Desktop/Experiments/gstories/cells/README.md); pre-`gs-run` key generation added to [cells/watcher/HANDOFF.md](file:///home/osmon/Desktop/Experiments/gstories/cells/watcher/HANDOFF.md) (Settle #10). |

### New findings

1. **Package-list delivery: settled in README vs. open in steward hand-off — Non-blocking**
   - **File & section:** [cells/README.md](file:///home/osmon/Desktop/Experiments/gstories/cells/README.md#L97-L105) ("The interfaces between them" #2), [cells/steward/HANDOFF.md](file:///home/osmon/Desktop/Experiments/gstories/cells/steward/HANDOFF.md#L101-L107) ("Settle in the spec" #5), and [cells/watcher/HANDOFF.md](file:///home/osmon/Desktop/Experiments/gstories/cells/watcher/HANDOFF.md#L84-L88) ("Settle in the spec" #2).
   - **What:** README interface 2 states as decided that the package list is "served only through the owner-only `detail` pull," whereas steward Settle #5 still presents two open options (`detail` pull vs. watcher relaying fixed fields). Also, watcher Settle #2 describes `cells/CONTRACT_state_file.md` as covering only the state file, omitting interface 2's section mentioned in README.
   - **Source:** [09_plan_E8_controls_v0.1.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/09_plan_E8_controls_v0.1.md#L140-L169) (H1, "The update download"); internal consistency across the three hand-offs.
   - **Fix:** Mark interface 2's package-list transport as settled in steward Settle #5 (or open in README #2), and add one line to watcher Settle #2 noting that the contract file also includes interface 2's AMDServer update marks/results.

2. **Paragraph join in README interim gap 4 — Non-blocking**
   - **File & section:** [cells/README.md](file:///home/osmon/Desktop/Experiments/gstories/cells/README.md#L57-L61) ("When" → "Known gaps until go-live", item 4).
   - **What:** The closing sentence ("AMDServer serves internal testers now, so the cells' own controls...") is merged onto item 4's `*Closed by:*` line instead of starting a new paragraph.
   - **Source:** Formatting / clarity in [cells/README.md](file:///home/osmon/Desktop/Experiments/gstories/cells/README.md#L57-L61).
   - **Fix:** Insert a blank line before "AMDServer serves internal testers now...".
