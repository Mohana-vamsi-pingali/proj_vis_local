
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
class MockTestTranscription(TranscriptionService):
    def transcribe_audio(self, gcs_uri: str) -> TranscriptionResult:
        return {
            "transcript": "Hello world. This is a test.",
            "words": [
                {"text": "Hello", "start_time": 0.0, "end_time": 0.5},
                {"text": "world.", "start_time": 0.5, "end_time": 1.0},
                {"text": "This", "start_time": 1.0, "end_time": 1.5},
                {"text": "is", "start_time": 1.5, "end_time": 2.0},
                {"text": "a", "start_time": 2.0, "end_time": 2.5},
                {"text": "test.", "start_time": 2.5, "end_time": 3.0},
            ]
        }

class MockTestEmbedding(EmbeddingService):
    def generate_embeddings(self, texts):
        # Return 768-dim vectors
        return [[0.1] * 768 for _ in texts]

async def test_worker_flow():
    settings = get_settings()
    engine = create_async_engine(settings.DATABASE_URL, echo=True)
    
    # Re-create tables to ensure schema match (since we modified models.py)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    
    AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    async with AsyncSessionLocal() as session:
        # 1. Create User
        demo_user_id = uuid.UUID("00000000-0000-0000-0000-000000000000")
        session.add(User(user_id=demo_user_id))
        await session.commit()
            
        doc_id = uuid.uuid4()
        job_id = uuid.uuid4()
        
        # 2. Create Document & Job
        # We use a dummy URI because we will Mock the transcription service
        doc = Document(
            document_id=doc_id,
            user_id=demo_user_id,
            source_type=DocumentSourceType.audio,
            title="bg-worker-test.mp3",
            source_uri="gs://mock-bucket/dummy.mp3",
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
        print(f"Created Job {job_id} for Document {doc_id}")
        
    # Run Worker Process Function Manually
    # Patch the factory functions to return our Mocks
    from worker import process_job
    
    with patch("worker.get_transcription_service", return_value=MockTestTranscription()), \
         patch("worker.get_embedding_service", return_value=MockTestEmbedding()):
        
        async with AsyncSessionLocal() as session:
            j = await session.get(Job, job_id)
            print("Running process_job with Mocks...")
            await process_job(session, j)
            print("process_job completed.")
            
    # Verify Results
    async with AsyncSessionLocal() as session:
        j = await session.get(Job, job_id)
        print(f"Job Status: {j.status}")
        if j.error_message:
            print(f"Error: {j.error_message}")
            
        # Check Chunks
        stmt = select(Chunk).where(Chunk.document_id == doc_id)
        result = await session.execute(stmt)
        chunks = result.scalars().all()
        print(f"Found {len(chunks)} chunks.")
        
        if len(chunks) > 0:
            c = chunks[0]
            print(f"Chunk 0: {c.text} (Offset: {c.start_offset}-{c.end_offset})")
            print(f"Embedding Dim: {len(c.embedding) if c.embedding is not None else 'None'}")

if __name__ == "__main__":
    if os.name == 'nt':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(test_worker_flow())
