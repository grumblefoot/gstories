#!/usr/bin/env bash
# Installs Gatehouse on AMDServer. A template for review: the owner runs it, on that machine only.
#
#   gatehouse-install.sh GATEHOUSE_DIR WHEELS_DIR
#
# GATEHOUSE_DIR is the reviewed gatehouse/ folder. WHEELS_DIR holds the wheels of cryptography,
# httpx and what they need, staged off the machine, and a SHA256SUMS that names each one.
#
# It may be run again, for instance to install new code. It never replaces a record, a log, the
# whitelist or a configuration, and never makes a lost record anew: that would hide the loss, and an
# empty google_ids.jsonl would let other Google accounts in (GH-R3).
#
# It doesn't start anything, and doesn't touch the firewall or the outbound rules. Those rules
# (egress-rules.service) must know gh-home, gh-front and gh-watcher before the first start.
set -euo pipefail
umask 077

die() {
    echo "[gatehouse] STOPPED: $*" >&2
    exit 1
}
say() { echo "[gatehouse] $*"; }

[[ "$(id -u)" == 0 ]] || die "run this as root"
[[ $# == 2 ]] || die "usage: gatehouse-install.sh GATEHOUSE_DIR WHEELS_DIR"
SOURCE="$(realpath -e -- "$1")"
WHEELS="$(realpath -e -- "$2")"
[[ -f "$SOURCE/src/gatehouse/front_main.py" ]] || die "no Gatehouse source in the first folder"
[[ -f "$WHEELS/SHA256SUMS" ]] || die "no SHA256SUMS in the second folder"

LIB=/usr/local/lib/gatehouse
ETC=/etc/gatehouse
STATE=/var/lib/gatehouse
LOGS=/var/log/gatehouse
UNITS=/etc/systemd/system

# --- 1. Accounts ---------------------------------------------------------------------------------
say "1/6 Accounts"
for group in gh-channel gh-logs; do
    getent group "$group" >/dev/null || groupadd --system "$group"
done
for user in gh-home gh-front gh-watcher; do
    if ! getent passwd "$user" >/dev/null; then
        useradd --system --user-group --no-create-home --home-dir /nonexistent \
            --shell /usr/sbin/nologin "$user"
    fi
done
usermod --append --groups gh-channel gh-home
usermod --append --groups gh-channel gh-front
# gh-logs reads all three logs. Only the watcher is in it.
usermod --append --groups gh-logs gh-watcher

# --- 2. Code: root's, readable by all, writable by no gh- account (GH-R27) ------------------------
say "2/6 Code"
(cd "$WHEELS" && sha256sum --check --strict --quiet SHA256SUMS) ||
    die "a wheel is not the staged one"
for wheel in "$WHEELS"/*.whl; do
    awk '{print $2}' "$WHEELS/SHA256SUMS" | grep -qxF -- "$(basename -- "$wheel")" || die "a wheel isn't in SHA256SUMS"
done
install -d -o root -g root -m 0755 "$LIB"
NEW="$(mktemp -d "$LIB/.new.XXXXXXXX")"
trap 'rm -rf -- "$NEW"' EXIT
install -d "$NEW/src/gatehouse"
install -m 0644 "$SOURCE"/src/gatehouse/*.py "$NEW/src/gatehouse/"
# -P: nothing in the folder this is run from may pass for a module.
python3 -P -m pip --isolated --disable-pip-version-check install --quiet --no-cache-dir \
    --no-index --find-links "$WHEELS" --only-binary=:all: --no-compile \
    --target "$NEW/deps" cryptography httpx
chown -R root:root "$NEW"
find "$NEW" -type d -exec chmod 0755 {} +
find "$NEW" -type f -exec chmod 0644 {} +
for part in src deps; do
    rm -rf -- "${LIB:?}/$part.old"
    [[ ! -e "$LIB/$part" ]] || mv -T -- "$LIB/$part" "$LIB/$part.old"
    mv -T -- "$NEW/$part" "$LIB/$part"
    rm -rf -- "${LIB:?}/$part.old"
done

# --- 3. Configuration: root's --------------------------------------------------------------------
say "3/6 Configuration in $ETC"
install -d -o root -g root -m 0755 "$ETC"
install -d -o root -g root -m 0700 "$ETC/secrets" "$ETC/tls"

# owner_file PATH: makes a root:root 0644 file from standard input, unless there is one.
owner_file() {
    local path="$1" temporary
    [[ ! -L "$path" ]] || die "$path is a symlink"
    if [[ -e "$path" ]]; then
        cat >/dev/null
        return
    fi
    temporary="$(mktemp "$(dirname -- "$path")/.new.XXXXXXXX")"
    cat >"$temporary"
    chown root:root "$temporary"
    chmod 0644 "$temporary"
    mv -T -- "$temporary" "$path"
}

owner_file "$ETC/whitelist.json" <<'JSON'
{"version": 1, "services": [], "users": []}
JSON
owner_file "$ETC/approved_passkeys.json" <<'JSON'
{"version": 1, "passkeys": []}
JSON
owner_file "$ETC/home.json.example" <<'JSON'
{
  "home_origin": "https://gatehouse.example.com:8443",
  "confirm_origin": "https://gatehouse.example.com:8446",
  "client_id": "REPLACE-ME.apps.googleusercontent.com",
  "client_secret_file": null,
  "socket_path": "/run/gatehouse/home.sock",
  "front_user": "gh-front",
  "whitelist_path": "/etc/gatehouse/whitelist.json",
  "google_ids_path": "/var/lib/gatehouse/home/google_ids.jsonl",
  "event_log_path": "/var/log/gatehouse/home.jsonl"
}
JSON
owner_file "$ETC/front.json.example" <<'JSON'
{
  "home_origin": "https://gatehouse.example.com:8443",
  "confirm_origin": "https://gatehouse.example.com:8446",
  "proxied_origin": "https://gatehouse.example.com:8444",
  "api_port": 8445,
  "listen_address": "192.0.2.1",
  "rp_id": "gatehouse.example.com",
  "provider_prefix": "https://accounts.google.com/",
  "tls_cert_path": "/run/credentials/gatehouse-front.service/tls_cert",
  "tls_key_path": "/run/credentials/gatehouse-front.service/tls_key",
  "socket_path": "/run/gatehouse/home.sock",
  "home_user": "gh-home",
  "whitelist_path": "/etc/gatehouse/whitelist.json",
  "approved_passkeys_path": "/etc/gatehouse/approved_passkeys.json",
  "waiting_passkeys_path": "/var/lib/gatehouse/front/waiting_passkeys.json",
  "keys_path": "/var/lib/gatehouse/front/keys.json",
  "source_key_path": "/var/lib/gatehouse/front/source.key",
  "known_devices_path": "/var/lib/gatehouse/front/known_devices.json",
  "event_log_path": "/var/log/gatehouse/front.jsonl",
  "allowlist_path": "/etc/gatehouse/allowlist.json",
  "proxied_service": "stories",
  "user_upstreams": {"u_sample01": {"address": "127.0.0.1", "port": 18001}},
  "spm_upstreams": {"u_sample01": {"address": "127.0.0.1", "port": 19001}}
}
JSON
owner_file "$ETC/watcher.json" <<'JSON'
{
  "logs": {
    "home": "/var/log/gatehouse/home.jsonl",
    "front": "/var/log/gatehouse/front.jsonl",
    "owner_admin": "/var/log/gatehouse/owner_admin.jsonl"
  },
  "watched": {
    "whitelist": "/etc/gatehouse/whitelist.json",
    "approved_passkeys": "/etc/gatehouse/approved_passkeys.json",
    "config_home": "/etc/gatehouse/home.json",
    "config_front": "/etc/gatehouse/front.json",
    "config_watcher": "/etc/gatehouse/watcher.json",
    "allowlist": "/etc/gatehouse/allowlist.json",
    "unit_home": "/etc/systemd/system/gatehouse-home.service",
    "unit_front": "/etc/systemd/system/gatehouse-front.service",
    "unit_watcher": "/etc/systemd/system/gatehouse-watcher.service",
    "code": "/usr/local/lib/gatehouse/src",
    "deps": "/usr/local/lib/gatehouse/deps"
  },
  "output_path": "/var/lib/gatehouse/watcher/output.jsonl",
  "state_path": "/var/lib/gatehouse/watcher/state.json",
  "poll_interval_s": 2
}
JSON

# --- 4. Records ----------------------------------------------------------------------------------
say "4/6 Records in $STATE"
install -d -o root -g root -m 0755 "$STATE"

# A folder of records is filled aside and moved into place whole, so a run that broke off leaves
# none. One that is there already keeps its files, and has to have all of them.
if [[ ! -e "$STATE/home" ]]; then
    part="$(mktemp -d "$STATE/.new.XXXXXXXX")"
    install -o gh-home -g gh-home -m 0600 /dev/null "$part/google_ids.jsonl"
    # Root's folder: `home` can add to the record in it, and make or replace nothing.
    chown root:gh-home "$part"
    chmod 0750 "$part"
    mv -T -- "$part" "$STATE/home"
fi
GOOGLE_IDS="$STATE/home/google_ids.jsonl"
[[ -f "$GOOGLE_IDS" && ! -L "$GOOGLE_IDS" ]] || die "$GOOGLE_IDS is lost; restore it"
# The kernel lets `home` add lines and nothing else, and only root can lift that (GH-R3).
chattr +a "$GOOGLE_IDS"
[[ "$(lsattr -- "$GOOGLE_IDS" | cut -d' ' -f1)" == *a* ]] || die "$GOOGLE_IDS isn't append-only"

if [[ ! -e "$STATE/front" ]]; then
    part="$(mktemp -d "$STATE/.new.XXXXXXXX")"
    echo '{"version":1,"devices":{}}' >"$part/known_devices.json"
    echo '{"version":1,"waiting":{}}' >"$part/waiting_passkeys.json"
    echo '{"version":1,"keys":{}}' >"$part/keys.json"
    # 32 random bytes, written as the 64 hex characters that `front` reads.
    od -An -v -N32 -tx1 /dev/urandom | tr -d ' \n' >"$part/source.key"
    [[ "$(wc -c <"$part/source.key")" == 64 ]] || die "the source key came out wrong"
    chmod 0600 "$part"/*
    chmod 0700 "$part"
    chown -R gh-front:gh-front "$part"
    mv -T -- "$part" "$STATE/front"
fi
for name in known_devices.json waiting_passkeys.json keys.json source.key; do
    [[ -f "$STATE/front/$name" && ! -L "$STATE/front/$name" ]] ||
        die "$STATE/front/$name is lost; restore it"
done
# The watcher makes its own files. The admin machine fetches output.jsonl from here.
[[ -e "$STATE/watcher" ]] || install -d -o gh-watcher -g gh-watcher -m 0750 "$STATE/watcher"

# --- 5. Event logs: each written by one account, all read by the watcher --------------------------
say "5/6 Event logs in $LOGS"
# Root's folder, so no service can rename or remove a log. To rotate one, rename it to <name>.1 and
# make a new one with the same owner and mode.
install -d -o root -g root -m 0755 "$LOGS"
while read -r name writer; do
    log="$LOGS/$name.jsonl"
    [[ ! -L "$log" ]] || die "$log is a symlink"
    [[ -e "$log" ]] || install -o "$writer" -g gh-logs -m 0640 /dev/null "$log"
done <<'LIST'
home gh-home
front gh-front
owner_admin root
LIST

# --- 6. Units ------------------------------------------------------------------------------------
say "6/6 Units"
for name in home front watcher; do
    install -o root -g root -m 0644 "$SOURCE/deploy/gatehouse-$name.service" "$UNITS/"
done
restorecon -RF "$LIB" "$ETC" "$STATE" "$LOGS" "$UNITS"/gatehouse-*.service 2>/dev/null || true
systemctl daemon-reload

cat <<'TEXT'
[gatehouse] Installed. Nothing was started. Still to do by hand, as root:
  1. /etc/gatehouse/secrets/google_client_secret   root:root 0400
  2. /etc/gatehouse/tls/cert.pem and key.pem       root:root 0400
  3. /etc/gatehouse/allowlist.json                 root:root 0644, SillyTavern's reviewed routes
  4. home.json and front.json from the .example files, root:root 0644
  5. The people and services in whitelist.json (GH-R5: 2-Step Verification confirmed first)
  6. Outbound rules for gh-home, gh-front and gh-watcher in egress-rules.service
Then start gatehouse-watcher, gatehouse-home and gatehouse-front, in that order.
TEXT
