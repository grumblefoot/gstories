# Castle: the services users touch

The castle is the product side of the stack: the services a user reaches. The castle's management
cells (watching, updating, self-healing) live in [`nobility/`](../nobility/README.md); machine setup
stays under `amdserver/` and `aiserver/` for now. Layers and their order:
`docs/plans/drafts/castle_layers.md`.

Each service folder holds everything for that service: its hand-off, code, deploy scripts, and its
own additions to the host (firewall set entries, unit drop-ins). The host setup includes them; it
doesn't copy them.

| Layer | Folder | State (2026-12-30) |
|---|---|---|
| Gatehouse: login, homepage, front door | `gatehouse/` (top level) | Slice 9 done; moves here after G1 so its active chat and paths aren't disturbed |
| Bailey: one account and container set per user | [bailey/](bailey/HANDOFF.md) | Plan 0.4 reviewed; hand-off ready, build not started |
| Forebuilding | not yet | Planned (S12) |
| Keep: SPM | its own repo (`../SillyTavern/SovereignPersistanceMesh`) | Live on AMDServer |

*Bailey moved here 2026-12-30 from `amdserver/bailey/`.*
