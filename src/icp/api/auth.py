"""Who is calling the API.

Two identity providers share one interface:

- ``TokenIdentity`` verifies a signed bearer token (JWT, HS256) that names the user and role and expires. It is used
  whenever ``ICP_AUTH_SECRET`` is set, and it is the only provider the API accepts beyond this machine.
- ``HeaderIdentity`` believes the ``X-User`` and ``X-Role`` headers. It exists for trying the API locally, and
  ``icp serve`` uses it only on a loopback address.

``identity_from_env`` fails closed: with no secret configured there is no identity provider, and the app does not start.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Protocol

import jwt

from icp.core.entitlements import Principal, Role

ALGORITHM = "HS256"
ISSUER = "icp"
AUDIENCE = "icp-api"
MIN_SECRET_BYTES = 32
MAX_MINUTES = 12 * 60
LOOPBACK = frozenset({"127.0.0.1", "::1", "localhost"})


class AuthError(Exception):
    """The caller could not be identified."""


class AuthConfigError(Exception):
    """The API is not configured to identify callers safely."""


class Identity(Protocol):
    def identify(self, bearer: str | None, user: str | None, role: str | None) -> Principal: ...


def _principal(user: str, role: str) -> Principal:
    if not user.strip():
        raise AuthError("the user is empty")
    try:
        return Principal(user, Role(role))
    except ValueError:
        raise AuthError(f"unknown role {role!r}") from None


class HeaderIdentity:
    """Local use only: the caller says who they are."""

    def identify(self, bearer: str | None, user: str | None, role: str | None) -> Principal:
        if user is None or role is None:
            raise AuthError("send the X-User and X-Role headers")
        return _principal(user, role)


class TokenIdentity:
    """Signed, expiring bearer tokens. The headers are ignored."""

    def __init__(self, secret: str) -> None:
        if len(secret.encode()) < MIN_SECRET_BYTES:
            raise AuthConfigError(f"ICP_AUTH_SECRET must be at least {MIN_SECRET_BYTES} bytes")
        self._secret = secret

    def issue(self, who: Principal, minutes: int = 60, now: datetime | None = None) -> str:
        if not 1 <= minutes <= MAX_MINUTES:
            raise ValueError(f"a token lasts between 1 and {MAX_MINUTES} minutes")
        issued = now or datetime.now(UTC)
        claims = {
            "iss": ISSUER,
            "aud": AUDIENCE,
            "sub": who.user,
            "role": who.role.value,
            "iat": issued,
            "exp": issued + timedelta(minutes=minutes),
        }
        return jwt.encode(claims, self._secret, algorithm=ALGORITHM)

    def identify(self, bearer: str | None, user: str | None, role: str | None) -> Principal:
        if not bearer:
            raise AuthError("send a bearer token")
        try:
            claims = jwt.decode(
                bearer,
                self._secret,
                algorithms=[ALGORITHM],
                issuer=ISSUER,
                audience=AUDIENCE,
                options={"require": ["iss", "aud", "sub", "role", "iat", "exp"]},
            )
        except jwt.ExpiredSignatureError:
            raise AuthError("the token has expired") from None
        except jwt.InvalidTokenError:
            raise AuthError("the token is not valid") from None
        return _principal(str(claims["sub"]), str(claims["role"]))


def identity_from_env(env: Mapping[str, str] | None = None) -> TokenIdentity:
    secret = (os.environ if env is None else env).get("ICP_AUTH_SECRET", "")
    if not secret:
        raise AuthConfigError("set ICP_AUTH_SECRET (at least 32 bytes) to serve the API")
    return TokenIdentity(secret)


def identity_for(host: str, env: Mapping[str, str] | None = None) -> Identity:
    """Tokens when a secret is set; otherwise headers, but only when the server listens on this machine alone."""
    env = os.environ if env is None else env
    if env.get("ICP_AUTH_SECRET"):
        return identity_from_env(env)
    if host in LOOPBACK:
        return HeaderIdentity()
    raise AuthConfigError(f"refusing to listen on {host} without authentication: set ICP_AUTH_SECRET")
