# S1.1 Round 3 review (Claude Opus D6): **LGTM with minor notes**

There are no blockers and no regressions. Notes 1 and 5 are resolved. Note 4 is resolved except for leftover version text. None of the notes below needs a code change or another review round.

This was a static review: I did not run the tests or compute any SHA-256. The owner's hash check still has to confirm `gs-update` is `f0eabecb…b647`, and the 27/27 pass is the hand-off's claim.

## Round 2 notes

**Note 1, rollback from S1.1 to S1: resolved**
- `PLAN.md:131-134` keeps S1 in `/root/run/w1s1/` and reverts with that directory's `apply`. `PLAN.md:135-140` keeps `rollback` for a full return to pre-S1.
- The deploy script supports this. It takes its source from its own directory (`s1_gs_update_deploy.sh:12-13`), so that `apply` installs the S1 copy.
- `apply` keeps the existing pre-S1 backup (`:54-60`) and does not touch the marks. S1's guards therefore stay in force after a revert.

**Note 4, outdated text: resolved for the main items**
- The status line (`PLAN.md:4`), S1 prerequisites (`:93-96`) and contract section (`:405-410`) now say S1 is live and v1.1 is frozen.
- `HANDOFF.md:20-54` has the S1.1 entry, with hashes, test result and review trail.
- The `gs-update:4-5` docstring still cites PLAN v0.9 and Contract v1.0. Leaving it is reasonable, because changing it would need a new hash.

**Note 5, test gap: resolved**
- **Running instance wins:** `test_s1.py:641-646` has `alt` active while `hauhau` is the enabled symlink, and expects `alt`.
- **Inactive instance falls back:** `test_s1.py:648-653` has `alt` loaded but inactive, and expects `hauhau`. Wrongly picking the inactive unit would fail this test.
- **Existing tests still hold:** the listing is reset at line 654, and the two failure cases still run with exactly one valid symlink present. They still prove there is no fall-through.
- The file has 27 test methods, matching the hand-off.

**`gs-update`:** the sections Round 2 cited are at the same line numbers with the behaviour it described. This is consistent with "unchanged", but only the hash proves it.

## Minor notes

**A. The staging rule doesn't mention the deploy script (put this in the window plan)**
- **Weakness:** `PLAN.md:131-132` lists only `h1/gs-update` for `/root/run/s1_1/`.
- **Failure path:** if the operator runs the copy in `/root/run/w1s1/` instead, `apply` reinstalls S1 and `check` still passes, because it compares against S1's own source. S1.1 would appear deployed when it isn't. This fails safe, since S1's guards remain.
- **Control:** stage `s1_gs_update_deploy.sh` in `/root/run/s1_1/` too, and run `apply` and `check` from there. Confirm the printed hash is `f0eabecb…b647`.
- **Cost:** one extra file and one hash comparison.

**B. Some S3 and S4 plan text predates contract v1.1 (fix before building those increments)**
- `PLAN.md:351` still lists the v1.0 freeze as an S4 prerequisite, and `PLAN.md:333` names the v1.0 golden fixture.
- `PLAN.md:13`, `:269` and `:348` still say 13 keys, but `HANDOFF.md:67` says `forebuilding` raises this to 15. The S2 tracking item (`HANDOFF.md:54`) covers only `SPEC.md`, so add these to it.

**C. Cosmetic**
- `HANDOFF.md:5` still says "Nothing is built".
- `test_s1.py:4-5` still cites PLAN v0.9 and Contract v1.0.

## Still open from Round 2
- **Note 2** (`SPEC.md` still uses `list-unit-files` for `gs-svc`) is tracked for S2 at `HANDOFF.md:54`. It must be fixed before S2 is built.
- **Note 3** (a failed `llm-chat` lookup is not logged) is optional and can wait for the next `gs-update` edit.
- **For the rehearsal to confirm:** on the castle's systemd version, `systemctl list-units` exits `0` when nothing matches, and piped output does not shorten unit names.

## Already good enough
The lock handling, mark ordering, scan limits, fallback logic and rollback design need no further work for S1.1. It can go to the Proving Ground rehearsal once the owner's hash check passes.

**Verdict: LGTM with minor notes.**
