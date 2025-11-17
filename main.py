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
    allow_origins=origins,      # or ["*"] for all origins (not recommended in prod)
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.mount("/api", api_app)

@app.get("/")
def home():
    #print(f"Status check: {api.status_check()}")
    return FileResponse("index.html")

def main():
    print(AZERICARD_API_PRIVATE_KEY)
    print(AZERICARD_API_PUBLIC_KEY)


if __name__ == "__main__":
    main()
    uvicorn.run("__main__:app", host="0.0.0.0", port=8000, reload=True, workers=1)
    #home()
