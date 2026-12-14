"""Cognito JWT verification and group-based authorization."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import Settings, get_settings

LOGGER = logging.getLogger(__name__)
bearer = HTTPBearer(auto_error=False)


@dataclass
class Principal:
    subject: str
    username: str
    groups: list[str] = field(default_factory=list)
    claims: dict[str, Any] = field(default_factory=dict)

    @property
    def is_admin(self) -> bool:
        return "admins" in self.groups


class Authenticator:
    """Verifies RS256 access tokens against the pool's JWKS."""

    def __init__(self, settings: Settings, *, jwks_client: Any | None = None) -> None:
        self.settings = settings
        self._jwks_client = jwks_client

    def _client(self) -> Any:
        if self._jwks_client is None:
            if not self.settings.cognito_user_pool_id or not self.settings.cognito_client_id:
                raise HTTPException(status_code=503, detail="Authentication is not configured.")
            self._jwks_client = jwt.PyJWKClient(self.settings.jwks_uri, cache_keys=True)
        return self._jwks_client

    def verify(self, token: str) -> Principal:
        try:
            signing_key = self._client().get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                audience=self.settings.cognito_client_id,
                issuer=self.settings.issuer,
                options={"require": ["exp", "iat", "sub", "iss", "aud"]},
            )
        except HTTPException:
            raise
        except Exception as exc:
            LOGGER.info("Rejected bearer token: %s", type(exc).__name__)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired access token.",
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc
        groups = claims.get("cognito:groups", [])
        if isinstance(groups, str):
            groups = [groups]
        return Principal(
            subject=str(claims["sub"]),
            username=str(claims.get("username", claims.get("cognito:username", claims["sub"]))),
            groups=[str(group) for group in groups],
            claims=claims,
        )


def get_principal(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> Principal:
    """FastAPI dependency returning the authenticated caller."""
    settings: Settings = getattr(request.app.state, "settings", get_settings())
    if settings.auth_disabled:
        return Principal(subject="local-dev", username="local-dev", groups=["admins", "engineers", "analysts"])
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Authentication required.", headers={"WWW-Authenticate": "Bearer"})
    return Authenticator(settings).verify(credentials.credentials)


def require_groups(*allowed: str):
    """Return a dependency that requires at least one Cognito group."""

    def dependency(principal: Principal = Depends(get_principal)) -> Principal:
        if not set(principal.groups).intersection(allowed):
            raise HTTPException(status_code=403, detail="Your account does not have access to this resource.")
        return principal

    return dependency
