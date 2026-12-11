import logging
import uuid
from pathlib import Path

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    HTTPException,
    UploadFile,
    status,
)
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.modules.auth.models import User
from app.core.deps import get_current_user
from app.modules.documents.models import Document, DocumentStatus
from app.modules.documents.processing import process_document
from app.modules.documents.schemas import DocumentResponse


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/documents",
    tags=["documents"],
)

ALLOWED_CONTENT_TYPES = {
    ".txt": {"text/plain", "application/octet-stream"},
    ".pdf": {"application/pdf", "application/octet-stream"},
}
DEFAULT_CONTENT_TYPES = {
    ".txt": "text/plain",
    ".pdf": "application/pdf",
}
CHUNK_SIZE = 1024 * 1024
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024


def _remove_file(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.exception("Failed to remove uploaded file")


@router.post(
    "",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    destination: Path | None = None

    try:
        if not file.filename:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="A filename is required",
            )

        safe_original_filename = Path(file.filename).name
        if not safe_original_filename:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="A filename is required",
            )

        extension = Path(safe_original_filename).suffix.lower()
        if extension not in ALLOWED_CONTENT_TYPES:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail="Unsupported file type. Allowed extensions: .txt, .pdf",
            )

        content_type = (file.content_type or DEFAULT_CONTENT_TYPES[extension]).lower()
        if content_type not in ALLOWED_CONTENT_TYPES[extension]:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail="The file content type does not match its extension",
            )

        document_id = uuid.uuid4()
        storage_key = Path(
            "documents",
            str(current_user.id),
            f"{document_id}{extension}",
        )
        storage_root = Path(settings.storage_dir).resolve()
        destination = (storage_root / storage_key).resolve()

        if not destination.is_relative_to(storage_root):
            logger.error("Generated document path escaped the storage directory")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Could not store the uploaded file",
            )

        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
            file_size = 0
            with destination.open("wb") as output:
                while chunk := await file.read(CHUNK_SIZE):
                    file_size += len(chunk)
                    if file_size > MAX_FILE_SIZE_BYTES:
                        raise HTTPException(
                            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            detail="File exceeds the maximum allowed size of 10 MB",
                        )
                    output.write(chunk)
        except HTTPException:
            _remove_file(destination)
            raise
        except OSError:
            _remove_file(destination)
            logger.exception("Failed to write uploaded file")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Could not store the uploaded file",
            )
        except Exception:
            _remove_file(destination)
            logger.exception("Unexpected failure while writing uploaded file")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Could not store the uploaded file",
            )

        if file_size == 0:
            _remove_file(destination)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="The uploaded file is empty",
            )

        document = Document(
            id=document_id,
            user_id=current_user.id,
            original_filename=safe_original_filename,
            storage_key=storage_key.as_posix(),
            content_type=content_type,
            file_size_bytes=file_size,
            status=DocumentStatus.PENDING.value,
        )

        try:
            db.add(document)
            db.commit()
            db.refresh(document)
        except Exception:
            db.rollback()
            _remove_file(destination)
            logger.exception("Failed to create document database record")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Could not create the document",
            )

        # Roda depois que a resposta for enviada.
        background_tasks.add_task(process_document, document.id)
        return document
    finally:
        try:
            await file.close()
        except Exception:
            logger.exception("Failed to close uploaded file")
