
import asyncio
import uuid
import os
import json
from datetime import datetime, timedelta
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import select, delete

from app.config import get_settings
from app.models import Chunk, Document, User, IngestionStatus, DocumentSourceType
from app.search import search_service

async def run_verification():
    print("Starting Semantic Search Verification...")
    
    settings = get_settings()
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    test_run_id = str(uuid.uuid4())[:8]
    user_id = uuid.uuid4()
    
    inputs = []
    results = []
    
    # helper to log
    def log_step(name, input_data, expected, actual, passed):
        results.append({
            "test_case": name,
            "inputs": input_data,
            "expected": expected,
            "actual": actual,
            "passed": passed
        })

    async with AsyncSessionLocal() as session:
        # 1. Setup Data
        # User
        session.add(User(user_id=user_id))
        
        # Docs
        doc1_id = uuid.uuid4()
        doc1 = Document(document_id=doc1_id, user_id=user_id, source_type=DocumentSourceType.text, title="search_doc_1.txt", source_uri="x", status=IngestionStatus.completed)
        session.add(doc1)
        
        doc2_id = uuid.uuid4()
        doc2 = Document(document_id=doc2_id, user_id=user_id, source_type=DocumentSourceType.text, title="search_doc_2.txt", source_uri="x", status=IngestionStatus.completed)
        session.add(doc2)
        
        # Chunks with orthogonal vectors (dimension 768)
        # We'll use start of vector to distinct them
        vec_a = [1.0] + [0.0] * 767
        vec_b = [0.0, 1.0] + [0.0] * 766
        vec_c = [0.0, 0.0, 1.0] + [0.0] * 765
        
        chunk1 = Chunk(
            chunk_id=uuid.uuid4(), user_id=user_id, document_id=doc1_id, chunk_index=0, 
            text="Apple Pie Recipe", embedding=vec_a, source_ref={}, created_at=datetime.utcnow()
        )
        chunk2 = Chunk(
            chunk_id=uuid.uuid4(), user_id=user_id, document_id=doc1_id, chunk_index=1, 
            text="Banana Bread Recipe", embedding=vec_b, source_ref={}, created_at=datetime.utcnow() - timedelta(days=5)
        )
        chunk3 = Chunk(
            chunk_id=uuid.uuid4(), user_id=user_id, document_id=doc2_id, chunk_index=0, 
            text="Carrot Cake Recipe", embedding=vec_c, source_ref={}, created_at=datetime.utcnow()
        )
        
        session.add_all([chunk1, chunk2, chunk3])
        await session.commit()
        
        # Case 1: Search Exact Match
        # Query: vec_a
        # Expected: chunk1 first
        query = vec_a
        search_results = await search_service.semantic_search(session, query, user_id, limit=5)
        
        passed = False
        top_text = "None"
        if search_results:
            top_text = search_results[0]['text']
            if top_text == "Apple Pie Recipe" and search_results[0]['score'] > 0.99:
                passed = True
                
        log_step(
            "Exact Vector Match",
            {"query_vector_preview": "[1.0, 0.0, ...]", "user_id": str(user_id)},
            "Top result: Apple Pie Recipe, Score ~ 1.0",
            f"Top result: {top_text}, Score: {search_results[0]['score'] if search_results else 0}",
            passed
        )
        
        # Case 2: Document Filter
        # Query: vec_a (matches chunk1 strongly) but Filter Doc 2 (contains only chunk3)
        # Expected: Should NOT find chunk1. Should find chunk3 (Carrot) even if low score, or nothing relevant, 
        # but technically cosine distance will assume some return.
        # Actually since vectors are orthogonal, score for others is 0 (dist 1) or worse.
        
        search_results = await search_service.semantic_search(
            session, query, user_id, limit=5,
            filters={"document_id": str(doc2_id)}
        )
        
        found_ids = [r['text'] for r in search_results]
        passed = "Apple Pie Recipe" not in found_ids and "Carrot Cake Recipe" in found_ids
        
        log_step(
            "Document Filter (Doc 2)",
            {"filter_doc_id": str(doc2_id)},
            "Should NOT contain 'Apple Pie Recipe', Should contain 'Carrot Cake Recipe'",
            f"Found: {found_ids}",
            passed
        )
        
        # Case 3: Date Filter
        # chunk2 was created 5 days ago. chunk1 today.
        # Filter for Start Date = Yesterday
        # Expected: chunk1 only (approx).
        
        yesterday = datetime.utcnow() - timedelta(days=1)
        search_results = await search_service.semantic_search(
            session, query, user_id, limit=5,
            filters={"start_date": yesterday}
        )
        
        found_ids = [r['text'] for r in search_results]
        passed = "Apple Pie Recipe" in found_ids and "Banana Bread Recipe" not in found_ids
        
        log_step(
            "Date Filter (> Yesterday)",
            {"start_date": yesterday.isoformat()},
            "Should contain 'Apple Pie Recipe', Should NOT contain 'Banana Bread Recipe'",
            f"Found: {found_ids}",
            passed
        )

        
        # Cleanup
        await session.execute(delete(User).where(User.user_id == user_id))
        await session.commit()
    
    # Write Report
    report_path = "verification_report_4_1.md"
    with open(report_path, "w", encoding="utf-8") as f:
        f.write("# Verification Report: Feature 4.1 (Semantic Search)\n\n")
        f.write("| Test Case | Inputs | Expected | Actual | Passed |\n")
        f.write("|-----------|--------|----------|--------|--------|\n")
        for r in results:
            # simple safe formatting
            inp = json.dumps(r['inputs']).replace("|", "\\|")
            f.write(f"| {r['test_case']} | {inp} | {r['expected']} | {r['actual']} | {'✅' if r['passed'] else '❌'} |\n")
            
    print(f"Verification finished. Report written to {report_path}")

if __name__ == "__main__":
    if os.name == 'nt':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(run_verification())
