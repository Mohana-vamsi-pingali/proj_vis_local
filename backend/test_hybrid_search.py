
import asyncio
import uuid
import os
import json
from unittest.mock import MagicMock, patch
from datetime import datetime
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import delete

from app.config import get_settings
from app.models import Chunk, Document, User, IngestionStatus, DocumentSourceType, Base
from app.search import search_service

# Mock Embedding Service to avoid API calls and ensure deterministic vectors
class MockSearchEmbedding:
    def generate_embeddings(self, texts):
        # Return a fixed vector for query to match specific chunks
        return [[1.0] + [0.0] * 767 for _ in texts]

async def run_hybrid_verification():
    print("Starting Hybrid Search Verification...")
    
    settings = get_settings()
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    user_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    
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
        # User & Doc
        session.add(User(user_id=user_id))
        session.add(Document(document_id=doc_id, user_id=user_id, source_type=DocumentSourceType.text, title="hybrid.txt", source_uri="x", status=IngestionStatus.completed))
        
        # Chunk A: Matches SEMANTIC ONLY (Embedding matches Mock [1,0...])
        vec_a = [1.0] + [0.0] * 767
        chunk_a = Chunk(chunk_id=uuid.uuid4(), user_id=user_id, document_id=doc_id, chunk_index=0, 
                        text="Unrelated text but vector matches.", embedding=vec_a, source_ref={}, created_at=datetime.utcnow())
        
        # Chunk B: Matches KEYWORD ONLY (Text matches "Hybrid")
        vec_b = [0.0] + [1.0] * 767 # Distinct from query
        chunk_b = Chunk(chunk_id=uuid.uuid4(), user_id=user_id, document_id=doc_id, chunk_index=1, 
                        text="Hybrid cars are efficient.", embedding=vec_b, source_ref={}, created_at=datetime.utcnow())
        
        # Chunk C: Matches BOTH (Text "Hybrid", Vector Match)
        vec_c = [1.0] + [0.0] * 767
        chunk_c = Chunk(chunk_id=uuid.uuid4(), user_id=user_id, document_id=doc_id, chunk_index=2, 
                        text="Hybrid approach is best.", embedding=vec_c, source_ref={}, created_at=datetime.utcnow())
        
        session.add_all([chunk_a, chunk_b, chunk_c])
        await session.commit()
        
        # Patch get_embedding_service
        # Must patch where it is defined since it is imported inside the method
        with patch("app.embeddings.get_embedding_service", return_value=MockSearchEmbedding()):
            # Query: "Hybrid"
            # - Keyword Search should find B and C.
            # - Semantic Search (Query vec [1,0...]) should find A and C.
            # - Result should have C ranked highest (present in both).
            
            res = await search_service.hybrid_search(session, "Hybrid", user_id, limit=10)
            
            # Checks
            if not res:
                log_step("Fusion Results", "Query 'Hybrid'", "3 results", "0 results", False)
            else:
                top_chunk_text = res[0]['text']
                # C should be top
                passed = top_chunk_text == "Hybrid approach is best."
                
                texts = [r['text'] for r in res]
                log_step("RRF Ranking", 
                         {"query": "Hybrid"}, 
                         "Top: 'Hybrid approach is best.' (C). Found A, B, C.",
                         f"Top: '{top_chunk_text}'. Found: {texts}",
                         passed)
                
                # Verify scores
                # C: Rank 1 Semantic (score ~1/61) + Rank 1 Keyword (~1/61) -> ~0.032
                # A: Rank 2 Semantic (~1/62) + Rank inf Keyword (0) -> ~0.016
                # B: Rank inf Semantic (0) + Rank 2 Keyword (~1/62) -> ~0.016
                # So C > A and C > B.
                # Between A and B, depends on tie-breaking or exact ranking.
                
                c_score = res[0]['fusion_score']
                log_step("Score Verification", "Check C score", "> 0.03 (approx 2/61)", f"{c_score}", c_score > 0.03)

    # Report
    report_path = "verification_report_4_3.md"
    with open(report_path, "w", encoding="utf-8") as f:
        f.write("# Verification Report: Feature 4.3 (Hybrid Retrieval RRF)\n\n")
        f.write("| Test Case | Inputs | Expected | Actual | Passed |\n")
        f.write("|-----------|--------|----------|--------|--------|\n")
        for r in results:
            inp = json.dumps(r['inputs']).replace("|", "\\|")
            f.write(f"| {r['test_case']} | {inp} | {r['expected']} | {r['actual']} | {'✅' if r['passed'] else '❌'} |\n")

    print(f"Hybrid verification finished. Report: {report_path}")

if __name__ == "__main__":
    if os.name == 'nt':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(run_hybrid_verification())
