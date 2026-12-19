# S7: Public edge and tunnel

Version 0.1 (draft), 2026-12-18.

## 1. Purpose and boundary

The edge provider (Cloudflare) is the outer wall at gstories.org. Everyone authenticates there
first: browsers with an allowlisted email sign-in (for the portal, S9), API clients with a valid
key (checked by S3's wall layer). Only authenticated API requests, and the portal's fixed
commands, cross into the host, through an outbound-only tunnel.

## 2. Inherits

`00_context.md`; S3 (gateway, both layers); S9 (portal, at the edge); S10 (commands); S5 (host);
S6 (secret delivery); S4 (the tunnel opens only on the isolated network).

## 3. Assets and attackers

Protects: everything behind the wall; the edge account itself (whoever controls it controls the
front door).
Attackers: A1, A10 (anyone on the internet), A9 (stolen key or login), A6 (a tricked agent trying
to change the edge's configuration).

## 4. Requirements

The wall
- **S7-R1** Every public hostname MUST require authentication at the edge before anything behind
  it is reached: allowlisted email sign-in for browser pages, a valid key for the API (S9-R19,
  failing closed). There is no unauthenticated path to the host.
- **S7-R2** Unauthenticated requests MUST get the edge's generic response, revealing nothing about
  what is behind it.
- **S7-R3** The edge MUST apply its protections against floods and abuse to all public hostnames.

The tunnel
- **S7-R4** The tunnel MUST be outbound-only from the host; the host has no inbound port open to the
  internet.
- **S7-R5** The tunnel MUST carry only (a) authenticated API requests to the gateway's local
  channel and (b) the portal's fixed commands to S10's channel, each authenticated separately (for
  example a service token for the command channel). Nothing else on the host is routable from the
  edge, even if the edge's routing is misconfigured (S5-R5).
- **S7-R6** The tunnel MUST NOT run while the host is on the household network (owner's order
  rule): it starts only after the host is on the isolated network and S4's checks pass.
- **S7-R7** If the host's isolated link fails, the tunnel MUST be stopped before any other network
  path is connected (S4-R7).

Edge secrets and account
- **S7-R8** The tunnel's credential MUST be limited to this one tunnel (not an account-wide
  certificate), created by the owner in the provider's dashboard on the admin device, delivered to
  the host only over the admin network (S6), never through an agent, the dev machine, install
  media or git, and replaced at every rebuild.
- **S7-R9** The edge account, the domain registrar and the DNS account MUST be protected by
  hardware-key sign-in for the owner, and the domain by a registrar lock. No agent holds these
  credentials, and edge settings change only by the owner's hand.
- **S7-R10** Edge configuration (hostnames, access rules, routes, key-check code) MUST be kept as
  reviewed text in the repo, without secrets, so drift can be compared.
- **S7-R11** The edge's sign-in and access logs MUST follow S11 (minimum data, shortest retention
  the provider allows).
- **S7-R12** Commands and key records MUST move from the edge to the host by one channel: the host
  pulls them over an outbound, authenticated connection, verifies each one, and applies only the
  fixed commands (S10-R1). The host keeps no inbound listener for control. The channel has its own
  credential, separate from the tunnel's and the edge credential.

## 5. Checks

| ID | Proves | What must be observed |
|---|---|---|
| S7-C1 | R1, R2 | Every public hostname and path, unauthenticated, gets the generic edge response; nothing reaches the host (host logs and tunnel counters unchanged). |
| S7-C2 | R3 | Flood protections are on for every hostname (recorded from the edge configuration). |
| S7-C3 | R4 | An internet scan of the host's public address (if any) finds no open port. |
| S7-C4 | R5 | Through the tunnel only the gateway and the command channel answer; a test route pointed at admin access or another local port fails at the host. Commands without the command channel's own credential are refused. |
| S7-C5 | R6, R7 | The tunnel service is disabled until the S4 checks are recorded; the link-failure procedure is written and rehearsed. |
| S7-C6 | R8, R9 | The tunnel credential works only for this tunnel; no account-wide certificate exists on the host; a new credential after each rebuild; the account requires hardware-key sign-in. |
| S7-C7 | R10 | The live edge configuration matches the repo text. |
| S7-C8 | R11 | Edge log retention is set to the minimum available. |
| S7-C9 | R12 | The host has no inbound control listener; a command with a bad credential or an unknown type is refused and logged; commands take effect within the stated freshness bound. |

## 6. Interfaces

- **Offers to S3, S9:** public hostnames, edge authentication, the wall layer's place to run.
- **Expects from S5:** the tunnel client's identity allowed to reach only the gateway's and S10's
  local channels.

## 7. Open decisions

- Public hostnames (for example one for the portal, one for the API).
- Which provider features hold the wall layer's key records, and how fast they update.

## 8. Changelog

- 0.1 (2026-12-18): first draft from plan E rev 3, step 9c, its D6 review, and the owner's outer
  wall decision.
