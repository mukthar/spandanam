"""Totals and the latest run (SP-034)."""
from fastapi import APIRouter

from app.api.v1.admin_auth import Database
from app.schemas.admin import Dashboard
from app.services import admin_monitoring

router = APIRouter()


@router.get("/dashboard")
def get_dashboard(db: Database) -> Dashboard:
    return admin_monitoring.dashboard(db)
