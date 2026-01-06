
import requests
import time
import os

# Using port 8001 as per runner configuration
BASE_URL = "http://127.0.0.1:8001/api"

def test_job_flow():
    # 1. Upload File
    upload_url = f"{BASE_URL}/ingest/upload"
    files = {'file': ('test_job.txt', b'Job polling test content')}
    
    print(f"Uploading file to {upload_url}...")
    resp = requests.post(upload_url, files=files)
    
    if resp.status_code != 201:
        print(f"Upload failed: {resp.status_code} - {resp.text}")
        exit(1)
        
    data = resp.json()
    job_id = data['job_id']
    print(f"Upload success. Job ID: {job_id}")
    
    # 2. Poll Job Status
    job_url = f"{BASE_URL}/jobs/{job_id}"
    print(f"Polling job status at {job_url}...")
    
    for _ in range(3):
        resp = requests.get(job_url)
        if resp.status_code == 200:
            job_data = resp.json()
            print(f"Job Status: {job_data['status']}")
            if job_data['job_id'] == job_id:
                print("Job ID matches.")
            else:
                print("Job ID mismatch!")
                exit(1)
        else:
            print(f"Get Job failed: {resp.status_code} - {resp.text}")
            exit(1)
        time.sleep(1)

    print("Job flow test passed.")

if __name__ == "__main__":
    test_job_flow()
