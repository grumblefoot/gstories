# Watcher: answers from the royal chat

The royal chat writes here; the watcher chat reads it after merging `main`. Kept in its own file so it
never collides with the watcher chat's branch. Newest first, dated.

## 2026-12-30: owner's go to BUILD W1 (code and scripts on your branch only)

**Scope:** W1 as SPEC.md v0.8 section 4 (W-R4 to W-R7) and section 7 define it: the status writer
(`gsmon-status.service`/`.timer`), `gsmon-dump`, `20-gsmon.conf`, the root-owned
`/etc/ssh/authorized_keys/gsmon` (installed **empty**: the key comes at W2), the journald caps and any
`gs-*` logrotate drop-in. **No AMDServer changes.** The royal chat deploys after review and the
owner's separate deploy go.

**Deliver on `watcher_spec_and_contract` (or a new `watcher_w1` branch), under `nobility/watcher/`:**
1. The code: `gsmon-status` and `gsmon-dump`, Python 3 stdlib only (AMDServer installs nothing new
   for W1; check the version it has with the royal chat if unsure), plus the unit files and config
   drop-ins.
2. `w1_build.sh` with `apply`, `check` and `rollback`, written like `amdserver/e8/h1/h1_build.sh`:
   - **sshd safety:** `sshd -t` before any reload; a 5-minute `systemd-run --on-active=5m` rollback
     timer armed before the reload and cancelled only after `check` passes; `check` must show that
     `amdserveradmin` is still allowed (`sshd -T -C user=amdserveradmin,addr=<aiserver>` reports it
     allowed) **and** `gsmon` is allowed only from aiserver's address. The royal chat also proves a
     fresh Titan login before cancelling.
   - **AllowUsers:** state in the script's header how the new global `AllowUsers gsmon@<aiserver>`
     combines with the existing `AllowUsers amdserveradmin` (they must add up, not replace), and make
     `check` prove it with `sshd -T`.
   - aiserver's address comes from a variable or argument, never hard-coded; no IPs in git.
   - `rollback` restores every file it replaced from a copy `apply` saved, and removes what it added.
3. Offline tests (pytest, run with `/home/osmon/Desktop/Experiments/gstories/.venv/bin/python`;
   worktrees have no `.venv`): the status schema (W-R5: strict keys, 16384-byte cap, enums);
   `gsmon-dump` (only `status` and `detail <category>`; any other `SSH_ORIGINAL_COMMAND` gives zero
   bytes and non-zero exit; argv ignored; `O_NOFOLLOW`, `S_ISREG`; the 16385-byte read); the
   `spm-postgres` query's 3-second timeout and fallback; the `nft` canonical rendering and retry;
   kernel error counts filtered to `_TRANSPORT=kernel`. Use fake inputs: never real chats, logs or
   journal text.
4. A short `nobility/watcher/W1_NOTES.md`: what `apply` changes, file by file, with owner and mode;
   the checks; the rollback; what discovery to record in SPEC section 9 after deploy.

**Then:** commit, write in your hand-off the SHA-256 of every file to be installed and of
`w1_build.sh`, and stop. The royal chat runs Claude's security review (D6) on the code. The owner
checks the hashes against the reviewer's own output, then gives the deploy go.

**Rules, unchanged:** never `ssh amdserver` or anything under `~/.ssh/cm/`; never `.env` or secrets;
`jj commit <explicit paths>`; no push (the owner pushes).

## 2026-12-30

**Gate 1, owner's hash check: passed.** The Claude round 6 LGTM was on commit `39d0818`. The royal chat
compared it with the branch tip `5328d95`: the only changes are the `cells/` to `nobility/` paths
(`/var/lib/gs-cells/` correctly unchanged; the changelog keeps the old names as history). The owner then
ran `sha256sum` independently, and both matched:

```
59741060b4b16165dbb873a4139271f9de43c62aeceba4063218602191fc089f  nobility/watcher/SPEC.md (v0.8)
91247ae0ac3ff330fa5d5ea9a34f62747a14f3795d203ea370bd377d8b221d51  nobility/CONTRACT_state_file.md (v0.7)
```

Any further change to either file needs a new review and a new hash check.

**SPEC section 8, open item 2 (Gatehouse drop bucket):** `gh-home` and `gh-front` count in
`drop_service` (the W-R13 default; they are services); `gh-watcher` counts in `drop_other`, as the spec
says. Applies at WG, after G1.

**Gate 2, contract freeze:** the steward chat reviews `CONTRACT_state_file.md` v0.7 next; then the owner
freezes it as v1.0. W1–W3 and W5 don't wait for it.
