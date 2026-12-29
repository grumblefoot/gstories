"""Google sign-in: OpenID Connect authorization code flow with state, nonce and PKCE (GH-R1, GH-R2).

Adapted from Personal Agent's `google_oidc.py`. Every refusal is one of the exceptions in
`auth_provider`, with a fixed text and never a value from Google or the visitor.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import logging
import math
import re
import secrets
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from urllib.parse import parse_qs, urlencode

import httpx
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.padding import PKCS1v15
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey, RSAPublicNumbers
from cryptography.hazmat.primitives.hashes import SHA256

from .auth_provider import (
    AttemptInvalidError,
    AuthStartResult,
    ProviderFailedError,
    RateLimitedError,
    TokenInvalidError,
    VerifiedIdentity,
)
from .whitelist import is_clean_text, strict_json

__all__ = ["GoogleOidcConfig", "GoogleOidcProvider"]

WINDOW_SECONDS = 600.0  # both the life of an attempt and the window for counting starts
MAX_STARTS_PER_SOURCE = 10
MAX_ATTEMPTS_PER_SOURCE = 10
MAX_ATTEMPTS_TOTAL = 1000

MAX_QUERY_LENGTH = 4096
HTTP_TIMEOUT_SECONDS = 10.0
CALLBACK_DEADLINE_SECONDS = 20.0
JWKS_MAX_TTL_SECONDS = 3600
JWKS_FORCED_REFRESH_SECONDS = 60.0
MIN_RSA_BITS = 2048

EXP_GRACE_SECONDS = 30
IAT_SKEW_SECONDS = 60
IAT_MAX_AGE_SECONDS = 900
GOOGLE_ISSUERS = ("https://accounts.google.com", "accounts.google.com")

_PRINTABLE_RE = re.compile(r"[\x21-\x7E]+\Z")
_BASE64URL_RE = re.compile(r"[A-Za-z0-9_-]+\Z")
_SECONDS_RE = re.compile(r"[0-9]{1,10}\Z")


def _silence_http_loggers() -> None:
    """httpx logs full URLs. Nothing below these two may reach any log (GH-R21)."""
    for name in ("httpx", "httpcore"):
        logger = logging.getLogger(name)
        logger.propagate = False
        logger.addHandler(logging.NullHandler())
        logger.setLevel(logging.CRITICAL + 1)


_silence_http_loggers()


@dataclass(frozen=True)
class GoogleOidcConfig:
    client_id: str
    client_secret: str = field(repr=False)
    redirect_uri: str
    auth_uri: str = "https://accounts.google.com/o/oauth2/v2/auth"
    token_uri: str = "https://oauth2.googleapis.com/token"
    jwks_uri: str = "https://www.googleapis.com/oauth2/v3/certs"

    def __post_init__(self) -> None:
        prefixes = {
            "client_id": "",
            "client_secret": "",
            "redirect_uri": "https://",
            "auth_uri": "https://accounts.google.com/",
            "token_uri": "https://",
            "jwks_uri": "https://",
        }
        for name, prefix in prefixes.items():
            value = getattr(self, name)
            if (
                not isinstance(value, str)
                or _PRINTABLE_RE.fullmatch(value) is None
                or not value.startswith(prefix)
            ):
                raise ValueError(f"{name} is not valid")
        if "?" in self.auth_uri or "#" in self.auth_uri:
            raise ValueError("auth_uri is not valid")


@dataclass(frozen=True)
class _Attempt:
    source: str
    created: float
    state: str = field(repr=False)
    nonce: str = field(repr=False)
    code_verifier: str = field(repr=False)


@dataclass(frozen=True)
class _CachedKeys:
    keys: dict[str, RSAPublicKey]
    fetched: float
    ttl: int


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64url_decode(text: str) -> bytes:
    if _BASE64URL_RE.fullmatch(text) is None:
        raise ValueError("not base64url")
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _same(left: str, right: str) -> bool:
    """Compare in constant time. Text outside ASCII never matches."""
    try:
        return hmac.compare_digest(left.encode("ascii"), right.encode("ascii"))
    except UnicodeEncodeError:
        return False


def _single(params: dict[str, list[str]], name: str) -> str:
    """The one non-empty ASCII value of a query parameter."""
    values = params.get(name, [])
    if len(values) != 1 or not values[0] or not values[0].isascii():
        raise AttemptInvalidError("callback parameter is missing or malformed")
    return values[0]


def _is_number(value: object) -> bool:
    return type(value) is int or (type(value) is float and math.isfinite(value))


def _cache_seconds(headers: httpx.Headers) -> int:
    """How long Google allows these keys to be kept; 0 when it doesn't clearly say."""
    cache_control = ",".join(headers.get_list("cache-control"))
    if '"' in cache_control:  # a quoted value could hide or fake a directive
        return 0
    max_ages: list[str] = []
    for directive in cache_control.split(","):
        name, _, value = directive.strip().partition("=")
        name = name.lower()
        if name.strip() in ("no-store", "no-cache"):
            return 0
        if name.strip() == "max-age":
            max_ages.append(value if name == "max-age" else "")
    ages = headers.get_list("age") or ["0"]
    if len(max_ages) != 1 or len(ages) != 1:
        return 0
    if not (_SECONDS_RE.fullmatch(max_ages[0]) and _SECONDS_RE.fullmatch(ages[0])):
        return 0
    return max(0, min(int(max_ages[0]) - int(ages[0]), JWKS_MAX_TTL_SECONDS))


def _parse_jwks(body: bytes) -> dict[str, RSAPublicKey]:
    document = strict_json(body)
    entries = document.get("keys") if isinstance(document, dict) else None
    if not isinstance(entries, list):
        raise ProviderFailedError("key set is malformed")
    keys: dict[str, RSAPublicKey] = {}
    for entry in entries:
        if not isinstance(entry, dict) or entry.get("kty") != "RSA":
            continue
        if entry.get("alg", "RS256") != "RS256" or entry.get("use", "sig") != "sig":
            continue
        kid, n, e = entry.get("kid"), entry.get("n"), entry.get("e")
        if not (isinstance(kid, str) and kid and isinstance(n, str) and isinstance(e, str)):
            continue
        try:
            numbers = RSAPublicNumbers(
                int.from_bytes(_b64url_decode(e), "big"), int.from_bytes(_b64url_decode(n), "big")
            )
            key = numbers.public_key()
        except ValueError:
            continue
        if key.key_size >= MIN_RSA_BITS:
            keys[kid] = key
    if not keys:
        raise ProviderFailedError("key set has no usable key")
    return keys


class GoogleOidcProvider:
    """A `SignInProvider` for Google. Keeps unfinished attempts and Google's keys in memory."""

    def __init__(
        self,
        config: GoogleOidcConfig,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        clock: Callable[[], float] = time.monotonic,
        wall_clock: Callable[[], float] = time.time,
        callback_deadline: float = CALLBACK_DEADLINE_SECONDS,
    ) -> None:
        self._config = config
        self._transport = transport
        self._clock = clock
        self._wall_clock = wall_clock
        self._callback_deadline = callback_deadline
        self._attempts: dict[str, _Attempt] = {}  # by cookie value, oldest first
        self._starts: dict[str, deque[float]] = {}  # by source, oldest first
        self._cached_keys: _CachedKeys | None = None
        self._last_forced_refresh: float | None = None

    # --- Starting ---------------------------------------------------------------------------

    def _prune(self, now: float) -> None:
        for cookie, attempt in list(self._attempts.items()):
            if now - attempt.created >= WINDOW_SECONDS:
                del self._attempts[cookie]
        for source, times in list(self._starts.items()):
            while times and now - times[0] >= WINDOW_SECONDS:
                times.popleft()
            if not times:
                del self._starts[source]

    def start_signin(self, source: str) -> AuthStartResult:
        now = self._clock()
        self._prune(now)

        # A refusal stores nothing, so a flood can't use up memory.
        if len(self._starts.get(source, ())) >= MAX_STARTS_PER_SOURCE:
            raise RateLimitedError("too many sign-in starts")
        own = [cookie for cookie, item in self._attempts.items() if item.source == source]
        if len(own) >= MAX_ATTEMPTS_PER_SOURCE:
            del self._attempts[own[0]]
        elif len(self._attempts) >= MAX_ATTEMPTS_TOTAL:
            raise RateLimitedError("too many unfinished attempts")

        cookie = _b64url(secrets.token_bytes(32))
        attempt = _Attempt(
            source=source,
            created=now,
            state=_b64url(secrets.token_bytes(32)),
            nonce=_b64url(secrets.token_bytes(32)),
            code_verifier=_b64url(secrets.token_bytes(64)),
        )
        self._attempts[cookie] = attempt
        self._starts.setdefault(source, deque()).append(now)

        query = urlencode(
            {
                "response_type": "code",
                "client_id": self._config.client_id,
                "redirect_uri": self._config.redirect_uri,
                "scope": "openid email profile",
                "state": attempt.state,
                "nonce": attempt.nonce,
                "code_challenge": _b64url(
                    hashlib.sha256(attempt.code_verifier.encode("ascii")).digest()
                ),
                "code_challenge_method": "S256",
                "prompt": "select_account",
            }
        )
        return AuthStartResult(f"{self._config.auth_uri}?{query}", cookie)

    # --- Coming back ------------------------------------------------------------------------

    async def complete_callback(
        self, source: str, attempt_cookie: str | None, query: str
    ) -> VerifiedIdentity:
        # Used up before anything else is looked at, so no request can try an attempt twice.
        attempt = None if attempt_cookie is None else self._attempts.pop(attempt_cookie, None)
        if len(query) > MAX_QUERY_LENGTH:
            raise AttemptInvalidError("callback query is too long")
        params = parse_qs(query, keep_blank_values=True, strict_parsing=False)
        state = _single(params, "state")
        if (
            attempt is None
            or self._clock() - attempt.created >= WINDOW_SECONDS
            or not _same(attempt.source, source)
            or not _same(attempt.state, state)
        ):
            raise AttemptInvalidError("no such attempt")
        if "error" in params:
            raise ProviderFailedError("Google reported an error")
        code = _single(params, "code")

        try:
            async with asyncio.timeout(self._callback_deadline):
                id_token = await self._exchange_code(attempt, code)
                return await self._verify_id_token(id_token, attempt.nonce)
        except TimeoutError:
            raise ProviderFailedError("Google took too long") from None

    async def _request(
        self, method: str, url: str, form: dict[str, str] | None = None
    ) -> httpx.Response:
        try:
            # trust_env=False: no proxy, certificate file or password from the environment.
            async with httpx.AsyncClient(
                transport=self._transport,
                timeout=HTTP_TIMEOUT_SECONDS,
                trust_env=False,
                follow_redirects=False,
            ) as client:
                response = await client.request(method, url, data=form)
        except Exception:
            raise ProviderFailedError("request to Google failed") from None
        if response.status_code != 200:
            raise ProviderFailedError("Google answered with an error")
        return response

    async def _exchange_code(self, attempt: _Attempt, code: str) -> str:
        response = await self._request(
            "POST",
            self._config.token_uri,
            {
                "grant_type": "authorization_code",
                "code": code,
                "client_id": self._config.client_id,
                "client_secret": self._config.client_secret,
                "redirect_uri": self._config.redirect_uri,
                "code_verifier": attempt.code_verifier,
            },
        )
        try:
            payload = strict_json(response.content)
        except ValueError:
            raise ProviderFailedError("token reply is malformed") from None
        id_token = payload.get("id_token") if isinstance(payload, dict) else None
        if not isinstance(id_token, str) or not id_token:
            raise ProviderFailedError("token reply has no ID token")
        return id_token

    # --- Google's keys ----------------------------------------------------------------------

    async def _fetch_keys(self) -> dict[str, RSAPublicKey]:
        # Counted from before the request, so a slow reply shortens the time, never extends it.
        fetched = self._clock()
        response = await self._request("GET", self._config.jwks_uri)
        try:
            keys = _parse_jwks(response.content)
        except ValueError:
            raise ProviderFailedError("key set is malformed") from None
        ttl = _cache_seconds(response.headers)
        self._cached_keys = _CachedKeys(keys, fetched, ttl) if ttl > 0 else None
        return keys

    async def _signing_key(self, kid: str) -> RSAPublicKey:
        now = self._clock()
        cached = self._cached_keys
        if cached is None or now - cached.fetched >= cached.ttl:
            key = (await self._fetch_keys()).get(kid)
        else:
            key = cached.keys.get(kid)
            if key is None and (
                self._last_forced_refresh is None
                or now - self._last_forced_refresh >= JWKS_FORCED_REFRESH_SECONDS
            ):
                self._last_forced_refresh = now
                key = (await self._fetch_keys()).get(kid)
        if key is None:
            raise TokenInvalidError("unknown signing key")
        return key

    # --- The ID token -----------------------------------------------------------------------

    async def _verify_id_token(self, id_token: str, nonce: str) -> VerifiedIdentity:
        invalid = TokenInvalidError("ID token failed a check")
        parts = id_token.split(".")
        if len(parts) != 3:
            raise invalid
        try:
            header = strict_json(_b64url_decode(parts[0]))
            payload = _b64url_decode(parts[1])
            signature = _b64url_decode(parts[2])
        except ValueError:
            raise invalid from None
        if not isinstance(header, dict) or header.get("alg") != "RS256":
            raise invalid
        kid = header.get("kid")
        if not isinstance(kid, str) or not kid:
            raise invalid

        key = await self._signing_key(kid)
        try:
            key.verify(signature, f"{parts[0]}.{parts[1]}".encode("ascii"), PKCS1v15(), SHA256())
            claims = strict_json(payload)
        except (InvalidSignature, ValueError):
            raise invalid from None
        if not isinstance(claims, dict) or not self._claims_hold(claims, nonce):
            raise invalid

        name = claims.get("name")
        return VerifiedIdentity(
            subject=claims["sub"],
            email=claims["email"],
            display_name=name if isinstance(name, str) else "",
        )

    def _claims_hold(self, claims: dict[str, object], expected_nonce: str) -> bool:
        client_id = self._config.client_id
        aud, exp, iat = claims.get("aud"), claims.get("exp"), claims.get("iat")
        nonce, email = claims.get("nonce"), claims.get("email")
        now = self._wall_clock()
        return (
            claims.get("iss") in GOOGLE_ISSUERS
            and (
                aud == client_id
                or (isinstance(aud, list) and client_id in aud and claims.get("azp") == client_id)
            )
            and _is_number(exp)
            and exp > now - EXP_GRACE_SECONDS
            and _is_number(iat)
            and now - IAT_MAX_AGE_SECONDS <= iat <= now + IAT_SKEW_SECONDS
            and isinstance(nonce, str)
            and _same(nonce, expected_nonce)
            and is_clean_text(claims.get("sub"), 255)
            and claims.get("email_verified") is True
            and isinstance(email, str)
            and bool(email.strip())
            and email.isascii()
        )
