# Plan C rev 4, round 4 resolution

Date: 2026-12-01. Audits A, B and C of commit `e102eda` (records `planC_rev4_audit_*.md`). Audit
A passed with changes; B and C failed on six blocking findings, all text-level. Owner decisions
recorded here; fixes are in plan C rev 5.

## Owner decisions taken during the round

- **Chrome: the RPM build**, from Google's repository so it updates with the system; the Flatpak
  goes. Owner's condition: it must keep updating. Met by the repository the RPM installs.
- **Tailnet management off aiserver.** The Tailscale admin console (policy, shares, device
  approval, keys) and the accounts' security pages are used from the phone; the laptop's work
  account is the fallback; never aiserver or AMDBox. Sign-in flows for apps on aiserver (Tailscale
  client, Antigravity, games) stay, in the dedicated profile.
- **The tester's Postgres.** The owner has an open task to package SPM as a container for other
  platforms. Resolution: Quadlet units (root-managed containers with a pinned user namespace, no
  network, socket volume) are preferred if the packaging is ready by sprint 4, native PostgreSQL
  under `pg-t` is the fallback; in neither shape does the container isolate the database from the
  account that runs it, so the account and the unit do. The release form keeps the database port
  unpublished and the pod network internal.

## Blocking findings and their resolution

| Audit | Finding | Resolution in rev 5 |
|---|---|---|
| B | B1: `llm-t` and `lemonade` "loopback only" reaches every unauthenticated uid 1000 service | 4.3: `llm-t` makes no new connections at all; `lemonade` only to its own backend ports; sprint 4 tests a connect from `llm-t` to the household SPM port |
| B | B2: a sandboxed `spm` unit cannot run rootless podman; the builder would drop the sandbox | 4.3: the database never runs from the `spm` unit; Quadlet units or native PostgreSQL; `PrivateDevices` replaces `InaccessiblePaths=/dev/shm`; no subuid ranges for service accounts |
| B | B3: the root-owned Chrome policy reaches Flatpak Chrome only through a uid 1000-controlled mapping | C18, 4.7: RPM Chrome, Flatpak removed, snapshot checks it stays gone |
| B | B4: `nftables.service` reload flushes firewalld's table | 4.3: own-table flush, reload override, unit ordering, snapshot assertion, sprint 4 restart test |
| C | C-1: C18's residual omits Antigravity's own session, the console session as the prize, and counts Google's monitoring | C18, 4.7: residual completed; console from the phone; the watcher polls Tailscale's configuration audit log instead of a policy hash; Antigravity scopes reviewed from the phone; Google's monitoring weighted at zero |
| C | C-2: a 0600 household proxy log is still agent-readable | 4.6, C2, AGENTS.md: named as attacker text; `permissions.deny` read rule in the managed settings; household digest to the validating reader or stopped; account move later |

## Audit A's changes (non-blocking) and the round's build requirements

Folded into rev 5: C16 reworded to what a connection cap does; `error_page` for 400, 404, 405, 500,
502, 504 with `proxy_intercept_errors`; invite wording corrected and one handover method; the
diagram redrawn; `--api-key-file`, `--no-slots`, `--no-webui`, explicit host and no metrics, props
or slot save for `llama-server`; SPM reads the backend key from the credentials directory; rotation
is a restart; the `map` includes the credential path; restart settings for the bind race; the
appendix `ssh` source replaced by the owner's login and a `tests` entry for the tester's email;
renumbering and sharee count in the watcher; tester notice additions (SillyTavern secrets file,
synced backups, address from their own status, GPU not server, 90-day address retention); admin
router not mounted in the tester instance; separate socket directories and peer authentication;
`PartOf=` and a tested target stop; `pam_u2f` on `polkit-1` and a text-console admin seat; udisks2
denied to uid 1000 and the off-site copy as the real backup control; `llm-t` in the output list;
digest reader under its own account with `python3 -I`; audits read the root-owned brief and record
its hash; persistence list widened; lingering off and the KDE Connect autostart removed; `adm`
covered by "no group"; `ptrace_scope=1`; archives in the wipe sequence and the `/srv` tree excluded
from backups.

## Still open after this round

Setting `disableClaudeAiConnectors: true` in the user settings today (audit C, zero cost) awaits
the owner's word; the plan already requires it in sprint 1.
