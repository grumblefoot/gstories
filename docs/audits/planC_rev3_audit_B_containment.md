# Plan C rev 3, audit B: containment and lateral movement

Date: 2026-12-01. Auditor: `security-architect` agent, independent of the other auditors; did
not read earlier audit records. Audited commit `bfb2d21`. Condensed record written by the
coordinating session. Owner decisions on the blocking findings: pending.

**Verdict: FAIL.** Three blocking findings, all text-level; none needs a design pivot.

## Blocking findings

**B1. The plain Lemonade key, held by uid 1000, is control of the process that sees every tester
prompt.**

- 4.4 says the plain key "can at worst disturb the `lemonade` account", but `lemonade` sees all
  tester text, and the load route needs only the plain key and takes `llamacpp_args` (only a short
  list of flags is rejected) plus `pinned` and `merge_args=false`; different options reload the
  model. Pinning blocks eviction of other models, not a reload of the pinned model itself, so the
  sprint 3 test "a plain-key load cannot evict the pinned model" tests the wrong thing.
- Attack path: a prompt-injected agent at uid 1000, which holds the plain key by design, reloads
  the pinned model with a log-file flag into the world-readable cache directory (the vendor unit
  sets `CacheDirectoryMode=0755`), or a slot-save path followed by a slot save to dump the tester's
  KV cache; or registers a crafted model from any path `lemonade` can read. Every tester turn after
  that is readable by the agent. This defeats the goal in section 1.
- Control: the tester's model is never served by a server whose key uid 1000 holds. Boring option:
  a second Lemonade system instance with its own state, config, privileged port and plain key held
  only by `spm`; or two fixed `llama-server` units (chat, embeddings) with an API key from a
  root-owned credential. The owner's Lemonade keeps its key and features. `CacheDirectoryMode=0750`
  on both. Rewrite the test: "uid 1000 cannot reach the tester instance's model server with any key
  it holds".
- Cost: one more unit and drop-in; the chat model loaded twice during the window if the owner wants
  it too (fits the memory pool).

**B2. The front-door port can be squatted outside the window.**

- 4.3 closes loopback squatting for the inner services, but 4.4 stops nginx outside the window and
  its port is not stated as privileged. Any uid 1000 process can bind the Tailscale address on an
  unprivileged port, and the sprint 5 firewall rule accepts the port from any tailnet address
  regardless of the listener.
- Attack path: the agent binds the front-door port on the Tailscale addresses while nginx is down;
  the tester's SillyTavern sends the bearer key and the full chat history on its next turn; the
  agent streams a plausible reply. Direct read of tester content plus key theft, with nothing in the
  digest.
- Control: front-door port below 1024 with `CAP_NET_BIND_SERVICE` on the nginx unit, and nginx left
  running outside the window answering the generic error (only SPM and the model server stop). Add
  "the dev account cannot bind the front-door port" to the sprint 4 checks.
- Cost: none.

**B3. No rule on where the trusted-core web consoles are used.**

- The tailnet policy is trusted core; the plan uses the Tailscale console in sprints 1 and 5 and for
  revocation, but never says from which device. Chrome runs as uid 1000 on aiserver (verified).
  Hardware keys protect sign-in, not an established session's cookies, and the desktop wallet is
  readable by any uid 1000 process. Whether a Google session exists in the dev session's browser was
  not verified by this auditor; the gap is in the text either way.
- Attack path: the agent copies browser session cookies, opens the Tailscale console, adds a grant
  or an SSH rule, or accepts a device; the host allow-list falls with it since it trusts addresses the
  policy hands out.
- Control: the Tailscale console, both Google accounts, GitHub web and the password manager web UI
  only from the phone or the laptop's mode-B account; browsers on aiserver stay signed out of those
  accounts; the sprint 1 check and the monthly check say so. Plan B had this as B6.
- Cost: minutes.

## Non-blocking findings and build requirements

1. **`gst-fd` network settings fail closed.** `IPAddressDeny=any` with `IPAddressAllow=localhost`
   applies to packets sent and received, so nginx would refuse the tester, and "nothing over IP" in
   nftables drops its replies. Fix: allow the tailnet IPv4 and IPv6 ranges for `gst-fd`; nft allows
   established and related state for `gst-fd` and drops new connections.
2. **nginx identity and key file disagree.** "Runs as `gst-fd`" with a root-owned 0600 key file
   works only with a root master process. State the choice: `User=gst-fd` in the unit and the key via
   `LoadCredential=` or 0640 `root:gst-fd`.
3. **Linger escapes the unit sandbox.** Processes under `spm`'s user manager get none of the unit's
   restrictions; only `meta skuid` covers them. Prefer the static user-namespace option, run the
   container with `--network none` (it listens on a socket), and if linger is used put the same
   restrictions in a drop-in for the user manager.
4. **`NoNewPrivileges` does not close the container recipe**: podman falls back to a single-uid
   mapping. Add `RestrictNamespaces=yes`, `CapabilityBoundingSet=CAP_NET_BIND_SERVICE`, replace the
   vendor `CAP_SYS_RESOURCE` with `LimitMEMLOCK`, `ProtectSystem=strict` with `ReadWritePaths`,
   `UMask=0077`.
5. **Unit names and leftovers.** The packaged unit is `lemond.service`, not `lemonade.service`
   (sudoers rule). After migration mask the user `lemond.service` and remove the start script and the
   desktop launcher; the `podman.socket` user unit is enabled and belongs on the C12 list if the
   container recipe is retired. The listed Hermes leftovers exist as described.
6. **GPU residue.** uid 1000 in `render` shares the GPU with the tester's model; freed VRAM is not
   reliably zeroed on AMD. Write it into the C2 residual, or drop uid 1000 from `render` for the
   window via the timers.
7. **polkit wording.** After leaving `wheel`, dialogs offer `admin` as the admin identity, not
   nothing. Rule: the admin password is typed only at the text console or the second session, never
   into a dialog in the dev session.
8. **"Safe to prepare early"** includes creating service accounts, which is root work typed in the
   dev session before the admin seat exists. Move it to sprint 2 or later; writing unit and nft text
   is fine.
9. **LAN.** The grant from aiserver to the AMD box's model port lets a uid 1000 agent reach LM
   Studio; if nothing uses it after C12, drop it. The routers' admin page is reachable from uid 1000;
   note it under C2.

## Good enough

Five accounts, sockets in a `0750` directory and a privileged model-server port; `pam_wheel` on
`su` (`su-l` includes `su`, so `su -` is covered); leaving `input`; admin seat before secrets; admin
home unreadable; the stop-only rule as full argument lists; udev `0660 root:render`; journal ACL and
coredump drop-ins; `ProtectHome=yes` with a `/srv` home; the `/dev/shm` closure; root-owned
watchers; the `ssh` rule naming the owner's login with `autogroup:self`.

## Verified versus judgement

Verified: `id`, `getent group` (uid 1000 in `wheel` and `input`; `lemonade` exists, in `render`);
`ss` (Chrome and `tailscaled` on the Tailscale address); the packaged `lemond.service`
(`CAP_SYS_RESOURCE`, `CacheDirectoryMode=0755`, no `NoNewPrivileges` or `PrivateTmp`); the packaged
Lemonade API docs (key requirements, `llamacpp_args`, `pinned`, slot save, pin route); PAM files;
`pam_u2f` not installed; device node ACLs; udev default rules; nftables disabled; firewall zones;
`tailscale ip` and status (no tags); `/etc/login.defs`; Hermes leftovers; systemd and sudoers
manuals; SPM `proxy/main.py` and `evennia_world/app.py` bind host and port (no socket support yet);
`spm/run.py` spawns podman.

Judgement: podman's single-uid fallback; AMD VRAM residue; browser cookie theft as the practical
path to the console; two model instances fitting in memory.
