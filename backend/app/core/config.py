import os
from pathlib import Path
from pydantic_settings import BaseSettings

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = BASE_DIR.parent / "data"
UPLOADS_DIR = DATA_DIR / "uploads"
PARSED_DIR = DATA_DIR / "parsed"
CHROMA_DIR = DATA_DIR / "chroma_db"

for d in [DATA_DIR, UPLOADS_DIR, PARSED_DIR, CHROMA_DIR]:
    d.mkdir(parents=True, exist_ok=True)

class Settings(BaseSettings):
    # App
    APP_NAME: str = "Financial RAG"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = True

    # Database
    DATABASE_URL: str = f"sqlite:///{DATA_DIR}/app.db"

    # ChromaDB
    CHROMA_PERSIST_DIR: str = str(CHROMA_DIR)
    CHROMA_COLLECTION_NAME: str = "financial_docs"

    # Embedding
    EMBEDDING_MODEL: str = "BAAI/bge-large-zh-v1.5"
    EMBEDDING_DEVICE: str = "cpu"
    EMBEDDING_BATCH_SIZE: int = 32

    # LLM
    LLM_PROVIDER: str = "deepseek"  # deepseek | kimi | kimi-code
    LLM_API_KEY: str = ""
    LLM_BASE_URL: str = ""          # 空 = 由 provider 自动选择
    LLM_MODEL: str = ""             # 空 = 由 provider 自动选择
    LLM_TEMPERATURE: float = 0.3
    LLM_MAX_TOKENS: int = 2500

    # MinerU
    MINERU_BACKEND: str = "pipeline"
    MINERU_LANG: str = "ch"

    # Retrieval
    VECTOR_TOP_K: int = 20
    BM25_TOP_K: int = 20
    RERANK_TOP_K: int = 10
    FINAL_TOP_K: int = 5
    RRF_K: int = 60

    # Files
    MAX_UPLOAD_SIZE: int = 100 * 1024 * 1024  # 100MB
    ALLOWED_EXTENSIONS: set[str] = {".pdf", ".docx", ".pptx", ".xlsx", ".txt", ".md"}

    class Config:
        env_file = ".env"
        case_sensitive = True

settings = Settings()
