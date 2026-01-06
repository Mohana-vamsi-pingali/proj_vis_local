
import asyncio
import os
import uuid
import logging
from unittest.mock import MagicMock, patch
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import select, delete

from app.config import get_settings
from app.models import Base, Job, Document, Chunk, IngestionStatus, DocumentSourceType, User
from app.transcription import TranscriptionService, TranscriptionResult
from app.embeddings import EmbeddingService

# Mock Services
class MockTestEmbedding(EmbeddingService):
    def generate_embeddings(self, texts):
        return [[0.1] * 768 for _ in texts]

async def test_doc_ingest():
    settings = get_settings()
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    # 1. Create Data
    doc_id = uuid.uuid4()
    job_id = uuid.uuid4()
    demo_user_id = uuid.UUID("00000000-0000-0000-0000-000000000000")
    
    async with AsyncSessionLocal() as session:
        # User should exist from prev tests
        u = await session.get(User, demo_user_id)
        if not u:
             session.add(User(user_id=demo_user_id))
             await session.commit()

        doc = Document(
            document_id=doc_id,
            user_id=demo_user_id,
            source_type=DocumentSourceType.pdf,
            title="test-doc.pdf",
            source_uri="gs://mock-bucket/test-doc.pdf",
            status=IngestionStatus.pending
        )
        session.add(doc)
        
        job = Job(
            job_id=job_id,
            user_id=demo_user_id,
            document_id=doc_id,
            status=IngestionStatus.pending
        )
        session.add(job)
        await session.commit()
    
    # 2. Run Worker with Mocks
    from worker import process_job
    
    # Mock GCS and Extraction
    # We mock google.cloud.storage inside worker.py imports? No, it's imported inside function.
    # We have to patch 'google.cloud.storage.Client' where it is used.
    # AND patch 'app.extraction.extract_document_text' to avoid needing real PDF bytes.
    
    mock_extraction = MagicMock(return_value={
        "text": "Page 1 content.\n\nPage 2 content.",
        "pages": [
            {"page_number": 1, "text": "This is page 1 content."},
            {"page_number": 2, "text": "This is page 2 content. It has more text."}
        ]
    })
    
    with patch("worker.get_embedding_service", return_value=MockTestEmbedding()), \
         patch("app.extraction.extract_document_text", mock_extraction), \
         patch("google.cloud.storage.Client") as mock_gcs:
         
        # Mock blob download
        mock_bucket = MagicMock()
        mock_blob = MagicMock()
        mock_gcs.return_value.bucket.return_value = mock_bucket
        mock_bucket.blob.return_value = mock_blob
        mock_blob.download_as_bytes.return_value = b"fake pdf bytes"
        
        async with AsyncSessionLocal() as session:
            j = await session.get(Job, job_id)
            print("Processing Mock PDF Job...")
            await process_job(session, j)
            
    # 3. Verify
    async with AsyncSessionLocal() as session:
        j = await session.get(Job, job_id)
        print(f"Job Status: {j.status}")
        
        stmt = select(Chunk).where(Chunk.document_id == doc_id).order_by(Chunk.chunk_index)
        chunks = (await session.execute(stmt)).scalars().all()
        print(f"Chunks: {len(chunks)}")
        for c in chunks:
            print(f"Chunk {c.chunk_index} (Page {c.page_number}): {c.text}")

if __name__ == "__main__":
    if os.name == 'nt':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(test_doc_ingest())
