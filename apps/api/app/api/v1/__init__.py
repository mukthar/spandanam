"""Version 1 routes, mounted under /api/v1."""
from fastapi import APIRouter, Depends

from app.api.v1 import admin_auth, admin_dashboard, admin_ingestion, admin_sources, public_articles, public_stories
from app.core.security import require_same_origin
from app.schemas.errors import ADMIN_ERRORS, COMMON_ERRORS

# Everything but login needs a session. Add new admin routers here, not to `admin`.
protected = APIRouter(dependencies=[Depends(admin_auth.require_admin)], responses=ADMIN_ERRORS)
for module in (admin_auth, admin_dashboard, admin_sources, admin_ingestion):
    protected.include_router(module.router)

admin = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_same_origin)])
admin.include_router(admin_auth.login_router)
admin.include_router(protected)

router = APIRouter(responses=COMMON_ERRORS)
router.include_router(public_articles.router)
router.include_router(public_stories.router)
router.include_router(admin)
