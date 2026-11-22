# Plan 02: frontend compatibility research (Chub, then Jan)

Rev 4, 2026-11-21. Status: research plan, nothing built. Depends on plan 01 for keys and tenancy.
Section 7 holds the security constraints from plan 01 rev 5 and its audits.

## 1. Problem

With SillyTavern, our extension tags every request, so SPM knows which chat it is, who speaks, and
whether the turn is new or a swipe. Chub and Jan send a plain OpenAI request. SPM has to get the
same information another way, or do without it.

## 2. What the extension sends today

Headers found in `proxy/` and `st_extension/` on 2026-11-20:

| Header | Tells SPM | Likely source without the extension |
|---|---|---|
| `X-SPM-User` | Which tester | The key (plan 01). Solved, and no longer forgeable. |
| `X-SPM-Char` | Speaking character | Preset tag, else inferred from the card text |
| `X-SPM-Chat-ID` | Which chat | Preset tag if the frontend has a chat ID placeholder, else history matching |
| `X-SPM-Parent-Chat-ID`, `X-SPM-Parent-Chat` | Chat was branched from another | History matching |
| `X-SPM-Gen-Type` | New turn, swipe, continue | History matching |
| `X-SPM-User-Turns` | Turn count | Counted from the history |
| `X-SPM-Rule` | Tester-set rules | Portal page, or dropped |
| `X-SPM-Self-Goals` | Character goals | Card text, portal page, or dropped |
| `X-SPM-Memory-Check` | Memory check on or off | Per-tester setting in the portal |
| `X-SPM-Game-Over` | Game-over handling | Per-tester setting, or dropped |
| `X-SPM-Shadow` | Shadow compare | Internal only; not offered externally |
| `X-SPM-Export-Path` | Export location | Internal only; must be blocked externally |

Each row needs its exact meaning confirmed in the SPM code before the mapping is final.

## 3. Candidate mechanisms

### 3.1 The key

Gives the tester identity. Exact and trusted.

### 3.2 A shared preset with a tag line (owner's idea)

Testers import a preset we publish. It contains a short tag line built from the frontend's
placeholders, for example character name and persona name. The gateway reads the line and strips
it before the model sees it.

- Good for names, and for a chat ID if the frontend offers a placeholder for one.
- The tester can edit it, so it only carries hints inside their own data, never identity.
- Some testers will skip the setup; there must be a fallback and a clear "preset missing" signal.

### 3.3 History matching

Store a hash of each message per chat. Match the incoming history against the tester's known chats:

- Continues a known chat: same chat, new turn.
- Matches a known chat but is shorter or diverges: swipe, edit or restart, so rewind.
- Matches nothing: new chat.

Hard cases to test: the frontend trims old messages when its context is full; the frontend rewrites
or merges messages; two chats start with the same card and the same opening lines.

### 3.4 Portal settings

Per-tester switches and text (rules, memory check) set on the portal page, since there is no
extension panel.

## 4. Research steps

1. **Capture.** A logging endpoint on localhost, used with the owner's own Chub and Jan accounts.
   Record for each: where the call comes from (browser or the service's servers), origin and
   headers, streaming behaviour, the `model` field, what the frontend adds to the prompt, how it
   trims long chats, what a swipe, edit, continue and new chat look like on the wire.
2. **Placeholders.** List what each frontend's presets can insert (character, persona, chat ID).
3. **Map.** Fill in the table in section 2 with a final source per row: key, tag, inferred, portal, dropped.
4. **Design.** Chat-matching rules and the tag format, written against the captures.
5. **Replay tests.** Replay the captures against SPM: long chat, swipes, edits, restart, two chats
   on one card, trimmed history, preset missing.
6. **Quality check.** Compare SPM through Chub against SPM through SillyTavern on the same
   scenario, to see what is lost without the tags.

## 5. Browser access

If Chub calls from the browser, the API host must answer cross-origin requests for Chub's origin
only, and the edge must let the browser's preflight through. If Chub calls from its own servers,
no cross-origin rules are needed but the key passes through Chub. The capture decides this.

## 6. Open questions

1. Does Chub call from the browser or from its servers? Not verified.
2. Does Chub or Jan expose a chat ID placeholder? Not verified.
3. Which extension features do external testers really need (rules, memory check, game over)?
4. Do frontend-injected prompts (jailbreak text, formatting instructions) clash with SPM's own prompt building?
5. Where do these changes live: in the gateway (translate to `X-SPM-*` headers) or in SPM?
   Starting position: the gateway translates, so SPM stays unchanged where possible.

## 7. Security constraints (from plan 01 rev 5)

These override anything above that conflicts with them.

**Capture and replay (steps 1, 5 and 6); the capture is allowed before the audit gate (D26)**

- The logging endpoint listens on 127.0.0.1 only and runs under a throwaway Unix user, not the
  owner's daily account and not in the dev VM. No port is opened and no tunnel is started. If Chub turns out to call from its
  servers, that is the answer to open question 1; capturing that traffic needs a public endpoint
  and therefore a separate owner decision.
- Only the owner's own throwaway Chub and Jan accounts are used, and only cards the owner wrote
  (D38 in plan 01). No third-party card enters a capture or a replay.
- Replays (steps 5 and 6) run in the staging VM, not against dev SPM, so their logs never sit
  where an agent's own account can read them. With owner-written cards only, agents may help there.
- Captures are still treated as content. They are stored where the
  owner's account cannot read them without sudo, and no agent with shell or tool access reads
  them. The owner writes up the findings (who calls, which headers, how swipes look) in their
  own words.

**Tag line (3.2)**

- Strict grammar: one line, a fixed prefix, values limited to letters, digits, space, underscore
  and hyphen, at most 64 characters each. Anything else is rejected with the generic failure.
- The gateway always removes the line before the model sees the prompt, whether or not it parsed.
- Tag values are display strings. They are never used directly as identifiers, file names, table
  names or log fields. A chat ID from the tag line is first put through an HMAC with a per-stack
  secret; the result is what SPM uses as the session key.
- The tag parser and the chat matcher are new code that reads hostile input. They get a delta
  audit before they are built (plan 01, section 8).
- Chat-matching state (message hashes) lives inside the tester's stack, not in the front door,
  and is wiped with it. This settles open question 5: the front door strips and validates the tag
  line; matching runs in the stack.

**Headers and identity**

- The front door forwards no client header and sets all identity itself (plan 01, 4.5).
  `X-SPM-Export-Path` and `X-SPM-Shadow` do not exist on the external path, in either direction.
- Chat identity from history matching selects among one tester's own chats only. A wrong match
  can mix up that tester's chats and nothing else.

**Third-party cards**

- Card text feeds SPM's card extraction and stored memory, so it is the most likely injection
  route. The limits are SPM prerequisite 10 in plan 01 (caps on what is stored, stored text marked
  as data) and the per-tester budget on background jobs.

**Frontend order**

- If the capture shows that Chub calls from its own servers, Chub holds the key and all chat
  text, and the country alert in plan 01 stops working for Chub users. Jan then goes first.
