All five checks executed against the primary sources. Report follows.

Sources read: `castle/frontend_study/STUDY.md` (403 lines), `castle/frontend_study/HANDOFF.md`, `castle/bailey/allowlist_8444.json`, `castle/bailey/BUILD_SPEC.md`, `castle/bailey/b0/Containerfile.st`, `docs/reviewers/security-architect.md`, `docs/audits/frontend_study_r1_hermes.md`, plus `gatehouse/src/gatehouse/front_server.py` and a file listing of `castle/bailey/`. No forbidden paths read.

# Review: castle/frontend_study/STUDY.md — Round 2

## Item 1 — Allowlist tally (Round 1 Should-fix 1)

Re-counted `allowlist_8444.json` entry by entry: **50** `non_get_exact` (all POST — verified every tuple is `"POST"`, and §1.1:16 now names the JSON fields rather than saying "POST routes"), **16** `get_exact`, **13** `get_prefixes`, **79** total. Every JSON route appears exactly once in §1.3's three tables; every per-row count is right (tokenizers 6×2+1=13, groups 5, chats 5, snapshots 4, etc.); tables sum to 50/16/13.

Re-summed §1.3's priority column independently: Must-have 14+8+5 = **27**, Can-wait 11+1+1 = **13** (worldinfo 2 + groups 5 + search 1 + backgrounds POST 2 + backup 1 + `/thumbnail` 1 + `/backgrounds/` prefix 1 — matching the takeaway's "backgrounds POST + prefix" wording), Not-needed 25+7+7 = **39**. The takeaway (STUDY.md:98-102) says 39/13/27 of 79, and §8 (:376) says "39 of the 79". **Resolved.**

## Item 2 — HTTP/SSE server, disk-fill, ReDoS (Round 1 Should-fix 2)

- §3 (:137-144): primary recommendation is now reusing the audited, hash-pinned `fastapi`/`uvicorn`/`httpx` from `bailey-spm:v0.6.0` (0 *new* PyPI), with the stdlib `asyncio` server demoted to "an alternative" justified against `security-architect.md`'s "boring, well-understood controls" line.
- §4 (:181-194): recommended column = reuse base ("0 new packages"); stdlib-only is the alt column; totals row reads **0 new PyPI / 0 npm**; the note explicitly ties the choice to "avoiding a hand-rolled HTTP parser".
- §5.2 item 5 (:267-278): now a first-party risk covering all three sub-threats — (a) framing/slow-client (mitigated by uvicorn reuse plus explicit header-size, concurrency, disconnect limits behind Gatehouse), (b) disk-fill on `/chats/save` (4 MiB per-chat body cap + 100 MiB per-user `chats/` cap, written before write), (c) browser-Markdown ReDoS (linear-time single-pass scanner, no nested-quantifier regex).
- §7: C1 scope/deliverables carry "save/total size caps" and gates "body/storage size caps … SSE cancel"; C2 gate carries "ReDoS/adversarial Markdown tests" and the renderer is specified "linear-time". Consistent with BUILD_SPEC's S11-R7 quota-deferral (:473-474). **Resolved.**

## Item 3 — Round 1 Notes

- **uds-relay phrasing:** STUDY no longer cites `uds-relay.py` as an HTTP-server precedent; it's now only named in the "everything stays Python" list (:144, accurate). The asyncio alternative cites Gatehouse's `front_server.py` (:140-141) — I confirmed `gatehouse/src/gatehouse/front_server.py` exists and is a stdlib `asyncio`/`http`/`ssl` server, so the precedent is apt. **Resolved.**
- **"keep's model API keys" (:170):** reads cleanly and matches BUILD_SPEC (keep keys `backend_key`/`embedding_key` go only to `bailey-proxy`; ST/C reach SPM solely via pod-loopback relay `127.0.0.1:5050`, never `proxy.sock`). **Resolved.**
- **§5.1 cadence (:209):** "Upstream releases ~monthly; even if Bailey tracks only ~2–4 upgrades/year, each requires…" — the apparent contradiction is gone. **Resolved.**
- **C4 ownership (:334):** "coordinated Bailey-side `inst --frontend st|c` + `set-mode`/`inst check` delta (owned by the Bailey chat so `inst` is never forked)". §7 C5 and §8 fallback references to `--frontend st` are consistent with that ownership. **Resolved.**

## Item 4 — Internal consistency

No leftover stdlib-vs-FastAPI contradictions: §3 (recommended/alt), §4 (column order), §5.2 control 5, and §7 C1 ("FastAPI/Uvicorn server (reusing `bailey-spm` base)") all agree. Numbers cross-checked: 829 = 667+162 and 839 = 679+160, +10 delta stated correctly (:191); "96 / 839 / 679 / 554" identical in §1.1, §4, §5.1, §6; RAM math checks (1920m ≈ 23.4% of 8G ≈ "~24%"; 1920−128 = 1792 MiB ≈ "~1.8 GiB"; 1920/128 = "~15×"); "39 of 79" only in the two places, both correct; "79 → ~15" and "~12–15 routes" consistent; `Containerfile.st:17-19` confirms the npm/npx/corepack/`/opt/yarn*` deletion claimed in §6.

- **Note — §5.1 supply-chain C column (:208):** "0 npm packages, 0–1 Fedora RPM (signed) or 0 new PyPI packages" compresses both variants into one clause and reads slightly ambiguous in isolation (the recommended variant is 0 new PyPI; the 0–1 RPM belongs to the stdlib alt). §4's table makes it unambiguous; polish only.

- **Note — carried verification limit (unchanged from R1):** the `../SillyTavern/` and SPM checkouts are still not mounted in this cell, so upstream-sourced figures (SPM "24-pkg" lock, LOC/line refs, 829/839/554 lockfile counts, `data/` file counts, `index.js:465` deprecation, `budget.py` 413) remain checkable only for internal consistency. `requirements.lock` is confirmed absent from this worktree. Not a documentation defect.

## Item 5 — Final readiness

All 8 HANDOFF-mandated sections remain present and substantively complete (structure unchanged since R1's completeness pass, which passed); no "Decided: don't reopen" violations (A live, G work unpaused, D excluded, C owner-named, zero chat text — §1.2 is counts only). Neither Round 1 Should-fix regressed anything, and I found no new Blocking or Should-fix issues in §3–§8.

## Verdict

**LGTM** — both Round 1 Should-fixes are cleanly resolved and the two Round 3 Notes above are cosmetic; the study is internally consistent and matches `allowlist_8444.json`, `BUILD_SPEC.md`, and the security-architect posture. Per HANDOFF's review loop (clean LGTM reached in round 2), this branch can return as AGENTS.md step 3.
