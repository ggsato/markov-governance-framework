from __future__ import annotations

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from apps.api.routers import health, runs, ui


app = FastAPI(title="Markov Governance Demo")

app.include_router(health.router)
app.include_router(runs.router)
app.include_router(ui.router)

# Optional: serve static assets if present
try:
    app.mount("/static", StaticFiles(directory="static"), name="static")
except RuntimeError:
    # static dir may not exist in early stages
    pass


@app.get("/", response_class=HTMLResponse)
def root_redirect():
    return ui.index()
