from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from apps.api.routers import health, runs, ui


app = FastAPI(title="Markov Governance Demo")


@app.exception_handler(StarletteHTTPException)
async def contract_http_exception_handler(request, exc: StarletteHTTPException):
    # Keep contract error shape: {"error":{"code","message"}}
    if isinstance(exc.detail, dict) and "error" in exc.detail:
        return JSONResponse(status_code=exc.status_code, content=exc.detail)
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": f"http_{exc.status_code}", "message": str(exc.detail)}},
    )


@app.exception_handler(RequestValidationError)
async def contract_validation_exception_handler(request, exc: RequestValidationError):
    return JSONResponse(
        status_code=400,
        content={"error": {"code": "validation_error", "message": "request validation failed"}},
    )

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
async def root_redirect(request: Request):
    return await ui.index(request)
