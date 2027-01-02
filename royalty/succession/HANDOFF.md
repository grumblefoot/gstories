# Royal succession chat: hand-off, 2027-01-01

For the build chat (Antigravity/Gemini) that builds the tools for the royal succession, starting with
`gs-appoint`. Its own chat, branch `royal_succession`, workspace
`~/Desktop/Experiments/gstories-worktrees/royal_succession` (owner, 2027-01-01). Read `AGENTS.md` first (the
build-chat flow, and the rule that **a go comes only from the owner, in this chat, naming the step**), then
this file. Answers from the royal chat arrive in [ANSWERS.md](ANSWERS.md); you return here, under "Where
things stand". **Nothing is built.**

## Why

Generation 1 of Royalty (the royal chat, Claude) is handing over to Generation 2. The seed
(`docs/plans/drafts/nobility_seed.md`, section 2) says an appointment is recorded where no agent can
rewrite it, not only in a conversation. The full owner's manifest (B1 step 4) isn't built; its first piece
is the **appointments file**, written only by root through a small script, `gs-appoint`. The design is
reviewed (Gemini, three rounds, last LGTM): [`../APPOINTMENTS.md`](../APPOINTMENTS.md) draft 0.2. **Build
exactly that design**; if something in it can't work, say so in your hand-off instead of changing it.

## Increment A1: `gs-appoint` (at most 5 items)

1. **`royalty/succession/gs-appoint`**: one Python 3 program (stdlib only, runs with `python3 -IB`), with
   `--add-gen`, `--end-gen` and `--check` exactly as `APPOINTMENTS.md` describes: the tab-separated state
   table, every validation rule (lowercase hex, the `PATH` regex, dates, one `active` per role, increasing
   `gen`, the Generation 1 exception), the diff and the `yes` read from `/dev/tty`, the `flock`, the atomic
   write with both `fsync`s, the `O_CREAT|O_EXCL` snapshots with `.sha256` (skipped on first creation), and
   `--check`'s ownership and mode checks and exit codes (0 one active line, 3 none active, other non-zero for
   an invalid file). Paths are constants (`/etc/gstories/…`); **no environment variable or flag may change
   them** (tests patch them in-process).
2. **`royalty/succession/gs_appoint_install.sh`** (`apply` / `check` / `rollback`, run by the owner as root
   from `/root/run/succession/`): installs `gs-appoint` to `/usr/local/sbin/` `root:root 0755` (on this
   Fedora `/usr/local/sbin` is a symlink to `bin`; both are `bin_t`: check with `matchpathcon`), creates
   `/etc/gstories/` and `/etc/gstories/appointments.d/` `root:root 0755`, and runs `restorecon`. It does not
   write the appointments file (the owner does that with `gs-appoint`). `rollback` removes the program and
   the two folders only if they hold no appointments file. Follow the seed's "Before you… write a script that
   runs as root" checklist (section 3): no `sudo` inside, no `grep -q` under `pipefail`, count outputs.
3. **Tests** (`royalty/succession/tests/test_gs_appoint.py`, offline, no root): each validation rule
   accepting and refusing; the Generation 1 exception; refusing a second `active`; refusing a missing or
   ended `--end-gen`; a non-tty `yes` refused; snapshot refuses overwrite; atomic write leaves the old file
   on a failure; `--check` exit codes and the mode/ownership checks; no env var changes a path.
4. **Proving Ground rehearsal** (`AGENTS.md` step 6: a root install on aiserver): ask the royal chat to
   brief the Proving Ground once your reviews pass; don't run it yourself. It will run `apply`, `check`,
   `gs-appoint` with synthetic values (both First use steps, then `--check`), and `rollback`, in a
   throwaway guest with SELinux enforcing.
5. **Notes:** a short `royalty/succession/NOTES.md`: how the owner runs it (the commands for the First use in
   `APPOINTMENTS.md`, with placeholders), how to undo, and what the tests fake.

**Reviews:** `hermes-goldfish` rounds first (briefs of at most 5 items, exact paths), then the final round
with `claude-goldfish`, applying `docs/reviewers/security-architect.md` (it runs as root). Save each round as
`docs/audits/gs_appoint_r<N>_<hermes|claude>.md`. Loop until a clean LGTM; after 5 rounds without one, stop
and return with the open findings.

**Return** (here, under "Where things stand"): the reviewed commit; the SHA-256 of every file reviewed and
to be installed; the test command and its result; the review reports. Leave nothing uncommitted.

## Rules (from `AGENTS.md`, restated)

- Work only in your workspace, with `jj` (no `.git` there); commit explicit paths; move your bookmark after
  each commit (`jj bookmark set royal_succession -r @-`). Never push.
- Never run `ssh amdserver`; never read `.env` files, `logs/`, `qa-logs/`, `backups/` or chat content.
- Nothing runs as root from your chat: the owner runs root steps by the root route.
- Briefs carry no secrets, no real addresses and no household names.

## Where things stand

- **2027-01-01 (return from succession build chat — Increment A1 `gs-appoint` built & reviewed, Opus R3 clean LGTM):**
  - **Reviewed commit:** `f2c998cb0addfdd4b0ed00a3106e8441e0c4aac8` (change `vnpkrnyn`); branch `royal_succession` tip differs from `f2c998cb` only in this `HANDOFF.md` entry. No design deviations from `royalty/APPOINTMENTS.md` draft 0.2; nothing run as root on aiserver.
  - **SHA-256 of every file reviewed and to be installed** (verified via `jj file show -r f2c998cb <path> | sha256sum`):
    - **To be installed / run via `/root/run/succession/`:**
      - `royalty/succession/gs-appoint` (`-> /usr/local/sbin/gs-appoint`, `root:root 0755`, `bin_t`): `2fb11844d9c0bc7ff9c778f5056c6115784122a3e7f5c7ef345d7c2c13018898`
      - `royalty/succession/gs_appoint_install.sh` (root installer `apply` / `check` / `rollback`): `9758248da5e564219e2d33a92400fa02f40ec5eb240a5b7183e1b0b2a745239b`
    - **Tests and operator notes reviewed:**
      - `royalty/succession/tests/test_gs_appoint.py`: `cdc6f4ff9e532ccd3a55e1ae01d2151abf77886ef6537981c1c6f8c813ec216e`
      - `royalty/succession/NOTES.md`: `128423d7ad0248d6e89476eb1ce71f0a48a845d36bcdb5fa14666c91575b164b`
  - **Test commands and results (offline, unprivileged):**
    - `/usr/bin/python3 -IB -m unittest discover -s royalty/succession/tests -v` -> `Ran 19 tests in 1.472s — OK` (system Python 3.15.3 with `-IB`).
    - `pytest royalty/succession/tests/test_gs_appoint.py -v` -> `19 passed, 116 subtests passed in 1.63s` (Python 3.14.5).
  - **Review reports (committed in `f2c998cb`):**
    1. `docs/audits/gs_appoint_r1_hermes.md` (`54ee3c5ecbf599cefdc2f643e52b3f3759b02efc147378eae219208cf37f1c59`) — `hermes-goldfish`: `LGTM with changes` (1 should-fix on post-rename directory `fsync` error preserving the new snapshot, plus notes on `gen` digit bound / `OSError` clean exit, pre-creating `.appointments.lock` `0600` in `apply`, fault-injection subtests, and `resolved_sbin` check; all applied).
    2. `docs/audits/gs_appoint_r2_hermes.md` (`df47f5b2f7dddd92e575dcd86437d5acf01cf707f0f908c88147e96728cb0193`) — `hermes-goldfish`: `LGTM with changes` (all R1 fixes verified; 1 should-fix adding an executable `RESTORECON_PATH` non-zero exit test to match `NOTES.md`, plus 2 notes on `BaseException`-safe `committed` flag and testing `rollback` when `.appointments.lock` was removed; all applied).
    3. `docs/audits/gs_appoint_r3_claude.md` (`ad5e01320674fbc99a2cb6271b287e0bb0b2002bd34b350616187d7a3b623cfd`) — `claude-goldfish` (Opus, applying `docs/reviewers/security-architect.md`): **clean `LGTM`** (0 blocking, 0 should-fix, 6 optional notes left untouched so the committed files match the exact reviewed hashes).
  - **Next step (`AGENTS.md` step 6 / `HANDOFF.md` item 4):** Ready for Royalty's inspection and for Royalty to brief the Proving Ground (`nobility/proving_ground/`) to rehearse `gs_appoint_install.sh apply`, `check`, `gs-appoint` with synthetic values (both First use steps and `--check`), the `rollback` guard when `/etc/gstories/appointments` exists, and clean `rollback` in a throwaway Fedora 45 guest with SELinux enforcing.
- 2027-01-01: hand-off written by the royal chat (Generation 1). Waiting for the owner's go in your chat.
