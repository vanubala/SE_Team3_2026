from datetime import datetime, timezone
from http import HTTPStatus
import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException

logger = logging.getLogger(__name__)


def envelope(status: int, message: str) -> dict:
    """The standard error body (Schemas-Endpoints.md section 3). Feature handlers extend it."""
    try:
        error = HTTPStatus(status).name
    except ValueError:
        error = "ERROR"
    return {
        "timestamp": datetime.now(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z"),
        "status": status,
        "error": error,
        "message": message,
    }


def error_response(status: int, message: str, headers=None) -> JSONResponse:
    return JSONResponse(envelope(status, message), status_code=status, headers=headers)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        msg = exc.detail if isinstance(exc.detail, str) else "Request failed"
        return error_response(exc.status_code, msg, exc.headers)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
        # Never echo the rejected body: it can contain credentials.
        return error_response(400, "Invalid request")

    @app.exception_handler(SQLAlchemyError)
    async def storage_error(request: Request, exc: SQLAlchemyError) -> JSONResponse:
        # Do not log SQL parameters or expose database details.
        logger.error("Database operation failed (%s)", type(exc).__name__)
        return error_response(503, "Database unavailable")