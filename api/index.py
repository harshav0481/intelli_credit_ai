import subprocess
import sys

def handler(request):
    process = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", "app.py", "--server.port=8000", "--server.headless=true"]
    )
    return {"statusCode": 200, "body": "Streamlit app started"}