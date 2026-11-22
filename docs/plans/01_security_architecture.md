# Plan A (plan 01): external SPM testers on aiserver, next to dev work

Rev 5, 2026-11-21. Status: did not pass its fourth audit round; on hold while plan B
(`03_plan_B_dedicated_machine.md`) is drafted and audited. Nothing is built.

Rev 4 did not pass its third round: the edge and keys passed for the second time; containment
failed with three blocking findings and the shared model components with one. Rev 5 answers
those four. Main changes: the tunnel client moves to the host, so the tester VM has no internet
path at all; coding agents and dev services move into a dev VM; a small host-root core is
reviewed by a human engineer and then frozen; each tester gets their own embedding model and the
model server is restarted between testers; the timed rules are enforced from the host.

## 1. Goal, threat model and trust

Let about four invited testers use SPM from their own devices through an OpenAI-compatible endpoint
and a personal key, with the model backend provided by us. No bot, crawler or uninvited party gets
past Cloudflare to our machines. A compromise of the tester-facing side must not reach the rest of
aiserver, the LAN, the tailnet, or another tester's data.

Assumptions:

- Attackers are LLM-driven agents: fast, patient, parallel, thorough at enumeration, good at
  chaining small weaknesses and at adapting to error messages.
- Three starting positions: the open internet; a valid or stolen tester key; a foothold on
  aiserver or another device on the LAN or tailnet.
- Tester-written text reaches LLMs, including any operator-side agent that later reads logs.
- Every control fails at some point. Each one needs a second layer behind it and a way to notice
  the failure.

What is trusted, and what is not:

- **SPM is untrusted code**, in both directions. It was built by many agent sessions and has not
  been reviewed by a person. Its requests to the model and its replies to the client are both
  treated as hostile input and rebuilt by our own code.
- **The trusted core** is every component whose failure breaks a promise in this plan:
  - at the edge: the Worker and the WAF rules;
  - in the VM: front door, scheduler, portal backend, stack helper, log exporter, retention job,
    lockdown logic, content viewer, the release-disk manifest check, the provisioning script;
  - on the host: the model filter, `gst-link`, `gst-cloud`, and the host-root core (4.11);
  - configuration: firewall rules, SELinux policy, systemd unit files.
  Each part has a size budget so it can be read in full, and gets the review in 4.11.
- **Third-party parts that see every tester's traffic or text:** `cloudflared`, `llama-server`,
  podman and the kernels. They are covered by the patch policy (4.6) and by the layers around them.
- **The aiserver host is the trusted base of the tester VM.** The VM protects the host from
  testers; it does not protect testers from a compromised host. Sections 4.9 to 4.11 exist for
  that reason.

## 2. Decisions (owner)

| # | Decision | Date |
|---|---|---|
| D1 | Testers are invited people the owner knows (about four). The build still assumes strangers. | 11-20 |
| D2 | A custom gateway, in this repo. Testers get an endpoint and a key, never SillyTavern. | 11-20 |
| D3 | Cloudflare (`gstories.org`) is the outer layer and is invite-only. Two hostnames. | 11-20 |
| D4 | Release (external testers) runs on aiserver. The AMD box does not serve tester traffic. | 11-20 |
| D5 | Frontend order: Chub, then Jan. The plan 02 capture may reverse this. | 11-20 |
| D6 | In-house verification passes before any invite goes out. | 11-20 |
| D7 | Testers can rotate their key and wipe their data themselves. | 11-20 |
| D8 | Data is self-contained per tester. | 11-20 |
| D9 | Security first. Nothing is built until a plan revision passes the audit gate (section 8). | 11-21 |
| D10 | `cloudflared` is confined so the front door is the only local thing it can reach. Tunnel config is kept local. | 11-21 |
| D11 | Separate processes under separate Unix users, none of them the owner's daily account. | 11-21 |
| D12 | The owner reads tester logs and chats for debugging during alpha. The invite says so. The owner never pastes that content into an agent session. | 11-21 |
| D13 | The edge fails closed. | 11-21 |
| D14 | A key is live for 20 hours after activation at the portal with a second factor. | 11-21 |
| D15 | Lifetimes: key rotation 30 days; key disabled and stack stopped after 14 idle days; data deleted 30 days after expiry. | 11-21 |
| D16 | One tester VM on aiserver with one pod per tester inside it. | 11-21 |
| D17 | The tester model runs on the host as a dedicated `llama-server` instance, separate from Lemonade. | 11-21 |
| D18 | The second factor is an authenticator-app code (TOTP), checked by our portal. | 11-21 |
| D19 | During a Gufo run or other whole-machine work, the tester service is paused. Service hours are published. | 11-21 |
| D20 | An idle stack finishes its background work before it stops. Stopped stacks are not woken at night. | 11-21 |
| D21 | Every key failure returns the same generic text: "key unknown or not active; see the portal". | 11-21 |
| D22 | Automatic lockdown on a high-confidence alarm, without waiting for the owner. | 11-21 |
| D23 | Owner-away rule: the service switches off unless the owner has re-armed it within 48 hours. | 11-21 |
| D24 | No backups of tester data during alpha. | 11-21 |
| D25 | Authenticator enrolment and reset happen only in person or on a voice or video call. | 11-21 |
| D26 | The plan 02 capture may run before the audit gate, under the conditions in plan 02 section 7. | 11-21 |
| D27 | Before invites: a scan with standard non-LLM tools. Before any build: the audited plan goes to a human security engineer the owner knows. | 11-21 |
| D28 | A finding an auditor marks blocking stays blocking until the plan fixes it or the owner accepts the risk in writing. | 11-21 |
| D29 | A critical change detected by the Cloudflare watch also triggers automatic lockdown. | 11-21 |
| D30 | No owner or admin interface is reachable from the internet or the network. | 11-21 |
| D31 | Two hardware keys are in use before phase 3 (Cloudflare exposure). | 11-21 |
| D32 | A separate admin account on aiserver is the only one that can use `sudo`. The daily account loses `sudo` and the `input` group; the owner will see what that breaks. | 11-21 |
| D33 | Coding agents, and the dev services they work on, run inside a dev VM. The daily account runs no agent-written code. | 11-21 |
| D34 | SPM is treated as untrusted code. Trust rests on the trusted core. | 11-21 |
| D35 | A staging VM with no tunnel and only made-up data, where agents may help debug. | 11-21 |
| D36 | The paid Workers plan. | 11-21 |
| D37 | Lockdown only on the critical changes and host signals listed in 4.8; everything else goes to the digest. | 11-21 |
| D38 | Plan 02 captures and replays use only cards the owner wrote. | 11-21 |
| D39 | Design changes after the gate get a delta audit. The security engineer sees every accepted risk and the build-requirement list, and looks once more before invites. | 11-21 |
| D40 | `cloudflared` runs on the host. The tester VM has no route to the internet. | 11-21 |
| D41 | Cloudflare and registrar accounts are used only from the admin account's own graphical login. | 11-21 |
| D42 | The host-root core is reviewed by the security engineer, installed by hand, and frozen by fingerprint. Any change goes back to the engineer. | 11-21 |
| D43 | Each tester's pod has its own embedding model. The model server is restarted whenever the active tester changes; the delay is measured in phase 0. | 11-21 |
| D44 | A wipe locks the data at once and erases it one hour later unless the owner cancels. | 11-21 |

## 3. Starting point

SPM today (verified in the SPM source by the auditors, 2026-11-21):

- Built mostly by agent sessions (several tools); not reviewed by a person.
- `/v1` has no authentication. Identity comes from client-supplied values: `X-SPM-*` headers,
  `X-Session-ID`, `X-Chat-ID`, `X-Conversation-ID`, and body fields `session_id` and `user`.
- 38 admin routes share one app and port with `/v1`, plus `/`, `/health`, `/stats`, memory archive
  and reconstitute routes, import routes, an admin page and a UI mount.
- About 420 logging calls, several with content, to the console and to SPM's own rotating file.
- A client-supplied `max_tokens` is forwarded with no clamp. Replies stream a `reasoning_content`
  field as well as `content`. Nothing on the reply side handles image links.
- The LLM pipeline has no tool calling, and no subprocess, eval or pickle. Whether model output
  always passes a deterministic gate is **not verified**.
- Side effects: an export route writes a file to a client-supplied path; a cold-archive job writes
  files; a first request on a new session with more than 10 messages starts a bulk import.
- Character names from prompt text create database tables at runtime. About 28 f-string SQL lines
  in 13 files; the sites traced so far go through a sanitiser.
- A sleep cycle runs inside the proxy at 04:00 by default.
- SPM calls `/chat/completions`, `/completions`, `/embeddings` and `/props` on its backend over
  HTTP, sends structured-output schemas, and reaches its world engine at `localhost:4005`.
- The image runs as root, installs unpinned dependencies and ships `curl`. An untracked provider
  file in `config/` holds key fields and would be shipped by a build from the working folder.

aiserver today (checked 2026-11-21):

- Fedora 44, firewalld active (zones `FedoraWorkstation` and `tailnet`), SELinux enforcing, Secure
  Boot. KVM available, nested virtualisation on; libvirt, QEMU and `cloudflared` not installed.
- One Radeon 8060S iGPU sharing about 124 GiB with the CPU. Btrfs root without disk encryption.
  No backup or snapshot tool. Swap is zram only.
- The owner's daily account is in `wheel` and `input`. Coding agents, the editor, the browser,
  dev SPM, dev Postgres and SillyTavern all run as that account. Owner-writable folders come
  before `/usr/bin` in PATH. `ptrace_scope=0`, `kptr_restrict=0`.
- `/dev/kvm`, `/dev/vhost-vsock`, `/dev/kfd` and the GPU render node are world-writable.
- Listeners on all addresses: SSH 22, SillyTavern 8000, 27500 (unidentified), `kdeconnectd` 1716.
  On loopback: dev Postgres 5432, SPM admin 5050 (no auth), world engine 4005, Lemonade 13305,
  two keyless `llama-server`s on 8001 and 8002, and 9000.
- Tailscale SSH is on. All tailnet devices are the owner's property and signed in as the owner;
  internal testers get a device handed to them in person and return it.
- No automatic security updates; crash dumps active.

## 4. Architecture

```
tester client (Chub in a browser, Jan on a desktop)
      │ HTTPS
Cloudflare
  ├─ portal.gstories.org   Access: email allowlist, login required
  └─ api.gstories.org      WAF: method and path; Worker: key check, deny on any error
      │ Cloudflare Tunnel (outbound only, no router ports)
host: gst-edge (cloudflared) ───────────────┐
┌─ tester VM (KVM; no internet) ────────────▼────────────────────────┐
│ front door (hostile input, both directions)                        │
│      │ unix sockets                                                │
│ portal backend (keys, TOTP)      stack helper (start, stop, wipe)  │
│      ▼                                                             │
│ per-tester pod, no network, own Unix user:                         │
│      SPM, Postgres, world engine, embedding model                  │
│      │ per-stack unix socket                                       │
│ scheduler (rebuilds requests, queue, budgets)                      │
└──────│─────────────────────────────────────────────▲───────────────┘
       ▼ one TCP port, keyed                         │ SSH, host-initiated
host: model filter ─▶ llama-server      gst-link (typed data in and out, validated)
      gst-cloud (alerts, Cloudflare watch, key-hash publishing)
      host-root core: firewall with drop counters; kill switch
```

Hostnames are working names. Treat them as public.

### 4.1 Edge (Cloudflare)

The edge is a filter, not a trust anchor. Everything it checks, the gateway checks again.

**API host**

- **WAF custom rule:** only `POST /v1/chat/completions`, `GET /v1/models` and `OPTIONS` on those
  two paths pass. An optional second rule requiring a Bearer header with our key prefix exempts
  `OPTIONS`.
- **Worker** on a route pattern covering every path. `workers.dev` and preview URLs disabled.
  Worker logs off; it never logs the `Authorization` header.
- **Fail closed** means the Worker's own code denies on any storage error or exception.
  `passThroughOnException` is never used. (The route-level failure mode only concerns the free
  plan's daily limit, which the paid plan removes.)
- The Worker checks the Bearer key against the published key hashes. **Only keys inside their
  activation window are published**, so an inactive or stolen-but-inactive key is rejected at
  Cloudflare exactly like an unknown one and never reaches our machines.
- Each key is its own entry. A key that arrives over plain HTTP is burned: the Worker deletes the
  entry and writes a tombstone that publishing never overwrites; the portal learns of it through
  `gst-cloud` and requires a rotation. "Always Use HTTPS" stays off on this host so the Worker
  sees such a request. Minimum TLS 1.2.
- The Worker answers browser preflight itself: the exact allowed origin, no wildcard, no
  credentials, `Vary: Origin`. Failure responses carry the same CORS headers.
- **One response for every failure.** Unknown, inactive, locked, rotated or expired key; origin
  unreachable; maintenance; lockdown: the same status and text (D21). The Worker returns it
  itself when the origin does not answer. Maintenance and service hours are shown on the portal.
- Per-key limits are enforced by the gateway. Bot Fight Mode is off. Billing alerts are set.

**Portal host**

- Cloudflare Access with the owner's email allowlist and one-time PIN as the only identity
  provider. Access session length 12 hours.
- The front door routes by hostname and validates the Access token (signature, issuer, audience,
  expiry) before it parses any body. The signing keys reach it as a file delivered by `gst-link`.
  The portal backend then checks the email against its tester table and rejects any identity
  provider other than the pinned one.
- Every portal action carries a request-forgery token, an Origin check and SameSite cookies.

**Account, registrar and tunnel**

- Hardware-key sign-in on the Cloudflare account (D31), used only from the admin account's
  graphical login (D41). No Cloudflare session or token exists in the daily account or dev VM.
- The registrar is a separate trust anchor: strong sign-in, registrar lock, DNSSEC, a CAA record.
- The tunnel credential lives on the host, in `gst-edge`'s credential. The tunnel login
  certificate is removed after setup. `cloudflared` has automatic updates off.
- **`gst-cloud`** on the host holds two tokens: a read-only one for the watch, and one limited to
  key-value edits for publishing key hashes. A stolen publishing token could add a hash at the
  edge, but the gateway checks every key again against its own table.
- **Cloudflare watch.** At least hourly, `gst-cloud` compares hashes of: the Worker script,
  bindings, settings, routes; WAF, rate, redirect, transform, origin and snippet rules; Access
  applications, policies and identity providers; DNS records; account members and API tokens;
  logging settings; tunnel config source. It checks that exactly one tunnel connector exists and
  that its ID is the one `gst-edge` reports, and checks the domain's nameservers from outside.
  It stores hashes and emits codes only. If its own token stops working it alerts at once and
  uses the kill switch only after six hours of failure.

**Known costs and residual risk**

- Cloudflare can read traffic. Idle connections are cut after about 100 seconds.
- A newly activated key can take up to about two minutes to work. Revocation at the gateway is
  immediate.
- Whoever controls the Cloudflare account or the registrar can read or redirect traffic for up to
  an hour before the watch notices, and can collect keys that clients send in that time. The
  answer is the runbook's rotate-everything.

### 4.2 The tester VM

Everything a tester's bytes touch after the tunnel runs inside one KVM virtual machine: the
gateway processes, the tester stacks, their data and their logs.

**Setup**

- System libvirt only, never a session VM. Only the admin account manages it.
- Disk image owned by root/qemu, mode 0600, under `/var/lib/libvirt/images`. sVirt labels kept.
- Devices: virtio disk, virtio network, serial console, one read-only release disk (4.11).
  No graphics, USB, sound, guest agent, shared folders, memory balloon or clipboard.
- Nested virtualisation disabled for the guest. Crash dumps disabled for QEMU.
- The VM's disk is encrypted with LUKS inside the VM. The passphrase is typed on the serial
  console from the admin account at each VM start. There is never a key file or automatic unlock;
  the daily check verifies this. The console is used for nothing else, and its output is shown
  with control sequences stripped.
- Minimal OS, SELinux enforcing, other users' processes hidden. Clock from the hypervisor.
  No IPv6. A kernel update is applied with a reboot within 7 days.
- The VM disk is in no host backup or snapshot job. The daily host check verifies this.

**Network flows: the complete list.** The VM has no internet path, no DNS and no route to any
network. Adding any flow requires a plan revision and a delta audit.

| Direction | Flow | Enforced by |
|---|---|---|
| host to VM | `gst-edge` to the front door port, TCP | host firewall; VM firewall; unit sandbox |
| host to VM | `gst-link` SSH (4.7); operator SSH (4.10) | VM firewall; key restrictions |
| VM to host | scheduler to the model filter port, TCP | host firewall; per-user rule in the VM; API key |

- Everything else from the VM is dropped on the host, including every other host port and the
  host's tailnet address.
- The libvirt network uses open forwarding (or an owner-managed bridge) so libvirt adds no rules
  of its own, with its firewalld zone pinned explicitly to a custom zone with a reject default.
  Rules are permanent. Filters stop MAC, IP and ARP spoofing. Static guest address; libvirt's DNS
  and DHCP are off.
- The link is TCP, not vsock.

**Seen from the host.** The VM cannot be trusted to report its own compromise.

- Because the VM has only the one outbound flow, any other new connection attempt from it is a
  real signal. The host firewall counts such drops; a small root reader turns the counters into
  integers for `gst-cloud`.
- The model filter (4.6) counts every request it rejects.
- **Kill switch:** part of the host-root core. One verb: stop `gst-edge` and cut the VM's
  network. It needs nothing from the VM. `gst-cloud` may trigger it; so may the admin account.
- Both signals run in log-only mode for a 7-day soak before phase 3. They are wired to the kill
  switch only after a soak with zero false signals (4.8).

**Staging VM (D35).** A second VM with its own network, firewall zone, sVirt category, model
filter port and key. No tunnel, no route out, only made-up data, no production keys. It accepts
builds signed with a separate staging key. Agents reach it over SSH from the dev VM. Signals from
staging never trigger the production kill switch.

**Residual risk, stated plainly**

- Root in the VM can read every tester's data that is unlocked at that moment. It cannot send it
  anywhere except through replies to clients and through requests to the model filter, both of
  which are rebuilt and capped by code outside its control. That channel is slow and visible, not
  absent.
- `gst-edge` on the host sees traffic in transit and can reach Cloudflare's tunnel ranges. A
  compromised `cloudflared` could leak what passes through it. Its sandbox and the patch policy
  are the limits.

### 4.3 Processes and users inside the VM

| User | Runs | Network | May reach locally |
|---|---|---|---|
| `gst-front` | front door: parses hostile input from clients and from SPM | listens for `gst-edge` only | portal socket; per-stack SPM sockets; stack helper (verb: start) |
| `gst-portal` | key issue, rotation, activation, TOTP, usage view | none | its own database; stack helper (verbs: stop, wipe) |
| `gst-sched` | model scheduler | host model filter port | per-stack scheduler sockets |
| root, limited | stack helper | none | starts, stops and wipes stack units |
| `gst-t-<id>` | one tester's pod (rootless podman) | none | its own volume and its two sockets |

- The three `gst-*` service units get the full systemd sandbox: no new privileges, read-only
  system, no home access, private temp and devices, empty capability set, restricted address
  families and syscalls, network denied except what the table lists.
- Tester-stack units cannot use that sandbox, because rootless podman needs `newuidmap`, cgroup
  delegation and a runtime directory. Their looser unit is written once as a template.
- **One Unix user per tester**, each with its own subordinate uid range.
- **Stack helper:** runs as root with only the capabilities needed for disk encryption, mounting
  and unit control, listed in its unit. Three fixed verbs over a Unix socket; it checks which
  user is calling and allows each caller only its verbs; the stack ID must match a fixed pattern
  and an existing stack. It reads only exit status from a stack, never its output. Idle stops run
  on its own timer.
- Creating and removing a tester is done by the admin account over operator SSH with the
  provisioning script. Stack IDs are random hex generated then.
- Secrets are root-owned encrypted credentials handed to one unit each.
- An audit rule fires on any program started by the three service users other than their own
  service binary.

### 4.4 Keys, activation and second factor

- The portal backend's tester table is the authority: email, status, key hash, TOTP secret
  (encrypted with a key held in a unit credential), activation time, expiry, budgets.
- Keys are 256-bit random with a recognisable prefix, shown once, stored as SHA-256.

**What each portal action needs**

| Action | Needs | Result |
|---|---|---|
| Enrol or reset the authenticator | Access login, plus a single-use, high-entropy code bound to that account, issued by the admin account, valid 15 minutes | New TOTP secret; a reset also rotates the key |
| Activate | Access login and a fresh TOTP code | Key live for 20 hours by the portal's clock |
| Rotate | Access login and a fresh TOTP code | New key shown once; a new 20-hour window starts; old key dead at once |
| Lock now | Access login only | Activation cancelled; the next activation is a combined activate-and-rotate with one code |
| Wipe | Access login, a fresh TOTP code and a confirm step | Data locked at once; erased after one hour (4.5); the key must be rotated |

- The enrolment code is handed over only in person or on a call (D25).
- **One attempt counter per account covers every action that takes a TOTP code or an enrolment
  code.** Five wrong codes lock all of them for that account. The owner can unlock the counter
  (after speaking to the tester); that is separate from an authenticator reset. A global limit is
  only a high backstop. A code cannot be used twice.
- **Cutting streams.** During a stream the front door re-checks the key's state with the portal
  every 15 seconds, so lock, rotation, wipe and lockdown end a running stream within 15 seconds.
- **End of window:** new requests get the generic failure; a turn already running may finish
  within the per-turn time cap; queued requests are dropped.
- The activation page shows the previous window's use: requests, distinct networks and countries,
  with the rotate button.
- Lifetimes as in D15. On expiry: key rejected, stack stopped, data kept 30 days, then deleted.

**Stolen keys: what the design does and does not do**

A key is most likely stolen from the client that uses it: Chub's browser storage (where a
scripting flaw on that site would leak it), Chub's servers, or Jan's config.

- Outside its window a stolen key is rejected at Cloudflare like any unknown key. The thief
  learns nothing and reaches nothing.
- Inside a window the thief can do what the tester can do: continue chats, make the model recite
  what the stack remembers, and write into that memory. Rotation does not undo such writes.
- The harm is bounded to that one tester's stack and to the daily budget.
- What helps the tester notice: one request in flight per key; the usage summary at each
  activation; rotation every 30 days.
- The advice in the tester notice and the runbook: if you suspect theft, rotate and wipe.

This residual risk is accepted for a four-person alpha and is stated in the tester notice.

### 4.5 Per-tester stacks

- One rootless podman pod per tester, under that tester's Unix user, with **no network at all**.
  Inside, on the pod's loopback: SPM, its Postgres, its world engine and its embedding model.
  Nothing that holds tester text is shared between pods.
- Two Unix sockets are mounted in: SPM's listening socket, which only the front door may open,
  and a scheduler socket created for that stack. The scheduler identifies the caller by socket
  path, checks the peer's uid against the stack's range, and requires a per-stack token.
- **SELinux stays on.** `label=disable` is forbidden. The socket connection gets a one-rule policy
  module. Fallback: a per-stack relay under the stack's own label. Pod networking is never the
  fallback.
- Container baseline: non-root user, all capabilities dropped, no new privileges, read-only root
  filesystem, default seccomp, limits on processes, memory and CPU. Images pinned by digest.
  Podman's own log driver is off.
- All SPM logging goes to size-capped files inside the stack's volume (content log, 4.7).
- **Each stack's volume is its own fixed-size LUKS volume.** Its key exists only on the VM's
  encrypted disk; there is no header backup.
- **Wipe (D44):** the stack is stopped and its volume locked at once. One hour later the volume's
  key slot is erased, the pod and volume removed, that stack's front-door log lines deleted, and
  an empty stack created. The owner can cancel within the hour (the guard against a compromised
  portal wiping everyone). After erasure any residue on the disk stays protected by the VM's disk
  encryption.

**The front door rebuilds traffic in both directions.**

- Requests:
  - It checks key and window before reading a body or starting a stack.
  - Two routes only. `/v1/models` is answered by the front door with a fixed list.
  - Body fields from an allow-list. Message content is text only: no image parts, tools or
    response format. `n` is 1; `logit_bias` and `logprobs` dropped; `stop` and `max_tokens`
    capped; stream options fixed; message count and size capped.
  - No client header is forwarded. Identity headers are set by the front door. Body `session_id`
    and `user` are dropped. Of Cloudflare's headers only client IP and country are read.
- Replies:
  - Each stream chunk is rebuilt from an allow-list: role, content, and a finish reason of stop
    or length. `reasoning_content`, tool calls, function calls and unknown fields are dropped.
    Chunk and total sizes are capped. Error bodies are replaced with fixed text; response headers
    come from an allow-list.
  - Content is filtered on the text reassembled across chunks, with a short hold-back buffer:
    every image form (markdown, reference-style, HTML) and every HTML tag is removed. Replies
    reach the client as text and markdown only. Ordinary links remain as text.
- **Cold start:** the front door asks the stack helper to start the stack. A streaming request
  gets keepalives at once; a non-streaming request to a stopped stack gets `429` with `Retry-After`.
- **Idle stop (D20):** the stop sequence lets SPM run its consolidation within budget, with a hard
  deadline, then kills the pod.

**SPM prerequisites** (changes in the SPM repo, all required before phase 1 exits). SPM stays
untrusted after them; they exist so that SPM works inside the pod.

1. Listen on, and call the model over, Unix sockets. Run as non-root.
2. No admin routes in the release image.
3. All logging to size-capped files in the stack volume: nothing on the console.
4. These routes absent or disabled: memory archive, reconstitute, stats, imports, export, shadow,
   `/`, `/health`, the admin page and the UI mount. Archive directory on tmpfs or off.
5. Every f-string SQL site listed, then fixed or shown safe.
6. The Postgres role may create tables but is not a superuser and has no file or program functions.
7. Identity taken only from the header the front door sets; all other identity inputs ignored.
8. Hash-pinned dependencies; no `curl`; no shell where possible.
9. The gate on model output read end to end and confirmed, or the gap fixed.
10. Limits on what card extraction may store, and stored text marked as data in prompts.
11. The bulk-import trigger capped or removed.
12. No 04:00 timer; consolidation runs in the stop sequence.
13. A cap on characters (and so tables) per stack.
14. Model calls go only to the scheduler socket; embeddings only to the pod's own embedder.

### 4.6 Model backend and scheduling

**On the host: a filter in front of the model server**

- The VM connects to one port, which belongs to the **model filter**: a small program in a
  memory-safe language under its own host user. It checks the API key, accepts only the fixed
  endpoints and the field allow-list, accepts only schema names from the shipped set, enforces
  size caps and a per-minute cap on requests and bytes, and passes the request to `llama-server`
  over a Unix socket. It counts every reject.
- The filter and the scheduler load the allow-list from one shared definition, and the filter's
  size caps are slightly looser than the scheduler's, so a request the scheduler passes is never
  rejected by the filter. A differential fuzz test checks this, because a disagreement would let
  one key holder trip the kill switch.
- `llama-server` runs under host user `gst-model`: one fixed model and context size, one slot,
  listening only on that Unix socket. A pinned build of our own with compiler hardening, using
  the Vulkan backend. Not Lemonade's bundled binary.
- **Restart between testers (D43).** When the scheduler moves from one tester to another, the
  filter has `llama-server` restarted, so no process memory carries over. A memory bug triggered
  by one tester's text therefore cannot be used to read a later tester's prompts. Residual: a bug
  serious enough to escape `gst-model`'s sandbox. The delay per switch is measured in phase 0;
  if it is unbearable the owner may accept the cross-tester risk in writing instead.
- **Patch policy.** A script compares the pinned builds (`llama-server`, the embedding runtime,
  `cloudflared`) with upstream security advisories and reports in the daily digest. A fix for a
  server-side memory bug is deployed within 7 days or the tester service is paused. If the check
  has not run for 14 days, the service pauses.
- Units: full systemd sandbox, private devices everywhere except the GPU render node for
  `gst-model`; no network for `gst-model`; the filter reaches only the VM's address; no loopback;
  no core dumps. No slot-save path; slots, props and metrics endpoints off.
- The model server's log is set to write no prompt text and is still classed as content (4.7).
- Residual risk: the GPU driver is reachable through model workloads. Accepted.

**In the VM: the scheduler**

- It parses each stack's request and **builds a fresh request** from the allow-list.
- Structured-output schemas are chosen by name. A stack cannot send its own schema or grammar.
- Fixed endpoints only. `/props` is answered by the scheduler with fixed values.

**Queue and budgets**

- One running plus one queued request per tester. The scheduler serves one tester's queued work,
  background jobs included, before it switches, with a time slice so nobody waits indefinitely.
  `429` with `Retry-After` when the queue is full.
- A daily budget per tester in model-seconds and in tokens, background jobs included, plus caps on
  background jobs per turn and per hour. The pod's CPU limit bounds embedding work.
- Streaming is the documented requirement, with an SSE comment every 15 seconds. A non-streaming
  request is refused at once with `429` if estimated wait plus generation exceeds about 90 seconds.
- Limits: header timeout 10 s, body timeout 15 s, body cap about 1 MB, a wall-clock cap per turn,
  generation cancelled when the client disconnects.

**Availability**

- The maintenance switch (D19) unloads the tester model. The API returns the generic failure;
  the portal shows the maintenance notice and the service hours.

### 4.7 Logs, the host link and operator access

No reliable sanitizer for prompt injection exists, so the control is separation, enforced twice.

| Stream | Contains | Lives | Read by |
|---|---|---|---|
| Operational log | Typed fields only: timestamps, stack ID, enums, integers, durations, country code, network number, error codes | VM, then host | the owner and agents, after validation |
| Access log | Client IP per request | VM only | the owner |
| Content log | Chat text, SPM's log files, every client-supplied string, capped and escaped | VM only, per stack | the owner, through the viewer |
| VM journal | System messages | VM only | the owner |
| Model-server log | Server events; prompt text switched off | host, root and `gst-model` only | the owner, from the admin account |

Also classed as content, wherever they appear: the VM's serial console output, raw Cloudflare API
responses and Cloudflare's notification emails, incident evidence, tester bug reports and
messages, test fixtures derived from tester chats, and plan 02 captures and replays.

- **Operational log schema.** Every field has a type from a fixed list: integer, duration, enum,
  timestamp, or an ID matching a fixed pattern. No free strings. Errors are codes.
- **`gst-link`** is the only automated connection between host and VM. It is a host unit with the
  full sandbox that reaches the VM's SSH port and nothing else (no loopback, no internet), using
  a minimal client configuration: pinned host key, no forwarding, no local commands, no
  connection sharing. Its key allows fixed commands only.
  - Out of the VM, every minute: the operational log, the list of in-window key hashes, lockdown
    state and a heartbeat. Every line is validated in a memory-safe language, with caps on line
    length and total size, before it is written where anything else can read it.
  - Into the VM: the Access signing keys, burned-key hashes, and the lockdown order. The VM
    validates these the same way.
- **`gst-cloud`** reads `gst-link`'s validated files. It reaches Cloudflare's API and the
  notification service, and cannot reach the VM.
- **Validated twice:** by the exporter in the VM and by `gst-link` on the host.
- **Viewer.** The owner reads the content log inside the VM through a viewer that shows plain
  text with control characters stripped.
- **Agents.** No agent with shell or tool access reads anything classed as content. The owner
  does not paste such content into an agent session (D12).
- **Debugging with agents** happens in the staging VM, or from a debug bundle that code builds
  from typed fields only. To reproduce a tester's problem the owner writes a minimal example in
  their own words; tester material never enters staging.

### 4.8 Detection and response

**Channel.** `gst-cloud` sends push notifications to the owner's phone, with email as a second
path. Alert texts are fixed strings plus typed fields, and name a stack ID, never an email.

| # | Signal | Automatic response |
|---|---|---|
| 1 | A canary used or touched (VM) | VM locks down; kill switch if the next pull does not confirm it |
| 2 | A program started by a service user other than its own binary (VM) | same |
| 3 | Critical Cloudflare change: Worker script, bindings or routes; Access policy or identity provider; DNS record or nameserver; account member or token; connector count or ID | kill switch |
| 4 | Host view: a new connection attempt from the VM outside its one flow, or a model filter reject | kill switch (after the soak in 4.2) |
| 5 | Timers, kept by `gst-cloud` on the host: last re-arm older than 48 hours; no successful pull for 6 hours; the advisory check not run for 14 days | kill switch |
| 6 | Heartbeat irregular, or a stack restarting in a loop | alert only |

Everything else goes into a daily digest built by code: authentication-failure volume, other
Cloudflare changes, use from a new country or network, wipes, budget and quota use.

- **Canaries** exist only inside the VM (a key that was never issued, and credential files), so
  none can be triggered from the internet. The owner's own scans run with a maintenance flag set.
- **VM lockdown** is the inner layer: activations cancelled, streams cut, the front door stops
  answering. **The kill switch** is the outer layer and does not depend on the VM.
- In every case data and logs are kept and only the owner can re-arm.
- **Re-arm (D23).** A host command run from the admin account. It prints the digest first, then
  records the time and, after a kill, restores `gst-edge` and the VM's network. Re-arming after
  a kill also cancels all activations.
- There is no remote re-arm. If the owner is away for more than 48 hours, the service is off.
- **Daily checks** on the VM and the host: units, binaries, listening ports, the fingerprints of
  the host-root core, that the VM disk has no key file and is in no backup job. Retention
  deletions (4.12) run at each VM start as well as daily.

**Incident runbook** (written in phase 0): kill switch; rotate the tunnel credential, the
Cloudflare tokens, every tester key and every TOTP secret; rebuild the VM from the release disk
rather than cleaning it; old volumes are not attached to the rebuilt VM; evidence is never given
to an agent; tell testers; advise them to wipe.

### 4.9 Host hardening (phase 0 checklist)

Each item has a check that can be run and recorded. These do not depend on the gateway and can be
done at the owner's go at any time.

| Item | Done when |
|---|---|
| Admin account created; it alone is in `wheel`; `sudo` asks for its password | `sudo` from the daily account is refused |
| The admin account cannot log in over the network: refused by sshd and by the Tailscale SSH policy | both logins refused in a test |
| Daily account removed from `input` (D32) | group list; keystrokes typed on the admin console cannot be read from the daily session |
| Dev VM in use: agents, dev SPM, dev Postgres and the world engine run there (D33) | nothing agent-written runs as the daily account; from the dev VM, every host loopback port except the named model ports is refused |
| Owner-writable folders moved after the system folders in PATH | PATH checked |
| `/dev/kvm`, `/dev/kfd` and the GPU render node restricted to groups | permissions checked |
| `kdeconnectd` stopped or bound off | nothing listens on 1716 |
| Listener on 27500 identified, then closed or justified | recorded in the playbook |
| SillyTavern under its own Unix user, bound to loopback and the Tailscale address, passwords on all accounts | process owner and listen addresses checked |
| Keys on Lemonade, `llama-server` and LM Studio | an unauthenticated request is refused |
| Tailscale ACL: SSH to aiserver only from one named owner device, in check mode, to the daily account only; loaned tablets get their own identity that reaches only SillyTavern's port; aiserver starts connections only to the AMD box's model port | ACL tests pass from a tablet |
| Automatic security updates on | timer active |
| `ptrace_scope` 1 or higher, `kptr_restrict` 1 or higher | sysctl values |
| Registrar: strong sign-in, lock, DNSSEC, CAA | settings recorded |
| Incident runbook and patch policy written | files exist |

### 4.10 Accounts, agents, internal testers and operator access

- **The daily account** is for ordinary desktop use and for driving the dev VM. It has no route
  to root, holds no Cloudflare or registrar session, and runs no agent-written code: build tasks,
  git hooks, virtual environments and dev services all live in the dev VM.
- **The dev VM (D33)** holds the project repositories, the coding agents and the dev services.
  The editor attaches to it over SSH. It has internet access and reaches the host's model
  backends through named ports with keys. It cannot reach the tester VM, the model filter, or any
  other host port. It can reach the staging VM over SSH.
- **The admin account** logs in on its own console or its own graphical login, never through `su`
  or `sudo` from the daily session. It does: VM management and the console passphrase, operator
  SSH, release approval, re-arming, system administration, and all Cloudflare and registrar work
  (D41) in a browser used for nothing else. The hardware keys are used only there.
- **A remaining single control.** When the admin account runs a script an agent wrote, the only
  check is that it was read first. Such scripts are kept rare and short, get an independent agent
  review, and are copied to an admin-owned folder and fingerprinted before they are read and run.
  The admin account never runs git, make or any tool inside a folder the daily account or the
  dev VM can write.
- A kernel flaw could still take the daily account or the dev VM to host root. Patching is the
  control.
- Internal testers stay a separate path: the owner's own devices, handed over in person and
  returned, reaching SillyTavern over the LAN or Tailscale.
- **Operator SSH into the VM:** from the admin account, with a hardware-key SSH key that requires
  touch and PIN. No connection sharing, no agent forwarding, no X11 forwarding. Sessions are
  closed when the work is done.
- Hardware keys are a prerequisite for phase 3. In phases 1 and 2 nothing is reachable from
  outside, and a passphrase-protected key held by the admin account is acceptable.

### 4.11 The host-root core, the release path and review

**Host-root core (D42).** The few pieces that run as root on the host or decide what the host
enforces: the kill switch helper, the firewall-counter reader, the firewall and VM-network
configuration, the unit files of the host units, the release command, and the allowed-signers
file.

- They are kept to the smallest size that works.
- The security engineer reviews them. The admin account then installs them by hand and records
  their fingerprints in a root-owned file, which the daily check compares.
- They are not part of the automated release. Any change goes back to the engineer.

**Release path** for everything else: the SPM image, the gateway processes, the model filter,
the `llama-server` build, `gst-link`, `gst-cloud` and `cloudflared`. One command, run from the
admin account.

1. A release is a git tag signed with the owner's hardware key.
2. The command makes a fresh clone of the tag and fails if the build would use any file that is
   not in the tag. It prints the file list of the tag with a fingerprint for each trusted-core file.
3. It prints a change summary generated by code (commits and changed lines per component), the
   dependency lock-file difference, and whether any test file changed.
4. Dependencies are fetched in one step; the build runs in a second step with no network, under
   host user `gst-build` in a throwaway container with the full sandbox. Hash-pinned dependencies;
   base images pinned by digest.
5. **Evidence.** The admin account rebuilds the staging VM from the candidate disk, with no agent
   connected, and runs the black-box tests of section 6 there.
6. The owner approves with a touch on the hardware key, which signs a manifest of image digests.
7. The command writes the images, the manifest and a snapshot of signed OS updates to a **new**
   read-only disk image. The VM checks the manifest against a public key placed at provisioning,
   refuses a snapshot older than the one it last installed, and installs only from that disk.
8. A host timer refreshes the OS update snapshot daily, as a new disk image.

**Review of the trusted core.**

- The black-box tests are written from this plan in a separate agent session, before the code.
  They are run once against a build with a control deliberately switched off, to show they fail.
- Every change to a trusted-core component gets a review by an agent session that did not write
  it and has no shared context, plus static analysis and a dependency vulnerability scan.
- Every parser of hostile input is fuzzed: the front door in both directions, the scheduler, the
  model filter, `gst-link`'s validator, and plan 02's tag parser.
- Each component has a budget for lines of code and dependencies.
- The security engineer reviews the trusted core before invites (D27). After invites, changes to
  it are batched and go to the engineer.

What this does and does not prove: it proves that what runs is what was tagged and that the
owner approved it. It does not prove the code is good. For SPM that gap is covered by containment
(D34); for the trusted core, by the review above; for the host-root core, by the engineer.

### 4.12 Data lifecycle

| Data | Where | Who can read | Kept | On wipe |
|---|---|---|---|---|
| Chats, memory, world state, SPM's log files, message hashes for chat matching | the tester's LUKS volume in the VM | the owner, through the viewer | until wipe, or 30 days after expiry | locked at once; key slot erased after one hour |
| Front-door content log (client strings) | VM, tagged by stack | the owner, through the viewer | 14 days | that stack's lines deleted |
| Access log (IP addresses) | VM | the owner | 30 days | that tester's lines deleted |
| Operational log (stack ID, times, counts, country, network number) | VM and host | the owner and agents | 90 days | kept; it holds no content |
| VM journal | VM | the owner | 14 days | not affected; SPM output never reaches it |
| Model-server log | host | the owner, from the admin account | 14 days | not affected; holds no prompt text |
| Incident evidence | VM, or an admin-owned folder | the owner | until the incident is closed, then 30 days | may delay a wipe during an incident |
| Tester record (email, key hash, encrypted TOTP secret, activation times) | portal database in the VM | the owner | until the tester is removed | kept |
| In-window key hashes; Access login records | Cloudflare | Cloudflare and the owner | Cloudflare's retention | hash removed when the window ends or on rotation |

- The Worker logs nothing. No backups (D24): a lost or rebuilt VM means lost alpha data.
- The tester notice states this table and also says:
  - the owner reads chats for debugging;
  - Cloudflare and possibly Chub can read traffic, and the key sits in the client's storage;
  - anyone holding a live key can read and change what the stack remembers (4.4);
  - a third-party character card can steer what your stack remembers; wipe is the remedy;
  - replies arrive as text only: images and HTML are removed; links in replies are not checked;
  - a wipe makes your data unreachable at once and erases it within the hour; traces on the disk
    stay protected by disk encryption; a wipe can be delayed during a security incident; usage
    records without content are kept for 90 days.

## 5. Rollout

Nothing in this table starts before the audit gate (section 8), the security engineer's review
(D27) and the owner's go. Two exceptions: the host hardening in 4.9, and the plan 02 capture
under D26.

| Phase | Content | Exit condition |
|---|---|---|
| 0 | Host hardening (4.9). SPM prerequisites 5 and 9 (reviews). The black-box tests written. Prototypes with a written result each: VM network rules tested from VM root; SELinux with mounted sockets; SPM over Unix sockets as non-root; rootless podman per tester user; per-stack LUKS volumes; embedding model per pod; model-server restart time; model-server logging; release disk and offline updates; memory per stack; SPM's backend calls and schemas; the Cloudflare unknowns in section 7. | Every 4.9 item checked off; every prototype has a written result; a result that changes the design goes through a plan revision and a delta audit |
| 1 | Host-root core reviewed and installed. Staging and production VMs, gateway processes, scheduler, model filter and model instance, one test stack. All SPM prerequisites. | A scripted chat from the host succeeds end to end; the containment and model-path tests pass for one stack |
| 2 | Per-tester stacks, portal actions, wipe, expiry, budgets, logs, alerts, lockdown, kill switch | The tenancy, containment, log-leak, wipe, portal-action and detection tests pass with two fake testers |
| 3 | Cloudflare: `gst-edge`, Access portal, Worker, WAF, watch. Hardware keys in use. | Containment and tenancy tests repeated and passed, and the 7-day soak of signal 4 shows zero false signals, before the tunnel is switched on; then the edge tests pass from outside |
| 4 | Frontend compatibility (plan 02). Its tag parser and chat matcher get a delta audit. | The function tests in plan 02 pass for the first frontend |
| 5 | Full in-house verification, non-LLM scan, agentic red team, the engineer's review of the trusted core | Every test in section 6 passes; findings resolved or accepted in writing |
| 6 | First invites | Owner decision |

## 6. Verification

Each test has a pass condition. The number shows the phase at whose exit it is first run.

- **Access (3):** every failure case in 4.1 returns the same bytes. An inactive key is rejected at
  the edge and no request for it reaches the front door. Wrong, reused and rate-limited TOTP
  codes are refused. One account's lockout does not block another's activation.
- **Portal actions (2):** each row of the table in 4.4 is tried without each thing it needs and is
  refused. Wrong codes on rotate and wipe count against the same limit as activation. A forged
  cross-site request is refused. A TOTP reset is drilled once. A window ending mid-stream, and a
  lock mid-stream, behave as stated.
- **Tenancy (2):** tester A cannot read or continue tester B's chat using any header or body
  field. One stack cannot connect to another stack's sockets.
- **Surface (3):** other paths, path tricks, wrong methods, oversized bodies, plain HTTP and the
  `workers.dev` URL reach nothing. A key sent over plain HTTP is burned and stays burned after a
  later publish.
- **Reply filter (2):** a test SPM that emits tool calls, unknown fields, `reasoning_content`,
  every image form and HTML, each split across chunk boundaries, gets none of them to the client.
- **Client behaviour (4):** the real Chub and Jan clients, used normally, raise no signal.
- **Abuse (2):** `max_tokens` abuse, concurrency flood, slow requests, background-job
  amplification, bulk-import triggering and budget exhaustion are each stopped by the stated limit.
- **Containment (1, 2, 3):** from inside a tester container, from each service user, and from VM
  root, every destination outside the flow table is unreachable, including host ports 22, 8000,
  27500, 1716 and the host's tailnet address, and each new attempt from VM root raises signal 4.
- **Host separation (0):** from the daily account, `sudo`, `virsh`, the VM disk image and the
  input devices are refused. From the dev VM, the host's loopback services, the tester VM and the
  model filter are unreachable. The admin account cannot be logged into over the network.
- **Model path (1):** unknown fields, a custom schema, or an unknown endpoint sent to the
  scheduler socket get nothing through. The same sent straight to the model filter from VM root
  are rejected and counted. A differential fuzz finds no request that the scheduler passes and
  the filter rejects. After a tester switch the model server is a new process.
- **Log leak (2, 3):** a marker string sent in chat, in every header and in every body field,
  directly and through the real edge, appears nowhere in the exported operational log, on the
  host, or in the model-server log.
- **Wipe (2):** a wiped stack is unreachable at once; after the hour the key slot is gone and the
  marker string is not found in the VM's logs or on the host; a cancel within the hour restores it.
- **Retention (2):** with the clock moved forward, each deletion in 4.12 happens, including after
  the VM was off.
- **Detection (2, 3):** each signal in 4.8 is triggered on purpose and has its stated effect. The
  kill switch works with the VM deliberately unresponsive, and with the VM's own timers disabled.
- **Release (1):** the release command refuses an unsigned tag, a build with a file outside the
  tag, and approval without the touch. The VM refuses a disk whose manifest does not verify and
  an older update snapshot. The black-box tests fail against a deliberately weakened build.
- **Operations:** maintenance switch, expiry, the incident runbook walked through once.
- **Capacity:** four simulated testers; wait times and switch delays recorded.
- **Non-LLM scan (D27):** a port scan from outside and from VM root; a web scanner and a TLS check
  against both hostnames; a configuration audit of host and VM; `systemd-analyze security` for
  every unit; image, dependency and static-analysis scans.
- **Agentic red team:** one attacking agent per starting position, with a fixed tool list and a
  four-hour limit each. Fail condition: anything reached beyond that position's boundary.

## 7. Open decisions and unknowns

Decisions:

1. Per-tester daily budget.
2. The notification service for alerts.
3. Tester-facing rules of use and content terms (the notice contents are fixed by 4.12).
4. Whether to bring the spare machine (3950X, 64 GB, 16 GB GPU) into service later as a dedicated
   tester host. It would remove most of the dependence on the dev machine; its GPU is too small
   for the 28B model.

Unknowns, each with what happens if it goes the wrong way:

| Unknown | If it fails |
|---|---|
| Chub calls from its servers, not the browser | Chub holds the key and all chat text; Jan goes first (D5) |
| A plain-HTTP request does not reach the Worker | The burn is dropped; port 80 is refused for the API host; the notice warns testers |
| WAF rules do not run before the Worker | Junk reaches the Worker; cost only, on the paid plan |
| SELinux policy for mounted sockets | Per-stack relay under the stack's label (4.5) |
| The model-server restart is too slow | The owner accepts the cross-tester risk in writing, or the time slice is lengthened |
| An embedding model per pod uses too much memory | VM memory raised; a shared embedder would need a plan revision and delta audit |
| The model server writes prompt text at its quietest setting | Its log goes to memory-backed storage and is discarded |
| Signal 4 shows false signals in the soak | It stays alert-only until the cause is removed |
| Offline updates from the release disk prove unworkable | A plan revision and delta audit for an added flow |
| Connector IDs do not behave as assumed | The check falls back to "exactly one connector" |
| The world engine per stack is heavy | VM memory raised; design unchanged |
| Capacity with a restart per switch is poor | A usability problem; see the restart row |

## 8. Audit gate

- A revision passes a round when independent audits by different agents, each given the plans and
  the reviewer brief in `.claude/agents/security-architect.md` but not each other's findings,
  return no blocking finding.
- Blocking means: a weakness with a plausible attack path to serious harm that must be settled in
  the plan before a build starts. A point that can safely be settled during the build is recorded
  as a build requirement or a test instead.
- A finding marked blocking stays blocking until the plan fixes it or the owner accepts the risk
  in writing (D28).
- After the gate, any design change (a prototype result that changes the design, an added network
  flow, plan 02's parser and matcher) gets a delta audit before it is built (D39).
- LLM auditors share blind spots. After the agent rounds pass, the plan goes to a human security
  engineer before any build (D27), together with every risk the owner accepted in writing and the
  list of build requirements. The engineer reviews the host-root core before it is installed and
  the trusted core before invites.
- Records are kept in `docs/audits/`.
