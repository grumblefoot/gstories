# F1: How the gstories design compares with common web service patterns

2026-12-18. A finding, not a spec: background for the owner and for spec changes.

## The owner's flow

```
Cloudflare edge ─▶ user access gateway ─▶ key service ─▶ that key's SPM ─▶ model scheduler gate ─▶ LLM backend
 (S7)              (S9: sign-in, portal,   (S3: key check,  (S1, one per    (S12: fair queue,       (S2: 1, maybe 2
                    API wall check)         one in flight,   key; S10        token accounting)       engines)
                                            routing, wake)   lifecycle)
```

## Pattern by pattern

| Our piece | Common pattern | How we compare |
|---|---|---|
| Edge as outer wall, sign-in before anything | Zero-trust access: an identity-aware proxy in front of every app, nothing reachable without authentication (Google's BeyondCorp model; NIST SP 800-207). Cloudflare Access with a tunnel is a common product form of it. | Standard. The review's addition (fail closed at the edge, plus a second credential the host checks) is also standard: the origin never trusts that traffic came through the wall. |
| User access gateway plus key service | API gateway plus a separate authorisation service, which most API platforms use. LLM gateways (LiteLLM, Portkey, OpenRouter) add per-key "virtual keys", request and token rate limits, budgets and a maximum number of parallel requests per key. | Standard. Our "one request in flight" is the same as a per-key parallel-request limit of 1. Measuring tokens as well as requests is the usual practice, because request counts alone don't capture load. |
| One SPM per key | Multi-tenant SaaS has three isolation models (AWS SaaS Lens): **silo** (each tenant gets its own app and storage; strongest isolation, highest cost and management work), **pool** (all tenants share everything, kept apart by row-level checks; cheapest, weakest), and **bridge** (a shared web tier in front of siloed app tiers and storage). | We are the bridge model: shared edge, gateway and model, siloed SPM and database. Most services pool to save money; at fewer than 10 users the silo cost is affordable, and it means a bug in SPM can't leak one user's data to another. The cost is per-tenant provisioning, which S10 automates. |
| Idle instances stop, wake on request | Scale to zero (Knative, KEDA, Fly.io machines, serverless platforms). An "activator" holds the first request while the instance starts. | Standard. Known trade-offs: the first reply after idle is slower (cold start), and a burst of wake-ups can overload the host, so platforms cap concurrent starts. Both are in S10. |
| Model scheduler gate | Fair scheduling for shared LLM serving is an active research area. The baseline is the **Virtual Token Counter** (VTC, OSDI 2024): it counts the tokens each user has been served (input and output, weighted) and always serves the user with the lowest count, so a user alone gets everything, and users together get equal shares. Microsoft's FairServe adds throttling of abusive patterns; newer work (Equinox) also weighs latency and GPU use. | Our "share by demand, equal turns under contention" is exactly what VTC formalises. Recommendation for S12: count tokens per key, VTC-style, including SPM's background calls, and use that count both for fairness and for the safety ceiling. |
| Control plane vs data plane | Most platforms split the **control plane** (who exists, what runs, configuration: our portal, lifecycle, owner admin) from the **data plane** (serving requests: gateway, SPM, scheduler, model). A broken data plane must not change the control plane, and the control plane never handles user content. | We already have this shape; naming it helps. The review's fix (the host is the authority on key-to-instance mapping; the host pulls commands) is the "agent pulls desired state" pattern (GitOps, Fly, Tailscale): no inbound control listener on the host. |

## What similar services do that our specs didn't yet cover

- Off-host audit logs and alerting on sensitive control actions (key creation, allowlist changes).
- Domain and DNS account protection (registrar lock, hardware-key sign-in), because a hijacked domain lets an attacker phish keys.
- Separate hostnames for user, API and admin surfaces, each with its own access policy.
- A status page or simple "service down" message, so users don't retry in a loop when the box is off.

## Admin practices in similar stacks

From the UK NCSC's secure system administration guidance and common zero-trust practice:

- **The admin plane is its own trust domain:** a separate hostname and access policy, with its own identity, logging and change rules. It is reachable only through a zero-trust gateway or the admin network, never from the public user surface.
- **Phishing-resistant sign-in for admins** (hardware keys), shorter sessions than users, and a fresh step-up sign-in for each sensitive action (revoke, wipe, allowlist change).
- **Few named admins plus break-glass.** Here: the owner, plus the physical console.
- **Fixed admin operations, not general access:** admin tools perform named actions (add or remove a user, revoke a key, wipe an instance, wipe all), rather than giving a shell or a database view. This matches S11's "no tool shows content".
- **Audit every admin action** to a log the admin can't quietly edit, kept off the host, with an alert on each sensitive action.
- **Separation of duties** (one person approves, another executes) doesn't fit a single owner. The usual substitutes are a confirmation step for destructive actions, an off-host audit trail, and a short delay or undo window where it is safe.

These feed the new S13 (owner admin) spec.

## Sources

- AWS SaaS Lens, silo, pool and bridge models: https://docs.aws.amazon.com/wellarchitected/latest/saas-lens/bridge-model.html
- Sheng et al., "Fairness in Serving Large Language Models" (VTC), OSDI 2024: https://arxiv.org/abs/2401.00588
- FairServe: https://arxiv.org/abs/2411.15997 ; Equinox: https://arxiv.org/abs/2508.16646
- LiteLLM virtual keys, budgets and rate limits: https://docs.litellm.ai/docs/proxy/users
- NCSC, Secure system administration: https://www.ncsc.gov.uk/collection/secure-system-administration
- NIST SP 800-207, Zero Trust Architecture.
