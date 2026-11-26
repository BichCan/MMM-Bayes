from __future__ import annotations

from dataclasses import dataclass

from fastapi import APIRouter, FastAPI

from src.api.admin import audit, overview, priors, samplers, transforms, users


@dataclass(frozen=True)
class AdminModule:
    code: str
    name: str
    router: APIRouter


MODULES: tuple[AdminModule, ...] = (
    AdminModule("overview", "Tổng quan", overview.router),
    AdminModule("users", "Người dùng", users.router),
    AdminModule("priors", "Prior", priors.router),
    AdminModule("transforms", "Hàm biến đổi", transforms.router),
    AdminModule("sampler", "Lấy mẫu", samplers.router),
    AdminModule("audit", "Nhật ký", audit.router),
)


def register(app: FastAPI) -> None:
    for module in MODULES:
        app.include_router(module.router)
