# Review round 4 (confirmation): plan E revision 0.4: security architect (Claude)

2026-12-29. Scope: round 3's findings closed, nothing broken. Read-only. Recorded by the royal chat.

- G1 (`/dev/uinput`): closed (mask now, reboot check, 5.1 check, 5.9 watch; the reboot also closes any
  handle already held).
- G2 (`cf-token` handoff): closed in substance; folder permissions wrong (R1).
- G3 (log folder `root:osmonadmin 1775`): closed. G4 (export binding): closed. G5 (SDDM refusal, `gs-cf`
  hygiene): closed. G6 (diagnostics unit states): closed.
- Gemini round 3, findings 1–5: closed (folder point via R1).

**R1. Should fix: drop folder.** Root-owned sticky `1770`: `osmonadmin` can't delete `gs-cf`'s file, and
without a shared group may not read it. Fix: dedicated group (e.g. `gscfdrop`: `gs-cf`, `osmonadmin`),
folder `root:gscfdrop 2770` (setgid, not sticky), files `0640`; `gs-run cf-token`'s checks stand.
**N1. Nit:** SDDM refusal in PAM's `account` section (blocks autologin too).

**Verdict: LGTM with changes.**
