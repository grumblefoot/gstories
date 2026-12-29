# Audit: royal seed 0.3 and the agentic cell theory (Claude, self-review)

2026-12-28. Asked by the owner in a side chat of the royal chat; pasted back by the owner. Limits, as
the auditor stated them: a self-review by the same model that wrote the drafts, based only on that
conversation, without reopening the files. Plan D still needs an independent reviewer (Gemini, step 3).

## Verdict

The direction is sound, but most of its authority is procedural, not enforced. The design fits the
rules already in force: the split between survival on AMDServer and change from aiserver, the reading
rule for user data, plan D's review gates, and the quarantine pattern. The cell theory is the right
model for the project, and "escalation carries signals, not prose" is the most important rule in it.

The weakness: almost every protection in the seed is a sentence an agent is asked to obey. Very few are
permissions a machine enforces. The theory says an infected cell can hijack the system, and a rule
written in text is exactly what an infection can talk its way past.

## Findings, most important first

1. **Royal authority rests on text, not credentials.** Nothing records or verifies the owner's
   appointment, so any chat that reads the seed could act as Royalty. Fix: tie each role to what it can
   do (keys, accounts, file permissions); record appointments where only the owner can write.
2. **The geneline isn't protected from its own agents.** The seed, specs, `AGENTS.md` and memory can be
   changed by agents; "only with the owner's go" is a promise, not a lock. Fix: protect those paths, or
   record a hash of each approved version and have the steward alert on a mismatch.
3. **Memory is an unreviewed way to pass things to the next generation.** It loads into every new
   session and agents write it freely. Fix: keep memory to pointers and decisions; treat anything that
   changes a rule like the seed.
4. **Too many agents share the noble's power over AMDServer.** The admin key, with password-free sudo,
   is reachable by the dev user on aiserver, so every coding agent in every chat holds noble power.
   Fix: a separate change key for the noble's account only; other chats lose direct admin access.
5. **The hook has no spec.** Who may call an agent in, how the caller proves who it is, what the agent
   may do inside, how often. Fix: a hook spec covering the caller's identity, a fixed signal format
   defined by the receiver, the powers it lends, a rate limit and budget.
6. **Escalation signals can still be gamed.** Whoever chooses the words and categories can steer the
   reader; a flood can drown the owner or burn agent budget. Fix: the receiver defines the format,
   escalation is rate-limited, repeated escalations fail closed.
7. **The approved policies contradict each other.** The steward runs the weekly update "without
   asking" (seed), but E8 H1 says it is started by the owner or an agent on the owner's go. Fix: a
   standing approval in H1, or narrow the seed.
8. **Nothing watches the watcher.** A noble keeps its own records; the status file can be forged by
   root on AMDServer. Fix: records that can't be altered unnoticed, kept off the noble's device, checked
   now and then by Royalty or the owner against the actual state.
9. **aiserver is the bone marrow, and its barriers are thinner than AMDServer's.** Regrowth depends on
   the recipe and packages staged on aiserver, which runs coding agents, Personal Agent and goldfish web
   cells that can reach the LAN and tailnet (G7). Fix: aiserver's barriers in the table; G7 higher
   priority.
10. **No trigger for "cell death".** What evidence triggers a wipe, and who decides. Fix: a short list of
    triggers, the decision going to the owner.
11. **Pooled resources are a channel between cells.** The shared engine and forebuilding connect every
    user's cell (timing, queue position, context kept between calls). Fix: the forebuilding as a barrier
    with its own checks when S12 is refined.
12. **The geneline isn't versioned by generation.** Fix: a log of generations and adaptations, accepted
    or rejected.
13. **Everything depends on the owner being reachable.** Fix: say what happens when the owner can't be
    reached: changes wait, the castle fails closed.

## What's solid

Keeping the noble agent off AMDServer while it holds users' text; the steward / noble agent split; the
small self-healing list; "the higher the order, the further from users' text"; concrete first-generation
learnings.

## Suggested next steps

Gemini review through agy-goldfish with these findings as starting questions; findings 1, 2 and 4 as
the first barrier increment; the hook spec (finding 5) before any service gets a hook.
