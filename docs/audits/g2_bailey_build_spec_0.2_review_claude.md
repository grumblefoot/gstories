# D6 security review: bailey BUILD_SPEC 0.2, allowlist_8444.json, B0 1.20.2 audit (Claude, cross-family)

Reviewer: Claude security-architect subagent, run by the royal chat, 2026-12-30. Branch
`bailey_initial_review` at `4846cbd`. The royal chat re-checked findings 1–4 against the files
(aiserver's `/etc/login.defs` and `/etc/subuid`; BUILD_SPEC lines 83 and 92; SPM's
`gst-tester-postgres.container` and `gst-tester-spm.container`): all four confirmed.

## 1. Hash check

All three match the brief and HANDOFF.md:
- `castle/bailey/BUILD_SPEC.md` `e1efc981…b3`
- `castle/bailey/allowlist_8444.json` `ac2a3c95…15`
- `castle/bailey/b0_st_1.20.2_audit.md` `582a0c78…be`

The two staged SillyTavern archives also match the audit's table: 1.20.2 is `b0dbb959…c3c0` and
1.20.1 is `a32d30dc…3afd3df`.

## 2. Verdict: LGTM with changes

The design is sound and follows plan 0.4: one account per user, the pod and the `Network=none` split,
the nft sets, the fail-closed drop-in, the read-only library and the allowlist. No finding needs a
redesign; all are spec edits.

- Findings 1–4 are blocking: fix them in 0.3 before the B1 scripts are written. A short re-check of
  the diff is then enough.
- B0 (images, image store, library seed) can go ahead as written, apart from finding 6, which pins
  the SillyTavern config baked into the image.

## 3. Findings

**1. Blocking: the fixed subuid ranges can overlap other accounts' ranges** (§3 intro; §5 create
step 2).
- **What's wrong:** slot N gets `300000 + (N-1)*65536 : 65536`, so slots 1–4 cover 300000–562143.
  - Fedora's `useradd` gives each normal account its own range starting at `SUB_UID_MIN`. On aiserver
    that is 524288, with the first account at 524288:65536. AMDServer is unverified but likely the
    same, so slot 4 (496608–562143) would overlap the admin account's range.
  - `useradd` also gives each new `bu-` account an automatic range, so it would end up with two.
  - A gap freed by `inst delete` can be taken by a later `useradd`.
- **Failure:** two accounts own the same host uids, so the uid-separation guarantee is untrue.
- **Fix:**
  - Create the accounts with `useradd -K SUB_UID_COUNT=0 -K SUB_GID_COUNT=0`.
  - Use a base above every existing range (for example 1000000000).
  - Read `/etc/subuid` and `/etc/subgid` in B1's check.
  - `inst create` refuses on any overlap.

**2. Blocking: `p_sp` is published on host loopback in G2, against ANSWERS Q4** (§3 Unit 1).
- **What's wrong:** `front_ports` limits only `gh-front`. Accounts not named in rule 2 (root, the
  admin, anything run under the admin login) fall through to `oifname "lo" accept`.
- **Failure:** a local process or agent reaches a user's SPM proxy with no `front` in front of it.
- **Fix:** don't publish `p_sp` until G3. Record it in `instances.json` only.

**3. Blocking: the Postgres unit drops the hardening that SPM's reviewed tester unit has** (§3 Unit 2,
compared with `config/quadlet/gst-tester-postgres.container`).
- **What's missing:**
  - `POSTGRES_INITDB_ARGS=--auth-local=scram-sha-256 --auth-host=reject`
  - the quiet-logging `Exec=postgres -c log_min_error_statement=PANIC …`
  - the `POSTGRES_*`/`SPM_DB_*` environment
  - `LogDriver=none`
- **Failure:**
  - Socket logins with no password.
  - Failing SQL, possibly with chat text, logged to the user's journal (E-D4); that journal also
    outlives `inst delete`.
- **Fix:** carry the tester unit's `Exec` and `Environment` lines exactly, and add `LogDriver=none`.

**4. Blocking: the proxy and engine environments are not a superset of the tester units** (§3 Units
3–4).
- **Proxy is missing:**
  - `BACKEND_API_KEY_FILE`, `EMBEDDING_API_KEY_FILE`, `SPM_ADMIN_PASSWORD_FILE` (7a recorded that the
    key-file variables must be set)
  - `POSTGRES_*`
  - `SPM_DEBUG_HEADERS=0`, `SPM_LOG_HEADERS=0`, the bulk-import and card-pass hourly limits
  - `noexec,nosuid` tmpfs on `/tmp` and `/app/run`
- **Engine is missing:** `SPM_PROFILE=tester`, `SPM_REWRITE_LOCALHOST=0`, `SPM_LOG_CONSOLE=0`,
  `SPM_CONTENT_LOG_LEVEL=WARNING`, and `POSTGRES_*`.
- **Fix:**
  - Write each unit as "the tester unit's lines, plus or minus these", every line explicit.
  - Add unit ordering: proxy on engine and Postgres, engine on Postgres.
  - Specify the `spm init` oneshot's mounts and secrets, and that it never gets `pg_admin`.

**5. Should-fix: `egress.bailey.nft` is a new way to break the whole egress table** (§4, §5).
- **What's wrong:** the table loads as one transaction after `ExecStop` deletes it. A bad or missing
  include file leaves no table at all on the next restart or boot.
- **Fix:**
  - `inst` writes a temp file, runs `nft -c -f /etc/nftables/egress.nft` with the candidate in place,
    and renames it in only on success. `inst check` runs the same test.
  - Put `inst`, bailey's `check-egress.sh`, `instances.json`, the `user@*.service.d/bailey.conf`
    drop-ins and `/usr/local/share/bailey/*` in bucket P.
- **Checked by the reviewer** in a namespace with nft 1.1.6: the set types, the rules, an empty
  include and `nft get element` all work. `-nn` prints the counter fields, so the check's pattern
  must allow them.

**6. Should-fix: the SillyTavern config is only partly pinned** (§2.3).
- **Add:** `listen: false`, `protocol.ipv6: false`, `allowKeysExposure: false`,
  `enableServerPlugins: false`, `enableDownloadableTokenizers: false`, `extensions.autoUpdate: false`,
  `requestProxy.enabled: false`, `browserLaunch.enabled: false`, `basicAuthMode: false`, SSO off.
  Outbound attempts inflate the drop counter the watcher alerts on.
- **Also:**
  - Seed `settings.json` with the pod-local proxy address.
  - State how SillyTavern authenticates to its proxy.
  - Use `ReadOnlyTmpfs=false` with explicit `noexec` `Tmpfs=` lines.
  - B0 checks the key names against 1.20.2's `default/config.yaml`.

**7. Should-fix: nothing but `front` authenticates access to a user's SillyTavern.**
- **What's wrong:** forwarded connections arrive from 127.0.0.1, so any host account that falls
  through to the loopback accept can read users' chats on 18001–18004.
- **Fix:** one rule ahead of the loopback accept:
  `ip daddr 127.0.0.1 tcp dport { 18001-18099, 19001-19099 } meta skuid != "gh-front" counter drop`,
  with a root exception if `inst check` needs it.

**8. Should-fix: nft is the only wall to the LAN, tailnet and internet.**
- **What's wrong:** pasta turns all outbound traffic into host sockets, so nft is the only layer for
  anything not on loopback.
- **Fix:**
  - Add `IPAddressAllow=localhost` and `IPAddressDeny=any` to the `user@` drop-in (B4 tests it).
  - Pass `--no-map-gw` explicitly.
  - `inst start` also runs the root set check (with linger, `user@` stays up across stop and start).
  - Consider a periodic root `inst check` timer reporting numbers only.

**9. Should-fix: there's no disk bound, and the limits don't protect the household stack.**
- **What's wrong:** chats, saves and snapshots write to `/var/lib/bailey/users`, so one user can fill
  the filesystem the stack shares (S10-C2).
- **Fix:**
  - Give it its own LV or XFS project quota, or at least a numbers-only free-space alert.
  - Add `OOMScoreAdjust=500` and `CPUWeight=20` (or `CPUQuota=`) to the `user@` drop-in.

**10. Should-fix: the new places attacker-written text lands aren't covered by E-D4 and S10-C5.**
- **What's wrong:** SillyTavern has no `LogDriver=none`; the bailey user data and journals aren't in
  AGENTS.md's E-D4 list; `inst delete` doesn't remove the user's journal.
- **Fix:**
  - Set `LogDriver=none` on SillyTavern (or accept journald and list it).
  - B5 adds the paths to E-D4.
  - `inst delete` removes the journal files.
  - The B3/B4 scripts print only status codes, sizes and hashes.

**11. Note: the home directory's SELinux label.** Homes under `/var/lib/bailey/users` may get
`var_lib_t`. Use `semanage fcontext -a -e /home /var/lib/bailey/users` (or label `graphroot`
explicitly), and add `ls -Z` checks.

**12. Note: §4 duplicates G1's `gh-front` drop.**
- The patch should add only the `@front_ports` accept, directly above G1's drop (ANSWERS Q5).
- Neither check (Gatehouse's or bailey's) tests rule order. Consider adding an order check later.

**13. Note: `egress-rules` restarts now stop every instance.** Add "start each `user@<uid>`, then
try-restart `gatehouse-front`" to the B1, H1 and G1 restart lists.

**14. Note: small points.**
- `SPM_EVENT_HASH_SALT` is visible to the user through `podman inspect`. Acceptable.
- Rootless Podman secrets are plaintext on disk in the account's `secretsdata.json`, so an escape gets
  the keys. State it as plan §4 does.
- Pipe keys to `podman secret create … -` on stdin.
- Key rotation touches every account: add it to the runbook.

## 4. Checked and sound

**Pod and network shape:**
- Only SillyTavern and the proxy are in the pod. The pasta options exist and work as described.
- Podman adds `-U none` and `--no-map-gw` by default, and `--map-guest-addr none` closes 169.254.1.2.
- Other users' ports, `front`'s ports and the Gatehouse sockets are unreachable from the pod.

**Socket directories** are in `%t`, mode 0700. The chown and `:z` scheme is consistent.

**Keys:** only the proxy holds them.

**Content lock:**
- The allowlist is exactly live 7a minus the five account routes (53→50, 18→16, 13→13), with no
  content-writing routes.
- `front` refuses `multipart/*`.
- The library mounts are `:ro` on a root-owned, `container_ro_file_t` library.

**`GET /api/users/me`** is safe to keep.

**Image store** is root-owned and read-only to the users; there's no cross-user layer poisoning.

**`inst` ordering, ids, `MAX_INSTANCES=4` and the log** are sound.

**SPM tester settings, E-D8 and the init-script copy** are sound. The v0.6.0 blob's SHA-256 is
`27c3f32ffe3eb098246d43117a1a969a744815f6457ae9bad14bf5aff0381e94`.

**Owner decisions** all match the answers.

**Not verified:**
- the B0 route and template diff (SillyTavern source is off limits);
- the SPM proxy's auth from loopback and its debug defaults;
- anything on AMDServer: `/etc/subuid`, the nft, Podman and pasta versions, and SELinux home labels;
- rootless locks on a read-only image store.
