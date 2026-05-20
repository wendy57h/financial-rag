from datetime import datetime
from sqlalchemy import create_engine, Column, String, Integer, DateTime, Text, ForeignKey, Table, Float, Boolean
from sqlalchemy.orm import declarative_base, sessionmaker, relationship
from sqlalchemy.sql import func
from .config import settings

engine = create_engine(
    settings.DATABASE_URL,
    connect_args={"check_same_thread": False} if settings.DATABASE_URL.startswith("sqlite") else {},
    echo=settings.DEBUG
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# Association table for document tags
document_tag = Table(
    "document_tag",
    Base.metadata,
    Column("document_id", String, ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True),
    Column("tag_id", String, ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True)
)

class Folder(Base):
    __tablename__ = "folders"

    id = Column(String, primary_key=True, index=True)
    name = Column(String, nullable=False)
    parent_id = Column(String, ForeignKey("folders.id"), nullable=True)
    path = Column(String, default="")
    created_at = Column(DateTime, default=func.now())

    children = relationship("Folder", back_populates="parent", remote_side=[id])
    parent = relationship("Folder", back_populates="children", remote_side=[parent_id])
    documents = relationship("Document", back_populates="folder")

class Tag(Base):
    __tablename__ = "tags"

    id = Column(String, primary_key=True, index=True)
    name = Column(String, nullable=False, unique=True)
    color = Column(String, default="#0f3e17")
    created_at = Column(DateTime, default=func.now())

    documents = relationship("Document", secondary=document_tag, back_populates="tags")

class Document(Base):
    __tablename__ = "documents"

    id = Column(String, primary_key=True, index=True)
    filename = Column(String, nullable=False)
    original_name = Column(String, nullable=False)
    folder_id = Column(String, ForeignKey("folders.id"), nullable=True)
    status = Column(String, default="pending")  # pending, parsing, completed, failed
    parse_progress = Column(Integer, default=0)
    page_count = Column(Integer, default=0)
    file_size = Column(Integer, default=0)
    file_path = Column(String)
    parse_result_path = Column(String)
    metadata_json = Column(Text, default="{}")
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())

    folder = relationship("Folder", back_populates="documents")
    tags = relationship("Tag", secondary=document_tag, back_populates="documents")
    chunks = relationship("DocumentChunk", back_populates="document", cascade="all, delete-orphan")

class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id = Column(String, primary_key=True, index=True)
    document_id = Column(String, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    chunk_index = Column(Integer, nullable=False)
    chunk_type = Column(String, default="text")  # text, table, image, title
    text = Column(Text)
    page = Column(Integer, default=0)
    bbox = Column(String, nullable=True)
    is_financial_table = Column(Boolean, default=False)
    chroma_id = Column(String, nullable=True)
    created_at = Column(DateTime, default=func.now())

    document = relationship("Document", back_populates="chunks")

class QueryLog(Base):
    __tablename__ = "query_logs"

    id = Column(String, primary_key=True, index=True)
    query = Column(Text, nullable=False)
    answer = Column(Text)
    sources = Column(Text, default="[]")
    latency_ms = Column(Integer, default=0)
    created_at = Column(DateTime, default=func.now())

# Create tables
Base.metadata.create_all(bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
