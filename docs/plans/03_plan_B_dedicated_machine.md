# Plan B: external SPM testers on a dedicated machine

Rev 2, 2026-11-22. Status: draft for its second audit round. Nothing is built.

Plan A (`01_security_architecture.md`) runs the tester service on aiserver, next to agent-driven
dev work. Four audit rounds kept finding routes between the two. Plan B puts the tester service on
its own machine, where no dev work, no coding agent and no daily-use account ever runs.

This document stands alone. Plan 02 (frontend compatibility) is written against it.

Changes since rev 1 (first audit round, records in `docs/audits/planB_rev1_*`):

- Releases are built and tested in a throwaway release VM, never on the testbox host and never
  against tester data (4.9).
- An engineer-supplied baseline of fingerprints on the testbox decides which trusted-core code
  may be installed after invites (4.9).
- The "model on aiserver" alternative is removed. The testbox needs its own GPU (4.5).
- Hardware keys are split by machine; a firewall device sits in front of the testbox (4.1).
- The flow table is complete, including time, downloads and Cloudflare deployment (4.1).
- Links in replies are made unclickable during alpha (4.4).

## 1. Goal, threat model and trust

Let about four invited testers use SPM from their own devices through an OpenAI-compatible endpoint
and a personal key, with the model backend provided by us. No uninvited party gets past Cloudflare
to our machines. A compromise of the tester service must not reach aiserver, the LAN, the tailnet,
or another tester's data. A compromise of aiserver must not reach tester data.

Assumptions:

- Attackers are LLM-driven agents: fast, patient, parallel, thorough at enumeration, good at
  chaining small weaknesses and at adapting to error messages.
- Starting positions: the open internet; a valid or stolen tester key; a foothold on aiserver or
  another device on the LAN or tailnet.
- Tester-written text reaches LLMs, including any agent that later reads logs.
- Every control fails at some point. Each needs a second layer and a way to notice the failure.

What is trusted, and what is not:

- **SPM is untrusted code**, in both directions. It was built by many agent sessions and has not
  been reviewed by a person. Its requests to the model and its replies to the client are both
  rebuilt by our own code.
- **aiserver is untrusted** from the testbox's point of view. It is where agents work. Everything
  written there, including the trusted core's source and the tests, is agent-written. The only
  thing that travels from it to the testbox is source code in a git tag, and after invites the
  testbox installs trusted-core code only if its fingerprint is in the engineer's baseline (4.9).
- **The trusted core** is every component whose failure breaks a promise here:
  - at the edge: the Worker and the WAF, Access and DNS settings;
  - in the tester VM: front door, scheduler, portal backend, stack helper, log exporter, retention
    job, lockdown logic, content viewer, the release-disk check, the provisioning script;
  - on the testbox host: the model filter, `gst-link`, `gst-cloud`, and the host-root core (4.9);
  - configuration: firewall rules, SELinux policy, systemd unit files;
  - the black-box test tree.
- **Our own shared parts see every tester's data.** The front door, scheduler, exporter, viewer
  and stack helper handle all testers. A bug in one of them can cross between testers. They are
  written in a memory-safe language, kept small and reviewed (4.9); the risk that remains is
  stated in the tester notice.
- **Third-party parts that see every tester's traffic or text:** Cloudflare, `cloudflared`,
  `llama-server`, podman, the kernels. The patch policy (4.5) covers their known flaws. Nothing
  protects the confidentiality of traffic from Cloudflare or from `cloudflared` itself; what
  limits a tampered `cloudflared` is its Unix user, its firewall rule and the byte comparison in
  4.3.

## 2. Decisions

Carried over from plan A (owner decisions, 2026-11-20 and 11-21). Numbers are plan A's.

| # | Decision |
|---|---|
| D1 | About four invited testers the owner knows. The build still assumes strangers. |
| D2 | A custom gateway. Testers get an endpoint and a key, never SillyTavern. |
| D3 | Cloudflare (`gstories.org`) is the outer layer and is invite-only. Two hostnames. |
| D5 | Frontend order: Chub, then Jan. The plan 02 capture may reverse this. |
| D6, D27 | In-house verification and a non-LLM scan before invites. A human security engineer reviews the audited plan before any build. |
| D7, D44 | Testers can rotate their key and wipe their data. A wipe locks the data at once and erases it one hour later unless the owner cancels. |
| D8 | Data is self-contained per tester. |
| D9, D28, D39 | Nothing is built until the plan passes the audit gate. Blocking findings stay blocking until fixed or accepted in writing. Later design changes get a delta audit. |
| D12 | The owner reads tester logs and chats for debugging. The invite says so. That content is never pasted into an agent session. |
| D13 | The edge fails closed. |
| D14, D18, D25 | A key is live for 20 hours after activation with an authenticator code checked by our portal. Enrolment and reset only in person or on a call. |
| D15 | Key rotation 30 days; key disabled after 14 idle days; data deleted 30 days after expiry. |
| D19, D20 | A maintenance switch pauses the service; service hours are published. An idle stack finishes its background work before it stops. |
| D21 | Every key failure returns the same generic text. |
| D22, D29, D37 | Automatic lockdown on the high-confidence signals in 4.8; everything else goes to the digest. |
| D23, D30 | The service switches off unless re-armed within 48 hours. No admin interface is reachable from any network. |
| D24 | No backups of tester data during alpha. |
| D34 | SPM is untrusted code. |
| D36 | The paid Workers plan. |
| D38 | Plan 02 captures and replays use only cards the owner wrote. |
| D42 | The host-root core is reviewed by the security engineer, installed by hand and frozen by fingerprint. |
| D43 | Each tester's pod has its own embedding model. The model server is restarted whenever the active tester changes. |

Plan B decisions (owner, 2026-11-22):

| # | Decision |
|---|---|
| B1 | The tester service runs on a dedicated machine ("testbox": the spare 3950X, 64 GB, fresh Fedora install). No dev work, no agents, no desktop use, no tailnet membership. |
| B2 | The tester model runs on the testbox's own GPU: a card with about 24 GB, AMD preferred. There is no fallback to a model on aiserver. |
| B3 | The testbox is administered only at its physical console, from one admin account, with a hardware-key touch for login and for `sudo`. No SSH server listens on it. |
| B4 | The testbox sits behind its own firewall device, and its own firewall refuses the LAN as well. |
| B5 | The testbox fetches releases itself from the private git remote. Nothing is pushed or carried from aiserver to the testbox. |
| B6 | Cloudflare and registrar accounts are never used from aiserver. |
| B7 | Agent-assisted debugging happens on aiserver, in a staging copy with made-up data. |
| B8 | Releases are built and tested in a throwaway release VM. The owner's approval covers the fingerprints of what came out. |
| B9 | The security engineer supplies a baseline of fingerprints for the trusted core, off-line. After invites the testbox refuses trusted-core code that is not in it. An urgent flaw is answered by pausing the service. |
| B10 | Four hardware keys, split by machine (4.1). The testbox has its own keyboard and shares no USB or KVM switch with aiserver. |
| B11 | During alpha, links in replies are made unclickable plain text. |
| B12 | This repository is committed, and the engineer is given the commit hash of the plan they review. |

## 3. Starting point

SPM today (verified in the SPM source by auditors, 2026-11-21):

- `/v1` has no authentication. Identity comes from client-supplied headers and body fields,
  including `X-SPM-Card`.
- 38 admin routes share one app and port with the seven `/v1` routes, plus `/`, `/health`,
  `/stats`, memory archive, reconstitute and import routes, an admin page and a UI mount. A
  diagnostics module imported by the admin routes starts subprocesses.
- About 460 logging or print calls, several with content. A client-supplied `max_tokens` is
  forwarded unclamped. Replies stream a `reasoning_content` field as well as `content`.
- The LLM pipeline has no tool calling. Whether model output always passes a deterministic gate
  is **not verified**.
- Side effects: an export route writes a file and returns its path in a response header (whether
  the client can choose the path is not confirmed); a cold-archive job writes files; a first
  request on a new session with more than 10 messages starts a bulk import.
- Character names from prompt text create database tables at runtime. Table names are reduced to
  a safe character set at the sites traced so far; about 28 f-string SQL lines in 13 files.
- A sleep cycle exists inside the proxy and is disabled by default.
- SPM calls its model backend and an embedding server over HTTP, sends structured-output
  schemas, and reaches its world engine at `localhost:4005`. An empty embedding URL falls back to
  the model backend URL. There is no Unix-socket support.
- The image runs as root, installs unpinned dependencies, ships `curl`, and starts through
  `sh -c` and a launcher that spawns subprocesses. A provider file in `config/` holds key fields;
  it is git-ignored, so a build from a tag excludes it.
- Stored text is not marked as data in prompts. There is no hook to run consolidation at stop.

The testbox today: out of service. Nothing about it has been checked. Its hardware and firmware
state are phase 0 items.

The home network: two ASUS AX5400-class routers in a mesh. Their guest network isolates Wi-Fi
clients; an isolated wired segment is not assumed. The firewall device in 4.1 is therefore the
baseline, not a fallback.

aiserver today: Fedora 44; the daily account has `sudo`; agents run under that account; git uses
a plaintext credential store and no signing key; claude.ai connectors (mail, calendar, drive) are
present in agent sessions. Under plan B none of this is changed, and none of it is in the tester
path.

## 4. Architecture

```
tester client (Chub in a browser, Jan on a desktop)
      │ HTTPS
Cloudflare
  ├─ portal.gstories.org   Access: email allowlist, login required
  └─ api.gstories.org      WAF: method and path; Worker: key check, deny on any error
      │ Cloudflare Tunnel (outbound only, no router ports)
home router ── firewall device (testbox may reach the internet only)
════ testbox (dedicated machine, console-only admin) ══════════════════════════════
host: gst-edge (cloudflared) ───────────────┐
┌─ tester VM (KVM; no internet) ────────────▼────────────────────────┐
│ front door (hostile input, both directions)                        │
│ portal backend (keys, TOTP)      stack helper (start, stop, wipe)  │
│ per-tester pod, no network, own Unix user:                         │
│      SPM, Postgres, world engine, embedding model                  │
│ scheduler (rebuilds requests, queue, budgets)                      │
└──────│─────────────────────────────────────────────▲───────────────┘
       ▼ one TCP port, keyed                         │ SSH, host-initiated
host: model filter ─▶ llama-server (GPU)   gst-link (typed data in and out, validated)
      gst-cloud (alerts, Cloudflare watch, key-hash publishing)
      host-root core: firewall with counters; kill switch; timers; baseline; launchers
┌─ release VM (throwaway; no network; no tester data) ───────────────┐
│ builds and tests a fetched tag; hands back artifacts as a stream   │
└────────────────────────────────────────────────────────────────────┘
═══════════════════════════════════════════════════════════════════════════════════
aiserver (dev machine, agents): no connection to the testbox. Source reaches the
testbox only as a git tag that the testbox fetches from the private git remote.
```

### 4.1 Machines and network

**The testbox**

- A fresh, minimal Fedora install with full-disk encryption. The passphrase is typed at the
  console at each boot, so it never starts unattended. Secure Boot on, SELinux enforcing,
  automatic security updates from fixed HTTPS mirrors, a reboot within 7 days of a kernel update.
- The CPU is Zen 2. Phase 0 checks that current microcode is loaded; the daily self-check
  confirms that the kernel's side-channel mitigations are on. Whether SMT is switched off is
  decided with the engineer.
- One human account, `admin`. Login, `sudo` and polkit each need the password and a hardware-key
  touch. The `sudo` timestamp timeout is zero, so every `sudo` needs its own touch. `admin` is
  not in the `libvirt` group.
- No desktop session, no browser, no editor beyond the minimal one, no agent. Compilers and build
  tools exist only inside the release VM's image, never on the host.
- No SSH server, no Tailscale, no remote management of any kind (B3).
- **Console rule:** nothing an agent wrote is ever typed or pasted at the testbox console. The
  only free-form inputs are a tag name of a fixed pattern and the engineer's baseline (4.9).
- **No media from aiserver:** no USB stick, disk or cable ever travels from aiserver, or from any
  machine where agents run, to the testbox. The testbox has its own keyboard and shares no USB or
  KVM switch (B10).

**Hardware keys (B10).** A hardware key answers whatever site name the computer hands it, so a
process on aiserver could ask a plugged-in key to approve a Cloudflare login while the owner
thinks they are approving something else. Therefore:

| Key | Used for | Never |
|---|---|---|
| 1 | Testbox login and `sudo`; the Cloudflare and registrar accounts | plugged into aiserver or any machine where agents run |
| 2 | Backup of key 1, registered in the same places, stored apart | same |
| 3 | Anything signed or unlocked on aiserver | used on the testbox or for Cloudflare |
| 4 | Backup of key 3 | same |

The owner said "four keys"; the split above is this plan's reading of it and is confirmed with
the owner before purchase.

**The firewall device (B4).** A small dedicated firewall between the home router and the testbox.
The testbox is the only thing plugged into its inside port.

- Outbound from the testbox: allowed to the internet, refused to every private address range,
  including the home LAN and the router's own admin interface.
- Inbound to the testbox: nothing. IPv6 is off on the inside port.
- It hands the testbox a fixed address. It holds no secret. Its admin interface is reachable only
  from a dedicated port, used with a cable at setup and at a monthly update.
- If it is compromised, the attacker is where a LAN device would be, which the testbox's own
  firewall already assumes.

**Testbox network flows: the complete list.** Adding any flow needs a plan revision and a delta
audit. Every flow is enforced per Unix user by the testbox's firewall; every other outbound
packet is dropped and counted (signal 4 in 4.8).

| From | To | When |
|---|---|---|
| `gst-edge` | Cloudflare's documented tunnel addresses, port 7844 | always |
| `gst-cloud` | the Cloudflare API; the notification service; the fixed advisory sources for the patch check; two public resolvers over HTTPS for the nameserver check. All port 443 | always |
| the resolver | one fixed public resolver over TLS | always |
| the time service | two fixed time servers with authenticated time (NTS) | always |
| the system updater | fixed Fedora HTTPS mirrors | always |
| `gst-fetch` | the private git remote; the package index; the container registry; the model host. All port 443 | only while a fetch launcher runs |
| `gst-deploy` | the Cloudflare API | only while a deploy launcher runs |
| DHCP | the firewall device | at boot |
| inbound | nothing | never |

- Name lookups go over TLS to a fixed resolver, so no device on the path can answer for it.
- The clock uses authenticated time and refuses large steps after boot. A forward jump would
  otherwise trigger deletions, expiries and the 48-hour switch-off.
- Address allow-lists for shared providers do not stop data leaving through them. They narrow
  where a compromised service user can connect; they are not a confidentiality control.
- aiserver's firewall refuses inbound LAN traffic. Neither machine holds a credential for the
  other.

**aiserver's role**

- Dev work, agents, the owner's models and internal SillyTavern testing continue there as today.
  None of plan A's host changes on aiserver are required by plan B.
- A staging copy of the tester stack may run on aiserver with made-up data, under the daily
  account, for development and agent-assisted debugging (B7). It shares nothing with the testbox.
- Rules that do apply to aiserver:
  - it holds no Cloudflare, registrar or testbox credential, and those accounts are never opened
    there (B6);
  - tester content never goes there (D12);
  - the mailbox that receives tester, Cloudflare, registrar and alert mail belongs to an account
    with no agent connector, and is never opened on aiserver. The owner's current mail account
    has a connector in agent sessions, so a separate account is used.

### 4.2 Edge (Cloudflare)

The edge is a filter, not a trust anchor. Everything it checks, the gateway checks again.

**API host**

- **WAF custom rule:** only `POST /v1/chat/completions`, `GET /v1/models` and `OPTIONS` on those
  two paths pass. One per-IP rate rule caps floods.
- **Worker** on a route pattern covering every path. `workers.dev` and preview URLs disabled.
  Worker logs off; it never logs the `Authorization` header. It never reads a request body.
- **Cheap rejects first:** a missing header, a wrong prefix or a wrong key length is refused
  before any storage read.
- **Fail closed:** the Worker's own code denies on any storage error or exception.
  `passThroughOnException` is never used.
- The Worker checks the Bearer key against published key hashes. **Only keys inside their
  activation window are published**, so an inactive key is rejected at Cloudflare like an unknown
  one. Each entry is published with a 15-minute expiry and refreshed every 5 minutes while the
  testbox's list is fresh (4.7). If the testbox or the VM stops, every key dies at the edge
  within 15 minutes.
- **Response limits:** the Worker caps the size and duration of every response, and keeps a
  daily byte count per key. A key over its daily byte budget is refused until the next day. The
  counts go into the digest. The counter's mechanism is a phase 0 prototype (section 7).
- **Plain HTTP:** a key that arrives over plain HTTP and matches a currently published entry is
  burned. The Worker writes a tombstone as a separate entry, reads tombstones on every request,
  and a tombstone always wins. Tombstones are written only for published hashes and are kept 35
  days, longer than a rotation period. The portal learns of a burn through `gst-cloud` and
  requires a rotation. Minimum TLS 1.2.
- The Worker answers browser preflight itself: the exact allowed origin, no wildcard, no
  credentials, `Vary: Origin`. Failure responses carry the same CORS headers. Every response
  carries `Cache-Control: no-store`.
- The Worker passes the client's IP, country and network number to the front door in fixed-format
  headers and removes any the client sent.
- **One response for every key failure**, origin failure, maintenance and lockdown (D21).
- Per-key request limits are enforced by the gateway. Bot Fight Mode is off. Billing alerts are
  set.

**Portal host**

- Cloudflare Access with an email allowlist and one-time PIN as the only identity provider.
  The allowlist holds the owner and the testers, so each tester's mailbox security is part of
  the design. Access alone is one factor that Cloudflare controls; the authenticator code checked
  by our portal (4.6) is the second factor that Cloudflare cannot mint. Session length 12 hours.
- The front door has a separate listener for each hostname, so routing never depends on the Host
  header. It validates the Access token before parsing any body, and the portal backend validates
  it again itself:
  - the token is read from the `Cf-Access-Jwt-Assertion` header only;
  - the signature is checked against the key named by the token's key ID, with a fixed algorithm;
  - issuer, audience and expiry are checked against fixed values.
- Access signing keys rotate about every six weeks. `gst-cloud` fetches the key set daily and
  `gst-link` delivers it. If the delivered set is older than 3 days an alert is sent; if no key
  matches, the portal fails closed.
- Every portal action carries a request-forgery token, an Origin check and SameSite cookies. The
  portal refuses framing, uses a strict content policy and sends `Cache-Control: no-store`.

**Accounts and deployment**

- Hardware-key sign-in on the Cloudflare account and strong sign-in at the registrar, with
  registrar lock, DNSSEC and a CAA record. Both accounts are used only from the owner's phone
  with key 1, never from aiserver (B6). Whether the owner's Cloudflare plan supports hardware-key
  sign-in is a phase 0 check.
- The tunnel credential lives in `gst-edge`'s credential on the testbox host. The tunnel's
  configuration is a local file on the testbox with ingress to the two front-door ports only.
  `cloudflared` has automatic updates off; its metrics listener is off or bound to loopback.
- **`gst-cloud`** holds a read-only token for the watch and one limited to key-value edits for
  publishing hashes.
- **Deployment.** The Worker script and the WAF, Access, DNS and zone settings are files in the
  release. They are deployed only by the `gst-deploy` launcher, started by `admin` at the testbox
  console with a touch. It uses an edit token held in a root-only credential that no running
  service can read. It deploys only content whose fingerprint is in the baseline (4.9). No
  dashboard edits are made by hand, except adding or removing a tester's email in Access.
- **Expected changes.** Before a deploy, and before the owner edits the Access allowlist from the
  phone, `admin` declares the change at the console: its class, valid for 30 minutes, accepted
  once. The watch treats a matching change as expected and still reports it in the digest. Any
  other change is signal 3.
- **Cloudflare watch.** At least hourly, `gst-cloud` compares hashes of: the Worker script,
  bindings, settings and routes; WAF, rate, redirect, transform, cache, origin and snippet rules;
  Access applications, policies and identity providers; DNS records; account members and API
  tokens; logging settings; tunnel config source. The Worker script's hash is compared with the
  baseline. It reads the account audit log since its last check, so a change that was made and
  reverted is still seen. It checks that exactly one tunnel connector exists, and checks the
  domain's nameservers from outside. It stores hashes and emits codes only. If its own token
  stops working it alerts at once and uses the kill switch after six hours.

**Known costs and residual risk**

- Cloudflare can read traffic. Idle connections are cut after about 100 seconds.
- A newly activated key can take about three minutes to work. Revocation at the gateway is
  immediate; a burned key may still pass at the edge for about a minute.
- Whoever controls the Cloudflare account or the registrar can read or redirect traffic for up to
  an hour before the watch notices, can collect keys sent in that time, and can mint Access
  logins. After such an event every tester key is rotated before the service is re-armed.

### 4.3 The tester VM

Everything a tester's bytes touch after the tunnel runs inside one KVM virtual machine on the
testbox. The VM keeps the testbox's host, with its GPU, its tunnel and its alerting, outside the
reach of a compromised tester stack.

**Setup**

- System libvirt, managed only through `sudo`. Disk images owned by root/qemu, mode 0600. sVirt
  kept.
- Two disks. The **system disk** is read-only in use and is rebuilt from the installed release
  at every re-arm, so a change made by an intruder does not survive a re-arm. The **data disk**
  holds the per-stack volumes and the portal database.
- Devices: virtio disks, virtio network, serial console. No graphics, USB, sound, guest agent,
  shared folders, memory balloon or clipboard. Memory and CPU capped.
- Nested virtualisation off for the guest. No swap, hibernation or crash dumps in the VM.
- Minimal OS, SELinux enforcing, other users' processes hidden. Clock from the hypervisor.
  No IPv6. The VM's disks are protected by the testbox's full-disk encryption.

**VM network flows: the complete list**

| Direction | Flow | Enforced by |
|---|---|---|
| host to VM | `gst-edge` to the two front door ports, TCP | host firewall rules per Unix user; VM firewall |
| host to VM | `gst-link` SSH; `admin` operator SSH from the console with a hardware-backed key | same; key restrictions |
| VM to host | scheduler to the model filter port, TCP | host firewall; per-user rule in the VM; API key |

- The VM has no internet path, no DNS and no route to any network. Everything else from it is
  dropped on the host, with an explicit forward drop and the IPv6 ethertype dropped at its
  interface.
- The VM's bridge is not in the stock `libvirt` firewall zone, which would let the guest reach
  host services. It has its own zone with a reject default, no DHCP or DNS service on it, and a
  static address in the VM. The exact forwarding mode and anti-spoofing rules are settled in the
  phase 0 prototype and written into the host-root core. The link is TCP, not vsock.
- Host ports that serve the VM are bound so that other local users cannot reach them. Per-user
  rules cover loopback too.

**Seen from the host.** The VM cannot be trusted to report its own compromise.

- Any new connection attempt from the VM outside its one flow is counted by the host firewall.
- The model filter counts every request that violates its allow-list.
- The host counts the bytes that leave the VM towards `gst-edge` each day, and the bytes
  `gst-edge` sends to Cloudflare. The second may exceed the first only by a measured overhead.
- **Kill switch** (host-root core): one verb, stop `gst-edge` and cut the VM's network. It needs
  nothing from the VM.
- These signals run in log-only mode for a 7-day soak before the tunnel is first switched on.

**Residual risk, stated plainly**

- Root in the VM can read every tester's data, including stopped stacks, because the per-stack
  volume keys are on the VM's data disk. It also sees every key a tester sends, in plain text.
- It has no route out of its own. Its channels are the ones the design must allow:
  - replies through the tunnel to someone holding a key that is live at the edge;
  - requests to the model filter;
  - the typed data `gst-link` pulls.
- The front door that normally caps replies is inside the VM, so VM root can bypass it. What
  still limits the reply channel sits outside the VM:
  - `gst-cloud` publishes at most one hash per provisioned stack slot. The slot count is in a
    root-owned host file. A slot's hash may change at most three times a day;
  - every hash not seen before sends a push alert naming the slot;
  - the Worker's response caps and per-key daily byte budget;
  - the host's daily byte counter, which trips the kill switch above a threshold. The threshold
    is set above the most that four testers can produce within their budgets, so no key holder
    can trip it.
- What these do not stop: an attacker who came in with a tester's own key and gained VM root can
  send other testers' text out through that key, slowly, inside its byte budget. No new hash
  appears and no threshold trips. It ends when the key's window ends, the system disk is rebuilt
  at re-arm, or the tester rotates. This is accepted for a four-person alpha and stated in the
  tester notice.

### 4.4 Inside the VM: processes, stacks and the front door

| User | Runs | Network | May reach locally |
|---|---|---|---|
| `gst-front` | front door | listens for `gst-edge` only | portal socket; per-stack SPM sockets; stack helper (verb: start) |
| `gst-portal` | key issue, rotation, activation, TOTP, usage view | none | its own database; stack helper (verbs: stop, wipe) |
| `gst-sched` | model scheduler | host model filter port | per-stack scheduler sockets |
| root, limited | stack helper | none | starts, stops and wipes stack units |
| `gst-t-<id>` | one tester's pod (rootless podman) | none | its own volume and its two sockets |

- The three service units get the full systemd sandbox. Tester-stack units use a looser template,
  because rootless podman needs it; the containers inside carry the hardening.
- **Front door, scheduler and portal are written in a memory-safe language.** The front door
  binds each connection to one stack, from the key, before it parses the body.
- **One Unix user per tester**, each with its own subordinate uid range.
- **Stack helper:** root with only the capabilities needed for disk encryption, mounting and unit
  control. Three fixed verbs; it checks which user is calling; the stack ID must match a fixed
  pattern and an existing stack; it reads only exit status from a stack.
- Testers are created and removed by `admin` with the provisioning script, which also updates the
  host's slot count. Stack IDs are random hex.
- An audit rule fires on any program started by the three service users other than their own
  binary.

**Per-tester stacks**

- One rootless podman pod per tester with **no network at all**. Inside, on the pod's loopback:
  SPM, its Postgres, its world engine and its embedding model.
- Two Unix sockets are mounted in: SPM's listening socket, which only the front door may open,
  and a scheduler socket for that stack. The scheduler identifies the caller by socket path,
  checks the peer's uid against the stack's range, and requires a per-stack token.
- **SELinux stays on.** `label=disable` is forbidden. Fallback if the socket policy cannot be
  made to work: a per-stack relay under the stack's own label. Never pod networking.
- Container baseline: non-root, all capabilities dropped, no new privileges, read-only root
  filesystem, default seccomp, limits on processes, memory and CPU. Images pinned by digest.
  Podman's log driver off. All SPM logging goes to size-capped files in the stack's volume.
- **Each stack's volume is its own fixed-size LUKS volume.**
- **Wipe (D44):** the stack is stopped and its volume locked at once, and the owner gets a push
  alert. One hour later the volume's key is destroyed, the pod and volume removed, that stack's
  front-door log lines deleted, and an empty stack created. The owner can cancel within the hour.
  A wipe also forces a key rotation. Destroyed keys can leave traces on the disk; those stay
  protected by the testbox's disk encryption.
- **Hold rule.** A wipe is held (data stays locked, nothing is erased) if it is the second wipe
  within an hour, or if a security incident is open. The owner decides a held wipe within 7 days.

**The front door rebuilds traffic in both directions**

- Requests:
  - It checks key and window before reading a body or starting a stack.
  - Two routes only. `/v1/models` is answered with a fixed list.
  - Body fields from an allow-list. Message content is text only: no image parts, tools or
    response format. `n` is 1; `logit_bias` and `logprobs` dropped; `stop` and `max_tokens`
    capped; stream options fixed; message count and size capped.
  - No client header is forwarded. Identity is set by the front door. Of the Worker's headers
    only client IP, country and network number are read.
  - The plan 02 tag line is parsed and removed here. A malformed tag line gets its own fixed
    error, separate from the key-failure text, so a tester can tell a broken preset from a bad
    key.
- Replies:
  - Each stream chunk is rebuilt from an allow-list: role, content, and a finish reason of stop
    or length. `reasoning_content`, tool calls and unknown fields are dropped. Sizes are capped.
    Error bodies are replaced with fixed text.
  - Content is neutralised rather than parsed, so nothing can form however it is split across
    chunks:
    - every `![` is broken, so no image can form;
    - every `<` is neutralised, so no HTML can form. Whether by escaping or by a zero-width break
      is chosen in phase 4 by what the real clients render correctly;
    - link syntax and URL schemes are broken, so no link is clickable or auto-linked (B11).
  - The pass condition is in section 6: a corpus of hostile replies rendered in the actual Chub
    and Jan builds causes no fetch and shows no clickable link.
  - The chat matcher (plan 02) hashes the text as it is after this filter, which is what the
    client sends back.
- **Cold start:** a streaming request gets keepalives while the stack starts; a non-streaming
  request to a stopped stack gets `429` with `Retry-After`.
- **Idle stop:** SPM runs its consolidation within budget and a hard deadline, then the pod is
  killed.

**SPM prerequisites** (changes in the SPM repo, all required before phase 1 exits). SPM stays
untrusted after them; they exist so that SPM works inside the pod. Several are new work, not
configuration: 1, 10 and 12 have no existing code to build on.

1. Listen on, and call the model over, Unix sockets. Run as non-root. A new entrypoint that
   starts the server directly, with no shell and no launcher that spawns subprocesses.
2. No admin routes and no diagnostics module in the release image.
3. All logging to size-capped files in the stack volume: nothing on the console.
4. These routes absent or disabled: memory archive, reconstitute, stats, imports, export, shadow,
   `/`, `/health`, the admin page and the UI mount. Archive directory on tmpfs or off.
5. Every f-string SQL site listed, then fixed or shown safe.
6. The Postgres role may create tables but is not a superuser and has no file or program functions.
7. Identity taken only from the header the front door sets. `X-SPM-Card` and the body identity
   fields are ignored.
8. Hash-pinned dependencies; no `curl`; no shell and no subprocess use.
9. The gate on model output read end to end and confirmed, or the gap fixed.
10. Limits on what card extraction may store, and stored text marked as data in prompts.
11. The bulk-import trigger capped or removed.
12. The sleep cycle stays off; a new hook runs consolidation in the stop sequence.
13. A cap on characters (and so tables) per stack.
14. Model calls go only to the scheduler socket. The embedding URL is set explicitly to the
    pod's own embedder and never falls back to the model backend.
15. Runs on a read-only root filesystem: settings writes go to the stack volume or are removed.
16. Database migrations at each start are bounded in time and run before the socket opens.

### 4.5 Model backend and scheduling

**On the testbox host**

- The model runs on the testbox's own GPU (B2). The 28B model needs a card with about 24 GB; the
  spare machine's 16 GB card is too small. An AMD card is preferred because its driver is part
  of the kernel and needs no locally signed module under Secure Boot. Which card is an owner
  decision (section 7); a smaller model that fits 16 GB is a product decision. No tester text
  ever passes through aiserver.
- The VM connects to one port, which belongs to the **model filter**: a small memory-safe program
  under its own user. It checks the API key, accepts only the fixed endpoints, the field
  allow-list and schema names from the shipped set, enforces size caps, and passes the request to
  `llama-server` over a Unix socket.
- A **reject** means a request that violates the allow-list. Rate limits and upstream errors
  (for example during a restart) are not rejects and never feed the kill switch.
- The filter and the scheduler load the allow-list from one shared definition. The filter's size
  and rate caps are looser than the scheduler's, so a request the scheduler passes is never
  refused by the filter. A differential fuzz test checks this.
- `llama-server` runs under user `gst-model`: one fixed model and context size, one slot, a
  Unix socket only, a pinned and hardened build of our own, the Vulkan backend.
- **Restart between testers (D43).** Every request from the scheduler carries a slot number, a
  small integer. When it differs from the previous request's, the model filter triggers a fixed
  restart unit in the host-root core, which takes no input, and forwards the request only when
  the new process is ready. No process memory carries over. Restarts are rate-capped; VM root
  could cause extra restarts, which costs time and nothing else. The restart time is charged to
  the tester whose turn begins. Measured in phase 0.
- **Patch policy.** `gst-cloud` compares the pinned builds (`llama-server`, the embedding
  runtime, `cloudflared`) with fixed upstream advisory sources, reads only version and severity
  fields from them, and reports in the daily digest. A fix for a server-side memory bug is
  deployed within 7 days or the service is paused. If the check has not run for 14 days, the
  service pauses.
- Host units: full systemd sandbox, private devices except the GPU for `gst-model`, no network
  for `gst-model`, no core dumps. Whether they also get their own SELinux policies is decided
  with the engineer; without them they rely on the sandbox alone.
- The model server's log is set to write no prompt text and is still classed as content.
- **Model file.** The model was downloaded from a public model host. The testbox fetches it from
  there itself (4.9, "Provisioning downloads"); it is never copied from aiserver.

**In the VM: the scheduler**

- Builds a fresh request from the allow-list. Schemas by name only. `/props` answered with fixed
  values.
- One running plus one queued request per tester. It serves one tester's queued work, background
  jobs included, before switching, with a time slice.
- A daily budget per tester in model-seconds and tokens, background jobs included.
- Streaming is the documented requirement, with an SSE comment every 15 seconds. A non-streaming
  request is refused with `429` if wait plus generation would exceed about 90 seconds.
- Limits: header timeout 10 s, body timeout 15 s, body cap about 1 MB, a cap per turn, generation
  cancelled on client disconnect.
- Accepted: restart and queue timing let one key holder tell when another tester is active.

### 4.6 Keys, activation and second factor

- The portal backend's tester table is the authority: email, status, key hash, TOTP secret
  (encrypted with a key held in a unit credential), activation time, expiry, budgets.
- Keys are 256-bit random with a recognisable prefix, shown once, stored as SHA-256.

| Action | Needs | Result |
|---|---|---|
| Enrol or reset the authenticator | Access login, plus a single-use, high-entropy code bound to that account, issued by `admin`, valid 15 minutes | New TOTP secret; a reset also rotates the key |
| Activate | Access login and a fresh TOTP code | Key live for 20 hours by the portal's clock |
| Rotate | Access login and a fresh TOTP code | New key shown once; a new window starts; old key dead at once |
| Lock now | Access login only | Activation cancelled; the next activation is a combined activate-and-rotate with one code |
| Wipe | Access login, a fresh TOTP code and a confirm step | As in 4.4 |

- The enrolment code is handed over only in person or on a call (D25).
- TOTP codes are accepted at most one time step either side of the current one. A code cannot be
  used twice.
- One attempt counter per account covers every action that takes a code. Five wrong codes lock
  them all for that account until the owner unlocks the counter. Someone who controls a tester's
  mailbox can therefore lock that tester out; that is a nuisance, not a breach.
- During a stream the front door re-checks the key's state every 15 seconds; if it cannot, the
  stream is cut. Lock, rotation, wipe and lockdown therefore end a stream within 15 seconds.
- At the end of a window: new requests fail; a running turn may finish within the per-turn cap.
- The activation page shows the previous window's use, including any use from a country or
  network not seen before for that tester, with the rotate button.

**Stolen keys.** A key is most likely stolen from the client: Chub's browser storage, Chub's
servers if it syncs settings, or Jan's config.

- Outside its window a stolen key is rejected at Cloudflare like any unknown key.
- Inside a window the thief can do what the tester can: continue chats, make the model recite
  what the stack remembers, and write into that memory. Rotation does not undo such writes.
- A live key is also the entry ticket for attacking SPM and the parts behind it. The harm stays
  within that tester's stack only while the containment in 4.3 and 4.4 holds.
- What helps the tester notice: one request in flight per key, so an unexpected `429` can mean
  someone else is using the key; the usage summary with new countries and networks at each
  activation and in the owner's digest; rotation every 30 days. The advice: if you suspect
  theft, rotate and wipe.

Accepted for a four-person alpha and stated in the tester notice.

### 4.7 Logs and the host link

No reliable sanitizer for prompt injection exists, so the control is separation.

| Stream | Contains | Lives | Read by |
|---|---|---|---|
| Operational log | Typed fields only: timestamps, stack ID, enums, integers, durations, country code, network number, error codes | VM, then testbox host | the owner |
| Access log | Client IP per request | VM only | the owner |
| Content log | Chat text, SPM's log files, every client-supplied string, capped and escaped | VM only, per stack | the owner, through the viewer |
| VM journal; model-server log | System and server messages; no prompt text | VM; testbox host | the owner |

Also classed as content: console output of the VM, raw Cloudflare API responses, advisory feed
text, Cloudflare and tester emails, tester bug reports, incident evidence, and plan 02 captures.

- **No log leaves the testbox by any automated route.** aiserver and its agents have no access.
- **The debug bundle** is the one thing the owner may carry from the testbox to aiserver: typed
  fields only, built by a launcher, written by that launcher to a dedicated stick that is used in
  this direction only and never plugged back into the testbox after touching aiserver. A new or
  wiped stick each time.
- Content never goes to an agent (D12). To reproduce a tester's problem on aiserver's staging
  copy, the owner writes a minimal example in their own words. No technical check stops a tired
  owner from copying a content log; this rule rests on the owner.
- A fault that shows only on the testbox is debugged without an agent. If the owner cannot
  resolve it, the service stays off and the engineer is called.
- **`gst-link`** is the only automated connection between the testbox host and the VM: a host
  unit with the full sandbox that reaches the VM's SSH port and nothing else, with a minimal
  client configuration, a dedicated non-root user in the VM, and separate keys for each direction.
  - Out of the VM, every minute, as separate pulls: the heartbeat and lockdown state; the list of
    in-window key hashes as typed records (slot, hash, expiry, sequence number); the operational
    log. Everything is validated in a memory-safe language with caps on line length and size. A
    hash list with a sequence number that did not advance, or older than 5 minutes, is not
    published. If the log overflows it is truncated and the dropped lines are counted; an
    oversized log never blocks the heartbeat or the key list.
  - Into the VM, as size-capped typed files: Access signing keys, burned-key hashes, the
    lockdown order.
- **`gst-cloud`** reads `gst-link`'s validated files from a directory it cannot write, and writes
  files for the VM into one that `gst-link` cannot write back to. It publishes hashes within the
  limits in 4.3, runs the watch and sends alerts. It cannot reach the VM.
- The owner reads the content log inside the VM through a viewer that shows plain text with
  control characters stripped.

### 4.8 Detection and response

**Channel.** `gst-cloud` sends push notifications to the owner's phone, with email as a second
path, and a daily "alive" message so that silence is noticed. Alert texts are fixed strings plus
typed fields.

| # | Signal | Automatic response |
|---|---|---|
| 1 | A canary used or touched (VM) | VM locks down; kill switch if the next pull does not confirm it |
| 2 | A program started by a service user other than its own binary (VM) | same |
| 3 | A Cloudflare change that was not declared as expected, in a snapshot or in the audit log: Worker script (or its hash differs from the baseline), bindings or routes; Access policy or identity provider; DNS record or nameserver; account member or token; connector count | kill switch |
| 4 | Host view: a new connection attempt from the VM outside its flow; a dropped outbound packet from any host service user; a model-filter reject; the daily byte threshold; `gst-edge` sending more than the VM gave it | kill switch (after the soak) |
| 5 | Timers in the host-root core: last re-arm older than 48 hours; no successful heartbeat pull for 6 hours; advisory check or daily self-check not run | kill switch |
| 6 | Daily self-check finds: a host-root file or the baseline changed; an SSH server or remote-access software; an unknown account; an unexpected listening port; mitigations off | kill switch |
| 7 | A key hash not seen before; a wipe request; any other self-check failure; a stack restarting in a loop; the Access key set stale | push alert |

Everything else goes into a daily digest built by code.

- **Canaries** exist only inside the VM, so none can be triggered from the internet. An internet
  attacker without a key has no path to any lockdown, kill, burn or lockout. A key holder who
  stays within budgets cannot trip any signal.
- **Re-arm (D23):** a command `admin` runs at the testbox console, with a hardware-key touch. It
  prints the digest first and rebuilds the VM's system disk. After a signal-3 kill it also forces
  a rotation of every tester key. Expected load: three to four console visits a week.
- **Habits this design cannot catch:** leaving the hardware key plugged in, and touching without
  reading. Both are in the owner's checklist.
- **Incident runbook** (written in phase 0, walked through once), two cases:
  - *The VM is suspected:* kill switch; rotate the tunnel credential, the Cloudflare tokens,
    every key and every TOTP secret; rebuild the VM rather than clean it; old volumes are not
    re-attached.
  - *The testbox host is suspected:* power off; all of the above from the phone; reinstall the
    testbox from scratch, including the host-root core checked against the engineer's paper
    baseline; tester data is not carried over.
  - In both: evidence is never given to an agent; testers are told within 24 hours of the kill
    and advised to treat their chats as exposed; the security engineer is the named contact. The
    default when in doubt is to stay off.

### 4.9 Release path, baseline and review

aiserver cannot push anything to the testbox. A release is fetched by the testbox, built and
tested in a throwaway VM, and installed only after the owner approves the fingerprints of what
came out. Nothing from a fetched tree ever runs on the testbox host or next to tester data
before that approval.

**Host-root core (D42).** The pieces that run as root on the testbox or decide what it enforces:
the kill switch, the firewall-counter reader, the timers, the firewall and VM-network
configuration, the unit files, the model-server restart unit, the launchers, the baseline file
and its checker, the release-VM image builder, the OS update disk builder, the fixed smoke test,
and the mapping from signals to the kill switch.

- The security engineer reviews them and names their fingerprints.
- `admin` checks the fingerprints on the testbox, installs the pieces by hand, and the daily
  self-check compares them from then on.
- Any change goes back to the engineer.

**The baseline (B9).** A root-owned file on the testbox, part of the host-root core.

- It lists a fingerprint (a git tree hash) for each trusted-core component's source directory,
  including its build scripts and dependency lock file; for the Worker script and each Cloudflare
  settings file; and for the black-box test tree. It also names the component directories, so
  "what counts as trusted core" is defined on the testbox and not by paths in the repository.
- The fingerprints come from the engineer, who computes them from the commit they reviewed. They
  reach the owner on paper or read over a call, never by a route that passes through aiserver.
  `admin` types them at the console and the launcher shows them back for comparison.
- Before invites the baseline may be empty or partial; the launcher then labels each unlisted
  trusted-core component "not reviewed by a person" and the owner may still approve. Only fake
  testers exist in that period.
- **After invites the launcher refuses any trusted-core component, Worker script, settings file
  or test tree whose fingerprint is not in the baseline.** There is no override. The SPM image
  is not in the baseline and stays free to change, because SPM is untrusted by design.
- An urgent flaw in the trusted core is answered by pausing the service until the engineer has
  reviewed the fix and supplied a new fingerprint.

**The release VM (B8).** A throwaway VM created for one build or test run and destroyed after it.

- Its image is built by the host-root core from the testbox's own verified package cache. The
  compilers and build tools live in this image only.
- No network device at all. No tester data, no credential, no route to the tester VM.
- Inputs arrive on a read-only disk. Outputs leave as a plain archive stream written to a raw
  disk, which a launcher reads with a memory-safe parser under a locked-down user. The host
  never mounts a filesystem that code in the release VM wrote.
- Trusted-core components and the SPM image are built in **separate runs**, so SPM's build code
  cannot touch trusted-core output.

**A release** covers the SPM image, the gateway processes, the model filter, the `llama-server`
build, `gst-link`, `gst-cloud`, `cloudflared`, and the Cloudflare files. `admin` starts fixed
launchers; `admin` itself never runs anything from the fetched tree.

1. **Fetch.** `gst-fetch` fetches a named tag with a read-only deploy key that is valid for one
   repository, and the dependencies named in the lock files as prebuilt, hash-pinned packages.
   No code from the tag or from a package runs during the fetch: no hooks, no submodules, no
   source packages that build on download. The fetched tree is then made read-only to
   `gst-fetch`.
2. **Compare.** A launcher computes the fingerprints of the fetched tree and compares them with
   the baseline. After invites it stops here if a trusted-core fingerprint is not listed.
3. **Build.** The release VM builds the trusted-core components from the fetched tree; a second
   run builds the SPM image. The build fails if it would use a file that is not in the tag or the
   fetched packages.
4. **Test.** A fresh release VM runs the black-box test tree against a complete copy of the
   stack inside itself, with fake testers, and returns typed pass or fail results.
5. **Summary.** A launcher prints, with control characters stripped: the baseline comparison per
   component; the test results; changed lines per component; the lock-file difference; and the
   fingerprints of every built artifact.
6. **Approve.** `admin` approves with a hardware-key touch. The approval is recorded against the
   artifact fingerprints in the summary.
7. **Install.** A launcher installs exactly the artifacts with those fingerprints; they cannot
   change between test and install. Host components are installed by the launcher. VM components
   go onto a new read-only system disk with a manifest that the VM checks.
8. **Smoke test.** The production VM gets only the fixed smoke test from the host-root core: a
   scripted chat with a fake tester and a check of the flow table. No test from the tag ever
   runs against the production VM or its data.

**Tests that need the production network position** (for example "VM root cannot reach the LAN")
are run from a probe: the release VM image booted on the tester VM's bridge while the tester VM
is shut down and its data disk is not attached. Only a test tree whose fingerprint is in the
baseline runs there.

**Where the tag is signed.** Tags are signed on aiserver with hardware key 3, which needs a
touch. That stops a tag being created silently, and no more: the content of the tag is still
agent-written. The control that counts is the baseline.

**Provisioning downloads.** The model file, the embedding model and container base images are
fetched by `gst-fetch` from their public sources, each through a launcher that takes an expected
SHA-256. The owner reads that hash from the publisher's page on the phone and it is recorded in
the baseline. A file whose hash differs is deleted. Model files are data read by a parser in
`llama-server`; that parser is part of the attack surface the patch policy covers.

**OS updates for the VM** come from a disk the host-root core builds daily from the testbox's own
verified package cache. It is signed by the distribution, not by the owner; the VM refuses a
snapshot older than its last one.

**Review of the trusted core**

- The trusted core is about 20 agent-written components. Each has a line and dependency budget,
  set in phase 0.
- The black-box tests are written from this plan in a separate agent session, before the code,
  and are run once against a build with a control switched off, to show they fail. Tests travel
  in the same tag as the code, which is why the test tree is in the baseline.
- Every change to a trusted-core component gets a review by an agent session that did not write
  it, plus static analysis and a dependency vulnerability scan. These reduce flaws; they are not
  the gate.
- Every parser of hostile input is fuzzed.
- The engineer's time goes first to seven: the stack helper, the model filter, `gst-link`'s
  validator, `gst-cloud`, the front door, the Worker, the kill switch.
- The engineer reviews the whole trusted core before invites and supplies the baseline.

**What remains.** A subtle flaw that the engineer's review also misses. And before invites, with
fake testers only, unreviewed trusted-core code does run on the testbox inside the VMs.

### 4.10 Data lifecycle

| Data | Where | Who can read | Kept | On wipe |
|---|---|---|---|---|
| Chats, memory, world state, SPM's log files, message hashes for chat matching | the tester's LUKS volume in the VM | the owner, through the viewer | until wipe, or 30 days after expiry | locked at once; key destroyed after one hour |
| Front-door content log | VM, tagged by stack | the owner | 14 days | that stack's lines deleted |
| Access log (IP addresses) | VM | the owner | 30 days | that tester's lines deleted |
| Operational log | VM and testbox host | the owner | 90 days | kept; it holds no content |
| VM journal; model-server log | VM; testbox host | the owner | 14 days | not affected |
| Incident evidence | the testbox | the owner | until the incident is closed, then 30 days | a wipe is held while an incident is open |
| Tester record | portal database in the VM | the owner | until the tester is removed | kept |
| In-window key hashes, per-key byte counts; Access login records | Cloudflare | Cloudflare and the owner | Cloudflare's retention | hash expires within 15 minutes |
| Alert texts (codes and numbers, no content) | the notification service | that service and the owner | that service's retention | not affected |

- The Worker logs nothing. No backups (D24). Retention deletions run at each VM start and daily.
- The tester notice states this table and also says:
  - the owner reads chats for debugging;
  - the software was written largely by AI agents; only its security-critical parts were reviewed
    by a person;
  - Cloudflare and possibly Chub can read traffic, and the key sits in the client's storage;
  - anyone holding a live key can read and change what the stack remembers; an unexpected "busy"
    error can mean someone else is using your key;
  - a third-party character card can steer what your stack remembers; wipe is the remedy;
  - replies arrive as text only; links are shown as plain text on purpose, because a link written
    by a hostile card could carry chat text to its author if opened;
  - a wipe makes your data unreachable at once and destroys its key within the hour; the owner
    can cancel a wipe within that hour; a wipe is held during a security incident; usage records
    without content are kept 90 days;
  - your mailbox is one of the two things that protect your portal login; the authenticator app
    is the other;
  - the service is run by one person on home hardware: it may be off for days; a serious flaw
    could expose your chats to another tester or to an outside attacker; there are no backups.

## 5. Rollout

Nothing starts before the audit gate, the security engineer's review and the owner's go. One
exception: the plan 02 capture under its own conditions.

| Phase | Content | Exit condition |
|---|---|---|
| 0 | Hardware keys, firewall device and GPU in hand. Testbox hardware checked, firmware and microcode updated, fresh install. The black-box tests written. SPM prerequisites 5 and 9. Prototypes with a written result each: VM network rules tested from VM root; SELinux with mounted sockets; SPM over Unix sockets as non-root; rootless podman per tester user; per-stack LUKS volumes; embedding model per pod; model-server restart time; model-server logging; the release VM and launchers; memory per stack; the Cloudflare unknowns in section 7. | Every prototype has a written result; a result that changes the design goes through a plan revision and a delta audit |
| 1 | Host-root core reviewed and installed. VM, gateway processes, scheduler, model filter and model, one test stack. All SPM prerequisites. | A scripted chat succeeds end to end on the testbox; the containment, model-path and release tests pass |
| 2 | Per-tester stacks, portal actions, wipe, expiry, budgets, logs, alerts, lockdown, kill switch | The tenancy, containment, reply-filter, log-leak, wipe, portal-action and detection tests pass with two fake testers |
| 3 | Cloudflare: `gst-edge`, Access portal, Worker, WAF, watch. The tunnel is switched on here, before the engineer's code review, with fake testers only and the allowlist holding only the owner. | Containment and tenancy tests repeated and the 7-day soak clean before the tunnel is switched on; then the edge tests pass from outside |
| 4 | Frontend compatibility (plan 02); its tag parser and chat matcher get a delta audit | The function tests in plan 02 pass for the first frontend; the reply filter passes in the real clients |
| 5 | Full verification, non-LLM scan, agentic red team, the engineer's review of the trusted core, the baseline installed and complete | Every test in section 6 passes; findings resolved, or accepted in writing by the owner and countersigned by the engineer |
| 6 | First invites | The engineer's written sign-off, then the owner's decision |

## 6. Verification

Each test has a pass condition. The number shows the phase at whose exit it is first run.

- **Machine separation (0, 3):** from aiserver and from another LAN device, no port on the
  testbox answers. From the testbox host and from VM root, aiserver, the LAN, the router's admin
  page and the tailnet are unreachable, with the firewall device in place and again with the
  testbox's own firewall as the only layer. The testbox has no SSH server and no account other
  than `admin` and service users. `sudo` without the hardware-key touch is refused, and a second
  `sudo` needs a second touch.
- **Access (3):** every key-failure case returns the same bytes. An inactive key is rejected at
  the edge and nothing for it reaches the front door. With the testbox stopped, a live key is
  dead at the edge within 15 minutes. A forged, expired, wrong-audience or wrong-issuer Access
  token is refused by the front door and by the portal. Wrong and reused TOTP codes are refused;
  one account's lockout does not block another.
- **Portal actions (2):** each row of the table in 4.6 is refused without each thing it needs.
  Wrong codes on rotate and wipe count against the same limit. A forged cross-site request is
  refused. A window ending mid-stream and a lock mid-stream behave as stated.
- **Tenancy (2):** tester A cannot read or continue tester B's chat by any header or body field,
  including under concurrent requests that try to confuse key and stack. One stack cannot
  connect to another's sockets.
- **Surface (3):** other paths, methods, oversized bodies, plain HTTP and the `workers.dev` URL
  reach nothing. A key sent over plain HTTP is burned and stays burned after a later publish. An
  unpublished hash sent over plain HTTP creates no tombstone.
- **Reply filter (2, 4):** a test SPM that emits tool calls, unknown fields, `reasoning_content`,
  every image form, HTML and every link form, split across chunk boundaries, gets none of them
  to the client. In phase 4 the same corpus is rendered in the actual Chub and Jan builds: no
  fetch leaves the client (checked on the wire) and no link is clickable. Ordinary replies with
  `<` in code and prose still read correctly and round-trip through the chat matcher.
- **Injection containment (2):** with owner-written poisoned cards, poisoned memory stays in its
  own stack, a hostile character name cannot become a table name, and the model emitting
  exfiltration forms is stopped by the reply filter.
- **Client behaviour (4):** the real Chub and Jan clients, used normally, raise no signal.
- **Abuse (2):** `max_tokens` abuse, floods, slow requests, background-job amplification,
  bulk-import triggering and budget exhaustion are stopped by the stated limits. Four key
  holders each using their full budget cannot cause a kill: the byte threshold, rate limits,
  restarts and a flooded operational log raise no signal 4 or 5.
- **Containment (1, 2, 3):** from a tester container, from each service user and from VM root,
  everything outside the VM flow table is unreachable, and each new attempt from VM root raises
  signal 4. Each host service user can reach only its own row of the testbox flow table.
- **VM-root channel (2):** with root in the VM and one tester idle: publishing a hash for an
  unprovisioned slot is refused; a second hash for a slot replaces the first and raises the
  new-hash alert; a fourth change in a day is refused; a replayed or stale hash list is not
  published; a bulk transfer trips the per-key budget at the edge and the host byte threshold.
- **Model path (1):** unknown fields, a custom schema or an unknown endpoint get nothing through
  the scheduler; sent straight to the filter from VM root they are rejected and counted. The
  differential fuzz finds no request the scheduler passes and the filter refuses. After a slot
  change the model server is a new process.
- **Log leak (2, 3):** a marker string sent in chat and in every header and body field, directly
  and through the real edge, appears nowhere in the operational log, on the testbox host outside
  the VM, in alert texts, or in the model-server log. The validators are fuzzed.
- **Wipe (2):** a wiped stack is unreachable at once and the push alert arrives; after the hour
  its key is gone and the marker string is not found; a cancel within the hour restores it; a
  second wipe within the hour and a wipe during an open incident are held.
- **Retention and clock (2):** with the clock moved forward inside a test VM, each deletion in
  4.10 happens. On the testbox, an unauthenticated time source is ignored and a large step is
  refused.
- **Detection (2, 3):** each signal in 4.8 is triggered on purpose and has its stated effect. The
  kill switch works with the VM unresponsive. A Cloudflare change made and reverted between two
  checks is still reported. A declared expected change raises nothing; the same change
  undeclared, or declared and made twice, raises signal 3. A tampered host-root file, an
  installed SSH server and an edited baseline each trip signal 6.
- **Release (1):** the launchers refuse an unsigned tag and a build that uses a file outside the
  fetched set. With a full baseline, a one-byte change in any trusted-core component, the Worker
  script or the test tree is refused. Code planted in a build script, a test helper and a
  dependency runs only inside the release VM, reaches no network and no tester data, and cannot
  alter another component's artifact. An artifact changed after approval is not installed. A
  malformed output stream does not crash or escape the parser (fuzzed). The VM refuses a system
  disk whose manifest does not verify. A change made as VM root is gone after a re-arm. The
  black-box tests fail against a deliberately weakened build.
- **Operations:** maintenance switch, expiry, both incident runbook cases, the phone alert path.
- **Capacity:** four simulated testers; wait times and restart delays recorded.
- **Non-LLM scan:** a port scan from outside, from the LAN and from VM root; a web scanner and a
  TLS check against both hostnames; a configuration audit of host and VM; `systemd-analyze
  security` for every unit; image, dependency and static-analysis scans.
- **Agentic red team (5), before any tester data exists.** No agent ever runs on the testbox
  (B1), so:
  - internet and key-holder positions: an attacking agent on another machine works through the
    real edge with a fake tester's key;
  - VM-root and tester-container positions: an attacking agent works on aiserver's staging copy.
    On the testbox itself these positions are covered by the scripted containment tests, not by
    an agent. This is a known limit of the red team.
  - A fixed tool list and a four-hour limit each. Fail condition: anything reached beyond that
    position's boundary.

## 7. Open decisions and unknowns

Decisions for the owner:

1. Which GPU goes into the testbox (B2): move the 24 GB card from the Windows machine, or buy one.
2. The firewall device model (B4), and confirmation of the four-key split in 4.1 (B10).
3. Where the private git remote lives (B5), and a read-only deploy key for the testbox there.
4. Per-tester daily budget; the notification service; tester-facing rules of use; the separate
   mail account for alerts.

Unknowns, each with what happens if it goes the wrong way:

| Unknown | If it fails |
|---|---|
| The testbox's hardware is unfit or its firmware cannot be trusted | Another machine, or plan A |
| The Cloudflare plan lacks hardware-key sign-in | Authenticator-app sign-in from the phone only; stated as a residual |
| Which changes appear in the Cloudflare audit log | The hourly snapshot is the only detector for the missing kinds; stated |
| A per-key byte counter at the edge is not practical | The Worker's per-response caps and the host byte threshold remain; the residual in 4.3 is restated |
| Chub calls from its servers, or syncs the key to them | Chub holds the key and all chat text, and country and network notices stop working for Chub users; Jan goes first |
| A plain-HTTP request does not reach the Worker | The burn is dropped; port 80 is refused for the API host |
| WAF rules do not run before the Worker | Junk reaches the Worker; cost only |
| The clients cannot show neutralised `<` or links acceptably | The neutralising form is changed, never removed; a delta audit if it weakens |
| SELinux policy for mounted sockets | Per-stack relay under the stack's label |
| The model-server restart is too slow | The owner accepts the cross-tester risk in writing, or the time slice is lengthened |
| An embedding model per pod uses too much memory | VM memory raised; a shared embedder would need a plan revision |
| The model server writes prompt text at its quietest setting | Its log goes to memory-backed storage and is discarded |
| The stack cannot run complete inside the release VM | Tests run from the probe position before invites only; after invites the smoke test is the only check on the testbox; restated |
| Signals show false positives in the soak | They stay alert-only until the cause is removed |

## 8. Plan A and plan B compared

| | Plan A (one machine) | Plan B (dedicated machine) |
|---|---|---|
| Where testers run | A VM on aiserver | A VM on the testbox |
| Dev work and agents | Same machine; needs a dev VM, a separate admin account, a hardware-key `sudo`, no Tailscale SSH | Unchanged on aiserver |
| Route from a compromised agent to tester data | Through the host, guarded by several layers that each drew findings | Only through code in a release, and after invites only through code the engineer has fingerprinted |
| Model | aiserver's GPU, shared with dev work | The testbox's own GPU (needs a 24 GB card) |
| Staging | A second VM sharing the model with production | A copy on aiserver, sharing nothing |
| Admin | Console and separate graphical login on aiserver | The testbox console |
| Owner's daily workflow | Changes substantially | Unchanged; adds three to four visits a week to the testbox |
| Hardware | None | The spare machine, a GPU, a firewall device, four hardware keys, a keyboard |
| Edge, keys, portal, stacks, filters, logs | The same design in both plans | |

## 9. Audit gate

- A revision passes a round when independent audits by different agents, each given the plans and
  the reviewer brief in `.claude/agents/security-architect.md` but not each other's findings,
  return no blocking finding.
- Blocking means: a weakness with a plausible attack path to serious harm that must be settled in
  the plan before a build starts. A point that can safely be settled during the build is recorded
  as a build requirement or a test.
- A blocking finding stays blocking until the plan fixes it or the owner accepts the risk in
  writing. An accepted blocking risk is shown to the engineer, who countersigns or objects.
  Auditors may answer "cannot assess".
- After the gate, any design change gets a delta audit before it is built.
- Agent rounds are a filter, not the gate. LLM auditors share blind spots, and repeating rounds
  until agents pass tunes the plan to those auditors. The gate is the human security engineer's
  review, before any build, of the plan together with every accepted risk and a
  build-requirements list that maps each item to its phase.
- The plans, the reviewer brief and the audit records are committed (B12). The engineer is given
  the commit hash of what they review, by a route that does not pass through aiserver's agents.
- Records are kept in `docs/audits/`.
