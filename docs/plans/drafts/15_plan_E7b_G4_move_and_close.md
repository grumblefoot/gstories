# Plan E7b, step G4: everyone moves; port 8000 closes

DRAFT 0.1 (basic plan from the royal chat), 2026-12-30. The bailey chat refines it into build-spec
sections and scripts on its branch. Follows plan E7b step G4 and its notes on moving chats, the castle
model, and S12 (forebuilding). Not built; needs a review (plan D, D6) and the owner's go.

## 1. Goal

The household leaves the v0.1 shared stack for their own instances behind the gate. Then port 8000, its
passwordless SillyTavern accounts and the shared SPM close, and **the gate can no longer be bypassed**.

## 2. Preconditions

- G1 (Gatehouse), G2 (privileged instances) and G3 (keys) live; each household member on the whitelist
  with the right services.
- WG live (alerts reach the owner), as for any user beyond the owner.
- Forebuilding F1 live, so several instances share the model fairly; F2 (inner gatehouse) planned to land
  with or right after this step, since the shared `spm` account retires here.
- A quiet time the owner picks, with the household told.

## 3. Moving one person (one at a time, owner's account first)

1. Create their instance (`inst create`, privileged or basic as the owner decides).
2. Copy their SillyTavern folder from v0.1 into the instance's data volume **without reading it**:
   copy, count and hash only. (Household data on aiserver/AMDServer is household-only today; the E-D4 rule
   returns as soon as a non-household user joins, so the procedure is written to E-D4 now.)
3. SPM memories stay in the old shared database. The new SPM imports a long chat when it first sees it
   (`_check_bulk_import`), so memories rebuild from the chat. Tested on the owner's account first; the
   build spec records how long a rebuild takes and what the user sees meanwhile.
4. Check: file counts and hashes match; content locks (S11) hold; the person signs in, opens a chat, and
   confirms it's theirs and complete.
5. Their v0.1 account is disabled (not deleted).

## 4. Closing 8000 (after the last person)

- Stop and disable `stfront` and the v0.1 SillyTavern, close 8000 in the firewall and tailnet policy
  (owner's OK), and confirm nothing answers on it.
- The shared `spm` stack retires; F2's inner gatehouse rule then leaves only the gate reaching the models.
- The watcher's unit list and the steward's allowlist drop the retired units (contract v1.x change,
  agreed by both cells).
- The v0.1 data (SillyTavern folders, the shared SPM database) is kept, unread, until the owner says
  otherwise; then removed by the owner.

## 5. Rollback

Before 8000 closes: the person's v0.1 account is re-enabled; nothing was deleted. After: reopen 8000 and
restart the v0.1 units; the data is still there.

## 6. Open, for the build spec

- The copy tool: which paths, ownership and SELinux labels in the instance volume; how it proves it read
  nothing (no content in logs, hashes only).
- Memory rebuild: time per chat, and whether anything is lost compared with the old memories.
- Whether to keep the shared SPM database read-only for a while, or export nothing at all (S11).
- Order of F2 against the 8000 close.
