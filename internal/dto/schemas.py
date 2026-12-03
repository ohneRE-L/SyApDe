"""
DTO (Data Transfer Objects) для запросов и ответов REST API.

Включает декларативные правила валидации (Pydantic Field), запрет неизвестных полей
(extra="forbid"), кросс-полевую проверку и единую схему ошибок API.
"""

from __future__ import annotations

from datetime import datetime
from typing import List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

from internal.domain.models import Category, Ticket, User


class CategoryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=1, max_length=100, description="Название категории")
    description: Optional[str] = Field(default=None, max_length=2000, description="Описание")
    is_active: bool = Field(default=True, description="Признак активности категории")

    @model_validator(mode="after")
    def validate_title_not_blank(self) -> CategoryRequest:
        if not self.title.strip():
            raise ValueError("title must not be blank")
        return self


class CategoryResponse(BaseModel):
    id: str
    title: str
    description: Optional[str]
    is_active: bool
    created_at: datetime

    @classmethod
    def from_domain(cls, category: Category) -> CategoryResponse:
        return cls(
            id=category.id,
            title=category.title,
            description=category.description,
            is_active=category.is_active,
            created_at=category.created_at,
        )


class CreateTicketRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject: str = Field(..., min_length=5, max_length=255, description="Тема обращения")
    description: str = Field(..., min_length=10, max_length=5000, description="Подробное описание")
    priority: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] = Field(
        default="MEDIUM",
        description="Приоритет обращения",
    )
    category_id: UUID = Field(..., description="UUID категории")
    requester_id: Optional[UUID] = Field(
        default=None,
        description="UUID заявителя (при аутентификации берётся из токена)",
    )

    @model_validator(mode="after")
    def validate_subject_differs_from_description(self) -> CreateTicketRequest:
        if self.subject.strip().lower() == self.description.strip().lower():
            raise ValueError("description must provide more detail than subject")
        return self


class TicketResponse(BaseModel):
    id: str
    subject: str
    description: str
    status: str
    priority: str
    category_id: str
    requester_id: str
    assignee_id: Optional[str]
    sla_policy_id: str
    response_due_at: datetime
    resolution_due_at: datetime
    first_responded_at: Optional[datetime]
    resolved_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_domain(cls, ticket: Ticket) -> TicketResponse:
        return cls(
            id=ticket.id,
            subject=ticket.subject,
            description=ticket.description,
            status=ticket.status,
            priority=ticket.priority,
            category_id=ticket.category_id,
            requester_id=ticket.requester_id,
            assignee_id=ticket.assignee_id,
            sla_policy_id=ticket.sla_policy_id,
            response_due_at=ticket.response_due_at,
            resolution_due_at=ticket.resolution_due_at,
            first_responded_at=ticket.first_responded_at,
            resolved_at=ticket.resolved_at,
            created_at=ticket.created_at,
            updated_at=ticket.updated_at,
        )


class ErrorDetail(BaseModel):
    field: str
    issue: str


class ErrorBody(BaseModel):
    code: str
    message: str
    details: Optional[List[ErrorDetail]] = None
    requestId: str
    timestamp: str


class ErrorResponse(BaseModel):
    error: ErrorBody


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=2, max_length=100, description="Имя пользователя")
    email: EmailStr = Field(..., max_length=255, description="Email")
    password: str = Field(..., min_length=8, max_length=128, description="Пароль (минимум 8 символов)")

    @model_validator(mode="after")
    def validate_name_not_blank(self) -> RegisterRequest:
        if not self.name.strip():
            raise ValueError("name must not be blank")
        return self


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr = Field(..., max_length=255)
    password: str = Field(..., min_length=1, max_length=128)


class UserResponse(BaseModel):
    id: str
    name: str
    email: str
    role: str
    is_active: bool
    created_at: datetime

    @classmethod
    def from_domain(cls, user: User) -> UserResponse:
        return cls(
            id=user.id,
            name=user.name,
            email=user.email,
            role=user.role,
            is_active=user.is_active,
            created_at=user.created_at,
        )


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "Bearer"
    expires_in: int
