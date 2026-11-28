from datetime import datetime, timezone
from http import HTTPStatus
import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException

logger = logging.getLogger(__name__)


def envelope(status: int, message: str, headers=None) -> JSONResponse:
    try:
        error = HTTPStatus(status).name
    except ValueError:
        error = "ERROR"
    return JSONResponse(
        status_code=status,
        headers=headers,
        content={
            "timestamp": datetime.now(timezone.utc)
            .isoformat(timespec="seconds")
            .replace("+00:00", "Z"),
            "status": status,
            "error": error,
            "message": message,
        },
    )


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        msg = exc.detail if isinstance(exc.detail, str) else "Request failed"
        return envelope(exc.status_code, msg, exc.headers)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
        # Never echo the rejected body: it can contain credentials.
        return envelope(400, "Invalid request")

    @app.exception_handler(SQLAlchemyError)
    async def storage_error(request: Request, exc: SQLAlchemyError) -> JSONResponse:
        # Do not log SQL parameters or expose database details.
        logger.error("Database operation failed (%s)", type(exc).__name__)
        return envelope(503, "Database unavailable")