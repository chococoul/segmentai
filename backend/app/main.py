from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.analytics import router as analytics_router
from app.config import CORS_ORIGINS
from app.json_response import SafeJSONResponse
from app.security import WriteProtectionMiddleware
from app.services.verification import ensure_table


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Idempotent : crée la table de veille si elle n'existe pas encore.
    ensure_table()
    yield


app = FastAPI(
    title="Malibaara Insights API",
    version="1.0.0",
    lifespan=lifespan,
    default_response_class=SafeJSONResponse,
)

app.add_middleware(WriteProtectionMiddleware)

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
        "message": "Malibaara Insights API",
        "status": "running"
    }

@app.get("/health")
def health_check():
    return {
        "status": "healthy"
    }
app.include_router(
    analytics_router,
    prefix="/api"
)
