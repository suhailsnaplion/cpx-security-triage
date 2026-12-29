"""Start the website on this computer: python run_web.py, then open http://localhost:8000"""

import uvicorn

if __name__ == "__main__":
    print("Open http://localhost:8000 in your browser. Press Ctrl+C here to stop.")
    uvicorn.run("alert_helper.web:app", host="127.0.0.1", port=8000, log_level="warning")
