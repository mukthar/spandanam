"""Version 1 routes, mounted under /api/v1. Admin endpoints arrive in M4."""
from fastapi import APIRouter

from app.api.v1 import public_articles
from app.schemas.errors import COMMON_ERRORS

router = APIRouter(responses=COMMON_ERRORS)
router.include_router(public_articles.router)
