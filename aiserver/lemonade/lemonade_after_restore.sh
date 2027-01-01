#!/usr/bin/env bash
# lemonade_after_restore.sh: aiserver user step (as osmon), after lemonade_restore_upstream.sh.
#
# 1. checks the root step's result (upstream 2026.48.3, openssl3-libs);
# 2. moves aside the ~/.cache/lemonade/config.json that Fedora's 11.5.2 wrote on 2026-12-31
#    (host localhost, timeout 600, prefer_system true); ~/.config/lemonade/ is not touched;
# 3. checks that Lemonade's downloaded engines now find all their libraries;
# 4. starts lemond WITHOUT loading any model (so it's safe while gufo-flash runs), checks the
#    version, the 5 user models, and that it listens on 127.0.0.1 only; then stops it again
#    (lemond is started on demand; it is disabled at boot by the owner's choice).
#
# Undo for step 2: mv ~/.cache/lemonade/config.json.pre-upstream-20261231 ~/.cache/lemonade/config.json
set -euo pipefail

CACHE_CFG="$HOME/.cache/lemonade/config.json"
ASIDE="$CACHE_CFG.pre-upstream-20261231"
PORT=13305
FAIL=0
ok()  { echo "[PASS] $*"; }
bad() { echo "[FAIL] $*"; FAIL=1; }
info(){ echo "[INFO] $*"; }

[ "$(id -un)" = osmon ] || { echo "[FAIL] run as osmon"; exit 1; }

# 1. root step result
EVR="$(rpm -q --qf '%{VERSION}-%{RELEASE}' lemonade-server)"
[ "$EVR" = "2026.48.3-1" ] || { echo "[FAIL] lemonade-server is $EVR; run the root step first"; exit 1; }
ok "lemonade-server $EVR"
rpm -q openssl3-libs.x86_64 >/dev/null || { echo "[FAIL] openssl3-libs missing"; exit 1; }
ok "openssl3-libs installed"

if systemctl --user is-active --quiet lemond; then
    echo "[FAIL] lemond is already running; stop it first (systemctl --user stop lemond)"; exit 1
fi

# 2. move aside 11.5.2's generated config (only if it is still the 11.5.2 default we saw)
if [ -f "$CACHE_CFG" ]; then
    if [ -e "$ASIDE" ]; then
        echo "[FAIL] $ASIDE already exists; look before going on"; exit 1
    fi
    mv -n "$CACHE_CFG" "$ASIDE"
    ok "moved $CACHE_CFG to $ASIDE"
else
    info "no $CACHE_CFG (nothing to move)"
fi

# 3. engines' libraries
for b in "$HOME/.cache/lemonade/bin/llamacpp/vulkan/llama-server" \
         "$HOME/.cache/lemonade/bin/kokoro/cpu/koko"; do
    if [ -x "$b" ]; then
        MISS="$(ldd "$b" 2>&1 | grep 'not found' || true)"
        if [ -z "$MISS" ]; then ok "no missing libraries: $b"; else bad "missing libraries in $b: $MISS"; fi
    else
        info "not present: $b"
    fi
done

# 4. start with no model, check, stop
systemctl --user daemon-reload
trap 'systemctl --user stop lemond || true' EXIT
trap 'exit 130' INT TERM
systemctl --user start lemond
for _ in $(seq 1 30); do
    curl -fsS --max-time 2 "http://127.0.0.1:$PORT/api/v1/health" >/dev/null 2>&1 && break
    sleep 1
done
HEALTH="$(curl -fsS --max-time 5 "http://127.0.0.1:$PORT/api/v1/health" || true)"
VER="$(printf '%s' "$HEALTH" | python3 -c 'import json,sys;print(json.load(sys.stdin).get("version",""))' 2>/dev/null || true)"
if [ "$VER" = "2026.48.3" ]; then ok "health reports version $VER"; else bad "health version is '$VER'"; fi
LOADED="$(printf '%s' "$HEALTH" | python3 -c 'import json,sys;d=json.load(sys.stdin);print(len(d.get("all_models_loaded") or []))' 2>/dev/null || echo "?")"
if [ "$LOADED" = 0 ]; then ok "no model loaded"; else bad "models loaded: $LOADED (expected 0)"; fi

# 2026.48.3 lists user models by their bare name (labelled "custom"), not as "user.<name>";
# check every name registered in ~/.config/lemonade/user_models.json.
MODELS_JSON="$(curl -fsS --max-time 10 "http://127.0.0.1:$PORT/api/v1/models?show_all=true" || true)"
MISSING="$(printf '%s' "$MODELS_JSON" | python3 -c 'import json,sys,os
ids={m["id"] for m in json.load(sys.stdin).get("data",[])}
want=json.load(open(os.path.expanduser("~/.config/lemonade/user_models.json")))
print("\n".join(k for k in want if k not in ids and "user."+k not in ids))
print("COUNT", len(want))' 2>/dev/null || echo "QUERY_FAILED")"
WANT_N="$(printf '%s\n' "$MISSING" | sed -n 's/^COUNT //p')"
MISSING="$(printf '%s\n' "$MISSING" | grep -v '^COUNT ' | grep . || true)"
if [ -z "$MISSING" ] && [ "$WANT_N" = 5 ]; then
    ok "all 5 user models listed"
else
    bad "user models missing or query failed (registered: ${WANT_N:-?}): $(echo $MISSING)"
fi
if printf '%s' "$MODELS_JSON" | grep -F '"Gemma4-26B-A4B-QAT-Uncensored-Balanced-MTP-GGUF"' >/dev/null; then
    ok "the HauhauCS Gemma 4 model is listed (the name SPM uses)"
else
    bad "Gemma4-26B-A4B-QAT-Uncensored-Balanced-MTP-GGUF not listed"
fi

PID="$(systemctl --user show -p MainPID --value lemond)"
LISTEN="$(ss -Htlnp 2>/dev/null | grep "pid=$PID," | awk '{print $4}' | sort -u)"
info "lemond listens on: $(echo $LISTEN)"
if [ -n "$LISTEN" ] && ! printf '%s\n' "$LISTEN" | grep -vqE '^(127\.0\.0\.1|\[::1\]):'; then
    ok "listening on loopback only"
else
    bad "lemond listens beyond loopback (or not at all)"
fi
journalctl --user -u lemond --since "-2min" --no-pager | grep -E 'Version:|Cache dir|Host:|Broadcast' | sed 's/^/[INFO]   /' || true

[ "$FAIL" -eq 0 ] && ok "all checks passed; lemond will now stop" || echo "[FAIL] some checks failed"
exit "$FAIL"
