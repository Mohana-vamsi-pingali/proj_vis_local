
import requests

def test_upload():
    url = "http://127.0.0.1:8001/api/ingest/upload"
    # Create a dummy file
    files = {'file': ('test.txt', b'Hello world content')}
    
    try:
        response = requests.post(url, files=files)
        print(f"Status: {response.status_code}")
        print(f"Response: {response.text}")
    except Exception as e:
        print(f"Request failed: {e}")

if __name__ == "__main__":
    test_upload()
