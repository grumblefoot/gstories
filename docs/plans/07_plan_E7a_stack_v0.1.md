# Plan E, step 7a: internal SPM testing moves to AMDServer, stack v0.1 (rev 4.9, 2026-12-20)

Status: **two D6 reviews complete. The owner hands the build to antigravity (Gemini) as builder, with this repo's Claude chat as the elephant, 2026-12-20.** Build brief: `docs/plans/07_plan_E7a_build_brief.md`. Rev 4.3 (2026-12-20): Gemini's spec edits from rev 4.2 got their own D6 review (Claude); its fixes are in the specs and here: GPU devices are open to every account, so each unit's device rules decide; `stfront` matches raw paths exactly and forwards what it matched; key delivery; the embedding check; SPM's secret-file mode as a deviation. Rev 4.4 (2026-12-20): that review's round 2 (front filter rules that SillyTavern can live with; no device restriction on the Postgres user unit; default zone `drop`), with SillyTavern facts verified from the 1.19.1 source by a Hermes read-only audit and checked by the elephant. Rev 4.5 (2026-12-20): round 3 of that review (GET prefixes listed one by one; the settings write path recorded and checked; re-locking after new accounts; the `Forwarded` header); the owner accepted it without a fourth round. Rev 4.6 (2026-12-20): names the goldfish tools for the reading rule and for version lookups (E-D4, P0, P4, P6). Their Claude review (`docs/audits/goldfish_v0.3_review_claude.md`) found the quarantine reader not ready (F1, F2), so it may be used only once those two are fixed and checked; until then E-D4 works as in rev 4.5. Rev 4.7 (2026-12-20): goldfish v0.3.2 fixes F1 and F2, a Claude re-audit (`docs/audits/goldfish_v0.3.1_review_claude.md`) marks the quarantine reader ready, and the elephant checked the fixes with hostile inputs, so the condition is met. One end-to-end run on a harmless file is still due before the first real use, as is G7 (the web profile doesn't block LAN or tailnet traffic). Rev 4.8 (2026-12-20): the elephant's after-the-fact review of the build (`docs/audits/plan_E7a_build_review_claude.md`) found request smuggling in `stfront` and a command injection in `st_add_content.sh`; P4 now has a framing rule (S3-R20, S3 0.5), a Layer 2 list taken from SillyTavern 1.20.1's folders, symlink rules and new checks. Fix brief: `docs/plans/07_plan_E7a_fix1_brief.md` (fixes verified, `docs/audits/plan_E7a_build_review_claude.md`). Rev 4.9 (2026-12-20): P7 written out with the owner's decisions (old chats stay on aiserver; final dump, then the old SPM leftovers stop; AMDServer backups are follow-up F4), two scripts and a rollback; P7 waits for a household session. Review brief: `docs/audits/plan_E7a_review_brief.md`. Rev 3 had one D6 review (Claude, 2026-12-19, `docs/audits/plan_E7a_review1_claude.md`): passes with changes, one blocking
finding. Rev 4 folds in that finding and the eight others with the owner's answers (section
"Review of rev 3"). Rev 4.1 (owner, 2026-12-19): users can't upload or import into
SillyTavern; new content comes only through aiserver (P4). Rev 4.2 (2026-12-19): folds in the outside D6 review (Gemini, `docs/audits/plan_E7a_review2_gemini.md`: LGTM with changes, zero blocking findings, seven should-fix and one wording item; section "Review 2 of rev 4.1").

## Why

aiserver has carried SPM development and the household's and testers' SPM: run directly on the
machine, not in containers, with full logging. This step moves internal use of SPM (household and
testers) to AMDServer, so that:

1. SPM and its model can be tested on AMDServer and compared with the aiserver results;
2. aiserver is free for other experiments and development;
3. SPM stays up while aiserver reboots or runs other work;
4. a fresh install of SPM is tried as a new user would do it, and every gap in its instructions
   is written down for the standalone SPM release.

**Roles from here (owner, 2026-12-19):** aiserver is the admin and dev machine, which builds,
experiments with and controls AMDServer. AMDServer is the service stack, and the primary place
where internal users test SPM and the server pieces.

## Stack versions (owner, 2026-12-19)

| Version | What it is | Users |
|---|---|---|
| **v0.1 (this step)** | aiserver's stack as it runs today, moved to AMDServer: one shared SillyTavern, one shared SPM, one model across both cards. | Household and invited testers, over the tailnet. |
| v1.0 | The first user gate (S9), a SillyTavern and SPM per user in containers (S1, S10), and the first backend resource gate in front of the model (S12). | The same internal users, signing in at the gate. |
| v2.0 | AMDServer opened to outside testers: rebuilt from the recipe, isolated network, tunnel and allowlist (plan E step 9). | Invited outside testers. |

Each version's use informs the next. v0.1's logs and install notes feed the v1.0 specs.

**AMDServer as a set of cells (owner, 2026-12-20).** AMDServer is planned as a collection of
higher- and lower-order agentic cells. In its current configuration there are four:

| Cell | Specs | In v0.1 |
|---|---|---|
| Gateway | S9 (user access gateway), S3 (key service) | Only an early form: `stfront`, the front filter (P4) |
| SPM | S1 | SPM's proxy, engine and Postgres (P3) |
| Resource manager | S12 (scheduler gate) | Not present: SPM calls the model directly |
| LLM engine | S2 | `llama-server` with the `hauhau` profile (P2) |

The host (S5) is the body they live in. SillyTavern is a test-phase frontend, not one of the
cells. Which cell owns instance lifecycle (S10) is open. Grouping the specs by cell is a
follow-up for the spec set.

## How AMDServer is treated in this phase (owner, 2026-12-19)

AMDServer is an **extension of aiserver's capabilities**, built out a piece at a time by the
owner's agents on aiserver over SSH. It is an immature cell: every piece added here is recorded,
so that the final spec set (`docs/specs/`) is verified by use before the box is rebuilt to stand
alone (step 9a). This step is a **partial expression** of the specs. It is not the live shape;
the section "What this step defers" lists what is left out.

**Two kinds of account on AMDServer:**
- **The admin account** (`amdserveradmin`, with sudo). aiserver controls it over SSH and makes
  every change through it.
- **Service accounts without root, sudo or a login** (`llm`, `spm`, `st`, `stfront`). They hold the running
  services. Someone who breaks in through SillyTavern lands in `st` only: not root, not the admin
  account, and with no way to reach the internet.

**Each link sees only its neighbours:**
- the tailnet reaches the front filter, which passes only chat requests to SillyTavern;
- SillyTavern reaches SPM's API;
- SPM reaches its engine, its database and the model;
- the model reaches nothing.

No link can skip ahead or reach the internals behind its neighbour. SPM shows the frontend only
its API, the input and return points, never its engine, database or admin routes.

## Decisions

| ID | Decision |
|---|---|
| E-D3 (amended 2026-12-19) | Internal use of SPM, by the household and the invited testers (SillyTavern, SPM and the model), moves from aiserver to AMDServer while the box is still on the home LAN. This lowers risk overall: tester data now sits on the box that gets wiped, not on the owner's dev machine. Users are developers, the household and invited testers, who know their data may be deleted, read and used for development. There are no live users, and no new testers are invited in this step. |
| E-D4 (amended 2026-12-19) | Agents keep passwordless `sudo` on AMDServer during the test phase. AMDServer's chats, cards and SPM logs may be read for logging and build improvements, **but only in a session without shell, file-writing or network tools**: a plain chat, or a tool-free Claude session given the text, or through SPM's validating digest. When an agent needs facts from this data, the approved tool is `goldfish-research --profile quarantine` (rev 4.6; `~/Desktop/Playbooks/agent_goldfish_playbook.md`), (findings F1 and F2 of `docs/audits/goldfish_v0.3_review_claude.md` fixed in goldfish v0.3.2 and checked, rev 4.7; first real use after one end-to-end run on a harmless file): a script, not the agent, opens one file from `~/quarantine/amdserver/` and passes it to the local model with no tools and no network; the calling agent gets back only numbers and fixed status words (`--strict-metrics` with a caller-written `--schema`: small schemas of whole numbers, true/false and fixed words, no number lists), never uses `--prose-report` or `--allow-external-target`, and treats key names as data. Prose summaries (`--prose-report`) go to `~/quarantine/reports/` for the owner alone; no tool-using agent opens them. This is because the reader runs on aiserver, which is not wiped: text from the internet read by a tool-using agent there could act on aiserver and the owner's accounts. Copies of this data onto aiserver go into a quarantine folder (`~/quarantine/amdserver/`) that no tool-using agent opens. Tool-using agents on aiserver may run commands on AMDServer that touch this data (copying, counting, checking sizes and hashes, restarting services) as long as its content doesn't come back into their context. The exception ends at the step 9a wipe, or as soon as anyone outside the household gets access, whichever comes first. On aiserver the AGENTS.md rule applies in full, including to its household SillyTavern and SPM logs. |
| E-D7 (new) | Each piece added to AMDServer is a script in this repo (`amdserver/e7/`) and an entry in `~/AGENT.md`. The scripts are the first draft of the rebuild recipe (E-D5). |
| E-D8 (new, 2026-12-19) | **AMDServer does not reach the internet. Its path for new software, models and content is aiserver.** Things are fetched on aiserver, inspected there (publisher hashes, signatures, a look at what is being installed) and copied to AMDServer over the LAN by SSH. AMDServer downloads nothing itself, including cards: SillyTavern on AMDServer can't fetch from the internet. New content for the shared stack is inspected on aiserver, under the E-D4 reading rule (by the owner, or in a tool-free session), then exported to AMDServer. Interim exceptions: Fedora's signed OS and kernel updates through `dnf`, run by hand from the admin account; Tailscale's own coordination and relay traffic (P5). The follow-up F1 below decides the lasting model. |

## Owner answers (2026-12-19)

- **The model:** HauhauCS Gemma 4 26B, split across both cards, at full context. Other models,
  context sizes and layouts are tried once the service is up (P2).
- **Data:** a fresh start for everyone, testers and household alike. Nothing is copied from
  aiserver. The fresh install also tests SPM's install instructions (P3).
- **The household moves too.** AMDServer becomes the primary SPM for the household and the
  testers. aiserver's SillyTavern and SPM stop serving the tablets at cutover (P7).
- **Access stays as it is now:** the same people, the same tailnet devices, SillyTavern accounts
  without passwords. More layers come with v1.0.
- **Context:** SPM is meant to detect the context the model serves and the context the frontend
  asks for. In v0.1 every layer is simply set by hand and left there (P2).

## Parts

Each part lists what changes and its check. Each part is one script under `amdserver/e7/`, run
over SSH from aiserver.

**SSH from aiserver:**
- port forwards only from aiserver toward AMDServer (`-L`), never `-R`;
- `ForwardAgent no`;
- files move one way, aiserver to AMDServer, except numbers-only results and the quarantine
  copies under E-D4.

### P0. Staging on aiserver (E-D8)

Everything AMDServer needs is fetched and inspected on aiserver, in a staging folder outside the
repo, then copied over by `scp`/`rsync` as `amdserveradmin`:
- **Models:** each file checked against the publisher's SHA-256 (Hugging Face's listing).
  HauhauCS, which E5 downloaded straight onto AMDServer, is re-checked against the publisher's
  hash before use. So is the embedding model, fetched on aiserver.
- **SPM:** a `git archive` of the pinned commit from aiserver's SPM checkout.
- **Python packages:** the interpreter is named: `python3.14`, already on AMDServer. SPM's
  `requirements.txt` says it is tested on 3.13 and 3.14. SPM's `requirements.lock` is built for
  the `python:3.13-slim` container, so it doesn't match. The steps:
  1. A hashed lock for Python 3.14 on Linux x86_64 is built on aiserver from `requirements.txt`,
     with hashes from PyPI's listing, explicitly targeting `--python-version 3.14 --platform manylinux_2_28_x86_64 --only-binary=:all:` (aiserver runs Fedora 44 while AMDServer runs Fedora 45, and SPM uses ABI-specific binary wheels).
  2. The `cp314` wheels are downloaded to match.
  3. They are installed on AMDServer with `pip install --no-index --find-links <wheel_dir> --require-hashes`.

  The mismatch is an install gap (P3) and goes to the SPM repo (follow-up F2).
- **Postgres image:** `podman pull` by digest on aiserver, `podman save --format oci-archive`,
  copy, `podman load`. The image ID is compared on both sides. The unit sets `Pull=never`.
- **SillyTavern:** the release tarball, fetched on aiserver. `npm ci` runs on aiserver in a clean
  folder, with the same Node major version as AMDServer's, and the built tree (with `node_modules/.bin` symlinks preserved) is packed into one archive on aiserver, hashed in `staged_hashes.txt`, copied over and unpacked on AMDServer (never `scp -r`). If a
  dependency needs a native build for Fedora 45, it's recorded as an install gap.
- **The SPM extension for SillyTavern:** copied from the pinned SPM checkout into SillyTavern's
  extensions folder, not installed through SillyTavern's in-app installer (that runs `git clone`
  on the server).
- **Tailscale:** its RPM is downloaded on aiserver from Tailscale's repository and its signature
  checked against Tailscale's published key, then installed on AMDServer from the file.
- **Node.js:** from Fedora through `dnf`, under the interim exception.
- **Finding versions (rev 4.6):** which release is newest and stable, and what its notes say, may
  be looked up with `goldfish-research --profile web` (questions carry no host, project or personal details). Its answer is a lead, not evidence: the
  pinned version, URL and hash in `staged_hashes.txt` come from the publisher's own listing,
  checked by the builder.

Staging files carry no secrets and go nowhere but AMDServer.

**Check:** a hash list (file, size, SHA-256, source URL) in `amdserver/e7/staged_hashes.txt`,
matched on AMDServer after the copy.

### P1. Host preparation

- LLMNR off (port 5355 listens on all interfaces today).
- Cockpit and SSH on the LAN (`FedoraServer` zone) allowed from aiserver's address only, as E-D4 already said. Today the `cockpit` service
  is open to the whole LAN in the `FedoraServer` zone, and `ssh` is open to the whole LAN.
- New firewalld zone `tailnet` for `tailscale0`, allowing only 8000/tcp (SillyTavern). No ssh and
  no cockpit in it.
- **Default zone `drop` (S5-R9, S5-R21).** Bind the LAN interface permanently to `FedoraServer` and
  confirm it with a fresh SSH session. Then set the default zone to `drop`, keeping one session
  open as STOP 2 says. An interface with no zone binding then accepts nothing.
- **Service accounts** `llm`, `spm`, `st` and `stfront` (the front filter, P4):
  - no login shell, not in `wheel`, no sudo;
  - SSH allows only `amdserveradmin` (`AllowUsers`), with `PasswordAuthentication no`, `KbdInteractiveAuthentication no` and `PermitRootLogin no` explicitly set and checked;
  - `spm` gets subuid and subgid ranges and lingering, for rootless podman that starts at boot.
- **Outbound rules per account, by port (the "neighbours only" rule).** IPv4 and IPv6:

  | Account | May connect to | Nothing else, in particular |
  |---|---|---|
  | `stfront` | 127.0.0.1, ports 8001 (SillyTavern) and 5050 (SPM's API, via its local filter port 5051) | everything else |
  | `st` | 127.0.0.1 and ::1, port 5051 (`stfront`'s API-only filter in front of SPM:5050) | SPM's raw 5050 (`/admin`, `/v1/memories/*`, `/v1/imports*`), SPM's engine (4005), Postgres, the model, sshd, Cockpit, the LAN, the tailnet, the internet |
  | `spm` | 127.0.0.1 and ::1, ports 4005 (engine), 5432 (Postgres) and the two model ports | the LAN, the tailnet, the internet |
  | `llm` | no new connections at all | |

  This closes two paths found in SPM's code: SPM's engine on 4005 has unauthenticated
  admin routes (shutdown, rewind, snapshots), and SPM's proxy on 5050 mounts `/admin/*`, `/v1/memories/*`, `/v1/imports*` and `/openapi.json` when `SPM_PROFILE` isn't `tester`. Routing `st` through `127.0.0.1:5051` (which passes only `POST /v1/chat/completions` and `GET /v1/models` to `127.0.0.1:5050`) ensures `st` sees only the two chat API routes (S1-R3). Hardening the engine and non-tester route separation is SPM work (F2).
- **How the rules are loaded, so nothing wipes them:**
  - The rules live in their own table, `table inet egress`. A dedicated unit, `egress-rules.service`,
    loads it from a file that creates, deletes and redefines only that table. It never flushes the
    whole ruleset. Fedora's `nftables.service` stays disabled: its reload and stop run
    `flush ruleset`, which would wipe firewalld's and Tailscale's rules.
  - `ct state established,related accept` comes first, so SillyTavern can answer the tablets and
    SPM's replies flow.
  - Every service unit — **including `user@<spm_uid>.service` via a system drop-in**, so lingered rootless Postgres cannot bypass it — has `Requires=` and `After=egress-rules.service`, so if the rules aren't
    loaded, the services and rootless containers don't start (fail closed, S5-R8).
- **No GPU access for services that don't need it (S5-R6).** The GPU devices are open to every
  account on Fedora. So every unit except `llm-chat@` sets `PrivateDevices=yes`: the embedding
  server, SPM's proxy and engine, SillyTavern and `stfront`. The rootless Postgres container gets
  no `--device` and no `--privileged`, so its `/dev` has no GPU nodes. A private `/dev` on its user
  unit would likely remove `/dev/net/tun`, which rootless networking (pasta, verified as Podman's
  rootless network on AMDServer) needs.

**Check:**
- `ss -tlnp` shows nothing new outside loopback, apart from 8000.
- Run inside each service's unit (as `st`, `stfront`, `spm` and the embedding server), opening
  `/dev/kfd` fails. Run inside `llm-chat@hauhau`, opening it works. This is re-run at STOP 3,
  once the units exist. Inside the Postgres container (`podman exec`), opening `/dev/kfd` fails.
- `firewall-cmd --get-default-zone` is `drop`, and the LAN interface is bound to `FedoraServer`
  permanently. With `tailscale0` unbound (tested in P5), nothing on it answers.
- `firewall-cmd --list-all` per zone matches the lists above (LAN SSH and Cockpit limited to aiserver's IP only), and `sshd -T` confirms password, keyboard-interactive and root logins are off.
- A connection test as each account shows the allowed port open and the refused destinations
  closed: aiserver's LAN address, an internet address, and for `st` ports 5050, 4005, 5432, the model
  ports, 22 and 9090.
- A connection attempt from inside the Postgres container to an internet address and to
  aiserver is refused. This proves the account rules hold for rootless podman's network helper.
- With `egress-rules.service` forced to fail, none of `llm`, `spm`, `user@<spm_uid>.service` (rootless Postgres), `st` or `stfront` starts; restoring `egress-rules.service` lets them start cleanly.
- The `egress` table is still loaded after a reboot and after `firewall-cmd --reload` (and after `systemctl restart tailscaled`, checked once Tailscale is installed in P5).

### P2. The model server and model profiles

- llama.cpp `llama-server` (the E5 ROCm build) and its `libllama`/`libggml*` shared libraries installed to root-owned `/usr/local/` (never executed out of `~amdserveradmin`'s `0700` home folder), running under `llm`.
- **One chat profile active at a time.** Each profile is a systemd unit, `llm-chat@<profile>`, with `DevicePolicy=closed` and `DeviceAllow=` for exactly `/dev/kfd` and the two cards' `/dev/dri/renderD*`. On Fedora these devices are mode 0666, open to every local account (verified 2026-12-20, `environments/amdserver.md`), so group membership is not what grants access, and unit device rules are what keeps other services off the GPUs.
  A switch script stops the current profile and starts the next. Every profile serves on the same
  local port, under the same model name SPM is given, so SPM and SillyTavern need no change when
  the model is swapped.
- **Embeddings run on the CPU:** Qwen3-Embedding-0.6B Q8_0, as on aiserver, in its own unit with `PrivateDevices=yes` (no GPU device access, S2-R9), so
  both cards' VRAM goes to the chat model.
- Both bind to 127.0.0.1, pass `--no-webui` (S2-R2), and require separate API keys (chat and embeddings, S2-R6), delivered with systemd `LoadCredential=` (or a `root`-owned file readable by no other service account, S2-R18) and loaded with `--api-key-file`. Never `--api-key` on the command line.
- `gpu-tune.service` (installed from `amdserver/e6/` to `/etc/systemd/system/` and `/usr/local/sbin/`) runs first, and `llm-chat@<profile>` has `Requires=` and `After=gpu-tune.service` (S2-R19, S5-R18).

**v0.1 profile: `hauhau`.**
- HauhauCS Gemma 4 26B-A4B Uncensored Balanced Q4_K_M, ROCm split over both cards.
- **Full context, set at every layer:**
  - llama-server with `--parallel 1` (one slot, so the context isn't divided), `-fa on`, `--fit off` (so v1.1.1 doesn't silently offload to host RAM), q8_0 KV cache as in
    E5, and the context set to 262,144. E5 loaded every MoE model at 262k, but HauhauCS Q4_K_M at
    262k wasn't measured. If it doesn't fit with no spill to system RAM, use the largest context
    that does, and record it.
  - SPM's context override set to the same number (SPM defaults to 32,768).
  - Each SillyTavern account's context set to match.
- The same settings are used on aiserver for the comparison (P6).
- E5 speeds: 79 tok/s on AMDServer split over two cards; 54 on aiserver.

**Later profiles, one at a time as experiments** (E5 decode speed on AMDServer and aiserver, in
tok/s):
- `wicked`: Wicked Stuff 26B Q5_K_M, 75 and 51.
- `qwen4rp`: Qwen4-35B-A3B RP Q5_K_M with MTP, 76–78 on AMDServer.
- `gembrain`: Gembrain 31B dense with MTP, 29.5 and 15.9.
- Two copies, one per card, for several users at once. That belongs with the backend gate in v1.0.

**Check:**
- `hauhau` starts under `llm` with `gpu-tune.service` active. `/props`, the start-up log and `/sys/bus/pci/devices/0000:{0c,0f}:00.0/mem_info_gtt_used` confirm one slot with the full context and no GTT/host-RAM spill. It answers a test request, and the WebUI route is disabled.
- The switch script stops and starts a profile cleanly (tested by restarting `hauhau`).
- Requests without a key (or with the wrong service's key) to chat and embedding ports are refused, and no key appears in `/proc/<pid>/cmdline`.
- `llm` cannot start any connection: not to the internet, the LAN, the tailnet or loopback.
- The units start at boot with the default profile.

### P3. SPM: a clean install, as a new user would do it

- **Install as a new user would:** from the SPM repo at a pinned commit, following only SPM's own
  `README.md` and install docs. Nothing is taken from aiserver's working setup unless the docs say
  so. The one difference from a new user is the offline install (P0). Where the docs assume
  internet access on the target, that is noted too: it's useful for offline users.
- **Every gap is written down** in `amdserver/e7/spm_install_notes.md`, with the step, what the
  docs said, what was needed and how it was fixed. Gaps include: missing steps, wrong commands,
  defaults that don't work, and settings only aiserver had. The notes go to the SPM repo as specs
  or findings (F2).
- Run directly on the machine, not in containers, under `spm`, as systemd units:
  - proxy on 127.0.0.1:5050;
  - engine on 127.0.0.1:4005;
  - Postgres (pgvector) in rootless podman, a user unit under `spm`, published on 127.0.0.1:5432
    only.

  A user unit and system units can't be ordered with `After=`. So the proxy and engine wait for
  Postgres to accept connections before starting, and restart on failure.
- **Full logging, as on aiserver.** Read only under E-D4's tool-free rule.
- Admin page on, local only. The owner reaches it through an SSH port forward from aiserver.
- **SPM's profile:** not `tester`, because the tester profile refuses to start with the admin
  page on. Without it, SPM only warns about a secret file that others can read, so S1-C11's
  fail-closed part is not met. The build checks every secret file's owner and mode itself, and
  records S1-C11's fail-closed part as a deviation. The fix is an F2 item.
- Outside providers off:
  - the shadow and judge providers (the old LAN box at :1234, which no longer exists);
  - the Chub `soji` provider.

  No outside API key is copied to AMDServer.
- Secrets (database password, admin password, chat model API key, embedding model API key) are made fresh on AMDServer, stored in `root`-owned secret files (or delivered via systemd `LoadCredential=` / Podman secrets / a `0600` `--env-file` for Postgres — never `-e` on a command line). Both `BACKEND_API_KEY_FILE` and `EMBEDDING_API_KEY_FILE` are set explicitly (SPM only sends `BACKEND_API_KEY` to `EMBEDDING_URL` when both share an origin, and `README.md` / `spm init` omit `EMBEDDING_API_KEY_FILE`; recorded in `spm_install_notes.md`). None comes from aiserver; none goes into git.

**Check:**
- A test chat through the proxy with the owner's own test card gets a reply. Memory is written to
  Postgres, **the stored memories from the test turn are embedded** (confirming embeddings didn't fail with 401 and fall back silently to text-only search, S1-C16), and the engine answers.
- After a reboot, everything comes back with no one logged in.
- `spm` reaches only its allowed ports (P1 test), and no secret appears in `ps` / `/proc/<pid>/cmdline`.
- `spm_install_notes.md` exists, even if it says "no gaps".

### P4. SillyTavern for the household and the testers

- SillyTavern, the current release, staged on aiserver (P0), plus the SPM extension copied in.
  Install gaps go in the same notes file.
- Under `st`, as a systemd unit that runs `node server.js` directly with `NODE_ENV=production`.
  The stock `start.sh` runs `npm install` on every start, which would try to reach the internet,
  and sets nothing else that matters (verified in SillyTavern 1.19.1's source, 2026-12-20).
- SillyTavern listens on 127.0.0.1:8001 only. The front filter (below), in its own account
  `stfront`, listens on `127.0.0.1:8000` (for P4's SSH-forward check before Tailscale is installed) and on `<tailnet-ip>:8000` (using `IP_FREEBIND` / `FreeBind=yes` so boot order against `tailscaled` can't fail the bind), and is the only thing the tailnet reaches. SillyTavern's whitelist:
  127.0.0.1 only, since every request now arrives from the filter. The forwarded-address whitelist
  is off (`enableForwardedWhitelist: false`; SillyTavern's shipped config has it on and also
  trusts `X-Real-IP`). `stfront` strips incoming `X-Forwarded-For`, `X-Real-IP` and `Forwarded`,
  so nothing behind it acts on an address a client made up. Every request reaches SillyTavern from
  127.0.0.1, so its address whitelist tells no one apart: account passwords are the only gate
  between users. In v0.1 accounts have none, by the owner's decision (supervised household access,
  as on aiserver today). Passwords, or v1.0's user gate, come before access stops being
  supervised.
- User accounts on: an admin account (the password made fresh) and one account per household
  member and tester, without passwords as now. Each account's context is set (P2).
- Its API connection points at `stfront`'s local SPM filter on `127.0.0.1:5051`, which forwards only `POST /v1/chat/completions` and `GET /v1/models` to SPM on `127.0.0.1:5050` (keeping SPM's `/admin/*`, `/v1/memories/*`, `/v1/imports*` and `/openapi.json` unreachable from `st`).
- **No uploads or imports by users (owner, 2026-12-19).** Users can't add files to SillyTavern on
  AMDServer: no cards, lorebooks, chats, presets, images, backgrounds, sprites, assets or
  extensions, from their devices or from a URL. Typing and pasting text into a chat stays: that
  is the service itself.
  - **New content goes only through aiserver (E-D8).** A user asks; the file is inspected on
    aiserver under the E-D4 reading rule (by the owner, or in a tool-free session; an agent's check
    uses `goldfish-research --profile quarantine`, numbers and status words only, and the owner
    decides); then the admin
    account copies it into that user's SillyTavern data folder on AMDServer and restarts
    SillyTavern if needed. A script, `amdserver/e7/st_add_content.sh <user> <file>`, does the
    copy, sets ownership (`amdserveradmin:st`, read-only to `st`), and logs the file name, size and SHA-256.
  - **Layer 1, a front filter.** A small reverse proxy listens on `127.0.0.1:8000` and `<tailnet-ip>:8000` and
    forwards to SillyTavern on `127.0.0.1:8001` (with response buffering disabled and streaming timeouts sized for long generations). Its matching rules (verified against SillyTavern 1.19.1's routes):
    - **Every non-GET request** matches the raw path exactly against an allowlist of
      `(METHOD, path)` pairs (S3-R13's rule). Any percent-escape, backslash, dot-segment,
      repeated or trailing slash, or case difference gets a generic not-found.
    - **GET requests** are allowed on exact paths plus fixed static prefixes recorded at build
      time. The prefixes are the top-level entries of `public/`, listed one by one (never `/`
      itself), plus the exact root path `/`. The prefixes cover SillyTavern's `public/` tree and the per-user asset routes it needs for chatting
      (for example `/characters/`, `/backgrounds/`, `/User%20Avatars/`, `/thumbnail`). Percent-escapes
      are allowed in GET paths only if they decode to no `/`, `\`, dot-segment, NUL or control
      character. SillyTavern itself requests `/User%20Avatars/...`, and file names may contain
      spaces.
    - **Query strings** are never used for matching and are forwarded unchanged (for example
      `/thumbnail?type=…&file=…`).
    - The path forwarded is always exactly the one matched. It never decodes, lowercases or
      rewrites before forwarding: matching one form and forwarding another is a known bypass.
    - **One unambiguous request per connection (S3-R20, rev 4.8):** no `Transfer-Encoding` at
      all, exactly one digits-only `Content-Length` under a size cap, no duplicate
      `Content-Length`, `Content-Type` or `Host`, no body on GET, no `Expect` header, no control
      characters or malformed header lines, no bytes after the body, no `%25` in GET paths; time limits on head and body, and a connection cap. Without this rule a
      chunked request hid a second request behind the filter's back (review, finding 1).
    It answers only an allowlist of exact `(METHOD, path)` pairs that chatting needs, and refuses everything else, including every upload, JSON/base64 content-write and import
    route and any multipart body. Allowlist, not denylist, so a new import route in a later
    SillyTavern release is refused by default. The allowlist is built at build time from
    SillyTavern's routes and recorded in `amdserver/e7/`.
  - **Layer 2, inside SillyTavern.** After the first start, which seeds each user's default
    content, every folder SillyTavern doesn't need for chatting is owned by `amdserveradmin:st`
    and read-only to `st`. This covers both multipart uploads and the JSON/base64 routes that
    write files. **The read-only list is every folder in the deployed release's
    `USER_DIRECTORY_TEMPLATE` (`src/constants.js`) minus the writable set below** (rev 4.8: a
    hand-typed list had wrong names). Root scripts refuse symlinks, and the data root and user
    roots are `amdserveradmin:st 1770`, so `st` can't move a locked folder aside. Facts verified in
    SillyTavern 1.19.1's source (1.20.1 is deployed; its multer runs for every route and still
    stages in `_uploads`):
    - **Multipart uploads** land first in `<dataRoot>/_uploads` (multer). That folder is
      read-only, so every multipart upload fails.
    - **JSON/base64 writers** and the folders they write:
      - `/api/files/upload` → `user/files`;
      - `/api/images/upload` → `user/images`;
      - world info import and edit → `worlds/`;
      - character create and edit → `characters/`;
      - also groups, quick replies, themes, presets, sprites, backgrounds and avatars.

      All of these folders are read-only.
    - **Writable, because chatting needs them:**
      - `chats/`, `group chats/` and their backups;
      - `settings.json`, `stats.json`, `thumbnails/` (the `GET /thumbnail` route writes its
        cache there);
      - the settings `backups/` made at each start;
      - `content.log`;
      - the data root's `_storage`, `_cache`, `_webpack`, `access.log` and cookie secret
        (`_errors` and `_css` are read at start). The lock skips every `_` entry at the data root
        except `_uploads`, which it locks.

    - **Settings are a write path:** `/api/settings/save` stores the request body as-is (verified,
      `src/endpoints/settings.js:206-209` in 1.19.1). A user can set any field in their own
      `settings.json`, including a backend URL that SillyTavern's server will call. The `st`
      egress rule (P1) is the only layer against that; accepted for v0.1. Settings and chats are
      attacker-written text under E-D4.
    - **Accounts created later:** creating an account seeds its folders too. After any new
      account, re-run the lock script, then check that its folders are read-only to `st`.

    The exact list is confirmed at build (build brief, item 3).
    The household and tester accounts aren't SillyTavern admins, so they can't change server
    settings or install extensions for everyone. In 1.20.1 a non-admin can install an extension
    for their own account (`src/endpoints/extensions.js`); the `st` egress rule (no internet) and
    the read-only `extensions/` folder are the layers against that (rev 4.8).
  - Whatever can't be blocked cleanly at the build (a route chatting really needs that also
    takes a file, or a folder SillyTavern refuses to run without writing) is listed in the install notes and brought to the owner before go.
- Downloads SillyTavern tries at runtime (for example Transformers.js models) fail closed. Each
  one is recorded as an install gap. If one is needed, it's staged on aiserver.
- No LAN zone opening for 8000: only `tailnet` allows it (and `stfront` does not bind the LAN IP).

**Check:**
- From aiserver over the LAN, port 8000 is refused.
- Framing probes on `127.0.0.1:8000` (S3-C14): a hidden request after a chunked body, duplicate
  `Content-Length`/`Content-Type`/`Host`, `Content-Length: +5` or `5_0`, an `Expect` header,
  extra bytes after the body and `%252e%252e` are each refused; an offline test shows the service behind receives no bytes.
- For every user, `sudo -u st test -w` on every folder of the template, the user root,
  `settings.json` and `_uploads` matches the expected read-only or writable state.
- Over SSH forward to `127.0.0.1:8000`, SillyTavern loads through `stfront` and a user account can stream a chat reply through `127.0.0.1:5051` → SPM, with the extension
  active.
- After saving settings that name an outside backend URL (and one on the LAN), a chat turn fails
  and nothing leaves the host (checked at STOP 3).
- Setting a SillyTavern account's API address to `http://127.0.0.1:4005` or `http://127.0.0.1:5050` fails; calling `/admin` or `/v1/memories/stats` through `127.0.0.1:5051` is refused.
- From a tablet (in P5, and over SSH forward to `127.0.0.1:8000` in P4), signed in as a household account, each of these fails (including mixed-case and `%xx`-encoded path variants): importing a card, a
  lorebook and a chat; saving a lorebook or base64 image via JSON; uploading an image, an avatar and a background; importing from a URL.
  Chatting and swiping still work.
- Sending both multipart uploads and JSON/base64 content writes (`/api/worldinfo/edit`, `/api/images/upload`) straight to SillyTavern on `127.0.0.1:8001` (skipping the filter, from the admin
  account) also fails, which proves layer 2.
- A card copied in with `st_add_content.sh` is read-only to `st` and shows up for that user only.

### P5. Tailscale

- Installed from the RPM staged on aiserver (P0). Its auto-update is off. A `tailscaled.service` drop-in (`ExecStartPost=/usr/bin/firewall-cmd --zone=tailnet --change-interface=tailscale0`) re-binds the unmanaged `tailscale0` TUN device into `tailnet` whenever `tailscaled` restarts.
- The tailnet policy (edited by the owner from the phone, as in plan D step 2) adds:
  - a tag `tag:amdserver`, owned by the owner;
  - the phone and both tablets, **named by their device addresses or host aliases**, →
    `tag:amdserver:8000`. Not by user: every device is signed in as the owner, so naming the user
    would also admit aiserver;
  - nothing else to or from the tag. AMDServer starts no connections to tailnet devices;
  - no Tailscale SSH. aiserver gets no tailnet rule to AMDServer (admin stays on LAN SSH in this
    phase).

  Checked in the admin console's rule preview before saving.
- The owner makes a tagged, single-use, short-lived auth key on the phone and types it at
  AMDServer's console (`tailscale up` with that key, plus: no accept-routes, no exit node, no
  Tailscale SSH, no DNS changes). Agents never see the key.

**Check:**
- `tailscale status` on AMDServer shows the tag.
- Both after a reboot and after `systemctl restart tailscaled`, `firewall-cmd --get-zone-of-interface=tailscale0` says `tailnet` and the `egress` nftables table is still loaded. (An unassigned
  interface would fall into the `drop` default zone (P1), breaking port 8000 but exposing nothing.)
- From a tablet, SillyTavern on AMDServer loads.
- From AMDServer, a TCP connection to aiserver's and the phone's tailnet addresses (port 22, and
  8000 on aiserver) fails. Not `tailscale ping`, which ignores the policy.
- Over the tailnet, AMDServer answers only on 8000: a port-scanner app on the phone. Not a
  browser, which refuses port 22 without trying.
- Tailscale's own traffic (coordination server and relays) is the interim exception under E-D8.

### P6. Comparison

- Same model, quant, context and settings on both machines (P2).
- The owner's own test flow and test cards, run against SPM on both machines from aiserver: SPM on
  AMDServer through an SSH port forward, and SPM on aiserver locally.
- Recorded per turn: time to first token, generation speed, SPM's own processing time, GPU power.
- Results in `amdserver/results/E7_spm_compare_<date>.md` (numbers only). Numbers taken from
  AMDServer's SPM logs come from commands that print only numbers, or from
  `goldfish-research --profile quarantine` with `--strict-metrics`; no log line enters an agent's
  context (E-D4).

### P7. Cutover: aiserver becomes the admin and dev machine

**Gate (owner):** the household and testers have used AMDServer for a session without problems.
Not met on 2026-12-20. **Met and run 2026-12-28:** all checks passed (expression record,
`amdserver/e7/expression_record.md`, P7). Owner decisions that day: the laptop gets SSH to aiserver
only (not 22 + 8443), and the old AMD box (now a gaming PC) gets no lab grants. The firewall script
runs as root from the admin account, since the dev user has no sudo.

**Changed 2026-12-28 (owner):** aiserver stays reachable for Personal Agent, on port 8443 only, until
that service moves to AMDServer (`../../../../WifeAI/PersonalAgent/docs/HANDOFF_AMDSERVER.md`). Steps 2, 3 and 5 and the checks
below say so. **State that day (read-only):** the backup and digest cron lines are commented out;
`spm-postgres` is stopped; the `tailnet` zone opens ssh, 8000 and 8443; nothing listens on 8000. The
final dump in step 1 was not checked. The tailnet policy can't be read from here.

**State on 2026-12-20 (elephant, read-only):** on aiserver SillyTavern isn't running (nothing on
8000), SPM's proxy and engine are down, and `lemond.service` is disabled. The `tailnet` zone
still opens ssh **and 8000/tcp**. `spm-postgres` (the household's aiserver SPM database) runs on
loopback, started by hand (`restart=no`, no enabled unit). Three cron jobs: nightly DB backup
(`spm_backup_live.sh`, keeps 14), daily `spm digest`, and logrotate.

**Owner decisions (2026-12-20):**
- the household's old chats and SPM memories **stay on aiserver**: nothing moves, nothing is
  deleted, no agent reads them. The household starts fresh chats on AMDServer;
- aiserver's old SPM leftovers: **one final dump, then stop** (container, nightly backup, digest);
- backups of AMDServer's household data are a **follow-up (F4)**. Until then, new chats and
  memories exist only on AMDServer and end at the 9a wipe; the household knows. **Changed
  2026-12-28 (owner): no backups.** AMDServer's chats and memories are discarded at the rebuild,
  which starts from a fresh state; F4 is dropped.

**Steps (after the gate):**

| # | Who | What |
|---|---|---|
| 1 | elephant | `amdserver/e7/p7_aiserver_retire_spm.sh`: a final manual dump of the aiserver SPM database (`*_p7final.dump`, never pruned, checked with `pg_restore --list`, hashed, never read); stop `spm-postgres`; comment out the nightly backup and digest cron lines (crontab saved first). Logrotate stays. |
| 2 | owner, from the phone | Tailnet policy: the tablets and phone keep `tag:amdserver` `tcp:8000`, and on aiserver reach `tcp:8443` (Personal Agent) and nothing else; the owner's own devices keep SSH to aiserver too. Template below; no device names or addresses go into git. |
| 3 | owner (root) | `konsole --noclose -e bash amdserver/e7/p7_aiserver_firewall.sh`: saves the zone file, removes 8000/tcp from `tailnet`, reloads, and passes only if the zone lists `ssh` and 8443/tcp, nothing else, on `tailscale0`. SillyTavern's own config on aiserver isn't touched (that checkout is off limits); it stays installed for localhost dev use. |
| 4 | owner + elephant | Checks below. |
| 5 | elephant, draft first | PLAYBOOK "Network security": aiserver answers only SSH and Personal Agent (8443) on the tailnet; AMDServer serves 8000 through `stfront` under the `tag:amdserver` grant; out-of-date lines removed (no ACLs; LM Studio on the old AMD box). Committed in the playbooks repo after the owner's go. |
| 6 | elephant | P8 records. |

Policy template (grants syntax; the owner fills in the sources from the console):

```
{"src": ["<tablets and phone>"], "dst": ["tag:amdserver"], "ip": ["tcp:8000"]},
{"src": ["<tablets and phone>"], "dst": ["<aiserver>"], "ip": ["tcp:8443"]},
{"src": ["<owner's own devices>"], "dst": ["<aiserver>"], "ip": ["tcp:22", "tcp:8443"]}
```

and no other grant whose destination is aiserver. Tailscale SSH rules, if used, stay as they are.

**Check:**
- From a tablet, aiserver:8000 no longer loads, and AMDServer:8000 loads and streams a chat.
- From a tablet, Personal Agent on aiserver:8443 still loads.
- aiserver's `tailnet` zone lists only ssh and 8443/tcp (the firewall script's own check).
- The phone's port scan of aiserver shows 8443 only (and SSH, for the owner's devices).
- `spm-postgres` is stopped; `crontab -l` has no active backup or digest line; the final dump
  exists with its hash in the script log.

**Rollback:** `p7_aiserver_firewall.sh --rollback` re-opens 8000; `p7_aiserver_retire_spm.sh
--rollback` restores the crontab and starts `spm-postgres`; the owner restores the policy grant
and starts SillyTavern and SPM on aiserver by hand. Nothing was deleted.

### P8. Records

- `~/AGENT.md` on AMDServer and its mirror get a status entry and a "Services" section:
  - the accounts, ports and units;
  - how to stop the stack;
  - the E-D4 reading rule.
- One expression record (`docs/specs/templates/expression_record.md`) for this partial
  expression: which S1, S2, S4, S5 and S6 requirements it meets, and which it defers.

## Follow-ups (not built in this step)

- **F1. AMDServer's internet access.** The starting position is no internet. Open questions:
  - a host-wide outbound block (today only the service accounts are blocked; the admin account
    can still reach out, and by E-D8 uses that only for `dnf`);
  - fixed carve-outs, such as Fedora's update mirrors and Tailscale;
  - a switch that aiserver can turn on, but AMDServer can't, for routes aiserver has inspected
    and approved, such as the SPM git repo. Then switched off again.

  It needs its own small plan and review.
- **F2. SPM repo hand-off.** Items for the SPM repo, each written as a spec or finding there,
  after the owner's go:
  - auth on the engine (or a Unix socket), so only the proxy can reach it;
  - separating `/admin/*`, `/v1/memories/*` and `/v1/imports*` from the chat API listener when `SPM_PROFILE` isn't `tester`;
  - documenting `EMBEDDING_API_KEY` / `EMBEDDING_API_KEY_FILE` in `README.md` and teaching `spm init` to honour `*_FILE` keys and separate-port embedding keys;
  - an install path for a named Python version that matches the lockfile;
  - Postgres readiness at start-up;
  - a start-up embedding probe that alerts on failure (S1-R19); today embeddings degrade silently;
  - refusing group- or other-readable secret files in every profile, not only `tester` (S1-R14,
    S1-C11);
  - offline install notes;
  - whatever else `spm_install_notes.md` collects.
- **F3. Question for the specs: what kind of interface SPM is.** SPM is an **API**: an
  OpenAI-compatible HTTP API, sitting as middleware between a frontend and a model. It is not an
  MCP server, which offers tools to an agent, and not an agent-to-agent link: SPM doesn't decide
  or act for anyone, it takes a request and returns a reply. The "neighbours only" rule above is
  the S1 requirement "the endpoint is the only door". Worth stating plainly in S1 when v1.0 is
  specced.
- **F4. Dropped (owner, 2026-12-28).** AMDServer's chats and SPM memories are disposable: they are
  discarded at the rebuild, which starts from a fresh state. Kept below as a record only.
  *Original text:* **Backups of AMDServer's household data (owner, 2026-12-20: follow-up).** After P7, the
  household's chats and SPM memories exist only on AMDServer. Candidate: a nightly job copying
  SillyTavern's chat folders and an SPM `pg_dump` to aiserver's `~/quarantine/amdserver/backups/`
  (copied, hashed and rotated; never read, E-D4), plus a restore test.

## What this step defers (by design, until the cell matures)

- The v1.0 shape:
  - the user gate (S9);
  - a SillyTavern and SPM per user (S1-R12, S10);
  - the key service (S3);
  - the backend gate (S12);
  - containers with no network for SPM (S1).
- No-chat-text logging (S1, S2-R14). Full logging is on, on purpose.
- Secure Boot, disk encryption, the hardware-key `sudo` (S5), and tailnet-only admin (S6). All
  come at 9a.
- The isolated network (S4). The box stays on the home LAN.
- A host-wide outbound block (F1).

## Risks accepted in this step

- AMDServer sits on the home LAN with a service reachable from the owner's tablets and phone.
  The exposure is the same as aiserver's today, on a box that holds nothing else of value and
  will be wiped.
- Loopback is shared between accounts. The per-port rules in P1 are the wall between SillyTavern
  and everything except SPM's API; the model's API key is a second layer.
- Agents with passwordless sudo on AMDServer can reach household and tester data. The reading
  rule in E-D4 keeps its content out of tool-using sessions. That rule is a habit and a tripwire,
  not a wall.
- Users can still type or paste text into a chat. That is the service; it is not blockable.

## Review of rev 3 (D6, 2026-12-19)

One reviewer (security-architect), verdict "passes with changes". How each finding was handled
(owner approved all, 2026-12-19):

| # | Finding | Handled in |
|---|---|---|
| 1 | BLOCKING: under E-D4 the reader of attacker-written text is an agent on aiserver, which isn't wiped | E-D4: the tool-free reading rule and the quarantine folder |
| 2 | SillyTavern could reach SPM's unauthenticated engine on loopback | P1 per-port rules; P4 check; F2 |
| 3 | `nftables.service` flushes the whole ruleset; replies were blocked; the rules could vanish | P1: own table, own unit, fail closed, persistence checks |
| 4 | The lockfile doesn't match Python on Fedora 45; P0 and P3 contradicted | P0 named interpreter and hashed lock; F2 |
| 5 | The Postgres image digest, subuid ranges, lingering, start order | P0, P1, P3 |
| 6 | SillyTavern's start script, in-app extension install, forwarded whitelist, runtime downloads | P0, P4 |
| 7 | Full context wasn't set end to end | P2 |
| 8 | Tailscale checks could pass falsely; the policy source; the RPM source | P5 |
| 9 | Wording: SSH forwards; `llm` egress | "SSH from aiserver"; P2 check |

## Review 2 of rev 4.1 (D6, outside non-Claude reviewer, 2026-12-19)

Second independent reviewer (Gemini, `docs/audits/plan_E7a_review2_gemini.md`), verdict **LGTM with changes** (zero blocking findings). How each finding is handled in rev 4.2:

| # | Finding | Handled in |
|---|---|---|
| 1 | SHOULD-FIX: separate-port embeddings 401 silently without `EMBEDDING_API_KEY_FILE` while P3's check passes; non-root shared key files fail SPM's `read_secret_file()`; no `--api-key` on cmdlines | P2 `--api-key-file` and `root`-owned separate keys; P3 `EMBEDDING_API_KEY_FILE` and non-null vector check; F2 |
| 2 | SHOULD-FIX: P4 Layer 2 missed JSON/base64 file-write routes; Express path normalization could bypass `stfront` | P4 read-only content folders, path canonicalization and unbuffered SSE in `stfront`, JSON Layer-2 check |
| 3 | SHOULD-FIX: port 5050 still exposed `/admin/*`, `/v1/memories/*` and `/v1/imports*` to `st` | P1 & P4 local API-only filter port `127.0.0.1:5051` in `stfront`; F2 |
| 4 | SHOULD-FIX: `llm` binary in `0700` home, missing `render`/`video` groups, uninstalled `gpu-tune.service`, `--fit on` / WebUI defaults and GTT spill check | P2 `/usr/local/` install, `SupplementaryGroups=render video`, `PrivateDevices=yes` on embeddings, `gpu-tune.service` dependency, `--fit off -fa on --no-webui`, `mem_info_gtt_used` check |
| 5 | SHOULD-FIX: LAN SSH left open to the whole LAN in `FedoraServer` without checking password auth off | P1 LAN SSH limited to aiserver's IP; `PasswordAuthentication no` / `KbdInteractiveAuthentication no` / `PermitRootLogin no` checked |
| 6 | SHOULD-FIX: lingered `user@<spm_uid>.service` bypassed `Requires=egress-rules.service`; missing fail-closed test; P1/P4/P5 `tailscaled` & `stfront` step order and `tailscale0` zone re-bind | P1 `user@` drop-in and forced-failure check; P3 DB secret off cmdline; P4 `127.0.0.1:8000` + `IP_FREEBIND`; P5 `ExecStartPost` zone re-bind and post-restart check |
| 7 | SHOULD-FIX: P0 Python 3.14 ABI targeting on Fedora 44 (`aiserver`) and SillyTavern symlink/hash archive | P0 `--python-version 3.14 --platform manylinux_2_28_x86_64 --only-binary=:all:` and single hashed archive |
| 8 | WORDING: P2/P3 key-file ownership contradiction; P5 `FedoraServer` description | P2, P3, P5 |

## Rollback

- `systemctl stop` the stack's units on AMDServer and `tailscale down`.
- The tablets go back to aiserver's SillyTavern. Before P7 nothing on aiserver changes, so
  rollback until then is instant. After P7: reverse the tailnet policy line and reopen 8000 in
  aiserver's `tailnet` zone.
