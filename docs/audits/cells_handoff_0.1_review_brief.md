# Review brief: watcher and steward cell hand-offs (round 1)

You are an independent reviewer with no earlier context. Read-only. Do not read `logs/`, `qa-logs/`,
`backups/`, any `.env` file, credentials, or SillyTavern `data/`.

## What is being reviewed

Three hand-off documents that start two new build chats, one per "cell":
- `cells/README.md` (shared rules, read first by both chats)
- `cells/watcher/HANDOFF.md`
- `cells/steward/HANDOFF.md`

The **watcher** is a deterministic program (no model) on aiserver. It pulls a numbers-only status from
AMDServer, alerts the owner's phone, and writes a fixed-word state file. The **steward** is a deterministic
program that runs the weekly update and a few fixed containment actions from that state file. The owner
decided both start on today's AMDServer before it is wiped and rebuilt from the repo. That is a discovery
phase, so the repo must end up holding everything needed to regrow them.

## Source documents the hand-offs must match

- `docs/plans/drafts/11_plan_E_rev_admin_seat.md`: sections 3 and 5 (5.2, 5.3, 5.8, 5.9), 8 and 9.
  Decided by the owner, not yet folded into the others; it wins where they differ.
- `docs/plans/drafts/09_plan_E8_controls_v0.1.md`: H1 ("The update download" and the standing approval),
  H2 (all) and H3.
- `docs/plans/drafts/nobility_seed.md`: sections 2a, 2d, 2e, 2f and 4.
- `amdserver/e8/h1/gs-update`: the update script as it exists today.
- `AGENTS.md`: the repo's rules.

## Check

1. **Fidelity.** Does anything in the hand-offs contradict or drop a requirement in the sources? Look
   especially at:
   - the standing approval's guards;
   - the `gsstew` design (revision 5.8);
   - `gsmon`'s limits;
   - E-D4 (numbers and fixed words only);
   - who can write the state file.
2. **Things the sources settle that the hand-offs present as open**, or the reverse: open items stated as
   decided.
3. **Safety of the interim phase** (README, "When"). Running the cells on the live box before the
   aiserver walls and `gs-run` exist: are the stated gaps complete and honest? Does anything let an agent
   in `osmon` gain power over AMDServer that it lacks today? Since B1a, agents reach AMDServer only
   inside an owner-opened Titan window.
4. **Hand-off quality.** Could a fresh chat start the spec from these alone, without asking? Are
   dependencies and order between the two cells (state file contract, W7 before S4) clear and consistent
   across the three files?
5. Anything else that would cause a wrong build.

## Output

A verdict line first: **LGTM**, **LGTM with changes**, or **Not ready**. Then numbered findings, each
with:
- file and section;
- what is wrong;
- the source that shows it (file and section);
- a suggested fix;
- blocking or not.

Keep it under 900 words.
