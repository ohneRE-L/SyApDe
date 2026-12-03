"""
HTTP-контроллер аутентификации: регистрация и вход.
"""

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse

from internal.controller.auth_deps import get_auth_service
from internal.dto.schemas import AuthResponse, LoginRequest, RegisterRequest, UserResponse
from internal.service.auth_service import AuthService


def create_auth_router() -> APIRouter:
    router = APIRouter(prefix="/api/v1/auth", tags=["Auth"])

    @router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
    async def register(
        body: RegisterRequest,
        svc: AuthService = Depends(get_auth_service),
    ):
        user = await svc.register(name=body.name, email=body.email, password=body.password)
        dto = UserResponse.from_domain(user)
        return JSONResponse(
            status_code=status.HTTP_201_CREATED,
            content=dto.model_dump(mode="json"),
            headers={"Location": f"/api/v1/users/{user.id}"},
        )

    @router.post("/login", response_model=AuthResponse)
    async def login(
        body: LoginRequest,
        svc: AuthService = Depends(get_auth_service),
    ) -> AuthResponse:
        token, ttl = await svc.login(email=body.email, password=body.password)
        return AuthResponse(access_token=token, expires_in=ttl)

    return router
