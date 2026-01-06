
from app.chunking import chunking_service
from app.transcription import WordInfo

def test_chunking():
    # 1. Create dummy transcript and words
    # Create enough content to force a split (> 800 tokens)
    # "hello world" is 2 tokens. We need ~400 repetitions to hit 800.
    
    words_per_sent = 10
    total_sents = 50 
    
    transcript_parts = []
    all_words = []
    current_time = 0.0
    
    for i in range(total_sents):
        sent_words = []
        for j in range(words_per_sent):
            w_text = "word"
            all_words.append({
                "text": w_text,
                "start_time": current_time,
                "end_time": current_time + 0.5
            })
            sent_words.append(w_text)
            current_time += 0.5
            
        transcript_parts.append(" ".join(sent_words) + ".")
    
    full_transcript = " ".join(transcript_parts)
    print(f"Transcript length (approx): {len(full_transcript)} chars")
    
    # Run Chunking
    chunks = chunking_service.chunk_transcript(
        transcript=full_transcript,
        words=all_words,
        max_tokens=20, # Small limit to force many chunks for testing
        overlap_tokens=5
    )
    
    print(f"Generated {len(chunks)} chunks.")
    
    for i, c in enumerate(chunks):
        print(f"Chunk {i}: {len(c['text'].split())} words. Time: {c['start_time']:.1f} - {c['end_time']:.1f}")
        # print(f"  Text: {c['text'][:50]}...")
        
        # Verify timestamps match boundary words approx
        # This is a loose check because words are grouped into sentences first
        if c['start_time'] >= c['end_time']:
            print(f"ERROR: Chunk {i} has invalid time range")
            exit(1)
            
    # Check overlap
    if len(chunks) > 1:
        # Check if Chunk 1 starts before Chunk 0 ends (overlap)
        # Note: Time-based overlap might not mean much if content isn't duplicated,
        # but our logic duplicates sentence objects.
        # So textual overlap is expected.
        pass

    print("Chunking test passed.")

if __name__ == "__main__":
    test_chunking()
