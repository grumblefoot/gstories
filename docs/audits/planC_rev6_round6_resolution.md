# Plan C rev 6, round 6 resolution

Date: 2026-12-02. Audits A, B and C of commit `05b019c` (records `planC_rev6_audit_*.md`). Five
blocking findings, all text-level; none needed an owner decision. Fixes are in plan C rev 7. The
owner decisions of 2026-12-02 taken while the round ran (C18 Tailscale login on devices, C20
container shape first, C22 connectors off) were committed as `f3594ff` and are carried in rev 7.

## Blocking findings and their resolution

| Audit | Finding | Resolution in rev 7 |
|---|---|---|
| A | A-1: the tester's database role was unspecified and SPM's initialiser expects a superuser, which is code execution and persistence | 4.3: database and extension created at the admin seat by the superuser; the `spm` role owns the database only, no superuser, create-database, create-role or server-file and server-program roles; SPM initialises against the existing database (SPM change); `execve` audit extended to `pg-t` and `llm-t`; sprint 4 checks `COPY ... TO PROGRAM` and `ALTER SYSTEM` are refused |
| B | B1: group removals do not reach running processes; `id` in a fresh shell passes while agents keep `input` and `wheel` | 4.7, sprints 1 and 2: lingering off and every uid 1000 process terminated before the bootstrap; reboot after group changes and before any admin or root password is typed; verification reads groups from `/proc/<pid>/status` of the user manager and agent processes |
| B | B2: loopback had one layer and the stack starts when nftables fails | 4.3: `PrivateNetwork=yes` on the `llm-t` units and `JoinsNamespaceOf=` on the tester SPM unit, so the tester stack has its own loopback; `Requires=nftables.service`; the watcher asserts our table too |
| C | C-1: the audit gate reads agent-writable steering (user `CLAUDE.md`, `AGENTS.md`, auto memory) and the plugin-only setting would disable the project agent | Section 8, C21: audits with auto memory disabled; the brief from a managed root-owned location; hashes of every instruction file recorded per audit; baseline-accept before each round; memory keys pinned in the managed file |
| C | C-2: sprint 1's bootstrap password could be captured by a planted shell wrapper or an already-open input device | 4.7, sprint 1: bootstrap sequence (no uid 1000 process, shell checked for wrappers, root password first, the rest as root, dev password changed, reboot); the pre-snapshot persistence read widened to the directories listed |

## Non-blocking findings

All folded into rev 7: one replacement status on every intercepted error and 409 added; C8 reworded
(reference codes only in successful replies); SPM debug response headers off and hidden at nginx;
grants checked for wildcard or shared sources; sharee-set assertion and the direct prediction-cap
test at sprints 4 and 5; notice wording "every device signed in to your account"; the body temp
directory reason corrected (audit A). Postgres socket mode by directory, not group; `pg-t` as a
hand-written unit; the subuid sentence corrected to `RestrictNamespaces`; the vendor `polkit-1` file
copied into the created one; the persistence read widened; the local configuration file root-owned;
Lemonade backend ports pinned; absolute path in sudoers; SELinux port label; GPU residual symmetric
in C2; the container shape confirmed buildable and the mapped range above both subuid ranges
(audit B). The household log reduction stated as "full payloads stop; fragments remain" with
dedicated loggers as an SPM change and the household digest through the validating reader;
`autoMemoryEnabled` and `autoMemoryDirectory` pinned; the managed file `0644` asserted; a root push
wrapper over the reader's output; audit event types through an allow-list; the native Postgres
logging text; re-initialising the cluster on wipe with the engine database and the nginx temp path;
`GET /admin` and the UI mount checked absent; the permission-rules usability cost in C2 (audit C).

## Carried to the SPM requirements list

Initialise against an existing database with a least-privilege role; dedicated content loggers;
debug response headers off by default in the tester configuration; fixed text on the 409 body.
