"""Run history, source logs and the manual refresh (SP-036, SP-037)."""
from typing import Annotated

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from app.api.v1.admin_auth import Database
from app.api.v1.admin_sources import configured_sources
from app.models import SourceStatus
from app.schemas.admin import IngestionLogPage, RefreshAccepted, RefreshConflict, RunPage
from app.schemas.errors import ErrorDetail
from app.services import admin_monitoring
from spandanam_ingestion.errors import RunAlreadyActive
from spandanam_ingestion.runner import start_background_run

router = APIRouter()

Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=1_000_000)]


@router.get("/ingestion-runs")
def list_runs(db: Database, limit: Limit = 20, offset: Offset = 0) -> RunPage:
    """Every run, newest first."""
    items, has_more = admin_monitoring.list_runs(db, limit=limit, offset=offset)
    return RunPage(items=items, limit=limit, offset=offset, has_more=has_more)


@router.get("/ingestion-logs")
def list_logs(db: Database, limit: Limit = 20, offset: Offset = 0,
              status: SourceStatus | None = None) -> IngestionLogPage:
    """What happened to each source in each run, newest first. status=failed leaves only errors."""
    items, has_more = admin_monitoring.list_logs(db, status=status, limit=limit, offset=offset)
    return IngestionLogPage(items=items, limit=limit, offset=offset, has_more=has_more)


@router.post("/ingestion/refresh", status_code=202, response_model=RefreshAccepted,
             responses={409: {"model": RefreshConflict, "description": "A run is already active."}})
def refresh():
    """Start a run in the background. Only sources enabled in sources.yaml are fetched."""
    try:
        return RefreshAccepted(run_id=start_background_run(configured_sources()))
    except RunAlreadyActive as exc:
        conflict = RefreshConflict(error=ErrorDetail(code="conflict", message=str(exc)),
                                   active_run_id=exc.run_id)
        return JSONResponse(conflict.model_dump(mode="json"), status_code=409)
