# Royal appointments file: design (draft 0.2, 2027-01-01)

The seed (section 2) says a royal appointment is recorded in the owner's manifest (B1 step 4), which
isn't built. This is its first piece, small enough to build before Generation 2. Tightened after the
whole-geneline review (`docs/audits/geneline_gen1_review_gemini.md`, finding 6; round 2, `geneline_gen1_r2_gemini.md`, findings 1 and 2, applied in 0.2). **Design only:** the
script is built through the usual review, rehearsed in the Proving Ground (root install on aiserver,
`AGENTS.md` step 6), and installed on the owner's go.

## What it is, and isn't

- A record only the owner can change: an agent can read who is appointed, and no agent can rewrite it.
- **Not enforcement.** Until B1's launch gate (step 5), nothing stops a chat from *claiming* to be
  Royalty; the file lets the owner, and any agent, check the claim. Royalty holds no key, so a false
  claim gains nothing it can run (seed, section 2).

## The file

- `/etc/gstories/appointments` on aiserver, `root:root 0644`, `etc_t`.
- **A state table: one line per generation**, tab-separated, a header line first:

  ```
  gen	role	agent	appointed	ended	status	seed_commit	seed_sha256	review
  1	royalty	gstories-royal-chat-gen1	2026-12-28	<date>	ended	<40 hex>	<64 hex>	docs/audits/<passing review>.md:<64 hex>
  2	royalty	<agent-id>	<date>	-	active	<40 hex>	<64 hex>	docs/audits/<passing review>.md:<64 hex>
  ```

- Fields, each checked by regex before writing:
  - `gen`: a positive integer, one line per `gen`, increasing.
  - `role`: `royalty` (other roles later).
  - `agent`: `[a-z0-9._-]{1,64}`, no spaces or quotes (a short id; the description lives in the seed's
    section 6 table).
  - `appointed`, `ended`: `YYYY-MM-DD`, or `-` for `ended` while active.
  - `status`: `active` or `ended`. **At most one `active` line per role.**
  - `seed_commit`: the full 40-hex commit of the seed the generation inherited. `seed_sha256`: the
    SHA-256 of `docs/plans/drafts/nobility_seed.md` at that commit.
  - `review`: the path and SHA-256 of the **passing** whole-geneline review report the hand-over rests on.
  - **Generation 1 is the exception:** it inherited no reviewed seed (it wrote the first one), so its row
    records the seed and the passing review at its hand-over, the same as Generation 2's.

**Validation (the script refuses anything else):**
- Hex fields are lowercase only (`[0-9a-f]{40}`, `[0-9a-f]{64}`).
- `review` is `PATH:HEX`, with `PATH` matching `^[A-Za-z0-9._/-]+$`, relative (no leading `/`), with no
  `..` segment and no colon; no field may hold a tab or newline.
- `appointed` is a real calendar date. `status=active` requires `ended=-`; `status=ended` requires a real
  calendar date on or after `appointed`.
- Adding a generation is refused while another line for the same role is `active`, and refused if `gen`
  isn't one more than the highest `gen`; ending one is refused if its line is missing or already ended.
- `role` defaults to `royalty` and is checked against a fixed list.

## The writer script

- `gs-appoint`, installed to `/usr/local/sbin/` (`bin_t`), `root:root 0755`; run by the owner with
  `sudo` from the admin login (the root route), never from an `osmon` shell.
- **Inputs by validated command-line flags**, never from a file `osmon` staged:
  - `--add-gen N --agent ID --appointed DATE --seed-commit HEX --seed-sha256 HEX --review PATH:HEX
    [--role royalty] [--status ended --ended DATE]` (the last pair only for recording a past generation);
  - `--end-gen N --ended DATE`.
- The owner runs it from the `osmonadmin` session in a terminal where pasting works (the hex values are
  long), not from the bare console.
- It prints the current file and the proposed one, shows the difference, and asks the owner to type
  `yes`, **read from `/dev/tty`**, never from piped input; anything else aborts with no change.
- **One writer at a time:** it takes a lock (`flock` on `/etc/gstories/.appointments.lock`) for the whole
  run.
- **Atomic write:** a temporary file in `/etc/gstories/`, `fsync`, then `rename`, then `fsync` of the
  folder; mode (`0644`), owner and label set before the rename. `/etc/gstories/` and
  `/etc/gstories/appointments.d/` are `root:root 0755`.
- **History:** before each change (not on the first creation, when there is nothing to keep) it copies
  the old file to `/etc/gstories/appointments.d/<UTC timestamp>`, created with `O_CREAT|O_EXCL` so it
  can't overwrite an existing snapshot, with a `.sha256` beside it, both `0444`.
- `gs-appoint --check` (runs as any user): validates the file (format, the rules above, one `active` per
  role, increasing `gen`; zero `active` lines is valid, and then it says so and exits 3, so a session can
  tell "nobody is appointed" from an error), checks it is `root:root 0644` and its folder `root:root 0755` (not writable by
  `osmon`), and prints the active line. Royalty runs it at the start of a session.

## First use (hand-over day)

1. Record Generation 1 as a past generation: `--add-gen 1 --agent gstories-royal-chat-gen1 --appointed
   2026-12-28 --status ended --ended <date>`, with seed 0.9's commit and hash and the passing review.
2. Add Generation 2: `--add-gen 2 --agent <id> --appointed <date>`, with the same seed and review.
3. The seed's section 6 table points to this file; Generation 2 adds its row with the owner's go.

## Later

The file becomes the first section of the owner's manifest (B1 step 4); B1 step 5's launch gate reads it
before a royal session starts.
