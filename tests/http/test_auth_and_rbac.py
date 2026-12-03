"""
HTTP-тесты аутентификации, JWT, RBAC и проверки владения ресурсом (ЛР #9).
"""

from datetime import datetime, timezone
from typing import Dict, List, Optional
import uuid

from fastapi.testclient import TestClient

from cmd.app.main import create_app
from internal.controller.auth_deps import get_auth_service
from internal.controller.category_controller import get_category_service
from internal.controller.ticket_controller import get_ticket_service
from internal.domain.errors import AlreadyExistsError, NotFoundError
from internal.domain.models import Category, SlaPolicy, Ticket, User
from internal.repository.user_repository import UserRepository
from internal.service.auth_service import AuthService
from internal.service.category_service import CategoryService
from internal.service.ticket_service import TicketService
from tests.unit.test_category_service import FakeCategoryRepository
from tests.unit.test_ticket_service import FakeSlaRepo, FakeTicketRepo


class InMemoryUserRepo(UserRepository):
    def __init__(self) -> None:
        self.items: Dict[str, User] = {}

    async def find_all(self) -> List[User]:
        return list(self.items.values())

    async def find_by_id(self, user_id: str) -> Optional[User]:
        return self.items.get(user_id)

    async def find_by_email(self, email: str) -> Optional[User]:
        for u in self.items.values():
            if u.email == email:
                return u
        return None

    async def create(
        self, name: str, email: str, password_hash: str, role: str = "USER"
    ) -> User:
        if await self.find_by_email(email) is not None:
            raise AlreadyExistsError("User", "email", email)
        u = User(
            id=str(uuid.uuid4()),
            name=name,
            email=email,
            password_hash=password_hash,
            role=role,
            is_active=True,
            created_at=datetime.now(timezone.utc),
        )
        self.items[u.id] = u
        return u

    async def update(self, user: User) -> User:
        if user.id not in self.items:
            raise NotFoundError("User", user.id)
        self.items[user.id] = user
        return user

    async def delete(self, user_id: str) -> None:
        if user_id not in self.items:
            raise NotFoundError("User", user_id)
        del self.items[user_id]


def _setup_app():
    app = create_app()
    user_repo = InMemoryUserRepo()
    cat_repo = FakeCategoryRepository()
    ticket_repo = FakeTicketRepo()
    sla_repo = FakeSlaRepo()
    auth_svc = AuthService(user_repo, jwt_secret="test-secret-12345", jwt_ttl=3600)

    cat_id = str(uuid.uuid4())
    cat_repo.items[cat_id] = Category(
        id=cat_id,
        title="Network",
        description="VPN",
        is_active=True,
        created_at=datetime.now(timezone.utc),
    )

    admin_id = str(uuid.uuid4())
    user_repo.items[admin_id] = User(
        id=admin_id,
        name="Admin",
        email="admin@example.com",
        password_hash=AuthService.hash_password("AdminPass123"),
        role="ADMIN",
        is_active=True,
        created_at=datetime.now(timezone.utc),
    )

    app.dependency_overrides[get_auth_service] = lambda: auth_svc
    app.dependency_overrides[get_category_service] = lambda: CategoryService(cat_repo)
    app.dependency_overrides[get_ticket_service] = lambda: TicketService(
        tickets=ticket_repo,
        categories=cat_repo,
        users=user_repo,
        sla_policies=sla_repo,
    )
    return TestClient(app), cat_id


def test_register_and_login_success():
    client, _ = _setup_app()
    reg = client.post(
        "/api/v1/auth/register",
        json={"name": "Alice", "email": "alice@example.com", "password": "Password123"},
    )
    assert reg.status_code == 201
    assert "Location" in reg.headers
    user_data = reg.json()
    assert user_data["email"] == "alice@example.com"
    assert "password" not in user_data
    assert "password_hash" not in user_data

    login = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": "Password123"},
    )
    assert login.status_code == 200
    token_data = login.json()
    assert token_data["token_type"] == "Bearer"
    assert token_data["access_token"]


def test_login_wrong_password_returns_401_generic_message():
    client, _ = _setup_app()
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "unknown@example.com", "password": "WrongPassword"},
    )
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "UNAUTHORIZED"
    assert resp.json()["error"]["message"] == "invalid email or password"


def test_protected_endpoint_without_token_returns_401():
    client, _ = _setup_app()
    resp = client.get("/api/v1/tickets")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "UNAUTHORIZED"


def test_non_admin_cannot_create_category_returns_403():
    client, _ = _setup_app()
    client.post(
        "/api/v1/auth/register",
        json={"name": "Bob", "email": "bob@example.com", "password": "Password123"},
    )
    token = client.post(
        "/api/v1/auth/login",
        json={"email": "bob@example.com", "password": "Password123"},
    ).json()["access_token"]

    resp = client.post(
        "/api/v1/categories",
        json={"title": "Hardware"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "FORBIDDEN"


def test_ownership_prevents_accessing_other_users_ticket():
    client, cat_id = _setup_app()
    # Регистрируем двух пользователей
    client.post(
        "/api/v1/auth/register",
        json={"name": "User1", "email": "u1@example.com", "password": "Password123"},
    )
    client.post(
        "/api/v1/auth/register",
        json={"name": "User2", "email": "u2@example.com", "password": "Password123"},
    )
    tok1 = client.post(
        "/api/v1/auth/login",
        json={"email": "u1@example.com", "password": "Password123"},
    ).json()["access_token"]
    tok2 = client.post(
        "/api/v1/auth/login",
        json={"email": "u2@example.com", "password": "Password123"},
    ).json()["access_token"]
    admin_tok = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@example.com", "password": "AdminPass123"},
    ).json()["access_token"]

    # User1 создаёт тикет
    created = client.post(
        "/api/v1/tickets",
        json={
            "subject": "VPN is broken",
            "description": "Cannot connect to corporate VPN since morning",
            "priority": "HIGH",
            "category_id": cat_id,
        },
        headers={"Authorization": f"Bearer {tok1}"},
    )
    assert created.status_code == 201
    ticket_id = created.json()["id"]

    # User2 пытается прочитать или закрыть чужой тикет -> 403
    assert (
        client.get(
            f"/api/v1/tickets/{ticket_id}",
            headers={"Authorization": f"Bearer {tok2}"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/tickets/{ticket_id}/close",
            headers={"Authorization": f"Bearer {tok2}"},
        ).status_code
        == 403
    )

    # Admin может прочитать чужой тикет -> 200
    assert (
        client.get(
            f"/api/v1/tickets/{ticket_id}",
            headers={"Authorization": f"Bearer {admin_tok}"},
        ).status_code
        == 200
    )
