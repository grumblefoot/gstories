# Submission notes (for the owner: nothing has been sent)

Upstream had already fixed the bug before we found it. Commit `678d0b30f930` is in v7.4-rc5 and
queued for stable 7.3.10, so there is no patch of ours to send. The useful contributions are:

| # | What | Where | Value | What it makes public |
|---|---|---|---|---|
| 1 | **Tested-by** on the stable patch | reply to the 7.3.10-rc review email for `drm/amdgpu: Match VFCT using initial PCI bus number`, on the stable@ / lkml lists | Confirms the backport on real hardware that differs from the original reporter's (two discrete cards, different boards). The tag goes into the release log. | your name and email, permanently, in public list archives |
| 2 | **Fedora bug report** | bugzilla.redhat.com, product Fedora, component kernel | A record that Fedora users with two AMD cards can find. Lets Fedora pick up the patch early if 7.3.10 is slow. | your Bugzilla account. Email addresses are visible to logged-in users. |
| 3 | Nothing | (none) | The fix ships with 7.3.10 regardless | nothing |

Draft texts: [`stable-tested-by.md`](stable-tested-by.md) and
[`fedora-bugzilla.md`](fedora-bugzilla.md).

## Kernel rules for AI-assisted contributions

From `Documentation/process/coding-assistants.rst` and `generated-content.rst` in the kernel
tree, read 2026-12-16:

- Only a human may add `Signed-off-by`, `Tested-by` or any other tag certifying something.
  Agents never add them. A `Tested-by` from you says *you* stand behind the test.
- Be open about tool use. Name the tools, say what they did and how the result was tested. No
  special tag is required. The drafts include one short sentence on this, which you can edit.
- The assistant never sends anything. You do.
- This is a regular bug, not a security vulnerability (`threat-model.rst`): a boot-time failure
  on specific hardware that no attacker can trigger. So the normal public lists apply, not
  security@.

## Before sending

- Read the draft and the [README](../README.md) evidence. Be ready to answer questions about the
  test.
- Contribution #1 is timed. Wait for Greg Kroah-Hartman's `[PATCH 7.3 000/NNN] 7.3.10-rc1
  review` email (lore.kernel.org/stable). Reply **to the individual patch email** for the amdgpu
  VFCT patch, or to the 000 cover letter with a note naming the patch. Keep the original
  recipients, use plain text, and quote inline. Reviews close in about 2 days.
- If the stable rc's patch differs from `patches/upstream-678d0b30f930-stable-7.3.patch`,
  rebuild with `scripts/rebuild-amdgpu.sh` and re-run T3 before replying. Or test the whole rc
  kernel.
