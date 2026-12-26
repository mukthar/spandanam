"""The one error shape every endpoint returns (TDD section 9)."""
from pydantic import BaseModel, ConfigDict


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorEnvelope(BaseModel):
    model_config = ConfigDict(json_schema_extra={
        "example": {"error": {"code": "invalid_request", "message": "The request parameters are invalid."}}})

    error: ErrorDetail


# Codes for errors raised as an HTTPException. Anything else is "http_error".
CODES = {
    401: "unauthenticated",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
}

# What any /api/v1 route can answer, for the OpenAPI document.
COMMON_ERRORS = {
    422: {"model": ErrorEnvelope, "description": "The request parameters are invalid."},
    500: {"model": ErrorEnvelope, "description": "Unexpected error."},
    503: {"model": ErrorEnvelope, "description": "The database is unreachable."},
}
