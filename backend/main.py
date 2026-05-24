import logging
import uvicorn
from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from sandeep.backend.config import settings
from sandeep.backend.database import engine, Base
from sandeep.backend.routes import router as api_router

# Setup Logger
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("main")

# Auto-Create Database Tables (SQLite fallback fallback / basic setup)
try:
    logger.info("Initializing database schemas...")
    Base.metadata.create_all(bind=engine)
    logger.info("Database initialized successfully.")
except Exception as e:
    logger.error(f"Error creating database tables: {e}")

app = FastAPI(
    title=settings.APP_NAME,
    description="Scalable backend API supporting dynamic ad revenue distribution, game score verification, and secure cashouts.",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# CORS Policy
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], # In production, lock down to the Flutter Web/App domains
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount API Routers
app.include_router(api_router, prefix="/api/v1")

@app.get("/health", status_code=200)
def health_check():
    return {"status": "healthy", "service": settings.APP_NAME}

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=settings.DEBUG)
