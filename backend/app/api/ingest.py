import uuid
import os
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.db import get_db
from app.models import Document, Job, IngestionStatus, DocumentSourceType, User
from app.storage import StorageBackend, get_default_storage

router = APIRouter()

# Allowed file extensions
ALLOWED_EXTENSIONS = {".mp3", ".wav", ".m4a", ".pdf", ".md", ".txt"}
# Placeholder user for MVP
DEMO_USER_ID = uuid.UUID("00000000-0000-0000-0000-000000000000")


def validate_file_extension(filename: str) -> str:
    _, ext = os.path.splitext(filename)
    if ext.lower() not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type. Allowed: {ALLOWED_EXTENSIONS}",
        )
    return ext.lower()


def determine_source_type(ext: str) -> DocumentSourceType:
    if ext in {".mp3", ".m4a", ".wav"}:
        return DocumentSourceType.audio
    elif ext == ".pdf":
        return DocumentSourceType.pdf
    elif ext == ".md":
        return DocumentSourceType.markdown
    elif ext == ".txt":
        return DocumentSourceType.text
    return DocumentSourceType.text  # Default fallback


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    storage: StorageBackend = Depends(get_default_storage),
):
    try:
        """
        Upload a file for ingestion.
        """
        if not file.filename:
            raise HTTPException(status_code=400, detail="Filename is missing")

        ext = validate_file_extension(file.filename)
        source_type = determine_source_type(ext)

        # 1. Read file content (in memory for MVP; stream for larger files in prod)
        try:
            content = await file.read()
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Failed to read file: {e}")

        # 2. Upload to GCS
        document_id = uuid.uuid4()
        
        # Ensure demo user exists
        # Check if user exists
        user_query = await db.execute(select(User).where(User.user_id == DEMO_USER_ID))
        user = user_query.scalar_one_or_none()
        
        if not user:
            user = User(user_id=DEMO_USER_ID)
            db.add(user)
            # We need to flush/commit to ensure FK constraint is satisfied for doc
            try:
                await db.flush()
            except Exception:
                pass

        try:
            source_uri = storage.upload_raw_artifact(
                file_bytes=content,
                filename=file.filename,
                user_id=str(DEMO_USER_ID),
                document_id=str(document_id),
                content_type=file.content_type,
            )
        except Exception as e:
            import traceback
            traceback.print_exc()
            raise HTTPException(status_code=500, detail=f"Storage upload failed: {e}")

        # 3. Create Document
        doc = Document(
            document_id=document_id,
            user_id=DEMO_USER_ID,
            source_type=source_type,
            title=file.filename,
            source_uri=source_uri,
            status=IngestionStatus.pending,
            ingested_at=datetime.utcnow(),
        )
        db.add(doc)

        # 4. Create Job
        job_id = uuid.uuid4()
        job = Job(
            job_id=job_id,
            user_id=DEMO_USER_ID,
            document_id=document_id,
            status=IngestionStatus.pending,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )
        db.add(job)

        try:
            await db.commit()
        except Exception as e:
            await db.rollback()
            raise HTTPException(status_code=500, detail=f"Database error (ensure user exists): {e}")

        return {
            "job_id": job_id,
            "document_id": document_id,
            "status": "pending",
        }
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise e
