# Gatehouse hand-off, 2026-12-28

For the next elephant chat. Nothing is built. **The owner has not yet given the go to build.**

## Where things stand

- [SPEC.md](SPEC.md) 0.5 and the first build brief, [briefs/00_contract.md](briefs/00_contract.md), are
  final. Gemini and Hermes both gave LGTM on the same text in round 8.
- The home page [mock-up](mockup/index.html) is agreed. In the real thing the SPM key steps open as
  separate confirm pages served by `front`, not as pop-ups on the home page.

## The main design point

`home` talks to the internet, so assume it can be hacked. It can tell `front` one thing only: "Google
verified this person". `front` holds the sessions and serves the passkey and key pages itself, on
its own web origin (port 8446 in plan E7b). Rounds 1 and 2 of the review explain why.

## Next steps

1. Owner's go for slice 0. It produces text and sample data only.
2. Stop Personal Agent first (`systemctl --user stop personal-agent.service`); the local Hermes
   builder needs the memory. Start it again afterwards.
3. Run the brief with `goldfish-build`, giving it the notes below as well, or check them in its result.
4. One reviewer checks `CONTRACT.md` (plan D, D6). The owner freezes it. Then write the brief for slice 1.

Before anything goes onto AMDServer: correct step 7a's P7, get the owner's OK for the ports in plan
E7b 3.6, and decide how alerts reach the owner (before slice 7).

## Reviewers' notes for `CONTRACT.md` (round 8, none blocking)

1. A passing Google failure during `/auth/callback` is a 403 from `home`, not `home_reply_invalid`.
2. Reject extra attributes on the attempt cookie (`Domain`, `Expires`); fix its value's characters and length.
3. Give the exact API key header: `Authorization: Bearer <key>`.
4. `front` sends the body length it counted; a `Content-Length` from `home` that differs is `home_reply_invalid`.
5. `front` writes an alerting event when it stores a waiting passkey; approval is the owner's tool's event.
6. State that checking a key takes the same time whether or not it exists (GH-R17).

## Review record

Eight rounds, `../docs/audits/gatehouse_slice0_r<round>_<reviewer>.md`, brief
`../docs/audits/gatehouse_slice0_review_brief.md`.

| Round | Gemini | Hermes | Main change |
|---|---|---|---|
| 1 | changes, 2 blocking | ran out of time | `home` could swap in its own passkey or pass a tap to another device: `front` now serves those pages |
| 2 | changes | changes | Device ids, key ids, accepted limits |
| 3 | LGTM | changes | The two service ports described |
| 4 | changes | changes, 1 blocking | A new exemption let guessing go uncounted |
| 5 | changes | changes | Exact table of replies `front` accepts; limits on passkey tries |
| 6 | LGTM | changes | The "chats are logged" notice is always on the home page |
| 7 | changes | changes | Query strings; who makes the device key |
| 8 | **LGTM** | **LGTM** | none |
