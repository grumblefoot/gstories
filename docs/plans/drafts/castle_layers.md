<!-- Owner's layer model for AMDServer's services, mapped onto the specs. Draft for discussion. -->
# AMDServer service layers: the castle model

DRAFT 0.2, 2026-12-28 (0.2: the owner's answers, section 5). Not reviewed. Point in time: since then
the keep (SPM), parts of E8 and the cells' first increments are live; `royalty/STATE_OF_THE_REALM.md`
says what is built. "The AMDServer chat" below is now Royalty. It names the layers the owner described and maps
each onto the specs and plans that already cover it, so the gaps show. Where a spec exists, it
governs; this note decides nothing on its own.

This is an investigation and planning pass: the specs named here are not final either. Each service
(Gatehouse, bailey, forebuilding, keep) is built in its own dedicated chat, so each stays focused;
the AMDServer chat covers deployment onto the machine and its controls (owner, 2026-12-28).

## 1. The layers, outside in

```
 tailnet (later gstories.org)
   │
 ┌─▼──────────────┐   Google (sign-in only: "is this person on our list?")
 │ GATEHOUSE      │◀──────────────────────────────────────────────
 │ front + home   │
 └─┬──────────────┘
   │ one signed-in person
 ┌─▼──────────────┐
 │ HOUSE          │  that person's home page: only their own services
 └─┬──────────────┘
   │ front routes to that person's own containers, nobody else's
 ┌─▼──────────────────────────────────────────────┐
 │ BAILEY (ward)                                  │
 │  user A: [SPM] [SillyTavern]   user B: [SPM]   │  one set of containers per user
 └─┬──────────────────────────────────────────────┘
   │ model calls only
 ┌─▼──────────────┐
 │ FOREBUILDING   │  fair share of the model between users; model swaps
 └─┬──────────────┘
   │ INNER GATEHOUSE: the only door into the keep
 ┌─▼──────────────┐
 │ KEEP           │  the model engines (chat on both GPUs, embeddings on CPU)
 └────────────────┘
```

Across all layers, from outside the walls: **Nobility**, the admin flow on aiserver that updates,
watches, records and changes the castle on the owner's authority (`nobility_seed.md`). The castle
never changes itself.

Each layer talks only to the layer next to it. That is the "neighbours only" rule 7a already
applies per account (`07_plan_E7a_stack_v0.1.md`, P1), stretched over the whole stack.

## 2. Where each layer stands

| Layer | Job | Covered by | State | Gap |
|---|---|---|---|---|
| **Gatehouse** | Keeps attackers out; checks with Google that a person is who they claim, and that they are on the list; passkey; sessions; the only door from the network | `gatehouse/SPEC.md` 0.6; plan E7b (draft) | Spec final for slice 0; built in the other chat | Deployment onto AMDServer and its network changes (E7b 3.6) |
| **House** | One person's home page: their services, their SPM key, sign-out | Gatehouse spec GH-R11, GH-R12 (`home`) | Mock-up agreed | Part of the Gatehouse build |
| **Bailey** | Holds and serves each user's own containers: SPM (proxy, engine, Postgres) and, for privileged users, SillyTavern. Users can't reach each other | S10 0.2 (instance lifecycle); E7b 3.3 and steps G2–G4 | Spec draft; today one shared stack (7a) | A plan of its own (see 4); container images built on aiserver (E-D8) |
| **Forebuilding** | Shares the model fairly between users' SPMs; queues, counts use, keeps any one user from holding it; where model swaps happen | S12 0.1 (scoping) | Not built. Today one slot, first come first served; swaps by `llm-switch.sh` | Largest gap: S12 needs refining, then a plan |
| **Inner gatehouse** | Lets only the forebuilding into the keep | S12 ("the only identity that may reach the backends"), S2 | Today the shared `spm` account reaches the model ports directly | A firewall rule, not a program (decided): only the forebuilding's account reaches the keep's ports, and only it holds the keep's keys. Chat first; embeddings move behind it later |
| **Keep** | The model engines | S2 0.3 | Built (7a P2): `llm-chat@hauhau` on both GPUs, `llm-embed` on CPU, loopback, keys, no internet | Kernel and recipe items in step 8 (E8) |

## 3. Kinds of user

The owner (2026-12-28):

| Kind | Gets |
|---|---|
| Basic user | An SPM key only, for their own client |
| Privileged user | SPM key, their own SillyTavern, Personal Agent |

**Decided (owner, 2026-12-28): basic users get an SPM key only.** This changes the Gatehouse spec 0.6
(section 8), where a standard user (tester) gets SillyTavern and an SPM key; the Gatehouse chat owns
that spec and is told. SillyTavern is a privileged service.

Either way, **every user gets their own SPM**, basic users too. One shared SPM can't keep users apart:
it picks a chat's memories from a header the client sends (E7b section 2), so a key holder could
reach someone else's chats.

## 4. Suggested build order

Each step is its own plan or increment, reviewed and built on the owner's go (plan D).

1. **Keep:** done (7a).
2. **Step 8 controls** (`09_plan_E8_controls_v0.1.md`): outbound block, monitoring, recipe. They
   matter whatever runs on top.
3. **Gatehouse and House:** the other chat builds; this chat deploys it onto AMDServer (E7b G1).
4. **Bailey:** one user's containers first (the owner's), then a second user to prove they can't
   reach each other, then everyone (E7b G2–G4, with S10). Replaces 7a's shared stack and its
   passwordless port 8000.
5. **Forebuilding and inner gatehouse:** S12 refined, then built. Needed as soon as two users'
   SPMs compete for the one model slot. The inner gatehouse is enforced in the same step.
6. **Rebuild (plan E 9a)** once all of the above is tested with local users over the tailnet.

## 5. Owner's answers (2026-12-28)

1. **Basic users:** SPM key only. SillyTavern and Personal Agent are privileged (section 3). To tell
   the Gatehouse chat (its spec 0.6, section 8).
2. **Inner gatehouse:** a firewall rule, not a program. Only the forebuilding's account may reach the
   keep's ports, and only the forebuilding holds the keep's API keys.
3. **Embeddings:** through the forebuilding too, in a later increment; chat comes first.
4. **Model swaps:** a fixed command run by the owner, or by an agent on the owner's go, through the
   forebuilding, which drains the queue first. Never decided by an LLM on AMDServer. May be revisited.
5. **Personal Agent:** stays a plain link on the home page, to its own service with its own sign-in,
   not a bailey container, for now. It is for PII work that must not go onto a public agent network;
   use is expected to be rare, and it may get a flow of its own. Revisited when it moves to
   AMDServer (its own move plan).
