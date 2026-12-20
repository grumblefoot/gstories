# Spec edits from E7a review 2 (commit efa0424): D6 review (Claude, 2026-12-20)

**Reviewer:** Claude subagent, using the security-architect brief.
**Reviewed:** the spec edits Gemini made while folding in its own plan review (S1 0.2, S2 0.2,
S3 0.3, S5 0.2, S8 0.2, `environments/amdserver.md` 0.2).

## Round 1

**Verdict:** LGTM with changes. Nothing blocking. Every new rule tightens; none weakens an earlier
protection.

The owner approved all twelve fixes. They are applied in S1 0.3, S2 0.3, S3 0.4, S5 0.3,
S8 0.3, the environment file 0.3, the README, and plan rev 4.3.

1. **The environment file's GPU fact was wrong.** `/dev/kfd` and `/dev/dri/renderD*` are mode 0666
   from systemd's udev rules, so every account can open the GPUs. The elephant verified this on
   AMDServer. Fix: device rules per unit; group membership is not what grants access.
2. **S3-R13 canonicalized and then matched, but didn't say which path is forwarded,** and it
   lowercased. Fix:
   - match the raw path exactly;
   - refuse non-canonical forms;
   - forward exactly the path matched;
   - streaming moves to its own requirement, S3-R19.
3. **S2-R18:** the key must be readable by no other service identity.
4. **S2-R19** bundled two rules. The thermal-cap condition moved to S2-R20, and C12 was
   remapped. "Zero spill" in C15 became "within the idle baseline plus the budget".
5. **S2-C8** no longer assumes a CPU-only embedding service.
6. **S1-R18** was split: the start-up probe and alert became S1-R19, and C16 was reworded.
   SPM has no probe today, so it's an F2 item.
7. **SPM refuses group- or other-readable secret files only with `SPM_PROFILE=tester`.** Recorded
   in the environment file. The plan records the S1-C11 deviation and makes the fix an F2 item.
8. **S5-R9:** an interface with no zone binding is dropped. The `tailscale0` zone-loss claim is
   now labelled as belief.
9. **S8-R6:** link targets are confined to the extracted tree.
10. **The environment file's Python note:** the premise was wrong, since aiserver runs 3.14 too.
    The flags `--no-webui` and `--api-key-file` are labelled as belief.
11. **S1's API-only sentence:** the changelog now credits the owner's decision. The README states
    that draft specs (0.x) bump the minor version.
12. **S5-R6** bundled two rules. The read-only content rule moved to S5-R20, and C4 was remapped.

## Round 2 (2026-12-20)

**Verdict:** LGTM with changes. All twelve round-1 fixes are correct and complete. Nothing
blocking.

**New findings:**
1. **SHOULD-FIX, plan P4.** Applying S3-R13's raw exact matching to SillyTavern would break its
   web page: it serves static files, uses `%20` in paths, and sends query strings. Fix:
   - exact raw matching for every non-GET method;
   - for GET, exact paths plus static prefixes recorded at build time, with safe percent-escapes
     only;
   - query strings are not matched and are forwarded unchanged.
2. **SHOULD-FIX, plan P1.** `PrivateDevices=yes` on the rootless Postgres user unit would likely
   drop `/dev/net/tun`, which rootless networking needs (belief). Fix: start the container with
   no `--device` and no `--privileged`, and check `/dev/kfd` from inside it.
3. **SHOULD-FIX, plan P1 and P5 against S5-R9.** The default zone should be `drop`, with the LAN
   interface bound to `FedoraServer` permanently. Plan line 319 is fixed to match.
4. **SHOULD-FIX, S5-C5.** The default-deny in R9 needs a check: an unbound interface accepts no
   inbound connection.
5. **WORDING, S5-R9.** It holds three MUSTs. Moving the default-deny to S5-R21 is optional.
