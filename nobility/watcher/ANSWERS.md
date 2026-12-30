# Watcher: answers from the royal chat

The royal chat writes here; the watcher chat reads it after merging `main`. Kept in its own file so it
never collides with the watcher chat's branch. Newest first, dated.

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
