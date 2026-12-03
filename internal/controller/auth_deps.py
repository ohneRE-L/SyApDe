"""
Зависимости FastAPI для аутентификации (JWT) и проверки ролей (RBAC).
"""

from typing import Optional

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from internal.config.config import load_config
from internal.domain.errors import ForbiddenError, UnauthorizedError
from internal.repository.postgres.user_pg_repository import PgUserRepository
from internal.service.auth_service import AuthService, TokenClaims

_bearer_scheme = HTTPBearer(auto_error=False)


def get_auth_service(request: Request) -> AuthService:
    pool = getattr(request.app.state, "db_pool", None)
    cfg = getattr(request.app.state, "config", None) or load_config()
    return AuthService(PgUserRepository(pool), jwt_secret=cfg.jwt_secret, jwt_ttl=cfg.jwt_ttl)


async def get_current_user(
    request: Request,
    creds: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
    auth_svc: AuthService = Depends(get_auth_service),
) -> TokenClaims:
    if creds is None or creds.scheme.lower() != "bearer" or not creds.credentials:
        raise UnauthorizedError("missing or invalid Authorization header")
    claims = auth_svc.parse_token(creds.credentials)
    request.state.user_id = claims.user_id
    request.state.user_role = claims.role
    return claims


def require_admin(user: TokenClaims = Depends(get_current_user)) -> TokenClaims:
    if user.role != "ADMIN":
        raise ForbiddenError("admin role required")
    return user
