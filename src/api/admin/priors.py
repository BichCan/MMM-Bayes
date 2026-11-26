from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request, Response

from src.api.admin.deps import require_admin
from src.api.admin.uploads import read_file_field
from src.pipeline.modeling import distributions
from src.services.admin import prior_categories, prior_import, priors

router = APIRouter(prefix="/api/admin", tags=["admin"])
PRIOR_QUERY = ("q", "category_id", "status", "source", "scope", "page", "page_size")


@router.get("/distributions")
async def list_distributions(_: int = Depends(require_admin)) -> Any:
    return distributions.catalogue()


@router.get("/prior-categories")
async def list_categories(_: int = Depends(require_admin)) -> Any:
    return prior_categories.list_categories()


@router.post("/prior-categories", status_code=201)
async def create_category(body: dict[str, Any], admin_id: int = Depends(require_admin)) -> Any:
    return prior_categories.create_category(admin_id, body)


@router.put("/prior-categories/{category_id}")
async def update_category(category_id: int, body: dict[str, Any], admin_id: int = Depends(require_admin)) -> Any:
    return prior_categories.update_category(admin_id, category_id, body)


@router.delete("/prior-categories/{category_id}", status_code=204)
async def delete_category(category_id: int, admin_id: int = Depends(require_admin)) -> Response:
    prior_categories.delete_category(admin_id, category_id)
    return Response(status_code=204)


@router.get("/priors")
async def list_priors(request: Request, _: int = Depends(require_admin)) -> Any:
    return priors.list_priors({k: request.query_params.get(k) for k in PRIOR_QUERY})


@router.post("/priors/preview")
async def preview(body: dict[str, Any], _: int = Depends(require_admin)) -> Any:
    return priors.preview(body)


@router.post("/priors/import")
async def import_priors(request: Request, admin_id: int = Depends(require_admin)) -> Any:
    return prior_import.import_csv(admin_id, await read_file_field(request))


@router.get("/priors/{prior_id}")
async def get_prior(prior_id: int, _: int = Depends(require_admin)) -> Any:
    return priors.get_prior(prior_id)


@router.post("/priors", status_code=201)
async def create_prior(body: dict[str, Any], admin_id: int = Depends(require_admin)) -> Any:
    return priors.create_prior(admin_id, body)


@router.put("/priors/{prior_id}")
async def update_prior(prior_id: int, body: dict[str, Any], admin_id: int = Depends(require_admin)) -> Any:
    return priors.update_prior(admin_id, prior_id, body)


@router.delete("/priors/{prior_id}", status_code=204)
async def delete_prior(prior_id: int, admin_id: int = Depends(require_admin)) -> Response:
    priors.delete_prior(admin_id, prior_id)
    return Response(status_code=204)
