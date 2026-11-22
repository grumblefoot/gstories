# Plan B: external SPM testers on a dedicated machine

Rev 1, 2026-11-21. Status: draft for its first audit round. Nothing is built.

Plan A (`01_security_architecture.md`) runs the tester service on aiserver, next to agent-driven
dev work. Four audit rounds kept finding routes between the two. Plan B puts the tester service on
its own machine, where no dev work, no coding agent and no daily-use account ever runs. The
tester-side design that the audits repeatedly judged sound is kept; the parts of plan A that only
existed to separate testers from dev work on one machine are dropped.

This document stands alone. Plan 02 (frontend compatibility) applies to both plans.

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
- **aiserver is untrusted** from the tester machine's point of view. It is where agents work. The
  only thing that travels from it to the tester machine is source code in a signed tag (4.9).
- **The trusted core** is every component whose failure breaks a promise here:
  - at the edge: the Worker and the WAF rules;
  - in the tester VM: front door, scheduler, portal backend, stack helper, log exporter, retention
    job, lockdown logic, content viewer, the release-disk check, the provisioning script;
  - on the tester machine's host: the model filter, `gst-link`, `gst-cloud`, and the host-root
    core (4.9);
  - configuration: firewall rules, SELinux policy, systemd unit files.
- **Our own shared parts see every tester's data.** The front door, scheduler, exporter, viewer
  and stack helper handle all testers. A bug in one of them can cross between testers. They are
  written in a memory-safe language, kept small and reviewed (4.9); the risk that remains is
  stated in the tester notice.
- **Third-party parts that see every tester's traffic or text:** `cloudflared`, `llama-server`,
  podman, the kernels. Covered by the patch policy (4.5) and the layers around them.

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
| D31 | Two hardware keys. |
| D34 | SPM is untrusted code. |
| D36 | The paid Workers plan. |
| D38 | Plan 02 captures and replays use only cards the owner wrote. |
| D42 | The host-root core is reviewed by the security engineer, installed by hand and frozen by fingerprint. |
| D43 | Each tester's pod has its own embedding model. The model server is restarted whenever the active tester changes. |

New in plan B. **Proposed; the owner has not yet confirmed these.**

| # | Proposal |
|---|---|
| B1 | The tester service runs on a dedicated machine ("testbox": the spare 3950X, 64 GB, fresh Fedora install). No dev work, no agents, no desktop use, no tailnet membership. |
| B2 | The tester model runs on the testbox's own GPU. This needs a card with about 24 GB; the spare machine's 16 GB card is too small for the 28B model. See 4.5 for the alternative. |
| B3 | The testbox is administered only at its physical console, from one admin account, with a hardware-key touch for login and for `sudo`. No SSH server listens on it. |
| B4 | The testbox sits on an isolated network segment if the home router supports one, and its own firewall refuses the LAN either way. |
| B5 | Releases are built on the testbox from a signed tag fetched from the projects' private git remote. Nothing is pushed from aiserver to the testbox. |
| B6 | Cloudflare and registrar accounts are never used from aiserver's daily account. |
| B7 | Agent-assisted debugging happens on aiserver, in a staging copy with made-up data. |

## 3. Starting point

SPM today (verified in the SPM source during plan A's audits, 2026-11-21):

- `/v1` has no authentication. Identity comes from client-supplied headers and body fields.
- 38 admin routes share one app and port with `/v1`, plus `/`, `/health`, `/stats`, memory
  archive, reconstitute and import routes, an admin page and a UI mount. A diagnostics module
  imported by the admin routes starts subprocesses.
- About 420 logging calls, several with content. A client-supplied `max_tokens` is forwarded
  unclamped. Replies stream a `reasoning_content` field as well as `content`.
- The LLM pipeline has no tool calling. Whether model output always passes a deterministic gate
  is **not verified**.
- Side effects: an export route writes a file to a client-supplied path; a cold-archive job
  writes files; a first request on a new session with more than 10 messages starts a bulk import.
- Character names from prompt text create database tables at runtime. About 28 f-string SQL
  lines in 13 files; the sites traced so far go through a sanitiser.
- A sleep cycle runs inside the proxy at 04:00 by default.
- SPM calls its model backend and an embedding server over HTTP, sends structured-output
  schemas, and reaches its world engine at `localhost:4005`.
- The image runs as root, installs unpinned dependencies and ships `curl`. An untracked provider
  file in `config/` holds key fields and would be shipped by a build from a working folder.

The testbox today: out of service. Nothing about it has been checked. Its hardware, firmware
state and the home router's capabilities are phase 0 items.

aiserver today: as recorded in plan A section 3. Under plan B none of it is in the tester path.

## 4. Architecture

```
tester client (Chub in a browser, Jan on a desktop)
      │ HTTPS
Cloudflare
  ├─ portal.gstories.org   Access: email allowlist, login required
  └─ api.gstories.org      WAF: method and path; Worker: key check, deny on any error
      │ Cloudflare Tunnel (outbound only, no router ports)
════ testbox (dedicated machine, isolated segment, console-only admin) ════════════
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
      host-root core: firewall with counters; kill switch; timers; release launchers
═══════════════════════════════════════════════════════════════════════════════════
aiserver (dev machine, agents): no connection to the testbox. Source reaches the
testbox only as a signed tag that the testbox fetches from the private git remote.
```

### 4.1 Machines and network

**The testbox**

- A fresh, minimal Fedora install with full-disk encryption. The passphrase is typed at the
  console at each boot, so it never starts unattended. Secure Boot on, SELinux enforcing,
  automatic security updates, a reboot within 7 days of a kernel update.
- One human account, `admin`. Login, `sudo` and polkit each need the password and a hardware-key
  touch. No desktop session, no browser, no editor, no agent, no development tools.
- No SSH server, no Tailscale, no remote management of any kind (B3).
- Nothing on it listens on any network address except what the flow table lists.

**Testbox network flows: the complete list.** Adding any flow needs a plan revision and a delta
audit.

| From | To | When |
|---|---|---|
| `gst-edge` | Cloudflare's documented tunnel addresses, port 7844, and DNS for them | always |
| `gst-cloud` | the Cloudflare API and the notification service, port 443, and DNS | always |
| the system updater | Fedora update mirrors | always |
| `gst-fetch` | the private git remote and the package indexes | only while a release is being fetched |
| inbound | nothing | never |

- The testbox's firewall enforces this per Unix user and drops every other outbound packet,
  including everything to private address ranges other than the router and resolver.
- If the router supports it, the testbox is on its own segment with no route to the LAN (B4).
  This is the second layer behind the testbox's own firewall, and it also protects the LAN if
  the testbox's host is ever fully compromised.
- aiserver's firewall already refuses LAN traffic. Neither machine holds a credential for the
  other.

**aiserver's role**

- Dev work, agents, the owner's models and internal SillyTavern testing continue there as today.
  None of plan A's host changes on aiserver are required by plan B.
- A staging copy of the tester stack may run on aiserver with made-up data, for development and
  for agent-assisted debugging (B7). It shares nothing with the testbox.
- Two rules do apply to aiserver: it holds no Cloudflare, registrar or testbox credential (B6),
  and tester content never goes there (D12).

### 4.2 Edge (Cloudflare)

The edge is a filter, not a trust anchor. Everything it checks, the gateway checks again.

**API host**

- **WAF custom rule:** only `POST /v1/chat/completions`, `GET /v1/models` and `OPTIONS` on those
  two paths pass. A per-IP rate rule caps floods.
- **Worker** on a route pattern covering every path. `workers.dev` and preview URLs disabled.
  Worker logs off; it never logs the `Authorization` header. It caps the size and duration of
  every response.
- **Fail closed:** the Worker's own code denies on any storage error or exception.
  `passThroughOnException` is never used.
- The Worker checks the Bearer key against published key hashes. **Only keys inside their
  activation window are published**, each as its own entry with an expiry at the window's end, so
  an inactive key is rejected at Cloudflare like an unknown one.
- **Plain HTTP:** a key that arrives over plain HTTP and matches a published entry is burned. The
  Worker writes a tombstone as a separate entry, reads tombstones on every request, and a
  tombstone always wins. The portal learns of it through `gst-cloud` and requires a rotation.
  Minimum TLS 1.2.
- The Worker answers browser preflight itself: the exact allowed origin, no wildcard, no
  credentials, `Vary: Origin`. Failure responses carry the same CORS headers.
- **One response for every key failure**, origin failure, maintenance and lockdown (D21). A
  request that authenticates but has a malformed tag line (plan 02) gets a separate fixed error.
- Per-key limits are enforced by the gateway. Bot Fight Mode is off. Billing alerts are set.

**Portal host**

- Cloudflare Access with the owner's email allowlist and one-time PIN as the only identity
  provider. Access session length 12 hours.
- The front door has a separate listener for each hostname, so routing never depends on the Host
  header. It validates the Access token before parsing any body, and the portal backend validates
  it again itself. The signing keys reach the VM as a file delivered by `gst-link`.
- Every portal action carries a request-forgery token, an Origin check and SameSite cookies. The
  portal refuses framing and uses a strict content policy.

**Accounts**

- Hardware-key sign-in on the Cloudflare account and strong sign-in at the registrar, with
  registrar lock, DNSSEC and a CAA record. Neither account is ever opened from aiserver's daily
  account (B6); the device used for them is an open decision (section 7).
- The tunnel credential lives in `gst-edge`'s credential on the testbox host. `cloudflared` has
  automatic updates off and its metrics listener off.
- **`gst-cloud`** holds a read-only token for the watch and one limited to key-value edits for
  publishing hashes.
- **Cloudflare watch.** At least hourly, `gst-cloud` compares hashes of: the Worker script,
  bindings, settings and routes; WAF, rate, redirect, transform, origin and snippet rules; Access
  applications, policies and identity providers; DNS records; account members and API tokens;
  logging settings; tunnel config source. It reads the account audit log since its last check, so
  a change that was made and reverted is still seen. It checks that exactly one tunnel connector
  exists, and checks the domain's nameservers from outside. It stores hashes and emits codes
  only. If its own token stops working it alerts at once and uses the kill switch after six hours.

**Known costs and residual risk**

- Cloudflare can read traffic. Idle connections are cut after about 100 seconds.
- A newly activated key can take about three minutes to work. Revocation at the gateway is
  immediate; a burned key may still pass at the edge for about a minute.
- Whoever controls the Cloudflare account or the registrar can read or redirect traffic for up to
  an hour before the watch notices, and can collect keys sent in that time. After such an event
  every tester key is rotated before the service is re-armed.

### 4.3 The tester VM

Everything a tester's bytes touch after the tunnel runs inside one KVM virtual machine on the
testbox. The VM keeps the testbox's host, with its GPU, its tunnel and its alerting, outside the
reach of a compromised tester stack.

**Setup**

- System libvirt, managed only by `admin`. Disk image owned by root/qemu, mode 0600. sVirt kept.
- Devices: virtio disk, virtio network, serial console, one read-only release disk. No graphics,
  USB, sound, guest agent, shared folders, memory balloon or clipboard. Memory and CPU capped.
- Nested virtualisation off for the guest. No swap, hibernation or crash dumps in the VM.
- Minimal OS, SELinux enforcing, other users' processes hidden. Clock from the hypervisor.
  No IPv6. The VM's disk is protected by the testbox's full-disk encryption.

**VM network flows: the complete list**

| Direction | Flow | Enforced by |
|---|---|---|
| host to VM | `gst-edge` to the two front door ports, TCP | host firewall rules per Unix user; VM firewall |
| host to VM | `gst-link` SSH; `admin` operator SSH from the console | same; key restrictions |
| VM to host | scheduler to the model filter port, TCP | host firewall; per-user rule in the VM; API key |

- The VM has no internet path, no DNS and no route to any network. Everything else from it is
  dropped on the host, with an explicit forward drop and the IPv6 ethertype dropped at its
  interface.
- The libvirt network is pinned to a custom firewalld zone with a reject default; the exact
  forwarding mode and the anti-spoofing rules are settled in the phase 0 prototype and written
  into the host-root core. The link is TCP, not vsock.
- Host ports that serve the VM are bound so that other local users cannot reach them.

**Seen from the host.** The VM cannot be trusted to report its own compromise.

- Any new connection attempt from the VM outside its one flow is counted by the host firewall.
- The model filter counts every request that violates its allow-list.
- The host counts the bytes that leave the VM towards `gst-edge` each day.
- **Kill switch** (host-root core): one verb, stop `gst-edge` and cut the VM's network. It needs
  nothing from the VM.
- These signals run in log-only mode for a 7-day soak before the tunnel is first switched on.

**Residual risk, stated plainly**

- Root in the VM can read every tester's data, including stopped stacks, because the per-stack
  volume keys are on the VM's disk.
- It has no route out of its own. Its channels are the ones the design must allow:
  - replies through the tunnel to someone holding a key that is live at the edge;
  - requests to the model filter;
  - the typed data `gst-link` pulls.
- The front door that normally caps replies is inside the VM, so VM root can bypass it. What
  still limits the reply channel sits outside the VM:
  - `gst-cloud` never publishes more key hashes than there are provisioned testers, a number kept
    in a root-owned host file;
  - every hash not seen before sends a push alert naming the stack;
  - the Worker's response caps;
  - the daily byte counter, which trips the kill switch above a threshold.
- So VM root could leak data slowly through a key it stole or swapped in, until one of those
  signals is noticed. This is accepted for alpha and stated in the tester notice.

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
  host's count of provisioned testers. Stack IDs are random hex.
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
  More than one wipe in an hour is held for the owner. A wipe also forces a key rotation.
  Destroyed keys can leave traces on the disk; those stay protected by the testbox's disk
  encryption.

**The front door rebuilds traffic in both directions**

- Requests:
  - It checks key and window before reading a body or starting a stack.
  - Two routes only. `/v1/models` is answered with a fixed list.
  - Body fields from an allow-list. Message content is text only: no image parts, tools or
    response format. `n` is 1; `logit_bias` and `logprobs` dropped; `stop` and `max_tokens`
    capped; stream options fixed; message count and size capped.
  - No client header is forwarded. Identity is set by the front door. Of Cloudflare's headers
    only client IP and country are read.
- Replies:
  - Each stream chunk is rebuilt from an allow-list: role, content, and a finish reason of stop
    or length. `reasoning_content`, tool calls and unknown fields are dropped. Sizes are capped.
    Error bodies are replaced with fixed text.
  - Content is neutralised rather than parsed: every `![` is broken and every `<` is escaped, so
    no image or HTML can form however it is split across chunks. Replies reach the client as
    text and markdown. Ordinary links remain as text.
- **Cold start:** a streaming request gets keepalives while the stack starts; a non-streaming
  request to a stopped stack gets `429` with `Retry-After`.
- **Idle stop:** SPM runs its consolidation within budget and a hard deadline, then the pod is
  killed.

**SPM prerequisites** (changes in the SPM repo, all required before phase 1 exits). SPM stays
untrusted after them; they exist so that SPM works inside the pod.

1. Listen on, and call the model over, Unix sockets. Run as non-root.
2. No admin routes and no diagnostics module in the release image.
3. All logging to size-capped files in the stack volume: nothing on the console.
4. These routes absent or disabled: memory archive, reconstitute, stats, imports, export, shadow,
   `/`, `/health`, the admin page and the UI mount. Archive directory on tmpfs or off.
5. Every f-string SQL site listed, then fixed or shown safe.
6. The Postgres role may create tables but is not a superuser and has no file or program functions.
7. Identity taken only from the header the front door sets.
8. Hash-pinned dependencies; no `curl`; no shell and no subprocess use.
9. The gate on model output read end to end and confirmed, or the gap fixed.
10. Limits on what card extraction may store, and stored text marked as data in prompts.
11. The bulk-import trigger capped or removed.
12. No 04:00 timer; consolidation runs in the stop sequence.
13. A cap on characters (and so tables) per stack.
14. Model calls go only to the scheduler socket; embeddings only to the pod's own embedder, over
    a socket or the pod's loopback.

### 4.5 Model backend and scheduling

**On the testbox host**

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
- **Restart between testers (D43).** When the scheduler moves from one tester to another, the
  model server is restarted by a fixed unit in the host-root core, so no process memory carries
  over. The restart time is charged to the tester whose turn begins. Measured in phase 0.
- **Patch policy.** A script compares the pinned builds (`llama-server`, the embedding runtime,
  `cloudflared`) with upstream security advisories and reports in the daily digest. A fix for a
  server-side memory bug is deployed within 7 days or the service is paused. If the check has not
  run for 14 days, the service pauses.
- Host units: full systemd sandbox, private devices except the GPU for `gst-model`, no network
  for `gst-model`, no core dumps. Whether they also get their own SELinux policies is decided
  with the engineer; without them they rely on the sandbox alone.
- The model server's log is set to write no prompt text and is still classed as content.

**The GPU question (B2)**

- Preferred: the model runs on the testbox, on a card with about 24 GB. Then no tester text
  leaves the testbox except through the tunnel.
- Alternative, if no such card is put in the testbox: the model filter and `llama-server` run on
  aiserver, and the testbox's scheduler reaches the filter over one LAN flow. Stored data stays
  on the testbox, but every prompt and reply passes through a machine where agents work. A
  compromised aiserver could then read and alter all testers' conversations in transit. That
  would have to be accepted in writing and stated in the tester notice, and it brings back part
  of plan A's hardening of aiserver. Plan B does not recommend it.
- A smaller model that fits 16 GB is a product decision, not a security one.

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
- One attempt counter per account covers every action that takes a code. Five wrong codes lock
  them all for that account until the owner unlocks the counter. A code cannot be used twice.
- During a stream the front door re-checks the key's state every 15 seconds; if it cannot, the
  stream is cut. Lock, rotation, wipe and lockdown therefore end a stream within 15 seconds.
- At the end of a window: new requests fail; a running turn may finish within the per-turn cap.
- The activation page shows the previous window's use, with the rotate button.

**Stolen keys.** A key is most likely stolen from the client: Chub's browser storage, Chub's
servers if it syncs settings, or Jan's config.

- Outside its window a stolen key is rejected at Cloudflare like any unknown key.
- Inside a window the thief can do what the tester can: continue chats, make the model recite
  what the stack remembers, and write into that memory. Rotation does not undo such writes.
- A live key is also the entry ticket for attacking SPM and the parts behind it. The harm stays
  within that tester's stack only while the containment in 4.3 and 4.4 holds.
- What helps the tester notice: one request in flight per key; the usage summary at each
  activation; rotation every 30 days. The advice: if you suspect theft, rotate and wipe.

Accepted for a four-person alpha and stated in the tester notice.

### 4.7 Logs and the host link

No reliable sanitizer for prompt injection exists, so the control is separation.

| Stream | Contains | Lives | Read by |
|---|---|---|---|
| Operational log | Typed fields only: timestamps, stack ID, enums, integers, durations, country code, network number, error codes | VM, then testbox host | the owner |
| Access log | Client IP per request | VM only | the owner |
| Content log | Chat text, SPM's log files, every client-supplied string, capped and escaped | VM only, per stack | the owner, through the viewer |
| VM journal; model-server log | System and server messages; no prompt text | VM; testbox host | the owner |

Also classed as content: console output of the VM, raw Cloudflare API responses, Cloudflare and
tester emails, tester bug reports, incident evidence, and plan 02 captures.

- **No log leaves the testbox by any automated route.** aiserver and its agents have no access.
- If the owner wants an agent's help, the owner carries a debug bundle by hand: a file that code
  builds from typed fields only. Content never goes to an agent (D12). To reproduce a tester's
  problem on aiserver's staging copy, the owner writes a minimal example in their own words.
- Tester and Cloudflare emails go to a mailbox that no agent has a connector to.
- **`gst-link`** is the only automated connection between the testbox host and the VM: a host
  unit with the full sandbox that reaches the VM's SSH port and nothing else, with a minimal
  client configuration, a dedicated non-root user in the VM, and separate keys for each direction.
  - Out of the VM, every minute, as separate pulls: the heartbeat and lockdown state; the list of
    in-window key hashes; the operational log. Everything is validated in a memory-safe language
    with caps on line length and size. If the log overflows it is truncated and the dropped lines
    are counted; an oversized log never blocks the heartbeat or the key list.
  - Into the VM: Access signing keys, burned-key hashes, the lockdown order.
- **`gst-cloud`** reads `gst-link`'s validated files, publishes hashes within the cap in 4.3,
  runs the watch and sends alerts. It cannot reach the VM.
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
| 3 | Critical Cloudflare change, in a snapshot or in the audit log: Worker script, bindings or routes; Access policy or identity provider; DNS record or nameserver; account member or token; connector count | kill switch |
| 4 | Host view: a new connection attempt from the VM outside its flow; a model-filter reject; the daily byte threshold | kill switch (after the soak) |
| 5 | Timers in the host-root core: last re-arm older than 48 hours; no successful heartbeat pull for 6 hours; advisory check or daily self-check not run | kill switch |
| 6 | A key hash not seen before; a wipe request; a failed daily self-check; a stack restarting in a loop | push alert; a second wipe within the hour is held |

Everything else goes into a daily digest built by code.

- **Canaries** exist only inside the VM, so none can be triggered from the internet. An internet
  attacker without a key has no path to any lockdown, kill, burn or lockout.
- **Re-arm (D23):** a command `admin` runs at the testbox console, with a hardware-key touch. It
  prints the digest first. After a signal-3 kill it also forces a rotation of every tester key.
- **Daily self-check** on the testbox: units, binaries, listening ports, the fingerprints of the
  host-root core, the firewall rules, the account list, that no SSH server or remote-access
  software is present. A failure is a push alert; a missed check trips signal 5.
- **Incident runbook** (written in phase 0, walked through once): kill switch; rotate the tunnel
  credential, the Cloudflare tokens, every key and every TOTP secret; rebuild the VM rather than
  clean it; old volumes are not re-attached; evidence is never given to an agent; tell testers
  and advise a wipe. The security engineer is the named contact. The default when in doubt is to
  stay off.

### 4.9 Release path and review

aiserver cannot push anything to the testbox. A release is pulled, built and checked on the
testbox, and every step that touches agent-written material runs under a locked-down user.

**Host-root core (D42).** The pieces that run as root on the testbox or decide what it enforces:
the kill switch, the firewall-counter reader, the timers, the firewall and VM-network
configuration, the unit files, the model-server restart unit, the release launchers, the OS
update disk builder, and the mapping from signals to the kill switch.

- The security engineer reviews them and names their fingerprints.
- `admin` checks the fingerprints on the testbox, installs the pieces by hand, and the daily
  self-check compares them from then on.
- Any change goes back to the engineer.

**A release** covers the SPM image, the gateway processes, the model filter, the `llama-server`
build, `gst-link`, `gst-cloud` and `cloudflared`. `admin` starts fixed launchers; `admin` itself
never runs anything from the fetched tree.

1. **Fetch.** `gst-fetch` (network to the git remote and package indexes only) fetches a named
   tag and its hash-pinned dependencies. The tag must be signed with the owner's key.
2. **Build.** `gst-build` builds with no network, in throwaway containers, the SPM image
   separately from the trusted-core components. The build fails if it would use a file that is
   not in the tag.
3. **Test.** `gst-test` runs the black-box tests against the VM while the service is in
   maintenance, and returns typed pass or fail results.
4. **Summary.** A launcher prints, with control characters stripped: the test results; changed
   lines per component; the dependency lock-file difference; whether any test file changed; and
   the full difference in the trusted core since the tag the engineer last reviewed, labelled
   "not yet reviewed by a person".
5. **Approve.** `admin` approves with a hardware-key touch.
6. **Install.** Host components are installed by a launcher. VM components go onto a new
   read-only disk with a manifest that the VM checks.

**Where the tag is signed.** The tag is created on aiserver, where agents work, so the signature
alone proves little. What the release relies on instead is the check on the clean machine: steps
3 to 5 happen on the testbox, and the trusted-core difference is computed there.

**OS updates for the VM** come from a disk the host-root core builds daily from the testbox's own
verified package cache. It is signed by the distribution, not by the owner; the VM refuses a
snapshot older than its last one.

**Review of the trusted core**

- The black-box tests are written from this plan in a separate agent session, before the code,
  and are run once against a build with a control switched off, to show they fail.
- Every change to a trusted-core component gets a review by an agent session that did not write
  it, plus static analysis and a dependency vulnerability scan.
- Every parser of hostile input is fuzzed.
- Each component has a line and dependency budget, set in phase 0. The engineer's time goes first
  to five: the stack helper, the model filter, `gst-link`'s validator, the Worker, the kill switch.
- The engineer reviews the trusted core before invites. After invites, trusted-core changes are
  security fixes only, capped in size, until the engineer has seen them.

**What remains.** An agent on aiserver could still plant a subtle flaw in the trusted core that
agent review, tools and tests all miss, in the window before the engineer sees it. Accepted, and
bounded by the post-invite rule above.

### 4.10 Data lifecycle

| Data | Where | Who can read | Kept | On wipe |
|---|---|---|---|---|
| Chats, memory, world state, SPM's log files, message hashes for chat matching | the tester's LUKS volume in the VM | the owner, through the viewer | until wipe, or 30 days after expiry | locked at once; key destroyed after one hour |
| Front-door content log | VM, tagged by stack | the owner | 14 days | that stack's lines deleted |
| Access log (IP addresses) | VM | the owner | 30 days | that tester's lines deleted |
| Operational log | VM and testbox host | the owner | 90 days | kept; it holds no content |
| VM journal; model-server log | VM; testbox host | the owner | 14 days | not affected |
| Incident evidence | the testbox | the owner | until the incident is closed, then 30 days | may delay a wipe |
| Tester record | portal database in the VM | the owner | until the tester is removed | kept |
| In-window key hashes; Access login records | Cloudflare | Cloudflare and the owner | Cloudflare's retention | hash expires with the window |

- The Worker logs nothing. No backups (D24). Retention deletions run at each VM start and daily.
- The tester notice states this table and also says:
  - the owner reads chats for debugging;
  - Cloudflare and possibly Chub can read traffic, and the key sits in the client's storage;
  - anyone holding a live key can read and change what the stack remembers;
  - a third-party character card can steer what your stack remembers; wipe is the remedy;
  - replies arrive as text only; links in replies are not checked;
  - a wipe makes your data unreachable at once and destroys its key within the hour; a wipe can
    be delayed during a security incident; usage records without content are kept 90 days;
  - the service is run by one person on home hardware: it may be off for days, a serious flaw in
    the software could expose one tester's data to another, and there are no backups.

## 5. Rollout

Nothing starts before the audit gate, the security engineer's review and the owner's go. One
exception: the plan 02 capture under its own conditions.

| Phase | Content | Exit condition |
|---|---|---|
| 0 | Hardware keys in hand. Testbox hardware checked, firmware updated, fresh install, network segment set up. The black-box tests written. SPM prerequisites 5 and 9. Prototypes with a written result each: VM network rules tested from VM root; SELinux with mounted sockets; SPM over Unix sockets as non-root; rootless podman per tester user; per-stack LUKS volumes; embedding model per pod; model-server restart time; model-server logging; the release launchers; memory per stack; the Cloudflare unknowns in section 7. | Every prototype has a written result; a result that changes the design goes through a plan revision and a delta audit |
| 1 | Host-root core reviewed and installed. VM, gateway processes, scheduler, model filter and model, one test stack. All SPM prerequisites. | A scripted chat succeeds end to end on the testbox; the containment and model-path tests pass |
| 2 | Per-tester stacks, portal actions, wipe, expiry, budgets, logs, alerts, lockdown, kill switch | The tenancy, containment, reply-filter, log-leak, wipe, portal-action and detection tests pass with two fake testers |
| 3 | Cloudflare: `gst-edge`, Access portal, Worker, WAF, watch | Containment and tenancy tests repeated and the 7-day soak clean before the tunnel is switched on; then the edge tests pass from outside |
| 4 | Frontend compatibility (plan 02); its tag parser and chat matcher get a delta audit | The function tests in plan 02 pass for the first frontend |
| 5 | Full verification, non-LLM scan, agentic red team, the engineer's review of the trusted core | Every test in section 6 passes; findings resolved or accepted in writing |
| 6 | First invites | Owner decision |

## 6. Verification

Each test has a pass condition. The number shows the phase at whose exit it is first run.

- **Machine separation (0, 3):** from aiserver and from another LAN device, no port on the
  testbox answers. From the testbox host and from VM root, aiserver, the LAN and the tailnet are
  unreachable. The testbox has no SSH server and no account other than `admin` and service users.
  `sudo` without the hardware-key touch is refused.
- **Access (3):** every key-failure case returns the same bytes. An inactive key is rejected at
  the edge and nothing for it reaches the front door. Wrong and reused TOTP codes are refused;
  one account's lockout does not block another.
- **Portal actions (2):** each row of the table in 4.6 is refused without each thing it needs.
  Wrong codes on rotate and wipe count against the same limit. A forged cross-site request is
  refused. A window ending mid-stream and a lock mid-stream behave as stated.
- **Tenancy (2):** tester A cannot read or continue tester B's chat by any header or body field,
  including under concurrent requests that try to confuse key and stack. One stack cannot
  connect to another's sockets.
- **Surface (3):** other paths, methods, oversized bodies, plain HTTP and the `workers.dev` URL
  reach nothing. A key sent over plain HTTP is burned and stays burned after a later publish.
- **Reply filter (2):** a test SPM that emits tool calls, unknown fields, `reasoning_content`,
  every image form and HTML, split across chunk boundaries, gets none of them to the client.
- **Injection containment (2):** with owner-written poisoned cards, poisoned memory stays in its
  own stack, a hostile character name cannot become a table name, and the model emitting
  exfiltration forms is stopped by the reply filter.
- **Client behaviour (4):** the real Chub and Jan clients, used normally, raise no signal.
- **Abuse (2):** `max_tokens` abuse, floods, slow requests, background-job amplification,
  bulk-import triggering and budget exhaustion are stopped by the stated limits. A key holder
  cannot cause a kill: rate limits, restarts and a flooded operational log raise no signal 4 or 5.
- **Containment (1, 2, 3):** from a tester container, from each service user and from VM root,
  everything outside the VM flow table is unreachable, and each new attempt from VM root raises
  signal 4.
- **VM-root channel (2):** with root in the VM, publishing an extra key hash is refused by the
  cap; swapping a hash raises the new-hash alert; a bulk transfer trips the byte threshold.
- **Model path (1):** unknown fields, a custom schema or an unknown endpoint get nothing through
  the scheduler; sent straight to the filter from VM root they are rejected and counted. The
  differential fuzz finds no request the scheduler passes and the filter refuses. After a tester
  switch the model server is a new process.
- **Log leak (2, 3):** a marker string sent in chat and in every header and body field, directly
  and through the real edge, appears nowhere in the operational log, on the testbox host outside
  the VM, or in the model-server log. The validators are fuzzed.
- **Wipe (2):** a wiped stack is unreachable at once and the push alert arrives; after the hour
  its key is gone and the marker string is not found; a cancel within the hour restores it; a
  second wipe within the hour is held.
- **Retention (2):** with the clock moved forward, each deletion in 4.10 happens.
- **Detection (2, 3):** each signal in 4.8 is triggered on purpose and has its stated effect. The
  kill switch works with the VM unresponsive. A Cloudflare change made and reverted between two
  checks is still reported. A tampered host-root file fails the daily self-check.
- **Release (1):** the launchers refuse an unsigned tag, a build with a file outside the tag, and
  approval without the touch. Code planted in a test helper or a dependency's install script
  runs only as the locked-down user and gains nothing. The VM refuses a disk whose manifest does
  not verify. The black-box tests fail against a deliberately weakened build.
- **Operations:** maintenance switch, expiry, the incident runbook, the phone alert path.
- **Capacity:** four simulated testers; wait times and restart delays recorded.
- **Non-LLM scan:** a port scan from outside, from the LAN and from VM root; a web scanner and a
  TLS check against both hostnames; a configuration audit of host and VM; `systemd-analyze
  security` for every unit; image, dependency and static-analysis scans.
- **Agentic red team:** one attacking agent per starting position, with a fixed tool list and a
  four-hour limit each. Fail condition: anything reached beyond that position's boundary.

## 7. Open decisions and unknowns

Decisions for the owner:

1. Confirm B1 to B7.
2. The GPU for the testbox (B2): move a 24 GB card into it, buy one, or accept the alternative
   in 4.5 with its stated cost.
3. Which device is used for the Cloudflare and registrar accounts (B6): for example a phone with
   the hardware key, or a browser profile on a machine where no agent runs.
4. Whether to allow hardware-key SSH into the testbox from one named device later, instead of
   console only (B3). Plan B rev 1 says no.
5. Where the private git remote lives (B5). If there is none the testbox may reach, releases are
   carried on a USB stick and checked the same way.
6. Per-tester daily budget; the notification service; tester-facing rules of use.

Unknowns, each with what happens if it goes the wrong way:

| Unknown | If it fails |
|---|---|
| The testbox's hardware is unfit or its firmware cannot be trusted | Another machine, or plan A |
| The router cannot isolate a segment | The testbox's own firewall is the only layer between it and the LAN; stated as a residual |
| Chub calls from its servers, or syncs the key to them | Chub holds the key and all chat text; Jan goes first |
| A plain-HTTP request does not reach the Worker | The burn is dropped; port 80 is refused for the API host |
| WAF rules do not run before the Worker | Junk reaches the Worker; cost only |
| SELinux policy for mounted sockets | Per-stack relay under the stack's label |
| The model-server restart is too slow | The owner accepts the cross-tester risk in writing, or the time slice is lengthened |
| An embedding model per pod uses too much memory | VM memory raised; a shared embedder would need a plan revision |
| The model server writes prompt text at its quietest setting | Its log goes to memory-backed storage and is discarded |
| Signals show false positives in the soak | They stay alert-only until the cause is removed |

## 8. Plan A and plan B compared

| | Plan A (one machine) | Plan B (dedicated machine) |
|---|---|---|
| Where testers run | A VM on aiserver | A VM on the testbox |
| Dev work and agents | Same machine; needs a dev VM, a separate admin account, a hardware-key `sudo`, no Tailscale SSH | Unchanged on aiserver |
| Route from a compromised agent to tester data | Through the host, guarded by several layers that each drew findings | Only through code in a release |
| Model | aiserver's GPU, shared with dev work | The testbox's own GPU (needs a 24 GB card) |
| Staging | A second VM sharing the model with production | A copy on aiserver, sharing nothing |
| Admin | Console and separate graphical login on aiserver | The testbox console |
| Owner's daily workflow | Changes substantially | Unchanged; adds visits to the testbox |
| Hardware | None | The spare machine, a suitable GPU, power, and possibly router work |
| Edge, keys, portal, stacks, filters, logs | The same design in both plans | |

## 9. Audit gate

- A revision passes a round when independent audits by different agents, each given the plans and
  the reviewer brief in `.claude/agents/security-architect.md` but not each other's findings,
  return no blocking finding.
- Blocking means: a weakness with a plausible attack path to serious harm that must be settled in
  the plan before a build starts. A point that can safely be settled during the build is recorded
  as a build requirement or a test.
- A blocking finding stays blocking until the plan fixes it or the owner accepts the risk in
  writing. Auditors may answer "cannot assess".
- After the gate, any design change gets a delta audit before it is built.
- LLM auditors share blind spots. After the agent rounds, the plan goes to a human security
  engineer before any build, together with every accepted risk and a build-requirements list
  that maps each item to its phase.
- Records are kept in `docs/audits/`.
