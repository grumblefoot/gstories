#!/usr/bin/env bash
# Plan E step 7a — P4: Provision SillyTavern admin and non-admin user accounts,
# configure each account for SPM (127.0.0.1:5051/v1, 262k context, 8 X-SPM-* headers),
# and re-lock all non-chat content folders via st-lock-content.sh.
#
# Generic script: holds NO account names, secrets, or IP addresses.
#
# Usage (on AMDServer, as root):
#   sudo bash p4_setup_accounts.sh --admin <admin-handle> <user1> [user2 ...]

set -euo pipefail

if [[ "$(id -u)" -ne 0 ]]; then
  echo "ERROR: run as root (sudo)" >&2
  exit 1
fi

ADMIN_HANDLE="admin"
if [[ "${1:-}" == "--admin" ]]; then
  ADMIN_HANDLE="${2:?Missing admin handle}"
  shift 2
fi
USERS=("$@")
if [[ "${#USERS[@]}" -eq 0 ]]; then
  echo "Usage: sudo bash p4_setup_accounts.sh [--admin <handle>] <user1> [user2 ...]" >&2
  exit 1
fi

ADMIN_PW_FILE="/etc/gstories/secrets/st_admin.password"
if [[ ! -f "${ADMIN_PW_FILE}" ]]; then
  (umask 0177 && openssl rand -hex 20 > "${ADMIN_PW_FILE}")
  chown root:root "${ADMIN_PW_FILE}"
  chmod 0600 "${ADMIN_PW_FILE}"
fi

CTX_SIZE="${CTX_SIZE:-262144}"
MAX_TOKENS="${MAX_TOKENS:-4096}"
SPM_URL="${SPM_URL:-http://127.0.0.1:5051/v1}"

python3 - "${ADMIN_HANDLE}" "${ADMIN_PW_FILE}" "${CTX_SIZE}" "${MAX_TOKENS}" "${SPM_URL}" "${USERS[@]}" <<'PYEOF'
import http.cookiejar, json, os, sys, urllib.error, urllib.request

admin_handle = sys.argv[1]
pw_file = sys.argv[2]
ctx_size = int(sys.argv[3])
max_tokens = int(sys.argv[4])
spm_url = sys.argv[5]
user_names = sys.argv[6:]

admin_pw = open(pw_file, "r", encoding="utf-8").read().strip()
assert len(admin_pw) >= 16

SPM_HEADERS = "\n".join([
    'X-SPM-Chat-ID: "{{spmChatId}}"',
    'X-SPM-Parent-Chat: "{{spmParentChat}}"',
    'X-SPM-Gen-Type: "{{spmGenType}}"',
    'X-SPM-User-Turns: "{{spmUserTurns}}"',
    'X-SPM-Char: "{{spmChar}}"',
    'X-SPM-Shadow: "{{spmShadow}}"',
    'X-SPM-User: "{{spmUser}}"',
    'X-SPM-Card: "{{spmCard}}"',
])

def make_client():
    cj = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    def req(method, path, body=None, csrf=None):
        hdrs = {"Content-Type": "application/json"}
        if csrf:
            hdrs["X-CSRF-Token"] = csrf
        data = json.dumps(body).encode() if body is not None else None
        r = urllib.request.Request(f"http://127.0.0.1:8001{path}", data=data, headers=hdrs, method=method)
        try:
            with opener.open(r, timeout=30) as resp:
                return resp.status, resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", errors="replace")
    return req

req = make_client()
_, b = req("GET", "/csrf-token")
csrf = json.loads(b)["token"]

# Try logging in as configured admin first, else bootstrap from default-user
s, _ = req("POST", "/api/users/login", {"handle": admin_handle.lower(), "password": admin_pw}, csrf=csrf)
bootstrapped = False
if s != 200:
    s_def, _ = req("POST", "/api/users/login", {"handle": "default-user", "password": ""}, csrf=csrf)
    if s_def != 200:
        s_def, _ = req("POST", "/api/users/login", {"handle": "default-user", "password": admin_pw}, csrf=csrf)
    assert s_def == 200, f"Could not log in as {admin_handle} or default-user"
    bootstrapped = True

_, b = req("GET", "/csrf-token")
csrf = json.loads(b)["token"]

if bootstrapped:
    s_c, b_c = req("POST", "/api/users/create", {
        "handle": admin_handle,
        "name": admin_handle,
        "password": admin_pw,
        "admin": True,
    }, csrf=csrf)
    assert s_c in (200, 409), f"Failed creating admin: {s_c} {b_c}"
    # Switch to the new admin session and disable default-user (also protect it with password)
    req("POST", "/api/users/change-password", {"oldPassword": "", "newPassword": admin_pw}, csrf=csrf)
    req("POST", "/api/users/logout", {}, csrf=csrf)
    req = make_client()
    _, b = req("GET", "/csrf-token")
    csrf = json.loads(b)["token"]
    s_a, _ = req("POST", "/api/users/login", {"handle": admin_handle.lower(), "password": admin_pw}, csrf=csrf)
    assert s_a == 200, f"Login as new admin failed: {s_a}"
    _, b = req("GET", "/csrf-token")
    csrf = json.loads(b)["token"]
    req("POST", "/api/users/disable", {"handle": "default-user"}, csrf=csrf)

created_handles = [admin_handle.lower()]
for name in user_names:
    s_u, b_u = req("POST", "/api/users/create", {
        "handle": name,
        "name": name,
        "password": "",
        "admin": False,
    }, csrf=csrf)
    assert s_u in (200, 409), f"Failed creating user: {s_u} {b_u}"
    created_handles.append(name.lower())

print(f"Provisioned {len(created_handles)} accounts (1 admin + {len(user_names)} non-admin); default-user disabled.")

# Configure settings.json for every provisioned account (262k context, 127.0.0.1:5051/v1, 8 X-SPM-* headers)
for handle in created_handles:
    s_path = f"/var/lib/st/data/{handle}/settings.json"
    if os.path.exists(s_path):
        cfg = json.loads(open(s_path, "r", encoding="utf-8").read())
    else:
        cfg = {}
    cfg["main_api"] = "openai"
    oai = cfg.setdefault("oai_settings", {})
    oai["chat_completion_source"] = "custom"
    oai["custom_url"] = spm_url
    oai["custom_model"] = "gstories-chat"
    oai["openai_max_context"] = ctx_size
    oai["openai_max_tokens"] = max_tokens
    oai["stream_openai"] = True
    oai["custom_include_headers"] = SPM_HEADERS
    with open(s_path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=4)
    st_stat = os.stat(f"/var/lib/st/data/{handle}")
    os.chown(s_path, st_stat.st_uid, st_stat.st_gid)
    os.chmod(s_path, 0o640)
print(f"Configured SPM settings (ctx={ctx_size}, max_tokens={max_tokens}, url={spm_url}) on {len(created_handles)} accounts.")
PYEOF

# Re-lock all non-chat content folders across all accounts (including newly created ones)
/usr/local/sbin/st-lock-content.sh
systemctl restart sillytavern.service
for _ in $(seq 1 30); do
  curl -fsS http://127.0.0.1:8001/csrf-token >/dev/null 2>&1 && break
  sleep 1
done
echo "[p4_setup_accounts] Done."

