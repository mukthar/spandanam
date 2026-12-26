"""FastAPI entry point: `uvicorn app.main:app` from apps/api."""
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1 import router as v1_router
from app.core.config import get_settings
from app.core.database import check_database
from app.schemas.errors import CODES, ErrorDetail, ErrorEnvelope
from spandanam_ingestion.logs import configure_logging

API_PREFIX = "/api/v1"
logger = logging.getLogger("spandanam.api")


def error_response(status: int, code: str, message: str) -> JSONResponse:
    envelope = ErrorEnvelope(error=ErrorDetail(code=code, message=message))
    return JSONResponse(envelope.model_dump(), status_code=status)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    configure_logging()  # a manual refresh runs in this process, and its log lines belong here
    yield


def create_app() -> FastAPI:
    settings = get_settings()  # fails fast, naming any missing setting
    app = FastAPI(title="SPANDANAM API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        return error_response(exc.status_code, CODES.get(exc.status_code, "http_error"), str(exc.detail))

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        return error_response(422, "invalid_request", "The request parameters are invalid.")

    @app.exception_handler(OperationalError)
    async def database_error(_: Request, exc: OperationalError) -> JSONResponse:
        logger.error("Database unavailable", exc_info=exc)
        return error_response(503, "database_unavailable", "The service is temporarily unavailable.")

    @app.exception_handler(Exception)
    async def unexpected_error(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error")
        return error_response(500, "internal_error", "Something went wrong.")

    @app.get("/health")
    def health() -> JSONResponse:
        if check_database():
            return JSONResponse({"status": "ok", "database": "ok"})
        return JSONResponse({"status": "unavailable", "database": "unreachable"}, status_code=503)

    app.include_router(v1_router, prefix=API_PREFIX)
    return app


app = create_app()
