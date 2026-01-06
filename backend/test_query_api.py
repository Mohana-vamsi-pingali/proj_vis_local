
import asyncio
import uuid
import os
import json
from unittest.mock import MagicMock, patch
from datetime import datetime
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

from app.config import get_settings
from app.models import Chunk, Document, User, IngestionStatus, DocumentSourceType, Base
from app.api.query import query_endpoint, QueryRequest, QueryResponse

# Mock Search & LLM to verify orchestration
class MockLLMService:
    def generate_answer(self, query, context_chunks):
        if not context_chunks:
            return {"answer": "No info.", "citations": []}
            
        return {
            "answer": f"Answer to '{query}' based on {len(context_chunks)} chunks.",
            "citations": [
                {
                    "citation_marker": "[1]",
                    "document_id": context_chunks[0]['document_id'],
                    "text_snippet": "Snippet...",
                    "page_number": 1,
                    "score": 0.9
                }
            ]
        }

async def run_query_api_verification():
    print("Starting Query API Verification...")
    
    settings = get_settings()
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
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
        
    # Mock Search Service results
    mock_chunks = [
        {
            "chunk_id": str(uuid.uuid4()),
            "document_id": str(uuid.uuid4()),
            "text": "Relevant info about the query.",
            "fusion_score": 0.95,
            "method": "hybrid",
            "metadata": {"page_number": 1, "source_ref": {}}
        }
    ]

    async with AsyncSessionLocal() as session:
        # Patch Search and LLM
        with patch("app.api.query.search_service.hybrid_search", return_value=mock_chunks) as mock_search, \
             patch("app.api.query.get_llm_service", return_value=MockLLMService()):
            
            # Test 1: Simple Query
            req = QueryRequest(query="Test Question")
            # We call the endpoint function directly to allow dependency injection of 'db' if needed, 
            # Or simplified: use FastAPI TestClient?
            # TestClient is better for integration. But direct call works for logic check.
            
            resp = await query_endpoint(req, db=session)
            
            # Check LLM called and Response formatted
            passed = resp.answer == "Answer to 'Test Question' based on 1 chunks." and len(resp.citations) == 1
            log_step("Basic Query Flow", {"query": "Test Question"}, "Answer based on chunks", resp.answer, passed)
            
            # Verify Search Filters (Implicit)
            # Check if search was called with correct user_id
            # mock_search.assert_called() 
            # Note: parse_temporal_intent should return None
            
            # Test 2: Temporal Query "last week"
            req_time = QueryRequest(query="What happened last week?")
            resp_time = await query_endpoint(req_time, db=session)
            
            # Verify Search Filter
            # mock_search call args
            call_args = mock_search.call_args_list[-1]
            filters = call_args[1]['filters']
            
            passed_time = "start_date" in filters
            log_step("Temporal Parsing 'last week'", 
                     {"query": "What happened last week?"}, 
                     "Filter start_date present", 
                     f"Filters: {filters}", 
                     passed_time)

    # Report
    report_path = "verification_report_4_4.md"
    with open(report_path, "w", encoding="utf-8") as f:
        f.write("# Verification Report: Feature 4.4 (Query API)\n\n")
        f.write("| Test Case | Inputs | Expected | Actual | Passed |\n")
        f.write("|-----------|--------|----------|--------|--------|\n")
        for r in results:
            inp = json.dumps(r['inputs']).replace("|", "\\|")
            f.write(f"| {r['test_case']} | {inp} | {r['expected']} | {r['actual']} | {'✅' if r['passed'] else '❌'} |\n")

    print(f"Query API verification finished. Report: {report_path}")

if __name__ == "__main__":
    if os.name == 'nt':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(run_query_api_verification())
