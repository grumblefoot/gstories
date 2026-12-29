"""The home page and its files (CONTRACT.md section 3.2, GH-R10 to GH-R13).

The page is the same for everybody. `home.js` asks `/api/me` who is there, and shows the answer with
`textContent` and copies of the page's own templates only. Everything works under the strict policy
of section 4.4: no inline script or style, and nothing from outside.
"""

from __future__ import annotations

import html
from types import MappingProxyType

from .refusals import check_origin

__all__ = ["STATIC_FILES", "render_home_page"]


def render_home_page(confirm_origin: str) -> bytes:
    """The body of `/`. The confirm origin comes from the configuration, never from a request."""
    return _PAGE.format(confirm=html.escape(check_origin(confirm_origin))).encode("utf-8")


_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="gatehouse_confirm" content="{confirm}">
<link rel="icon" href="/static/icon.svg">
<link rel="stylesheet" href="/static/home.css">
<script defer src="/static/home.js"></script>
<title>Gatehouse</title>
</head>
<body>
<header class="band">
<div class="row">
<strong>Gatehouse</strong>
<div id="account" class="row" hidden>
<button type="button" id="end-all">End all my sessions</button>
<button type="button" id="sign-out">Sign out</button>
</div>
</div>
</header>
<main>
<section id="gate" aria-labelledby="title">
<svg id="picture" viewBox="0 0 600 700" preserveAspectRatio="xMidYMax slice" aria-hidden="true">
<defs>
<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
<stop stop-color="#0f4c52"/><stop offset="1" stop-color="#4b9a97"/>
</linearGradient>
<linearGradient id="glow" x1="0" y1="0" x2="0" y2="1">
<stop stop-color="#ffdd7d"/><stop offset="1" stop-color="#ffb52e"/>
</linearGradient>
</defs>
<path fill="url(#sky)" d="M0 0h600v700H0z"/>
<circle cx="478" cy="112" r="34" fill="#f3f7ea"/>
<circle cx="492" cy="103" r="30" fill="#1b5b61"/>
<path fill="#3a8583" d="M0 470q90-70 190-30t200-20 210 10v270H0z"/>
<path fill="#266c6d" d="M0 540q120-50 260-20t340-30v210H0z"/>
<path fill="#dfe8e2" d="M96 250h110v330H96zM394 250h110v330H394zM206 320h188v260H206z"/>
<path fill="#b8c9c4" d="M176 250h30v330h-30zM474 250h30v330h-30zM206 320h188v22H206z"/>
<path fill="#dfe8e2" d="M88 222h22v28H88zm34 0h22v28h-22zm34 0h22v28h-22zm34 0h24v28h-24z"/>
<path fill="#dfe8e2" d="M386 222h22v28h-22zm34 0h22v28h-22zm34 0h22v28h-22zm34 0h24v28h-24z"/>
<path fill="#dfe8e2" d="M214 298h22v24h-22zm50 0h22v24h-22zm50 0h22v24h-22zm50 0h22v24h-22z"/>
<path fill="#9fb4af" d="M234 580V446a66 66 0 0 1 132 0v134z"/>
<path fill="url(#glow)" d="M246 580V448a54 54 0 0 1 108 0v132z"/>
<path fill="#0f4c52" d="M139 310a12 12 0 0 1 24 0v44h-24zM437 310a12 12 0 0 1 24 0v44h-24z"/>
<path fill="#ffc93c" d="M143 314a8 8 0 0 1 16 0v36h-16z"/>
<path fill="#1b5256" d="M0 580h600v120H0z"/>
<path fill="#ffd566" d="M246 580h108l92 120H154z"/>
<path fill="#e9b13c" d="M326 580h28l92 120h-72z"/>
<path fill="#0f3a3e" d="M214 430h16v6h-6v8h-10zM370 430h16v14h-10v-8h-6z"/>
<path fill="#ffc93c" d="M210 444h18l-3 24h-12zM372 444h18l-3 24h-12z"/>
</svg>
<div id="panel">
<h1 id="title">Gatehouse</h1>
<p id="lead" aria-live="polite">Checking whether you are signed in…</p>
<noscript><p>This page needs JavaScript.</p></noscript>
<p id="sign-in" hidden><a class="button" href="/auth/start">Sign in with Google</a></p>
<p id="retry" hidden><a class="button" href="/">Try again</a></p>
<section id="doors" aria-label="Your services" hidden>
<ul id="door-list"></ul>
</section>
</div>
</section>
<section id="key" aria-labelledby="key-title" hidden>
<div>
<h2 id="key-title">SPM key</h2>
<p class="soft">Lets one other app, such as SillyTavern on your own computer, use your SPM.</p>
<div aria-live="polite">
<p id="key-state">Checking your key…</p>
<p id="key-used" class="soft" hidden></p>
</div>
</div>
<div id="key-actions" class="row"></div>
<details id="connect">
<summary>Connect another app</summary>
<dl>
<dt>Type</dt><dd>OpenAI-compatible</dd>
<dt>Address</dt><dd id="key-url"></dd>
<dt>Key</dt><dd>the one you saved when you made it</dd>
</dl>
<p class="soft">One request at a time. Lost the key? Replace it. Signing out or ending your
sessions doesn’t stop a key; revoking it does.</p>
</details>
</section>
<p id="notice">Gatehouse is an alpha. Chats are logged, may be read for development, and may be
wiped at any time.</p>
</main>
<p id="status" role="status"></p>
<template id="door-proxied">
<li><a class="door">
<svg viewBox="0 0 122 160" aria-hidden="true">
<path fill="#dfe8e2" d="M0 160V61a61 61 0 0 1 122 0v99z"/>
<path fill="#ffc93c" d="M12 160V61a49 49 0 0 1 98 0v99z"/>
<g class="leaf">
<path fill="#b4532f" d="M12 160V61a49 49 0 0 1 98 0v99z"/>
<path fill="#fff" d="M36 74h50a8 8 0 0 1 8 8v24a8 8 0 0 1-8 8H58l-14 13v-13h-8a8 8 0 0 1-8-8V82a8 8 0 0 1 8-8z"/>
<path stroke="#b4532f" stroke-width="5" stroke-linecap="round" d="M42 88h38M42 100h24"/>
<circle cx="99" cy="136" r="4" fill="#ffc93c"/>
</g>
</svg>
<span><b class="name"></b> <span>Your own space. You are signed in already.</span> <i>Open</i></span>
</a></li>
</template>
<template id="door-link">
<li><a class="door" rel="noopener noreferrer">
<svg viewBox="0 0 122 160" aria-hidden="true">
<path fill="#dfe8e2" d="M0 160V61a61 61 0 0 1 122 0v99z"/>
<path fill="#ffc93c" d="M12 160V61a49 49 0 0 1 98 0v99z"/>
<g class="leaf">
<path fill="#2b6f8f" d="M12 160V61a49 49 0 0 1 98 0v99z"/>
<path fill="#fff" d="M38 66h34l16 16v48H38z"/>
<path fill="#bcd5df" d="M72 66l16 16H72z"/>
<rect x="52" y="98" width="24" height="19" rx="3" fill="#2b6f8f"/>
<path fill="none" stroke="#2b6f8f" stroke-width="5" d="M57 99v-6a7 7 0 0 1 14 0v6"/>
<circle cx="99" cy="136" r="4" fill="#ffc93c"/>
</g>
</svg>
<span><b class="name"></b> <span>A separate site with its own sign-in.</span> <i>Open</i></span>
</a></li>
</template>
</body>
</html>
"""

_CSS = """:root {
  color-scheme: light dark;
  --bg: light-dark(#fff, #0d1f22);
  --ink: light-dark(#11292c, #eaf3f2);
  --soft: light-dark(#4a6265, #a9c0c0);
  --line: light-dark(#6b8487, #6b8a8d);
  --act: light-dark(#0f4c52, #ffc93c);
  --act-ink: light-dark(#fff, #11292c);
  --bad: light-dark(#a3271c, #ff9d8f);
}
* { box-sizing: border-box; min-width: 0; }
[hidden] { display: none !important; }
body {
  margin: 0;
  min-height: 100vh;
  display: flex;
  flex-direction: column;
  background: var(--bg);
  color: var(--ink);
  font: 16px/1.55 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
  overflow-wrap: anywhere;
}
h1 {
  font-size: clamp(32px, 5vw, 46px);
  line-height: 1.05;
  margin: 0 0 14px;
  letter-spacing: -0.02em;
  text-wrap: balance;
}
h2 { font-size: 23px; line-height: 1.2; margin: 0 0 6px; }
p { margin: 0 0 14px; max-width: 62ch; }
.soft { color: var(--soft); }
.row { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
:focus-visible { outline: 3px solid var(--act); outline-offset: 3px; }

button, .button {
  display: inline-block;
  font: inherit;
  font-weight: 650;
  min-height: 46px;
  padding: 9px 18px;
  border: 2px solid var(--act);
  border-radius: 9px;
  background: var(--act);
  color: var(--act-ink);
  text-decoration: none;
  cursor: pointer;
}
header button, .button.renew, .button.replace {
  background: transparent;
  color: var(--ink);
  border-color: var(--line);
}
header button:hover, .button.renew:hover, .button.replace:hover { border-color: var(--ink); }
.button.revoke { background: transparent; color: var(--bad); border-color: var(--bad); }
button:disabled { opacity: 0.6; cursor: default; }

/* The teal bands look the same in the light and the dark scheme. */
.band, .signed-in #gate {
  --ink: #fff;
  --line: #7fadb0;
  --act: #ffc93c;
  --act-ink: #11292c;
  background: #0f4c52;
  color: var(--ink);
}
header { padding: 14px max(16px, 5vw); }
header > .row { max-width: 1100px; min-height: 46px; margin: auto; }
header strong { font-size: 19px; margin-right: auto; }

main { flex: 1; display: flex; flex-direction: column; }
#gate { flex: 1; display: grid; grid-template-columns: minmax(0, 1.1fr) minmax(0, 1fr); }
#picture { width: 100%; height: 100%; min-height: 300px; display: block; background: #17626a; }
#panel { align-self: center; width: 100%; max-width: 620px; padding: 36px clamp(20px, 5vw, 72px); }

.signed-in #gate { flex: none; display: block; padding: 22px max(16px, 5vw) 40px; }
.signed-in #picture { display: none; }
.signed-in #panel { max-width: 1100px; margin: auto; padding: 0; }
.signed-in #panel > :last-child, .signed-in h1 { margin-bottom: 0; }

#doors { margin-top: 26px; }
#door-list {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 300px), 1fr));
  gap: 26px;
  margin: 0;
  padding: 0;
  list-style: none;
}
.door {
  display: grid;
  grid-template-columns: 132px minmax(0, 1fr);
  gap: 20px;
  align-items: center;
  border-radius: 14px;
  color: inherit;
  text-decoration: none;
}
.door svg { width: 100%; display: block; }
.door .leaf { transition: transform 0.25s; transform-origin: 12px 0; }
.door:hover .leaf, .door:focus-visible .leaf { transform: scaleX(0.62); }
.door span, .door b, .door i { display: block; }
.door b { font-size: 23px; line-height: 1.2; margin-bottom: 4px; }
.door i { font-style: normal; font-weight: 650; color: var(--act); margin-top: 8px; }

#key {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 18px 32px;
  align-items: end;
  width: calc(100% - 2 * max(16px, 5vw));
  max-width: 1100px;
  margin: 36px auto 0;
  padding-bottom: 28px;
  border-bottom: 1px solid var(--line);
}
#key p { margin-bottom: 6px; }
#key-state { font-weight: 650; }
details { grid-column: 1 / -1; }
summary { cursor: pointer; font-weight: 650; padding: 10px 0; }
dl { display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: 6px 18px; margin: 0 0 8px; }
dt { color: var(--soft); }
dd { margin: 0; font-family: ui-monospace, Consolas, monospace; }

#notice {
  width: calc(100% - 2 * max(16px, 5vw));
  max-width: 1100px;
  margin: 24px auto 48px;
}
#status {
  position: fixed;
  left: 16px;
  right: 16px;
  bottom: 22px;
  width: fit-content;
  margin: 0 auto;
  padding: 12px 18px;
  border-radius: 9px;
  background: var(--ink);
  color: var(--bg);
}
#status:empty { padding: 0; }

@media (max-width: 760px) {
  #gate { grid-template-columns: minmax(0, 1fr); grid-template-rows: auto 1fr; }
  #picture { height: 270px; min-height: 0; }
  #panel { align-self: start; }
  #key { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 480px) {
  header strong { flex: 1 0 100%; }
  .door { grid-template-columns: 96px minmax(0, 1fr); gap: 14px; }
}
@media (prefers-reduced-motion: reduce) {
  .door .leaf { transition: none; }
}
"""

_JS = """"use strict";

const byId = (id) => document.getElementById(id);
const show = (id) => { byId(id).hidden = false; };
const confirmOrigin = document.querySelector('meta[name="gatehouse_confirm"]').content;

// The refusal of someone who isn't signed in, or no longer.
class RefusedError extends Error {}

const answerOf = async (reply) => {
  if (reply.status === 404) throw new RefusedError();
  if (!reply.ok) throw new Error("unavailable");
  return reply.json();
};

const get = async (path) => answerOf(await fetch(path, { credentials: "same-origin" }));

// Services

const addDoor = (service) => {
  try {
    if (typeof service.url !== "string" || new URL(service.url).protocol !== "https:") return;
  } catch { return; }
  const door = byId(`door-${service.kind}`).content.cloneNode(true);
  door.querySelector("a").href = service.url;
  door.querySelector(".name").textContent = service.name;
  byId("door-list").append(door);
};

// The SPM key. Each action is only a link: the confirm site says what it does, and does it.

const KEY_ACTIONS = {
  none: [["issue", "Create a key"]],
  active: [["renew", "Renew"], ["replace", "Replace"], ["revoke", "Revoke"]],
  expired: [["issue", "Create a new key"], ["revoke", "Revoke"]],
};

const dayText = (value) =>
  new Date(value).toLocaleDateString("en-GB", {
    day: "numeric", month: "long", year: "numeric", timeZone: "UTC",
  });

const keyText = (key) => {
  if (key.state === "none") return "You have no key yet.";
  const verb = key.state === "active" ? "works until" : "expired on";
  return `gst_…${key.last_four} ${verb} ${dayText(key.expires)}.`;
};

const showKey = async (service) => {
  byId("key-url").textContent = service.url;
  show("key");
  try {
    const key = await get("/api/key");
    const links = KEY_ACTIONS[key.state].map(([action, label]) => {
      const link = document.createElement("a");
      link.className = `button ${action}`;
      link.href = `${confirmOrigin}/key?action=${action}`;
      link.textContent = label;
      return link;
    });
    byId("key-state").textContent = keyText(key);
    if (key.state !== "none") {
      byId("key-used").textContent =
        key.last_used_day ? `Last used on ${dayText(key.last_used_day)}.` : "Not used yet.";
      show("key-used");
    }
    byId("key-actions").replaceChildren(...links);
  } catch {
    byId("key-state").textContent = "Your key can't be shown right now. Reload the page.";
  }
};

// Sessions

const endSession = (path) => async () => {
  const buttons = [byId("sign-out"), byId("end-all")];
  for (const button of buttons) button.disabled = true;
  byId("status").textContent = "";
  try {
    let session = null;
    try {
      session = await get("/api/session");
    } catch (error) {
      if (!(error instanceof RefusedError)) throw error; // refused: it has ended already
    }
    if (session !== null) {
      await answerOf(await fetch(path, {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", "Gatehouse-CSRF": session.csrf },
        body: "{}",
      }));
    }
    location.replace("/");
  } catch {
    byId("status").textContent = "That didn't work. You may still be signed in. Try again.";
    for (const button of buttons) button.disabled = false;
  }
};

// The two views

const showSignIn = () => {
  byId("lead").textContent =
    "By invitation only. Sign in with the Google account you were invited with.";
  show("sign-in");
};

const showHome = (me) => {
  const doors = me.services.filter(({ kind }) => kind === "proxied" || kind === "link");
  const keyed = me.services.find(({ kind }) => kind === "keyed_api");
  document.body.classList.add("signed-in");
  byId("title").textContent = `Hello, ${me.name}`;
  byId("lead").textContent =
    me.services.length ? "" : "You have no services yet. Contact the person who invited you.";
  byId("lead").hidden = me.services.length > 0;
  show("account");
  if (doors.length) {
    doors.forEach(addDoor);
    show("doors");
  }
  if (keyed) showKey(keyed);
};

const start = async () => {
  try {
    showHome(await get("/api/me"));
  } catch (error) {
    if (error instanceof RefusedError) {
      showSignIn();
    } else {
      byId("lead").textContent = "Gatehouse is unavailable right now.";
      show("retry");
    }
  }
};

byId("sign-out").addEventListener("click", endSession("/api/session/end"));
byId("end-all").addEventListener("click", endSession("/api/session/end-all"));
// A page kept by the browser's Back button may show someone who has signed out, or an old key.
window.addEventListener("pageshow", (event) => { if (event.persisted) location.reload(); });
start();
"""

_ICON = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
    '<rect width="32" height="32" rx="6" fill="#0f4c52"/>'
    '<path fill="#ffc93c" d="M8 27V15a8 8 0 0 1 16 0v12z"/></svg>'
)

# Name: content type and body.
STATIC_FILES = MappingProxyType(
    {
        "home.css": ("text/css; charset=utf-8", _CSS.encode("utf-8")),
        "home.js": ("text/javascript; charset=utf-8", _JS.encode("utf-8")),
        "icon.svg": ("image/svg+xml", _ICON.encode("utf-8")),
    }
)
