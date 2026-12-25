"""FastAPI backend bridge for the HOWL grid-ranking game."""

import logging

# Preserve the existing "cd backend && uvicorn main:app" entry point.
if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.database import engine
from backend.routes import auth, game, issues, leaderboard
from backend.services.request_policy import RequestPolicy, allowed_origins
from backend.storage import prepare_application

logger = logging.getLogger("howl.main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    prepare_application(engine)
    yield
    # Shutdown


app = FastAPI(lifespan=lifespan)

app.add_middleware(RequestPolicy)
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins(),
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.exception_handler(RequestValidationError)
async def bad_request(request: Request, exc: RequestValidationError):
    # FastAPI's default validation response includes the submitted values.
    return JSONResponse(status_code=422, content={"detail": "Invalid request fields"})


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error("Request failed (%s)", type(exc).__name__)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(game.router, prefix="/api", tags=["game"])
app.include_router(leaderboard.router, prefix="/api/leaderboard", tags=["leaderboard"])
app.include_router(issues.router, prefix="/api/issues", tags=["issues"])
