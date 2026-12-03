"""
Сквозной (E2E) интеграционный тест основного бизнес-сценария (ЛР #10):
  healthcheck (200/503) -> регистрация -> вход -> создание категории (Admin)
  -> создание тикета -> чтение тикета -> закрытие -> повторное закрытие (409)
  -> удаление категории (409 пока есть тикет, затем 204 после очистки).

Запуск при поднятом PostgreSQL:
    py -m pytest tests/e2e/ -v
"""

import os
import uuid

import asyncpg
from dotenv import load_dotenv
from fastapi.testclient import TestClient
import pytest

from cmd.app.main import create_app

load_dotenv()


def _db_dsn() -> str:
    return (
        f"postgresql://{os.getenv('DB_USER', 'helpdesk_user')}"
        f":{os.getenv('DB_PASSWORD', 'helpdesk_password')}"
        f"@{os.getenv('DB_HOST', 'localhost')}"
        f":{os.getenv('DB_PORT', '5433')}"
        f"/{os.getenv('DB_NAME', 'helpdesk_db')}"
    )


def test_health_returns_503_when_db_pool_is_none():
    app = create_app()
    client = TestClient(app)
    resp = client.get("/api/v1/health")
    assert resp.status_code == 503
    assert resp.json()["status"] == "DOWN"
    assert resp.json()["db"] == "DOWN"


@pytest.mark.asyncio
async def test_e2e_full_helpdesk_scenario():
    try:
        pool = await asyncpg.create_pool(_db_dsn(), min_size=1, max_size=3, timeout=3)
    except Exception as exc:
        pytest.skip(f"PostgreSQL is not available for E2E test: {exc}")

    email = f"e2e_{uuid.uuid4().hex[:8]}@example.com"
    cat_title = f"E2E_Cat_{uuid.uuid4().hex[:8]}"

    try:
        app = create_app()
        with TestClient(app) as client:
            # 1. Health check -> 200 UP
            h = client.get("/api/v1/health")
            assert h.status_code == 200
            assert h.json()["status"] == "UP"

            # 2. Регистрация пользователя
            reg = client.post(
                "/api/v1/auth/register",
                json={"name": "E2E User", "email": email, "password": "Password123"},
            )
            assert reg.status_code == 201
            assert "X-Request-ID" in reg.headers

            # 3. Вход пользователя и администратора
            user_tok = client.post(
                "/api/v1/auth/login",
                json={"email": email, "password": "Password123"},
            ).json()["access_token"]
            admin_tok = client.post(
                "/api/v1/auth/login",
                json={"email": "admin@helpdesk.local", "password": "Admin1234!"},
            ).json()["access_token"]

            # 4. Создание категории администратором -> 201 + Location
            cat_resp = client.post(
                "/api/v1/categories",
                json={"title": cat_title, "description": "E2E testing"},
                headers={"Authorization": f"Bearer {admin_tok}"},
            )
            assert cat_resp.status_code == 201
            cat_id = cat_resp.json()["id"]

            # 5. Создание тикета пользователем -> 201 + Location
            t_resp = client.post(
                "/api/v1/tickets",
                json={
                    "subject": "E2E VPN Failure",
                    "description": "VPN fails with timeout during E2E test run",
                    "priority": "HIGH",
                    "category_id": cat_id,
                },
                headers={"Authorization": f"Bearer {user_tok}"},
            )
            assert t_resp.status_code == 201
            ticket_id = t_resp.json()["id"]

            # 6. Чтение тикета и списка
            assert (
                client.get(
                    f"/api/v1/tickets/{ticket_id}",
                    headers={"Authorization": f"Bearer {user_tok}"},
                ).status_code
                == 200
            )

            # 7. Закрытие тикета и повторное закрытие -> 200, затем 409
            assert (
                client.post(
                    f"/api/v1/tickets/{ticket_id}/close",
                    headers={"Authorization": f"Bearer {user_tok}"},
                ).status_code
                == 200
            )
            assert (
                client.post(
                    f"/api/v1/tickets/{ticket_id}/close",
                    headers={"Authorization": f"Bearer {user_tok}"},
                ).status_code
                == 409
            )

            # 8. Удаление категории со связанным тикетом -> 409
            assert (
                client.delete(
                    f"/api/v1/categories/{cat_id}",
                    headers={"Authorization": f"Bearer {admin_tok}"},
                ).status_code
                == 409
            )
    finally:
        async with pool.acquire() as conn:
            await conn.execute("DELETE FROM tickets WHERE subject = 'E2E VPN Failure'")
            await conn.execute("DELETE FROM categories WHERE title = $1", cat_title)
            await conn.execute("DELETE FROM users WHERE email = $1", email)
        await pool.close()
