"""One error envelope for the whole API. Stack traces are never returned."""

import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pymongo.errors import ConnectionFailure
from starlette.exceptions import HTTPException

from app.schemas.common import ErrorBody, ErrorDetail, FieldIssue

logger = logging.getLogger(__name__)

_HTTP_CODES = {401: "UNAUTHENTICATED", 403: "FORBIDDEN", 404: "NOT_FOUND"}


class AppError(Exception):
    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        *,
        retryable: bool = False,
        headers: dict[str, str] | None = None,
        fields: list[FieldIssue] | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.retryable = retryable
        self.headers = headers
        self.fields = fields


def _request_id(request: Request) -> str:
    if not hasattr(request.state, "request_id"):
        request.state.request_id = f"req_{uuid.uuid4().hex[:12]}"
    return request.state.request_id


def error_response(
    request: Request,
    status: int,
    code: str,
    message: str,
    *,
    retryable: bool = False,
    fields: list[FieldIssue] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    request_id = _request_id(request)
    detail = ErrorDetail(
        code=code, message=message, retryable=retryable, request_id=request_id, fields=fields
    )
    return JSONResponse(
        ErrorBody(error=detail).model_dump(),
        status_code=status,
        headers={**(headers or {}), "X-Request-ID": request_id},
    )


async def _app_error(request: Request, exc: AppError) -> JSONResponse:
    return error_response(
        request,
        exc.status,
        exc.code,
        exc.message,
        retryable=exc.retryable,
        fields=exc.fields,
        headers=exc.headers,
    )


async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    # Only the location and error type: never echo input values (they may be passwords).
    fields = [
        FieldIssue(path=".".join(str(p) for p in e["loc"][1:]) or str(e["loc"][0]), issue=e["type"])
        for e in exc.errors()
    ]
    return error_response(
        request, 422, "VALIDATION_FAILED", "The request is not valid.", fields=fields
    )


async def _http_error(request: Request, exc: HTTPException) -> JSONResponse:
    code = _HTTP_CODES.get(exc.status_code, "REQUEST_FAILED")
    return error_response(request, exc.status_code, code, str(exc.detail), headers=exc.headers)


async def _database_down(request: Request, exc: ConnectionFailure) -> JSONResponse:
    logger.error("MongoDB unavailable: %s", exc)
    return error_response(
        request,
        503,
        "DEPENDENCY_UNAVAILABLE",
        "The database is unavailable. Try again shortly.",
        retryable=True,
    )


async def _unexpected(request: Request, exc: Exception) -> JSONResponse:
    logger.error("Unhandled error (%s)", _request_id(request), exc_info=exc)
    return error_response(request, 500, "INTERNAL_ERROR", "Something went wrong.")


def install_error_handlers(app: FastAPI) -> None:
    @app.middleware("http")
    async def add_request_id(request: Request, call_next):  # noqa: ANN001, ANN202
        request_id = _request_id(request)
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response

    app.add_exception_handler(AppError, _app_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(HTTPException, _http_error)
    app.add_exception_handler(ConnectionFailure, _database_down)
    app.add_exception_handler(Exception, _unexpected)
