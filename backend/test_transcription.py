
from app.transcription import get_transcription_service, MockTranscriptionService
import sys

def test_transcription():
    print("Initializing Transcription Service...")
    try:
        service = get_transcription_service()
    except Exception as e:
        print(f"Failed to initialize service: {e}")
        sys.exit(1)

    if not isinstance(service, MockTranscriptionService):
        print("WARNING: Not using MockTranscriptionService (expected for default/local test)")
    
    gcs_uri = "gs://mock-bucket/test-audio.mp3"
    print(f"Transcribing {gcs_uri}...")
    
    try:
        result = service.transcribe_audio(gcs_uri)
        print("Transcription successful.")
        print(f"Transcript: {result['transcript']}")
        print(f"Word count: {len(result['words'])}")
        
        # Verify structure
        if "transcript" not in result or "words" not in result:
            print("ERROR: Result missing keys")
            sys.exit(1)
            
        first_word = result['words'][0]
        if not all(k in first_word for k in ("text", "start_time", "end_time")):
            print("ERROR: Word missing keys")
            sys.exit(1)
            
        print("Structure verification passed.")
        
    except Exception as e:
        print(f"Transcription failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    test_transcription()
