# Environment: service providers

Version 0.1 (draft), 2026-12-18. The external providers the live service uses. Specs name roles
(edge, identity provider, admin network); this file names the products filling them. Changing a
provider changes this file and the expressions, not the specs.

| Role | Provider (owner's choice) | Used by |
|---|---|---|
| Edge, tunnel, access policies, wall-layer code and storage | Cloudflare (Tunnel, Access, edge scripts) | S7, S9, S13 |
| Identity provider for users' sign-in | Google (others open) | S9 |
| Owner's sign-in to the edge, registrar and DNS | hardware security keys (FIDO2), two enrolled | S7, S13 |
| Hardware-key proof for admin (S13-R2) | the edge's own independent MFA with security keys, not the identity provider's reported method (consumer Google sign-in may not report it; believed, not verified) | S13 |
| Domain | gstories.org | S7 |
| Admin network | Tailscale tailnet (Tailnet Lock to consider) | S6 |
| Alert channel and off-host audit store | open (S13) | S5, S13 |

## Provider facts that affect the specs

- Cloudflare terminates TLS at its edge, so traffic, including chat text, is readable there.
  Disclosed in the privacy notice (S11-R12).
- Cloudflare edge scripts can be set to "fail open" when they hit request limits, and its rate
  limiting is best-effort; the wall layer must be configured to fail closed (S9-R19), and the host
  requires the edge credential (S3-R1). Sources:
  https://developers.cloudflare.com/workers/platform/limits/ ,
  https://developers.cloudflare.com/waf/rate-limiting-rules/troubleshooting/
- Edge key-value storage is believed to be eventually consistent (about a minute; not verified), so
  revocation is enforced at the host (S3-R4).
- Cloudflare Access can require hardware-key sign-in: https://developers.cloudflare.com/cloudflare-one/access-controls/access-settings/independent-mfa/ ,
  https://developers.cloudflare.com/cloudflare-one/examples/authentication-method
