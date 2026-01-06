
import asyncio
import uuid
import os
import json
from datetime import datetime
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import delete

from app.config import get_settings
from app.models import Chunk, Document, User, IngestionStatus, DocumentSourceType, Base
from app.search import search_service

async def run_keyword_verification():
    print("Starting Keyword Search Verification...")
    
    settings = get_settings()
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    
    # We might need to ensure indexes exist if we just added them to models.py
    # Since we are using an existing DB, we might need to recreate tables or manually add index.
    # For test script, let's try to pass 'create_all' safely?
    # Or assume user has migrated (which we are simulating by just updating code, 
    # but in dev env we usually recreate or alembic). 
    # Let's try to run a raw index creation command if needed or recreate tables.
    # Recreating is safest for verification script as it clears data.
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    user_id = uuid.uuid4()
    
    inputs = []
    results = []
    
    def log_step(name, input_data, expected, actual, passed):
        results.append({
            "test_case": name,
            "inputs": input_data,
            "expected": expected,
            "actual": actual,
            "passed": passed
        })

    async with AsyncSessionLocal() as session:
        # Setup Data
        session.add(User(user_id=user_id))
        doc_id = uuid.uuid4()
        session.add(Document(document_id=doc_id, user_id=user_id, source_type=DocumentSourceType.text, title="kw_doc.txt", source_uri="x", status=IngestionStatus.completed))
        
        # Chunks
        c1 = Chunk(chunk_id=uuid.uuid4(), user_id=user_id, document_id=doc_id, chunk_index=0, text="Project Apollo was a spaceflight program.", embedding=None, source_ref={}, created_at=datetime.utcnow())
        c2 = Chunk(chunk_id=uuid.uuid4(), user_id=user_id, document_id=doc_id, chunk_index=1, text="The Gemini mission preceded Apollo.", embedding=None, source_ref={}, created_at=datetime.utcnow())
        c3 = Chunk(chunk_id=uuid.uuid4(), user_id=user_id, document_id=doc_id, chunk_index=2, text="Random text about cooking.", embedding=None, source_ref={}, created_at=datetime.utcnow())
        
        session.add_all([c1, c2, c3])
        await session.commit()
        
        # Test 1: "Apollo" -> Should match c1 and c2 (c2 mentions Apollo)
        query = "Apollo"
        res = await search_service.keyword_search(session, query, user_id)
        
        found_texts = [r['text'] for r in res]
        passed = len(res) == 2 and "Project Apollo was a spaceflight program." in found_texts
        
        log_step("Single Keyword", {"query": query}, "Match c1, c2", f"Found {len(res)} chunks", passed)
        
        # Test 2: "Spaceflight" -> Match c1
        query = "Spaceflight"
        res = await search_service.keyword_search(session, query, user_id)
        found_texts = [r['text'] for r in res]
        passed = len(res) == 1 and "Project Apollo was a spaceflight program." in found_texts
        log_step("Unique Keyword", {"query": query}, "Match c1 only", f"Found {found_texts}", passed)
        
        # Test 3: "Gemini" -> Match c2
        query = "Gemini"
        res = await search_service.keyword_search(session, query, user_id)
        found_texts = [r['text'] for r in res]
        passed = len(res) == 1 and "The Gemini mission preceded Apollo." in found_texts
        log_step("Proper Noun", {"query": query}, "Match c2 only", f"Found {found_texts}", passed)
        
        # Test 4: "Cooking" -> Match c3
        query = "Cooking"
        res = await search_service.keyword_search(session, query, user_id)
        found_texts = [r['text'] for r in res]
        passed = len(res) == 1 and "Random text about cooking." in found_texts
        log_step("Topic Match", {"query": query}, "Match c3 only", f"Found {found_texts}", passed)

    # Report
    report_path = "verification_report_4_2.md"
    with open(report_path, "w", encoding="utf-8") as f:
        f.write("# Verification Report: Feature 4.2 (Keyword Search)\n\n")
        f.write("| Test Case | Inputs | Expected | Actual | Passed |\n")
        f.write("|-----------|--------|----------|--------|--------|\n")
        for r in results:
            inp = json.dumps(r['inputs']).replace("|", "\\|")
            f.write(f"| {r['test_case']} | {inp} | {r['expected']} | {r['actual']} | {'✅' if r['passed'] else '❌'} |\n")

    print(f"Keyword verification finished. Report: {report_path}")

if __name__ == "__main__":
    if os.name == 'nt':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(run_keyword_verification())
