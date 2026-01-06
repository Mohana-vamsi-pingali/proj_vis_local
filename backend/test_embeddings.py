
from app.embeddings import get_embedding_service, EmbeddingService
from app.config import get_settings
import sys

def test_embeddings():
    print("Initializing Embedding Service...")
    service = get_embedding_service()
    
    settings = get_settings()
    print(f"Project ID: {settings.GCP_PROJECT_ID}")
    
    # Test Data: 5 sentences
    texts = [
        "This is the first sentence.",
        "Here is another one.",
        "Embeddings are useful for semantic search.",
        "Vertex AI provides managed embeddings.",
        "Testing batch processing capabilities."
    ]
    
    print(f"Generating embeddings for {len(texts)} texts...")
    try:
        embeddings = service.generate_embeddings(texts)
        
        print(f"Generated {len(embeddings)} vectors.")
        
        if len(embeddings) != len(texts):
            print("ERROR: Count mismatch")
            sys.exit(1)
            
        dim = len(embeddings[0])
        print(f"Vector dimension: {dim}")
        
        if dim != 768:
            print(f"WARNING: Expected 768 dimensions, got {dim}")
            
        print("Embedding test passed.")
        
    except Exception as e:
        print(f"Embedding generation failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    test_embeddings()
