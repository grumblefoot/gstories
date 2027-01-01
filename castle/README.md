# Castle: the services users touch

The castle is the product side of the stack: the services a user reaches. The castle's management
cells (watching, updating, self-healing) live in [`nobility/`](../nobility/README.md); machine setup
stays under `amdserver/` and `aiserver/` for now. Layers and their order:
`docs/plans/drafts/castle_layers.md`.

Each service folder holds everything for that service: its hand-off, code, deploy scripts, and its
own additions to the host (firewall set entries, unit drop-ins). The host setup includes them; it
doesn't copy them.

| Layer | Folder | State (2026-12-30, evening) |
|---|---|---|
| Gatehouse: login, homepage, front door | `gatehouse/` (top level) | Slice 9 done; moves here after G1 so its active chat and paths aren't disturbed |
| Bailey: one account and container set per user | [bailey/](bailey/HANDOFF.md) | B0, B1 and B1.1 built and merged; B0 not yet run; B1 deploys after G1 |
| Forebuilding: shares the model fairly; inner gatehouse | [forebuilding/](forebuilding/HANDOFF.md) | S12 0.2 basic spec; build spec and plan being refined on `forebuilding_spec` |
| Frontend study: replace SillyTavern with our own? | [frontend_study/](frontend_study/HANDOFF.md) | Study done 2026-12-31; **owner chose the staged path**: SillyTavern frozen at 1.20.2 through G2–G4, then our own frontend (C0–C5) |
| Keep: SPM | [spm/](spm/README.md) (code in its own repo, `../SillyTavern/SovereignPersistanceMesh`) | v0.6.0 live on AMDServer; a cell since 2026-12-31 (test-suite password fix first) |

*Bailey moved here 2026-12-30 from `amdserver/bailey/`.*
