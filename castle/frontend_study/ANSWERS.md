# Frontend study: answers from the royal chat

The royal chat writes here; the study chat reads it after merging `main`. Newest first, dated. Owner
decisions are marked **owner**.

## 2026-12-31: study passed and merged; staged path chosen

Inspection passed: `STUDY.md` at `02f4d9d0` (`8528b0ad…05c8`) and all four Hermes reports match; the runs
are in the goldfish log. **Owner:** hash check passed; merged into `main`. Appendix A (RisuAI, Open WebUI,
forked RisuAI) was the **owner's** request, researched through `goldfish-research --profile web`.

**Owner decision 1: the staged path.** SillyTavern stays hardened and frozen at 1.20.2 through G2–G4 and the
forebuilding (no upgrade past 1.20.2 unless a critical CVE hits an allowlisted route); then C is built as a
drop-in for `bailey-st.container`, increments C0–C5, each rehearsed in the Proving Ground.

Still open, to settle when C starts: decision 2 (parity bar: World Info and groups before the household
switches?), decision 3 (keep SillyTavern on aiserver; recommended yes), decision 4 (C's name). This chat's
job is done; the workspace can close.

## 2026-12-31: start

**Owner:** go for the study (text only): compare keeping SillyTavern hardened (A) with our own small
frontend (C), and recommend. Start with `HANDOFF.md`.
