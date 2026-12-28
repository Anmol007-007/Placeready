from fastapi import FastAPI

from app.routers import auth, me

# Creates the web application. We call it "app".
app = FastAPI(title="PlaceReady API")


@app.get("/healthz")
def healthz():
    # A health check: a simple message that shows the server is running.
    return {"status": "ok"}


# Attach the sign-in and profile routes to the app.
app.include_router(auth.router)
app.include_router(me.router)