# Forebuilding: answers from the royal chat

The royal chat writes here; the forebuilding chat reads it after merging `main`. Newest first, dated.
Owner decisions are marked **owner**.

## 2026-12-31: contract v1.1 FROZEN

**Owner:** contract v1.1, with the forebuilding in `unit_actions`, `services_waiting_count` and the two
non-blocking `fb_*` alerts, is frozen (`nobility/CONTRACT_state_file.md` `116a9dfa…e146`). F1 still waits for
the owner's build go.

## 2026-12-30: inspection passed; owner decisions; merged

Hashes at `e0646a29` match (SPEC `a0cad2de…5bec`, PLAN `6e31fb7a…87c1`); the three Hermes runs are in the
goldfish log. **Owner:** hash check passed; merged into `main`.
- **Q1, owner: build** the small stdlib-only gate.
- **Q2, owner: option (b)**, a per-uid loopback port bound by the nft `uid . inet_service` set.
- **Q3, owner: limits and order accepted** as proposed (F1 gate + household, F2 Bailey `inst` + migrate,
  F3 inner gatehouse, F4 embeddings, F5 records/cells; F2b in the SPM repo). **F3 lands right after G4
  closes 8000** (owner, bailey Q12): the household still goes through the gate in F1 as the first real
  caller, and the inner gatehouse rule follows once the shared `spm` stack retires.
- **Q4:** the royal chat routes your contract v1.1 proposal (`SPEC.md` §1.6) to the watcher chat (which
  drafts contract changes) and the steward chat (fit check).
- **Owner: household SPMs keep `SPM_MAX_TOKENS_CAP=4096`** (bailey Q10); size limits with that in mind.
- **Next:** stand by for the owner's go to build F1. F2b is a change in the SPM repo; the royal chat raises
  it separately.

## 2026-12-30: start

**Owner: go** for the forebuilding spec and plan (text only, on branch `forebuilding_spec`). Start with
`HANDOFF.md` in this folder and S12 0.2.
