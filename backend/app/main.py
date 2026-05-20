import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager

from app.core.config import settings, DATA_DIR
from app.routers import files, folders, tags, query, stats
from app.services.vector_store import VectorStore
from app.services.embedder import BGEEmbedder

# Global service instances
vector_store: VectorStore = None
embedder: BGEEmbedder = None

@asynccontextmanager
async def lifespan(app: FastAPI):
    global vector_store, embedder
    # Startup
    embedder = BGEEmbedder()
    vector_store = VectorStore()
    yield
    # Shutdown
    pass

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="金融文档智能问答系统 - Financial Document RAG",
    lifespan=lifespan
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static files for uploads
uploads_path = DATA_DIR / "uploads"
app.mount("/uploads", StaticFiles(directory=str(uploads_path)), name="uploads")

# Include routers
app.include_router(folders.router, prefix="/api/folders", tags=["folders"])
app.include_router(files.router, prefix="/api/files", tags=["files"])
app.include_router(tags.router, prefix="/api/tags", tags=["tags"])
app.include_router(query.router, prefix="/api/query", tags=["query"])
app.include_router(stats.router, prefix="/api/stats", tags=["stats"])

@app.get("/health")
async def health_check():
    return {"status": "ok", "version": settings.APP_VERSION}

@app.get("/")
async def root():
    return {"message": "Financial RAG API", "docs": "/docs"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=settings.DEBUG)
