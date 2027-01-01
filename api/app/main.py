from fastapi import FastAPI

from app.routers import answers, attempts, auth, me, questions, results, tests

# Creates the web application. We call it "app".
app = FastAPI(title="PlaceReady API")


@app.get("/healthz")
def healthz():
    # A health check: a simple message that shows the server is running.
    return {"status": "ok"}


# Attach each group of routes to the app.
app.include_router(auth.router)
app.include_router(me.router)
app.include_router(questions.router)
app.include_router(tests.router)
app.include_router(attempts.router)
app.include_router(answers.router)
app.include_router(results.router)