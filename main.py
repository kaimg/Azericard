from config import AZERICARD_API_PRIVATE_KEY, AZERICARD_API_PUBLIC_KEY
from fastapi import FastAPI
import uvicorn
from pathlib import Path
from fastapi.middleware.cors import CORSMiddleware
from api import app as api_app
from fastapi.responses import FileResponse

app = FastAPI()

origins = [
    "http://127.0.0.1:3000",
    "http://127.0.0.1:8000",
    "http://127.0.0.1:8080",
    "http://162.55.61.229:8080",
]   

app.add_middleware(
    CORSMiddleware, 
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/api", api_app)

@app.get("/")
def home():
    return FileResponse("index.html")

def main():
    print("Private Key:", AZERICARD_API_PRIVATE_KEY[:50] if AZERICARD_API_PRIVATE_KEY else "NOT SET")
    print("Public Key:", AZERICARD_API_PUBLIC_KEY[:50] if AZERICARD_API_PUBLIC_KEY else "NOT SET")

if __name__ == "__main__":
    main()
    # FIXED: Proper indentation for uvicorn.run
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True, workers=1)