"""Refuse oversized uploads before the body is read.

FastAPI parses a multipart body before any dependency or handler runs, so the size
check on the stored file alone would come too late to protect the disk.
"""

from fastapi import FastAPI, Request, Response

from app.errors import error_response
from app.services import file_service

UPLOAD_PATH = "/api/v1/admin/files"
# Room for the multipart boundaries and part headers around the file.
_OVERHEAD = 64 * 1024


def install_upload_limit(app: FastAPI) -> None:
    @app.middleware("http")
    async def limit_upload(request: Request, call_next) -> Response:  # noqa: ANN001
        if request.method == "POST" and request.url.path.rstrip("/") == UPLOAD_PATH:
            length = request.headers.get("content-length", "")
            # No Content-Length (chunked) is refused: its size cannot be known up front.
            if not length.isdigit() or int(length) > file_service.MAX_FILE_BYTES + _OVERHEAD:
                error = file_service.too_large()
                return error_response(request, error.status, error.code, error.message)
        return await call_next(request)
