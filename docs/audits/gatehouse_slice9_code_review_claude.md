# Gatehouse slice 9: cross-family security review, round 1

Findings 2, 3 and 7 are fixed properly. Findings 1, 4 and 6 still have gaps: one Blocking and two Should-fix.

**Not verified:** I only had file reading and search. I didn't run the 1,677 tests, compute the embedded hashes, or run `jj show`. I reviewed the current files, not the diff. A1 and part of A2 rest on my knowledge of systemd and pip, whose sources weren't available here.

## Findings

### A1. Blocking for G1: the watcher's start check probably stops it from ever starting
- **Where:** `gatehouse/deploy/gatehouse-watcher.service:16` with `:27`; `gatehouse/deploy/check-egress.sh:15`
- **Problem:** The `+` prefix lifts user, capability and mount restrictions, but as far as I know not `PrivateNetwork=yes`. nftables tables belong to a network namespace, so `nft list table inet egress` runs in the watcher's empty one and finds no table.
- **Failure:** The watcher exits 1 on every start. `home` and `front` don't depend on it, so they can run with no alerts at all. The test only checks that both lines are present (`test_slice9_review_fixes.py:102-106`).
- **Confirm:** On a scratch machine that has the table loaded, run a unit with `PrivateNetwork=yes` and `ExecStartPre=+/usr/sbin/nft list table inet egress`.
- **Fix:** Remove the check from the watcher unit, since `PrivateNetwork=yes` is the stronger wall. Or run `nft` through `nsenter --net=/proc/1/ns/net`. Then update the test and rerun `make-release.sh`.

### A2. Should-fix: the installer can still install files it never verified
- **Where:** `gatehouse/deploy/gatehouse-install.sh:134-146` (checks), `:152-157` and `:328` (installs)
- **Attack 1, swap after the check:** Files are hashed in the staging folder, then read from it again. Plan G1 stages in `~/staging-gh/`, which a non-root account can write to. A tricked agent there can swap a file or wheel between the two reads.
- **Attack 2, no race needed:**
  - Only `*.whl` files are checked for being unexpected, but pip's `--find-links` also reads `.html` files in that folder as link pages.
  - An added `x.html` can link to `file:///…/cryptography-99.0-….whl`.
  - The install line names `cryptography httpx` without versions, so pip prefers the higher version. The attacker's code then runs as `gh-home` and `gh-front`.
- **Fix:**
  - Copy only the files named in the manifests into a new root-owned folder, verify the copies, and install only from there.
  - Give pip the nine exact wheel paths with `--no-index --no-deps`, and drop `--find-links`.
  - Add tests that run the verification against a swapped file, an extra wheel and an extra `.html`. Today's tests only compare manifest contents.
  - In plan G1, copy the installer to a root-owned path before hashing and running it.

### A3. Should-fix: common ways to override a unit are still unwatched
- **Where:** `gatehouse/deploy/gatehouse-install.sh:254-259`
- **Problem:** All the paths the brief lists are there, so this gap is in the brief. systemd also reads drop-ins from other folders.
- **Failure:** `systemctl set-property gatehouse-home.service IPAddressAllow=any` writes to `/etc/systemd/system.control/` and removes the new second wall without an alert. `systemctl edit --runtime` does the same through `/run/systemd/system/`.
- **Fix:** Add these as `missing_ok` entries:
  - each unit's `.service.d` under `/etc/systemd/system.control`, `/run/systemd/system.control` and `/run/systemd/system`;
  - `/etc/systemd/system/gatehouse-.service.d` and `/etc/systemd/system/service.d`;
  - `/etc/systemd/system/egress-rules.service.d`.

### Notes
- **N1. The egress check proves little** (`check-egress.sh:20`). A single `accept` line for the account passes, even if its final `drop` is missing. Traffic then reaches `oifname "lo" accept`. For `home`, the unit's IP rules still block loopback. Consider also requiring a `drop` line for the account.
- **N2. `home`'s deny list can't cover public IPv6 addresses** (`gatehouse-home.service:51`). The machine's own and other household devices' global IPv6 addresses are allowed, so only the nft rules limit those to port 443.
- **N3. Contract wording** (`CONTRACT.md:227`, `sessions.py:223-224`). The contract says both tokens derive from an internal secret. In the code, the home token is random and the confirm token is an HMAC of the session cookie value. This is safe, because `home` never receives that cookie and scripts can't read it. Correct the text before the freeze.
- **N4. Duplicate-parameter test** (`test_slice9_review_fixes.py:366`). It adds a tenth parameter, so the count check rejects it first. Add a case with nine parameters, one repeated and one missing. The code handles it correctly (`home_channel.py:191`).

## Checklist

| Item | Result |
|---|---|
| **1. Service wall** | **Partly.** The ranges match the brief and DNS isn't hard-coded. Partial UIDs, a missing table and unknown accounts are refused. I found no `PATH` route for the service accounts. A1 is open. |
| **2. Slow clients** | **Pass.** The 30 s limit covers head and body on both sites, and the service ports are untouched. Slots are released on TLS failure, error and disconnect. IPv6 and the exempt address are normalised the same way. |
| **3. Google URL** | **Pass.** Extra, repeated or encoded parameter names, fragments, and a wrong path, client, redirect or scope all fail. A missing `google_client_id` stops `front` from starting. |
| **4. Watcher** | **Partly.** Every absent, present, modified and deleted transition I traced alerts correctly. `google_id_recorded` is `single` in both code and contract. A3 is open. |
| **5. Installer** | **Fail.** The manifest is embedded and versions are pinned in `make-release.sh`, but A2 bypasses it. |
| **6. Confirm token** | **Pass.** `home` can't obtain or compute it, and each site refuses the other's token. |
| **7. Contract and spec** | **Pass, apart from N3.** 1.1 is marked draft, and the examples I read match the code. `SPEC.md` still says 0.7 with no slice 9 entry, but I couldn't diff it. |

VERDICT: CHANGES_REQUIRED
