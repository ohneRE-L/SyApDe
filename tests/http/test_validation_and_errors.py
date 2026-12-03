"""
HTTP-тесты уровня контроллеров для ЛР #8:
- декларативная валидация DTO и параметров запроса;
- запрет неизвестных полей и битого JSON;
- единый формат ошибок (code, message, details, requestId, timestamp);
- 404 и 500 без раскрытия внутренних подробностей.
"""

import uuid

from fastapi.testclient import TestClient

from cmd.app.main import create_app
from internal.controller.auth_deps import require_admin
from internal.controller.category_controller import get_category_service
from internal.domain.errors import NotFoundError
from internal.service.auth_service import TokenClaims
from internal.service.category_service import CategoryService
from tests.unit.test_category_service import FakeCategoryRepository


class BrokenCategoryService(CategoryService):
    async def get(self, category_id: str):
        raise RuntimeError("secret postgres connection string leaked")


def _make_client(broken: bool = False) -> TestClient:
    app = create_app()
    app.dependency_overrides[require_admin] = lambda: TokenClaims(user_id="admin-1", role="ADMIN")
    if broken:
        app.dependency_overrides[get_category_service] = lambda: BrokenCategoryService(
            FakeCategoryRepository()
        )
    else:
        app.dependency_overrides[get_category_service] = lambda: CategoryService(
            FakeCategoryRepository()
        )
    return TestClient(app, raise_server_exceptions=False)


def test_validation_error_returns_400_with_details_and_request_id():
    client = _make_client()
    resp = client.post("/api/v1/categories", json={"title": "   "})
    assert resp.status_code == 400
    body = resp.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert body["error"]["requestId"] == resp.headers.get("X-Request-ID")
    assert any("title" in d["field"] or d["field"] == "body" for d in body["error"]["details"])


def test_unknown_field_rejected_with_400_malformed_json():
    client = _make_client()
    resp = client.post(
        "/api/v1/categories",
        json={"title": "Network", "role": "ADMIN"},
    )
    assert resp.status_code == 400
    body = resp.json()
    assert body["error"]["code"] == "MALFORMED_JSON"
    assert body["error"]["requestId"] == resp.headers.get("X-Request-ID")


def test_not_found_returns_404_standard_format():
    client = _make_client()
    missing_id = str(uuid.uuid4())
    resp = client.get(f"/api/v1/categories/{missing_id}")
    assert resp.status_code == 404
    body = resp.json()
    assert body["error"]["code"] == "NOT_FOUND"
    assert "requestId" in body["error"]
    assert "timestamp" in body["error"]


def test_internal_error_returns_500_without_leaking_details():
    client = _make_client(broken=True)
    resp = client.get(f"/api/v1/categories/{uuid.uuid4()}")
    assert resp.status_code == 500
    body = resp.json()
    assert body["error"]["code"] == "INTERNAL_ERROR"
    assert body["error"]["message"] == "internal server error"
    assert "secret postgres" not in resp.text
    assert body["error"]["requestId"] == resp.headers.get("X-Request-ID")


def test_query_pagination_validation():
    client = _make_client()
    resp = client.get("/api/v1/categories?limit=500&offset=-1")
    assert resp.status_code == 400
    body = resp.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    fields = {d["field"] for d in body["error"]["details"]}
    assert "limit" in fields
    assert "offset" in fields
