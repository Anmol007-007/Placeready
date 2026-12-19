from fastapi import FastAPI

app = FastAPI(title="PlaceReady API")

@app.get("/healthz")
def healthz():
    return {"status": "ok"}