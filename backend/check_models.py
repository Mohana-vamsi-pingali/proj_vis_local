
import sys
import os

# Add backend to path
sys.path.append(os.getcwd())

try:
    from app.models import Document, Job, Chunk
    print("Models imported successfully.")
except Exception as e:
    print(f"CRASH: {e}")
    import traceback
    traceback.print_exc()
