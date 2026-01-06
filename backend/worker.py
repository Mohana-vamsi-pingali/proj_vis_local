
import asyncio
import logging
import os
import uuid
from datetime import datetime
from typing import List, Optional

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from app.config import get_settings
from app.models import Chunk, Document, DocumentSourceType, IngestionStatus, Job
from app.storage import get_default_storage
from app.transcription import get_transcription_service
from app.chunking import chunking_service
from app.embeddings import get_embedding_service

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

# Constants
POLL_INTERVAL_SECONDS = 5

async def process_job(session: AsyncSession, job: Job):
    logger.info(f"Processing Job {job.job_id} (Document: {job.document_id})")
    
    try:
        # 1. Update Job Status to Processing
        # We need to update and commit immediately so other workers (if any) don't pick it up
        # Ideally select ... for update skip locked, but for simple polling:
        job.status = IngestionStatus.processing
        job.updated_at = datetime.utcnow()
        await session.commit()
        
        # 2. Get Document and File Info
        # Re-fetch document to ensure we have it attached or query it
        stmt = select(Document).where(Document.document_id == job.document_id)
        result = await session.execute(stmt)
        document = result.scalar_one_or_none()
        
        if not document:
            raise ValueError(f"Document {job.document_id} not found")
            
        settings = get_settings()
        storage = get_default_storage()
        transcription_service = get_transcription_service()
        embedding_service = get_embedding_service()
        
        chunks_data = [] # List[ChunkMetadata]
        
        # 3. Process based on Source Type
        if document.source_type == DocumentSourceType.audio:
            logger.info(f"Transcribing audio from {document.source_uri}")
            
            # GCS URI is in document.source_uri
            # Transcription Service handles GCS URI directly
            transcription = transcription_service.transcribe_audio(document.source_uri)
            
            logger.info(f"Transcription complete. Chunking {len(transcription['words'])} words...")
            
            # Store full transcript somewhere? 
            # Ideally update Document content or store as a special Chunk?
            # For now, just chunk it.
            
            chunks_metadata = chunking_service.chunk_transcript(
                transcript=transcription['transcript'],
                words=transcription['words']
            )
            
            chunks_data = chunks_metadata
            
        elif document.source_type in (DocumentSourceType.text, DocumentSourceType.markdown, DocumentSourceType.pdf):
            logger.info(f"Downloading document from {document.source_uri}")
            
            # Download Logic
            from google.cloud import storage as gcs
            if document.source_uri.startswith("gs://"):
                parts = document.source_uri[5:].split("/", 1)
                bucket_name = parts[0]
                blob_name = parts[1]
                
                storage_client = gcs.Client()
                bucket = storage_client.bucket(bucket_name)
                blob = bucket.blob(blob_name)
                
                # Download as bytes to support PDF
                file_bytes = blob.download_as_bytes()
                
                # Extract Text
                from app.extraction import extract_document_text
                
                # Determine file type from extension of source_uri or document.title
                # Simple guess from title
                ext = document.title.split(".")[-1].lower() if "." in document.title else "txt"
                if document.source_type == DocumentSourceType.pdf: ext = "pdf"
                
                extracted_content = extract_document_text(file_bytes, ext)
                
                # Chunk Document
                chunks_metadata = chunking_service.chunk_document(
                    pages=extracted_content['pages']
                )
                
                chunks_data = chunks_metadata
            else:
                 # Local file testing?
                 chunks_data = [] # Not supported for now unless mocked
        
        logger.info(f"Generated {len(chunks_data)} chunks. Generating embeddings...")
        
        # 4. Generate Embeddings
        texts = [c['text'] for c in chunks_data]
        embeddings = embedding_service.generate_embeddings(texts)
        
        # 5. Store Chunks
        logger.info(f"Storing {len(embeddings)} encoded chunks...")
        
        for i, chunk_meta in enumerate(chunks_data):
            # Check for duplicates (Idempotency)
            # (document_id, chunk_index)
            stmt = select(Chunk).where(
                Chunk.document_id == job.document_id,
                Chunk.chunk_index == chunk_meta['chunk_index']
            )
            existing = (await session.execute(stmt)).scalar_one_or_none()
            
            if existing:
                # Update? Or Skip?
                # Let's update in case re-running with new logic
                existing.text = chunk_meta['text']
                existing.embedding = embeddings[i]
                existing.start_offset = chunk_meta.get('start_time')
                existing.end_offset = chunk_meta.get('end_time')
                existing.page_number = chunk_meta.get('page_number')
                existing.updated_at = datetime.utcnow()
            else:
                new_chunk = Chunk(
                    chunk_id=uuid.uuid4(),
                    user_id=job.user_id,
                    document_id=job.document_id,
                    chunk_index=chunk_meta['chunk_index'],
                    text=chunk_meta['text'],
                    embedding=embeddings[i],
                    start_offset=chunk_meta.get('start_time'),
                    end_offset=chunk_meta.get('end_time'),
                    page_number=chunk_meta.get('page_number'),
                    source_ref=chunk_meta.get('metadata', {}), 
                    created_at=datetime.utcnow()
                )
                session.add(new_chunk)
        
        # 6. Complete Job
        job.status = IngestionStatus.completed
        job.updated_at = datetime.utcnow()
        await session.commit()
        
        logger.info(f"Job {job.job_id} COMPLETED.")
        
    except Exception as e:
        logger.error(f"Job {job.job_id} FAILED: {e}")
        import traceback
        traceback.print_exc()
        
        # Rollback previous uncommitted changes if any userspace error
        # But we want to commit the Failure status.
        await session.rollback()
        
        job.status = IngestionStatus.failed
        job.error_message = str(e)
        job.updated_at = datetime.utcnow()
        await session.commit()


async def run_worker():
    logger.info("Starting Background Worker...")
    settings = get_settings()
    
    # Engine for worker
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    while True:
        try:
            async with AsyncSessionLocal() as session:
                # Poll for pending jobs
                # Skip locked to allow multiple workers (Postgres feature)
                stmt = select(Job).where(
                    Job.status == IngestionStatus.pending
                ).order_by(Job.created_at.asc()).limit(1)
                
                result = await session.execute(stmt)
                job = result.scalar_one_or_none()
                
                if job:
                    await process_job(session, job)
                else:
                    pass
                    # No jobs
            
        except Exception as e:
            logger.error(f"Worker Loop Error: {e}")
            await asyncio.sleep(5) # Backoff on DB error
            
        await asyncio.sleep(POLL_INTERVAL_SECONDS)

if __name__ == "__main__":
    if os.name == 'nt':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(run_worker())
