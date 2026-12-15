from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from app.api.analytics import router as analytics_router
from app.api.auth import router as auth_router
from app.config import CORS_ORIGINS
from app.json_response import SafeJSONResponse
from app.security import AuthMiddleware, WriteProtectionMiddleware
from app.services.verification import ensure_table


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Idempotent : crée la table de veille si elle n'existe pas encore.
    ensure_table()
    yield


app = FastAPI(
    title="Segment AI API",
    version="1.0.0",
    lifespan=lifespan,
    default_response_class=SafeJSONResponse,
)

app.add_middleware(WriteProtectionMiddleware)
app.add_middleware(AuthMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def root():
    return {
        "message": "Segment AI API",
        "status": "running"
    }

@app.get("/health")
def health_check():
    return {
        "status": "healthy"
    }


FAVICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <defs>
    <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#3b82f6"/>
      <stop offset="100%" stop-color="#1d4ed8"/>
    </linearGradient>
  </defs>
  <rect width="64" height="64" rx="16" fill="#0f172a"/>
  <rect x="14" y="30" width="8" height="20" rx="3" fill="url(#g)"/>
  <rect x="28" y="20" width="8" height="30" rx="3" fill="#60a5fa"/>
  <rect x="42" y="14" width="8" height="36" rx="3" fill="#93c5fd"/>
  <circle cx="18" cy="22" r="3.5" fill="#3b82f6"/>
  <path d="M18 22 L32 16 L46 10" stroke="#3b82f6" stroke-width="2.5" stroke-linecap="round" fill="none"/>
</svg>"""


@app.get("/favicon.ico", include_in_schema=False)
@app.get("/favicon.svg", include_in_schema=False)
def favicon():
    return Response(content=FAVICON_SVG, media_type="image/svg+xml")
app.include_router(auth_router, prefix="/api/auth")
app.include_router(
    analytics_router,
    prefix="/api"
)
