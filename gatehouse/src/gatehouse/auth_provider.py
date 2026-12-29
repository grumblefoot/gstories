"""What `home` needs from a sign-in provider (GH-R22), whoever it is.

`home_auth` knows only this file, so another provider can take over without changing internal ids.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

__all__ = [
    "AttemptInvalidError",
    "AuthStartResult",
    "ProviderFailedError",
    "RateLimitedError",
    "SignInError",
    "SignInProvider",
    "TokenInvalidError",
    "VerifiedIdentity",
]


class SignInError(Exception):
    """Base of the provider's refusals. Messages are fixed texts without visitor data."""


class RateLimitedError(SignInError):
    """Too many sign-in starts, or too many unfinished attempts."""


class AttemptInvalidError(SignInError):
    """No such attempt, used, too old, or it doesn't match this request."""


class ProviderFailedError(SignInError):
    """The provider reported an error or couldn't be reached properly."""


class TokenInvalidError(SignInError):
    """The provider's proof of identity failed a check."""


@dataclass(frozen=True)
class AuthStartResult:
    """Where to send the browser, and the attempt cookie's value."""

    redirect_url: str = field(repr=False)
    attempt_cookie: str = field(repr=False)


@dataclass(frozen=True)
class VerifiedIdentity:
    """A person as the provider proved them. `subject` is the provider's permanent account id."""

    subject: str = field(repr=False)
    email: str = field(repr=False)
    display_name: str = field(repr=False)


class SignInProvider(Protocol):
    def start_signin(self, source: str) -> AuthStartResult:
        """Begin an attempt for this device, or raise RateLimitedError."""
        ...

    async def complete_callback(
        self, source: str, attempt_cookie: str | None, query: str
    ) -> VerifiedIdentity:
        """Use up the attempt and prove who came back, or raise a SignInError."""
        ...
