"""Every configured source and how it is doing (SP-035)."""
import logging

from fastapi import APIRouter, HTTPException

from app.api.v1.admin_auth import Database
from app.core.config import SettingsError
from app.schemas.admin import SourceList
from app.services import admin_monitoring
from spandanam_ingestion.errors import SourceConfigError
from spandanam_ingestion.sources import SourceConfig, load_sources

logger = logging.getLogger("spandanam.api")
router = APIRouter()


def configured_sources() -> list[SourceConfig]:
    """sources.yaml as it is now, or an error the administrator can act on."""
    try:
        return load_sources()
    except (SettingsError, SourceConfigError) as exc:
        logger.error("The source configuration is invalid: %s", exc)
        raise HTTPException(500, "The source configuration is invalid. The API log says why.") from exc


@router.get("/sources")
def list_sources(db: Database) -> SourceList:
    return SourceList(items=admin_monitoring.source_statuses(db, configured_sources()))
