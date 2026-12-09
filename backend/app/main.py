"""beav API. Run from the backend folder:  uvicorn app.main:app --reload"""
import logging
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from . import telegram
from .config import settings
from .database import init_db
from .errors import register_error_handlers
from .routers import ai, analytics, auth, forms, greeting, groups, misc, organizations

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    telegram.start_bot()
    yield
    telegram.stop_bot()


app = FastAPI(title="beav API", version="1.0.0", lifespan=lifespan,
              description="Volunteer registration platform: forms, applications, groups, analytics and AI.")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url, "http://127.0.0.1:5173", "http://localhost:5173"],
    allow_methods=["*"], allow_headers=["*"],
)
register_error_handlers(app)

for r in (auth.router, organizations.router, forms.router, groups.router, analytics.router, ai.router, misc.router):
    app.include_router(r, prefix="/api/v1")
app.include_router(greeting.router)
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")


@app.get("/", include_in_schema=False)
def home():
    return RedirectResponse("/api/v1/greeting")
