from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.analytics import router as analytics_router
from app.config import CORS_ORIGINS
from app.security import WriteProtectionMiddleware

app = FastAPI(
    title="Malibaara Insights API",
    version="1.0.0"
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
