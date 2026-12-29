VERDICT: LGTM

No blocking findings. Slice 6 conforms to `SPEC.md` v0.7 (GH-R10–R13, R20, R21, R28, §8 item 6) and frozen `CONTRACT.md` v1.0 (§§2.1–2.3, 2.5, 3.2, 4.4, 5.1, 5.8–5.9, 7, 8).

### Should-fix

1. **Defense-in-depth URL scheme check in `addDoor`** ([home_page.py](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/src/gatehouse/home_page.py#L323-L328)):
   `addDoor` assigns `door.querySelector("a").href = service.url;` directly without checking that `service.url` begins with `https://`. This is **not** a blocking vulnerability because `whitelist.py` (`_url`) enforces `https://` on the server, `CONTRACT.md` §4.4 CSP (`script-src 'self'`) blocks `javascript:` navigation in the browser, and a compromised `home` already controls `/static/home.js`. Still, guarding `addDoor` with a `typeof service.url === "string" && service.url.startsWith("https://")` check before setting `.href` hardens the DOM builder against adversarial `/api/me` payloads.

### Notes

1. **Home page CSP, XSS, and basic-user UX** ([home_page.py](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/src/gatehouse/home_page.py#L18-L459)):
   - `/` is rendered once in `HomeServer.__init__` ([home_server.py](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/src/gatehouse/home_server.py#L101)) and served byte-identically regardless of `user`.
   - Zero external requests, zero inline `<script>`/`<style>`/`style=`/`on*=`, and valid `confirm_origin` escaping via `check_origin` + `html.escape`.
   - All dynamic `/api/me` and `/api/key` text is written via `textContent` with zero `innerHTML`/`outerHTML`/`document.write`; the GH-R12 alpha/logging/wipe notice (`#notice`) is static, never hidden, and untouched by `home.js`.
   - Basic users (`keyed_api` only) keep `#doors` hidden cleanly with `#key` rendered directly below; `/api/key` is fetched only when a `keyed_api` service is present; key actions link solely to `<confirm_origin>/key?action=...` matching `CONTRACT.md` §3.4 states.

2. **Unix-socket server, `SO_PEERCRED`, and `CONTRACT.md` §2.3** ([home_server.py](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/src/gatehouse/home_server.py#L64-L253)):
   - `_remove_stale_socket` uses `os.lstat` + `stat.S_ISSOCK`, refusing symlinks, files, and directories; `start()` binds and `chmod(0o660)`s before listening and passes `cleanup_socket=False` (avoiding path logging per GH-R21).
   - `accept` is synchronous, checks `SO_PEERCRED` UID (`struct.Struct("iII")[1]`) before any bytes are read, aborts the transport unread on mismatch, and emits `channel_client_refused`.
   - `_route` enforces strict framing (`max_body_bytes=0`), single valid `Gatehouse-Context` on every route except `/internal/health`, non-null `user` on `/api/me`, exact `Content-Length`, `Connection: close`, extension-matched `Content-Type`, and `404` empty body for unlisted users or unavailable whitelist on `/api/me`.

3. **Logging hygiene and test coverage** ([test_slice6_home_page.py](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/tests/test_slice6_home_page.py#L1-L1036)):
   - Neither `home_page.py` nor `home_server.py` imports `logging`/`sys`/`warnings` or calls `print`; only `EventLogger` emits logs, satisfying GH-C13.
   - `test_slice6_home_page.py` thoroughly covers GH-C6 (including WCAG contrast checks and CSP static assertions), GH-C7, GH-C13, `SO_PEERCRED` unread abort, symlink refusal, and `FrontServer <-> HomeServer` integration.
