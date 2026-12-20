# Specs

Specs say how each piece of the gstories service must behave to be secure. They don't say how to
build it. Any capable agent or person, given a spec and its inherited context, should be able to
build a version that meets it on whatever machine it runs on.

## The model

| Term | Meaning |
|---|---|
| **Spec** | One piece's requirements and checks. Stable, machine-agnostic, versioned. |
| **Inherited context** | What every spec assumes and every builder must read first: [`00_context.md`](00_context.md) (mission, attackers, data rules, shared rules) plus the specs it depends on. |
| **Environment** | One machine's facts, capabilities and limits: [`environments/`](environments/). A spec never names an environment's tools; an environment never changes a spec's requirements. |
| **Expression** | A built version of a spec in one environment (configs, units, code). Lives in the implementing repo, not here. |
| **Fitness** | How well an expression meets its spec in its environment: every check run, every result recorded in an expression record (below). |

The analogy: specs are the DNA, builder agents are the cells, the expression is the phenotype, and
the checks measure how well it fits its environment.

## How to read a spec

Every spec has the same sections:

1. **Purpose and boundary:** what the piece is for and what is not its job.
2. **Inherits:** the context and other specs a builder must read first. Inheritance is
   transitive: a builder also reads what those specs inherit.
3. **Assets and attackers:** what it protects, and from whom (drawn from `00_context.md`).
4. **Requirements:** numbered `Sn-Rk`. **MUST** and **MUST NOT** are mandatory. **SHOULD** may be
   skipped only with a written reason in the expression record. **MAY** marks something allowed
   but not required. Numbers are never reused, so they may appear out of order; `INDEX.md` lists
   them sorted.
5. **Checks:** numbered `Sn-Ck`. Each names the requirements it proves. A check says what must be
   observed, not which command to run; the builder picks the method for the environment and
   records it.
6. **Interfaces:** what this piece offers to and expects from other pieces.
7. **Open decisions:** questions for the owner that the builder must not settle alone.
8. **Changelog.**

## Rules for builders

- Read `00_context.md`, the spec, every spec under "Inherits", and the target environment file
  before starting.
- Meet every MUST and MUST NOT. If one can't be met in the environment, stop and report; don't
  weaken it or work around it.
- Don't settle open decisions. Ask the owner.
- Don't add capabilities the spec doesn't ask for (listeners, routes, accounts, outbound access,
  tools). Anything not required is left out.
- Run every check in the target environment and write an expression record.
- Builds still follow plan D: built on the owner's go, reviewed as plan D, D6 describes.

## Expression record

Kept with the expression, one per build, from the template
[`templates/expression_record.md`](templates/expression_record.md):

- spec IDs and versions built, and the commit of this repo they were read from;
- environment and its version (OS, key packages, pinned commits);
- for each check: method used, result (pass, fail, not run), evidence summary;
- every SHOULD skipped, with the reason;
- deviations and questions raised back to the spec.

Records contain no secrets, chat content, IPs, MACs, serials or household details.

## Changing a spec

Specs evolve. A change:

- bumps the spec's version (major when a requirement is added, removed or tightened; minor for
  wording and checks that prove the same thing). While a spec is a draft (0.x), every change bumps
  the minor version; the major/minor rule applies from 1.0;
- never reuses a requirement or check number; a removed one is marked "retired";
- is reviewed like any plan increment (plan D, D6) and committed after the owner's go;
- is recorded in the changelog with the reason.

Expressions built to an older major version are re-checked against the new one.

## Specs

| ID | Spec | Status |
|---|---|---|
| — | [`00_context.md`](00_context.md): inherited context | draft |
| S1 | [`S1_spm_service.md`](S1_spm_service.md): SPM roleplay service | draft |
| S2 | [`S2_model_server.md`](S2_model_server.md): model server | draft |
| S3 | [`S3_key_service.md`](S3_key_service.md): key service on the host: two credentials, one request in flight, limits, wake, routing | draft |
| S4 | [`S4_isolated_network.md`](S4_isolated_network.md): the host alone on its own segment | draft |
| S5 | [`S5_host.md`](S5_host.md): hardening, firewall, patching, monitoring | draft |
| S6 | [`S6_admin_access.md`](S6_admin_access.md): owner-only admin over a private network | draft |
| S7 | [`S7_edge.md`](S7_edge.md): the outer wall and the tunnel | draft |
| S8 | [`S8_rebuild.md`](S8_rebuild.md): rebuild from reviewed text; pinned, verified sources | draft |
| S9 | [`S9_access_gateway.md`](S9_access_gateway.md): user access gateway: sign-in, portal, keys, downloads, wall key check | draft |
| S10 | [`S10_instance_lifecycle.md`](S10_instance_lifecycle.md): create, renew, expire, delete instances | draft |
| S11 | [`S11_data_privacy.md`](S11_data_privacy.md): data minimisation, retention, deletion, no viewing | draft |
| S12 | [`S12_model_scheduler.md`](S12_model_scheduler.md): scheduler gate: the only door to the model, fair by demand | scoping |
| S13 | [`S13_owner_admin.md`](S13_owner_admin.md): owner's fixed admin actions, audit, alerts | scoping |

Environments: [`environments/amdserver.md`](environments/amdserver.md) (draft),
[`environments/service.md`](environments/service.md) (providers; draft).

Findings: [`findings/`](findings/): background that informs specs, such as
[`F1_architecture_patterns.md`](findings/F1_architecture_patterns.md).
