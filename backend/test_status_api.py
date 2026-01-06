
import asyncio
import uuid
import sys
import urllib.request
import json
from datetime import datetime
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import select, update, delete
from app.config import get_settings
from app.models import Job, User, Document, IngestionStatus, DocumentSourceType

# We need to hit the running API
API_URL = "http://localhost:8001/api/jobs"

async def verify_status_api():
    settings = get_settings()
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    job_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    demo_user_id = uuid.UUID("00000000-0000-0000-0000-000000000000")
    
    print(f"Test Job ID: {job_id}")

    try:
        async with AsyncSessionLocal() as session:
            # Upsert User
            u = await session.get(User, demo_user_id)
            if not u:
                session.add(User(user_id=demo_user_id))
                await session.commit()
                
            # Create Doc
            doc = Document(
                document_id=doc_id,
                user_id=demo_user_id,
                source_type=DocumentSourceType.text,
                title="status_test.txt",
                source_uri="test",
                status=IngestionStatus.pending
            )
            session.add(doc)
            
            # Create Job (Pending)
            job = Job(
                job_id=job_id,
                user_id=demo_user_id,
                document_id=doc_id,
                status=IngestionStatus.pending
            )
            session.add(job)
            await session.commit()
            
        print("Set DB state: PENDING. Verifying API...")
        check_api_status(job_id, IngestionStatus.pending)
        
        # PROCESSING
        async with AsyncSessionLocal() as session:
            await session.execute(
                update(Job).where(Job.job_id == job_id).values(status=IngestionStatus.processing)
            )
            await session.commit()
            
        print("Set DB state: PROCESSING. Verifying API...")
        check_api_status(job_id, IngestionStatus.processing)
        
        # COMPLETED
        async with AsyncSessionLocal() as session:
             await session.execute(
                update(Job).where(Job.job_id == job_id).values(status=IngestionStatus.completed)
            )
             await session.commit()

        print("Set DB state: COMPLETED. Verifying API...")
        check_api_status(job_id, IngestionStatus.completed)
        
        # FAILED
        async with AsyncSessionLocal() as session:
             await session.execute(
                update(Job).where(Job.job_id == job_id).values(
                    status=IngestionStatus.failed,
                    error_message="Test Error"
                )
            )
             await session.commit()

        print("Set DB state: FAILED. Verifying API...")
        data = check_api_status(job_id, IngestionStatus.failed)
        if data.get("error_message") != "Test Error":
            print(f"FAILED: Expected error_message 'Test Error', got {data.get('error_message')}")
            sys.exit(1)
            
        print("Status API Verification PASSED.")

    except Exception as e:
        print(f"Test Failed: {e}")
        sys.exit(1)
    finally:
        # Cleanup
        async with AsyncSessionLocal() as session:
            await session.execute(delete(Job).where(Job.job_id == job_id))
            await session.execute(delete(Document).where(Document.document_id == doc_id))
            await session.commit()

def check_api_status(job_id, expected_status):
    url = f"{API_URL}/{job_id}"
    try:
        with urllib.request.urlopen(url) as response:
            if response.status != 200:
                print(f"API Error: Status {response.status}")
                sys.exit(1)
            
            data = json.loads(response.read().decode())
            # Enum handling: expected_status might be Enum obj
            exp_str = expected_status.value if hasattr(expected_status, 'value') else str(expected_status)
            
            if data['status'] != exp_str:
                print(f"FAILED: Expected {exp_str}, got {data['status']}")
                sys.exit(1)
            return data
    except urllib.error.URLError as e:
        print(f"Could not connect to API: {e}. Is uvicorn running?")
        sys.exit(1)

if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(verify_status_api())
