"""
Сервис аутентификации (регистрация, вход, выпуск и проверка JWT).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import bcrypt
import jwt

from internal.domain.errors import UnauthorizedError
from internal.domain.models import User
from internal.repository.user_repository import UserRepository


@dataclass(frozen=True)
class TokenClaims:
    user_id: str
    role: str


class AuthService:
    """Бизнес-логика регистрации, проверки паролей (bcrypt) и работы с JWT."""

    def __init__(self, users: UserRepository, jwt_secret: str, jwt_ttl: int = 3600) -> None:
        self._users = users
        self._jwt_secret = jwt_secret
        self._jwt_ttl = jwt_ttl

    @staticmethod
    def hash_password(password: str) -> str:
        return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

    @staticmethod
    def verify_password(password: str, password_hash: str) -> bool:
        try:
            return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
        except ValueError:
            return False

    async def register(self, name: str, email: str, password: str) -> User:
        pw_hash = self.hash_password(password)
        return await self._users.create(
            name=name.strip(),
            email=email.strip().lower(),
            password_hash=pw_hash,
            role="USER",
        )

    async def login(self, email: str, password: str) -> tuple[str, int]:
        user = await self._users.find_by_email(email.strip().lower())
        if user is None or not user.is_active or not self.verify_password(password, user.password_hash):
            raise UnauthorizedError("invalid email or password")

        now = datetime.now(timezone.utc)
        payload = {
            "sub": user.id,
            "role": user.role,
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(seconds=self._jwt_ttl)).timestamp()),
        }
        token = jwt.encode(payload, self._jwt_secret, algorithm="HS256")
        return token, self._jwt_ttl

    def parse_token(self, token: str) -> TokenClaims:
        try:
            payload = jwt.decode(token, self._jwt_secret, algorithms=["HS256"])
        except jwt.ExpiredSignatureError as exc:
            raise UnauthorizedError("token expired") from exc
        except jwt.InvalidTokenError as exc:
            raise UnauthorizedError("invalid token") from exc

        sub = payload.get("sub")
        role = payload.get("role")
        if not sub or not role:
            raise UnauthorizedError("invalid token claims")
        return TokenClaims(user_id=str(sub), role=str(role))
