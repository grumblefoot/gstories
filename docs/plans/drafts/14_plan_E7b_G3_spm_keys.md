# Plan E7b, step G3: SPM keys and basic users

DRAFT 0.1 (basic plan from the royal chat), 2026-12-30. The bailey chat refines it into build-spec
sections and scripts on its branch. Follows plan E7b (`08_plan_E7b_home_gate_v1.0.md`) section 3.4 and
step G3, the castle model (`castle_layers.md`), Gatehouse contract 1.1 section 3.6–3.7, and Bailey's
`BUILD_SPEC.md` (the reserved `p_sp`). Not built; needs a review (plan D, D6) and the owner's go.

## 1. Goal

Every user can chat from their own client with an SPM key, against **their own SPM**:
- **basic users** (owner, 2026-12-28) get an SPM key only: an instance with SPM and no SillyTavern;
- **privileged users** keep their SillyTavern (G2) and get a key to the same SPM.

## 2. What exists

- **Gatehouse** (built, slice 5 and contract 1.1): `front` issues, renews, replaces and revokes keys
  (passkey for each), checks them in constant time, holds one request in flight per key, cuts replies
  within a minute when a key stops, and sends `chat_completions`/`models` on port 8445 to the person's
  entry in `spm_upstreams` (`front.json`).
- **Bailey** (B1, merged): `inst create` allocates and records `p_sp = 19000 + N` but publishes nothing on
  it; `front.json` keeps `spm_upstreams: {}`; `front_ports` doesn't hold `p_sp` (answer Q4).

## 3. Changes

1. **Bailey, publish the SPM port:** `PublishPort=127.0.0.1:<p_sp>:5050` (to `bailey-relay`), `p_sp`
   added to `front_ports`, and the user's `spm_upstreams` entry in `front.json`, all together and only
   for `active` rows (the same rule as `p_st`). `inst check` compares all three.
2. **Bailey, basic mode:** `inst create --mode basic` makes an instance with Postgres, engine, proxy and
   relay, and no SillyTavern (no `p_st`, no 8444 route). `--mode privileged` is today's B1 instance.
   `inst set-mode` changes it later without losing data.
3. **Gatehouse, port 8445:** `front` starts serving the API port (if not already on), and the person's
   whitelist entry carries the `keyed_api` service. No `front` code change is expected; the bailey chat
   confirms against `gatehouse/src/gatehouse/front_server.py` and asks the royal chat if one is needed.
4. **Network (owner's OK):** open 8445 on the tailnet only (E7b 3.6). Nothing from the internet.
5. **Forebuilding:** with more than one active instance, SPMs compete for one model slot. G3 for the
   owner's own instance can run before the forebuilding; **a second user's key waits for forebuilding F1**
   (S12), or the owner accepts first-come-first-served for a named trial period.

## 4. Checks (from E7b step G3)

- A client on another device chats with the key.
- Replaced, revoked and expired keys fail within a minute, ending a reply in progress.
- Stories are unchanged after replace, after revoke then issue, and after expiry then issue.
- The user's SillyTavern (privileged) keeps working throughout.
- A second request at once gets "busy".
- Each key created, renewed or replaced asks for the passkey.
- User B's key with user A's chat id reaches nothing of A's (separate SPMs).
- A basic instance has no SillyTavern route; 8444 refuses that person.
- `inst check` finds `p_sp`, `front_ports` and `spm_upstreams` consistent.

## 5. Rollback

Remove the `p_sp` publish, `front_ports` entries and `spm_upstreams`; close 8445. Instances and data stay.
The v0.1 stack on 8000 is untouched until G4.

## 6. Open, for the build spec

- Whether `front` needs any change for basic users (no 8444 entry).
- `set-mode` details (basic to privileged and back) and what happens to an open SillyTavern session.
- Order against forebuilding F1 (section 3.5), for the owner.
