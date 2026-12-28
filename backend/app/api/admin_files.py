from fastapi import APIRouter, UploadFile

from app.api.deps import AdminUser
from app.schemas.files import FileStored
from app.services import file_service

router = APIRouter(prefix="/admin/files", tags=["admin"])


@router.post("", status_code=201)
def upload_file(file: UploadFile, auth: AdminUser) -> FileStored:
    return file_service.store_pdf(file.file, file.filename)
