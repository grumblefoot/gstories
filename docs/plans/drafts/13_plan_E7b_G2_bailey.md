# Plan E7b, step G2: the bailey, one set of containers per user

DRAFT 0.5, 2026-12-30 (0.5: three changes from `castle/bailey/BUILD_SPEC.md` 0.6, which passed five Claude rounds with no blockers: a fifth container, `bailey-relay`; a second network wall, `IPAddressAllow=localhost` plus `IPAddressDeny=any`; `CPUQuota=200%` and `TasksMax=1152`. Where this plan and the build spec differ, the build spec's reviewed detail wins). Planning only: nothing is built. It turns plan E7b's section 3.3 and step G2
(`08_plan_E7b_home_gate_v1.0.md`) into a buildable plan, and follows:
- the castle model (`castle_layers.md`): the bailey layer, kinds of user, build order;
- S10 (instance lifecycle, alpha subset).

G2 comes after G1 (`12_plan_E7b_G1_deploy.md`).

0.2 takes the owner's answers to 0.1 (section 7). **One account per user**, not two: content is
curated, so SillyTavern never renders a stranger's card.

0.3 answers Gemini's round 1 (`docs/audits/g2_bailey_0.2_review_gemini.md`, Not ready, findings 1–6;
map in section 9). The changes:
- only SillyTavern and the proxy share a pod;
- the engine and Postgres run outside it, with no network at all;
- `pasta` forwards exactly the keep's two ports;
- users are added to the outbound rules through an nft set, without a reload;
- each instance refuses to start unless its user is in that set.

0.4 applies round 2 (`g2_bailey_0.3_review_gemini.md`, LGTM with changes):
- counters sit on the rules, not on the set;
- `front` reaches users' ports through a port set;
- the start check runs as root, and `inst delete` removes it;
- shared socket folders use `:z`.

## 1. Goal and scope

**Hosted SillyTavern is a trial** (owner, 2026-12-30). A user can try SPM on our server through their
own SillyTavern. For more than that, they move to their own device and use their SPM key (G3).
SillyTavern is a privileged service; basic users get an SPM key only (`castle_layers.md`, section 3).

**G2 delivers the owner's own instance:** SillyTavern, SPM (proxy and engine) and Postgres, as
rootless containers under the owner's own account (SillyTavern and the proxy in one pod; section 3), reached through Gatehouse's `front` on port 8444. A
**second instance** for a test user then proves that two users can't reach each other.

**Not in G2:**

| Item | Where |
|---|---|
| SPM keys on 8445 | G3 |
| Moving the household off port 8000 | G4 |
| Fair sharing of the model | The forebuilding, S12 |
| Idle stop and wake (S10-R8) | Later |
| Self-service create or delete | S10 full, later |
| Basic users' instances (SPM only, no SillyTavern) | Proven by G2's design, created from G3 on |

**Done when** (E7b G2, adjusted for one account):
- the owner chats end to end in their own SillyTavern through 8444;
- user B can't reach user A's instance by any port, header or cookie;
- **from inside the SillyTavern container:**
  - its own proxy and the keep's two ports answer, and the keep refuses it (no key);
  - the engine's and Postgres's sockets aren't there;
  - the keep's key files aren't there;
  - nothing else answers, including other users' ports, `front`'s ports, the LAN and the tailnet;
- **from inside the proxy container:** only the keep's two ports and its own engine and Postgres
  sockets answer;
- `inst` refuses unknown commands, malformed ids and a second instance per user (S10-C1, C2). After
  `inst delete`, nothing of the instance remains: account, volumes, secrets, set entry, table row,
  `front` upstream (S10-C5, alpha);
- no user can add content: uploading, importing, creating or editing a character, world, background
  or avatar fails, both at `front` (the allowlist) and in the container (read-only mounts);
- a SillyTavern page can't trigger a key action or a sign-in.

## 2. Content is curated (owner, 2026-12-30)

New cards, worlds and other content come in **only by request**. They are audited on aiserver by
Royalty, then copied in by the owner's reviewed script. That script is 7a's `st_add_content.sh`,
adapted to write into the **one curated library**: no content is read, the file is renamed to its
hash, and symlinks are refused. The library is a root-owned folder that every instance mounts read-only.
Per-user subsets can come later if wanted. **Users can't upload, import or create content**, not even
locally in their own SillyTavern.

Two locks, as in 7a today:
1. **`front`'s 8444 allowlist** carries 7a's list (`amdserver/e7/stfront_allowlist.json`): only read
   routes for content (`/api/characters/all`, `get`, `chats`, `/api/worldinfo/list`, `get`, and the
   avatar, background and asset reads). Nothing creates, imports, uploads, edits or deletes content.
   SillyTavern's own account routes come off the list as well (E7b 3.3).
2. **The container's content folders are mounted read-only** (7a P4 layer 2 becomes a mount). A
   route that slips through the allowlist still can't write.
   - The folder is pre-labelled on the host (`container_ro_file_t`) and mounted `:ro` without `:z` or
     `:Z`. A shared root-owned folder can't be relabelled by a user account. The same applies to the
     shared image store.
   - **Re-audited for 1.20.2 (step B0):** the allowlist and 7a's 23 read-only and 7 writable folders
     were checked on 1.20.1. B0 compares 1.20.2's routes and `USER_DIRECTORY_TEMPLATE` against them,
     and confirms that `_uploads` and `extensions/` stay read-only.

Chats and the user's own settings stay writable: they are the user's data.

## 3. Shape of one user's instance

```
                ┌──────────────────── account bu-<id> (rootless podman) ─────────────────────┐
                │  pod (network: pasta, forwards only host 8081/8082)                         │
front :8444 ───▶│  127.0.0.1:<p_st> ─▶ [SillyTavern] ─http, pod-local─▶ [SPM proxy]           │
front :8445 ───▶│  127.0.0.1:<p_sp> ─────────────────────────────────▶ [SPM proxy]           │
   (G3)         │                                                         │ unix (socket dirs)│
                │  outside the pod, Network=none:              [engine] ──┴── [Postgres]      │
                └──────────────────────────────────┬──────────────────────────────────────────┘
                                                   │ model calls (only the proxy holds the keys)
                                                   ▼
                                     keep: 127.0.0.1:8081 chat, :8082 embeddings
```

- **A fifth container, `bailey-relay` (0.5).** SPM `v0.6.0`'s tester profile serves the proxy on a Unix
  socket only, so a small relay (standard-library Python, no secrets, no traffic logs) inside the pod
  forwards SillyTavern's pod-local TCP `127.0.0.1:5050` to that socket. Port 5050 is not published to
  the host, and SPM stays unmodified. The diagram above shows the proxy's TCP side; read it as the relay.
- **One account per user** (owner, 2026-12-30). SillyTavern talks to its own SPM proxy inside a pod
  the two share. That traffic never reaches the host, and `front` needs no new route. If one is wanted
  later, Gatehouse can add it (owner).
- **Only SillyTavern and the proxy share the pod.** Pod members share a network namespace, so the
  engine and Postgres run as separate containers **outside the pod**, with `Network=none`. They share
  only Unix-socket folders with the proxy, as SPM's tester stack does. SillyTavern's container doesn't
  mount those folders.
- **The pod's network is `pasta` with explicit forwards.** Inside the pod, `127.0.0.1` is the pod's own
  loopback, so the pod is started with `pasta` forwarding only host loopback ports 8081 and 8082 (for
  example `Network=pasta:-T,8081,-T,8082` in Quadlet, which splits its options on commas). The builder fixes the exact options, and B1 verifies them.
- **SPM keeps its own hardening** (`config/quadlet/gst-tester-*.container`, plan C's tester stack):
  - the engine and Postgres talk over Unix sockets;
  - `SPM_PROFILE=tester`, so the proxy mounts no `/admin`, `/v1/memories` or `/v1/imports` routes;
  - read-only root filesystems, `DropCapability=ALL`, `NoNewPrivileges`, process caps;
  - Podman secrets with mode 0400.
- **The wall inside the account is the keep's keys.** SillyTavern and the proxy share the pod's
  network, and the host's outbound rules see one account. So the rules can't tell them apart, and both
  can reach 8081 and 8082. The keep has **two** API keys, chat (`BACKEND_API_KEY_FILE`) and embeddings
  (`EMBEDDING_API_KEY_FILE`). Only the proxy container gets them, as Podman secrets with mode 0400.
  SillyTavern's container has neither, so the keep refuses it. A user who points their SillyTavern
  somewhere else reaches nothing: the account's only destinations are the keep's two ports.
- **SillyTavern** runs with its own user accounts off. `front` decides whose instance a request
  reaches. Its API address is set to the pod-local proxy. A user can change it, but nothing else
  answers.
- **Images** are built on aiserver, because AMDServer downloads nothing (E-D8):
  - SillyTavern 1.20.2 with the SPM-Chat-ID extension;
  - SPM from `config/Containerfile`;
  - `pgvector:pg16`, pinned by digest.

  Each is copied as an OCI archive with its SHA-256 recorded, and loaded once into a **root-owned,
  read-only image store** that every per-user account reads (Podman's `additionalimagestores`). Images
  are shared; data is not.
- **Data** lives under the user's account home, in Podman volumes, SELinux-labelled. Nothing is shared
  between users.
- **Limits** (owner, approved): 2 GB of memory per container to start, SPM's own value. The real caps
  are set from B3's long-chat measurement.

## 4. The network walls (AMDServer's outbound table, per account)

| Account | May reach | Nothing else |
|---|---|---|
| every `bu-<id>` (one nft set) | 127.0.0.1:8081 and :8082 (the keep; keys held by the proxy only) | Other loopback ports, including other users' and `front`'s; the LAN; the tailnet; the internet |
| `gh-front` | 127.0.0.1 on the ports in the `front_ports` set: each user's `p_st` (G2), then `p_sp` (G3) | As in G1 |

- **Two nft sets, so no reload.** B1's one full reload adds to `egress.nft`, in rule 2 and before the
  machine-wide loopback rule:
  - **`bailey_uids`** (`type uid`, **no** counter on the set: a set's per-element counter would also
    count allowed packets). Its two rules:
    - members may reach 127.0.0.1:8081 and :8082;
    - `meta skuid @bailey_uids counter drop`: every other packet from a member is dropped, and the
      rule's own counter is the `drop_service` count for the bailey.

    Per-user drop counts are optional. One way: a separate dynamic set with counters, updated only in
    the drop rule. The builder may add it.
  - **`front_ports`** (`type inet_service`). Its rule lets `gh-front` reach 127.0.0.1 on those ports,
    above G1's `gh-front` drop. `inst create` adds the user's `p_st` (and `p_sp` from G3); `delete`
    removes them.

  `inst create` and `delete` add or remove an element with `nft add element` / `nft delete element`.
  That is not a reload, so nothing restarts: not the stack, Gatehouse or other instances. The set's
  contents (both sets) are also written to a root-owned include file (`egress.bailey.nft`) as
  `add element` lines, so a later full reload keeps them and an empty file is still valid. Only B1's
  first change to the table, adding the sets and their rules, is a full reload.
  It runs the G1 way (`nft -c`, dead-man's switch), then restarts everything that depends on
  `egress-rules` by then: the v0.1 stack, `tailscaled`, Gatehouse (`front` restarting signs everyone
  out) and any instances.
- **Each instance fails closed** (review finding 1, again). A system drop-in on the account's
  `user@<uid>.service`:
  - carries `Requires=` and `After=egress-rules.service`;
  - has an `ExecStartPre=+…`: the `+` runs it as root, since `user@.service` otherwise runs as the
    account, which can't list nft rules. It refuses to start unless the uid is in `bailey_uids` and
    the set's drop rule is present.

  An instance whose rules are missing never starts, and so never falls through to the loopback rule.
  A second wall (0.5, review finding 8): the `user@<uid>` drop-in sets `IPAddressAllow=localhost` and
  `IPAddressDeny=any`, which still lets `pasta` reach the keep on loopback. B4 tests it. (0.4 said
  `IPAddressDeny=` didn't fit; the review showed it does, paired with the loopback allow.)
- **Container traffic leaves as the account.** Rootless Podman uses `pasta`, whose sockets belong to
  the account, so `meta skuid` matches. Traffic inside the pod never reaches the host's table.
- **The keep's key is shared** by every user's proxy until the forebuilding exists. Only the
  forebuilding should hold it (`castle_layers.md`, inner gatehouse). Accepted for the alpha.
- **What one account costs** (accepted for the alpha; stated in full):
  - **A SillyTavern container taken over** through a server-side bug, for example by a malicious user
    (S10's attacker A8, who controls their own chats and settings):
    - can talk to its own proxy without `front`'s framing or one-request limit;
    - can reach the keep's TCP ports with no key: the unauthenticated `/health`, the HTTP parser, the
      connection slots. It can't run the model;
    - its own user's data is reachable through the proxy's tester routes, and that data is the same
      user's;
    - it doesn't reach another user.
  - **A container escape into `bu-<id>`** reaches that account's Podman secrets (**the keep's shared
    keys**, the same for every user until the forebuilding) and the engine and Postgres sockets.
    Mitigated by the containers' hardening (read-only roots, no capabilities, `NoNewPrivileges`,
    SELinux `container_t`). The keys move behind the forebuilding later.

  Accepted because content is curated (section 2) and only whitelisted people get an instance.
- **The watcher cell** gets the per-user accounts:
  - their drops go to `drop_service` (contained in place, seed 2d);
  - their writable places go to bucket S (E8 H2, "later each Bailey user").

## 5. `inst`: the lifecycle script (alpha subset of S10)

A root script on AMDServer, run by the owner or by the royal chat on the owner's go, in a window. The
website can't call it (E7b 3.3).

**Commands:** `create <user id>`, `start <user id>`, `stop <user id>`, `delete <user id>`,
`status`, `check <user id>`.

**Rules** (S10-R1–R4, R6, R10, alpha subset). Left out in the alpha, and stated:
- no storage encryption key per instance (S11-R7);
- no user's proof on create or delete, because `inst` is the owner's tool, never the portal's.

The rules:
- fixed commands, and well-formed ids only (`^u_[a-z0-9]{8}$`, Gatehouse's format; the account is
  `bu-` plus the 8 characters);
- idempotent; one instance per user; a cap on the total;
- `create` makes fresh secrets (Postgres, SPM) and empty data; the curated content mount is shared
  read-only;
- `delete` stops everything and removes:
  - the account, volumes and secrets;
  - both sets' elements and the include lines;
  - the `user@<uid>.service.d/` drop-in, followed by `systemctl daemon-reload`;
  - the instance table row and `front`'s upstream;
- every event is logged as fixed words.

**What `create` does:**
- makes the account, with subuid and subgid ranges and linger;
- writes the pod's Quadlet units from reviewed templates;
- picks the two ports from fixed ranges (owner, approved): 18001–18099 for SillyTavern and
  19001–19099 for SPM;
- records them in a root-owned instance table that `front`'s upstream config is generated from;
- adds the uid to `bailey_uids` (section 4), then starts the instance;
- regenerates `front.json`'s upstreams and restarts `gatehouse-front`. A restart signs everyone out,
  which is accepted in the alpha. A reload of the upstreams without a restart can be asked of the
  Gatehouse chat later;
- **basic users (from G3):** `create --spm-only <user id>`, with no SillyTavern container and no
  `p_st`. It is designed in B1 and used from G3.

## 6. Increments (each reviewed, built on the owner's go)

| # | Increment | Where |
|---|---|---|
| B0 | Images built and pinned on aiserver (OCI archives, SHA-256, versions); the 1.20.2 re-audit of routes and folders (section 2); the root-owned read-only image store and curated library on AMDServer, pre-labelled | aiserver, then AMDServer |
| B1 | The `bailey_uids` set and its rules: **one** full reload, the G1 way, in a quiet window, restarting everything listed in section 4. Then `inst` plus the Quadlet templates, the `user@` fail-closed drop-in, and the owner's instance created. The `pasta` forwards verified | AMDServer |
| B2 | `front`'s 8444 route: upstream config from the instance table; the allowlist (section 2) without the account routes; the 8444 port on the tailnet (**owner's OK**). The content intake script adapted to the one curated library | AMDServer |
| B3 | The owner chats end to end. Memory measured over a long chat, then the caps set. Page-load speed measured through `front` (E7b section 5) | AMDServer |
| B4 | The second instance (test user B, one of the owner's Google accounts; owner, approved) and section 1's checks: per account, from inside the SillyTavern and proxy containers separately, `inst`'s refusals and delete, and end to end through Gatehouse | AMDServer |
| B5 | Records: `amdserver/AGENT.md` and its live copy; an expression record. The watcher cell told about the new paths: the set and the include file in bucket P, `bu-*` writable places in bucket S, the set's per-element counters as `drop_service` | repo, cells |

**Rollback:** `inst delete <id>` for a test instance, or `inst stop` for the owner's. Then the
account's rule lines are removed. Port 8000 and the v0.1 stack are untouched throughout. G4 is where
they retire.

## 7. Owner's decisions (2026-12-30)

| # | Question | Decision |
|---|---|---|
| Q1 | How SillyTavern reaches its own SPM | Inside the user's own isolated account, in one pod. Gatehouse can add a route later if one is needed |
| — | Two accounts per user (0.1) | **Rejected.** Content is curated and users can't add cards, so SillyTavern doesn't render strangers' cards. One account per user |
| Q2 | Limits | 2 GB per container to start, then from B3's measurement |
| Q3 | Ports | 18001–18099 SillyTavern, 19001–19099 SPM |
| Q4 | Test user B | One of the owner's own Google accounts. Review finding 5 still holds: it is the owner |
| Q5 | Who builds | Claude plans and reviews; Antigravity builds. They hand off through one shared doc: `castle/bailey/HANDOFF.md` |
| Q6 | Reply length for trial users (2026-12-30) | `SPM_MAX_TOKENS_CAP=1024` (live allows 4096): trial users share the GPUs with the household |
| Q7 | How many instances (2026-12-30) | `MAX_INSTANCES=4` to start: 64 GB of RAM, each user capped at 8 GB; raised after real use is measured |

## 8. Open for the build chat's spec

- The SillyTavern image: base (Fedora minimal with `nodejs26`, as on the box today, or a pinned Node
  image), its user, a read-only root, and where its config, data and the read-only content mount go.
- Which of SillyTavern's data folders are content (read-only, curated) and which are the user's
  (chats, settings: writable). 7a's 23 read-only and 7 writable folders are the starting list.
- Postgres initialisation and the SPM schema in a fresh instance, as plan C's tester stack does.
- The keep's **two** keys (chat and embeddings) delivered to the proxy container only, as Podman
  secrets (0400), never in the environment or git.
- The tester profile's inputs, from SPM's `gst-tester-spm.container`: `SPM_PROFILE=tester`,
  `SPM_DEFAULT_MODEL`, `SPM_MAX_TOKENS_CAP`, `SPM_EVENT_HASH_SALT` (per instance),
  `SPM_ADMIN_PASSWORD_FILE` and the other settings that unit sets.
- The exact `pasta` options, and a test that the pod reaches only host 8081 and 8082.
- SELinux labels:
  - `:Z` only for a volume one container uses alone;
  - `:z` for the Unix-socket folders the proxy, engine and Postgres share, as SPM's Quadlets do;
  - the curated library and the image store pre-labelled on the host and mounted `:ro`.

  And `systemd --user` units under
  linger.
- The instance table's format, and generating `front.json`'s upstreams from it.

## 9. Round 1 map (Gemini, Not ready)

| # | Finding | Where answered |
|---|---|---|
| 1 | Postgres can't be `Network=none` inside a pod; the pod can't reach host loopback without `pasta` forwards (blocking) | Section 3: only SillyTavern and the proxy in the pod; engine and Postgres outside with `Network=none`; `pasta` forwards 8081/8082 only; section 8 |
| 2 | No fail-closed guard against the loopback rule (blocking) | Section 4: the `user@<uid>` drop-in (`Requires=`, an `ExecStartPre=` set check); the nft set |
| 3 | The cost of one account understated; checks lumped | Section 4 (stated in full); section 1 (checks split per container) |
| 4 | Two keep keys; tester-profile settings | Sections 3 and 8 |
| 5 | The content mount model; SELinux on shared mounts; the 1.20.2 audit | Section 2 (one curated library, pre-labelled, `:ro`; the re-audit), B0 |
| 6 | S10 alpha omissions; `inst delete` cleanup; the restart scope of reloads; records, watcher, page loads, SPM-only mode | Section 5; section 4 (the nft set, so `inst` never reloads); B1, B3, B5 |

**Round 2** (Gemini, LGTM with changes): round 1's 1, 3, 4, 5 and 6 resolved, 2 partly.

| # | Finding | Where answered |
|---|---|---|
| 1 | A per-element counter on the set counts allowed traffic; an empty include file (blocking) | Section 4: counters on the rules, none on the set; the include file as `add element` lines |
| 2 | No rule lets `gh-front` reach users' ports (blocking) | Section 4: the `front_ports` set, maintained by `inst` |
| 3 | The start check needs root; `inst delete` must remove the drop-in (blocking) | Section 4 (`ExecStartPre=+`), section 5 |
| 4 | `:z` for shared sockets; `pasta`'s comma syntax; wording | Sections 1, 3, 6 and 8 |

