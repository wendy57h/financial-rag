import os
import uuid
import shutil
import json
import asyncio
from datetime import datetime
from typing import List, Optional
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, BackgroundTasks, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from sqlalchemy import func, desc, asc, or_

from app.core.database import get_db, Document, Tag, document_tag, Folder
from app.core.config import settings, UPLOADS_DIR, PARSED_DIR
from app.models import (
    DocumentResponse, DocumentListResponse, DocumentUpdate,
    BatchMoveRequest, BatchTagRequest, BatchDeleteRequest,
    UploadResponse, TagResponse
)

router = APIRouter()


def _doc_to_response(doc: Document) -> DocumentResponse:
    return DocumentResponse(
        id=doc.id,
        filename=doc.filename,
        original_name=doc.original_name,
        folder_id=doc.folder_id,
        folder_name=doc.folder.name if doc.folder else None,
        tags=[TagResponse(id=t.id, name=t.name, color=t.color, doc_count=0, created_at=t.created_at) for t in doc.tags],
        status=doc.status,
        parse_progress=doc.parse_progress,
        page_count=doc.page_count,
        file_size=doc.file_size,
        metadata=json.loads(doc.metadata_json or "{}"),
        created_at=doc.created_at,
        updated_at=doc.updated_at
    )


@router.post("/upload", response_model=UploadResponse)
async def upload_file(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    folder_id: Optional[str] = Form(None),
    db: Session = Depends(get_db)
):
    # Validate extension
    ext = Path(file.filename or "").suffix.lower()
    if ext not in settings.ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported file type: {ext}")

    # Check folder exists
    if folder_id:
        folder = db.query(Folder).filter(Folder.id == folder_id).first()
        if not folder:
            raise HTTPException(status_code=404, detail="Folder not found")

    doc_id = str(uuid.uuid4())
    original_name = file.filename or "unnamed"
    safe_name = f"{doc_id}{ext}"
    file_path = UPLOADS_DIR / safe_name

    # Save file
    content = await file.read()
    if len(content) > settings.MAX_UPLOAD_SIZE:
        raise HTTPException(status_code=413, detail="File too large")

    with open(file_path, "wb") as f:
        f.write(content)

    # Create document record
    doc = Document(
        id=doc_id,
        filename=safe_name,
        original_name=original_name,
        folder_id=folder_id,
        status="pending",
        parse_progress=0,
        file_size=len(content),
        file_path=str(file_path),
        metadata_json="{}"
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    # Trigger async parsing
    background_tasks.add_task(_parse_document_async, doc_id, str(file_path), original_name)

    return UploadResponse(
        id=doc_id,
        filename=original_name,
        status="pending",
        message="File uploaded, parsing queued"
    )


@router.post("/batch-upload")
async def batch_upload(
    background_tasks: BackgroundTasks,
    files: List[UploadFile] = File(...),
    folder_id: Optional[str] = Form(None),
    db: Session = Depends(get_db)
):
    results = []
    for file in files:
        try:
            result = await upload_file(background_tasks, file, folder_id, db)
            results.append(result)
        except HTTPException as e:
            results.append({"filename": file.filename, "error": e.detail})
    return results


@router.get("", response_model=DocumentListResponse)
def list_files(
    folder_id: Optional[str] = None,
    tags: Optional[str] = None,
    status: Optional[str] = None,
    keyword: Optional[str] = None,
    sort_by: str = "created_at",
    sort_order: str = "desc",
    page: int = 1,
    page_size: int = 20,
    db: Session = Depends(get_db)
):
    query = db.query(Document)

    if folder_id:
        query = query.filter(Document.folder_id == folder_id)
    if status:
        query = query.filter(Document.status == status)
    if keyword:
        query = query.filter(or_(
            Document.original_name.contains(keyword),
            Document.filename.contains(keyword)
        ))
    if tags:
        tag_names = [t.strip() for t in tags.split(",")]
        query = query.join(Document.tags).filter(Tag.name.in_(tag_names))

    total = query.count()

    sort_col = getattr(Document, sort_by, Document.created_at)
    if sort_order == "desc":
        query = query.order_by(desc(sort_col))
    else:
        query = query.order_by(asc(sort_col))

    docs = query.offset((page - 1) * page_size).limit(page_size).all()

    return DocumentListResponse(
        items=[_doc_to_response(d) for d in docs],
        total=total,
        page=page,
        page_size=page_size
    )


@router.get("/parsed/{doc_id}/images/{filename}")
def get_parsed_image(doc_id: str, filename: str):
    """Serve an extracted image from parsed output."""
    image_path = PARSED_DIR / doc_id / "images" / filename
    if not image_path.exists():
        raise HTTPException(status_code=404, detail="Image not found")
    return FileResponse(str(image_path))


@router.get("/{doc_id}/raw")
def get_raw_file(doc_id: str, db: Session = Depends(get_db)):
    """Serve the original uploaded file."""
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    if not doc.file_path or not os.path.exists(doc.file_path):
        raise HTTPException(status_code=404, detail="File not found")

    ext = Path(doc.file_path).suffix.lower()
    media_type = "application/pdf"
    if ext == ".txt":
        media_type = "text/plain"
    elif ext == ".md":
        media_type = "text/markdown"

    return FileResponse(
        doc.file_path,
        media_type=media_type,
        content_disposition_type="inline"
    )


@router.get("/{doc_id}", response_model=DocumentResponse)
def get_document(doc_id: str, db: Session = Depends(get_db)):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return _doc_to_response(doc)


@router.get("/{doc_id}/parse-status")
def get_parse_status(doc_id: str, db: Session = Depends(get_db)):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return {
        "id": doc.id,
        "status": doc.status,
        "parse_progress": doc.parse_progress,
        "page_count": doc.page_count
    }


@router.put("/{doc_id}/move")
def move_document(doc_id: str, folder_id: str, db: Session = Depends(get_db)):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    if folder_id:
        folder = db.query(Folder).filter(Folder.id == folder_id).first()
        if not folder:
            raise HTTPException(status_code=404, detail="Folder not found")
    doc.folder_id = folder_id if folder_id else None
    db.commit()
    db.refresh(doc)
    return _doc_to_response(doc)


@router.put("/{doc_id}/tags")
def update_document_tags(doc_id: str, tag_names: List[str], db: Session = Depends(get_db)):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    # Clear existing tags and add new ones
    doc.tags.clear()
    for name in tag_names:
        tag = db.query(Tag).filter(Tag.name == name).first()
        if not tag:
            tag = Tag(id=str(uuid.uuid4()), name=name)
            db.add(tag)
        doc.tags.append(tag)

    db.commit()
    db.refresh(doc)
    return _doc_to_response(doc)


@router.delete("/batch")
def batch_delete(data: BatchDeleteRequest, db: Session = Depends(get_db)):
    from app.main import vector_store

    docs = db.query(Document).filter(Document.id.in_(data.file_ids)).all()
    for doc in docs:
        try:
            if vector_store:
                vector_store.delete_by_doc(doc.id)
        except Exception:
            pass
        try:
            if doc.file_path and os.path.exists(doc.file_path):
                os.remove(doc.file_path)
            if doc.parse_result_path and os.path.exists(doc.parse_result_path):
                shutil.rmtree(doc.parse_result_path, ignore_errors=True)
        except Exception:
            pass
        db.delete(doc)
    db.commit()
    return {"message": f"Deleted {len(docs)} documents"}


@router.post("/batch-move")
def batch_move(data: BatchMoveRequest, db: Session = Depends(get_db)):
    if data.target_folder_id:
        folder = db.query(Folder).filter(Folder.id == data.target_folder_id).first()
        if not folder:
            raise HTTPException(status_code=404, detail="Folder not found")

    db.query(Document).filter(Document.id.in_(data.file_ids)).update(
        {Document.folder_id: data.target_folder_id},
        synchronize_session=False
    )
    db.commit()
    return {"message": f"Moved {len(data.file_ids)} documents"}


@router.post("/batch-tag")
def batch_tag(data: BatchTagRequest, db: Session = Depends(get_db)):
    docs = db.query(Document).filter(Document.id.in_(data.file_ids)).all()
    for doc in docs:
        if data.operation == "add":
            for name in data.tag_names:
                tag = db.query(Tag).filter(Tag.name == name).first()
                if not tag:
                    tag = Tag(id=str(uuid.uuid4()), name=name)
                    db.add(tag)
                if tag not in doc.tags:
                    doc.tags.append(tag)
        else:
            for tag in list(doc.tags):
                if tag.name in data.tag_names:
                    doc.tags.remove(tag)
    db.commit()
    return {"message": f"Updated tags for {len(docs)} documents"}


@router.delete("/{doc_id}")
def delete_document(doc_id: str, db: Session = Depends(get_db)):
    from app.main import vector_store

    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    # Delete from vector store
    try:
        if vector_store:
            vector_store.delete_by_doc(doc_id)
    except Exception:
        pass

    # Delete files
    try:
        if doc.file_path and os.path.exists(doc.file_path):
            os.remove(doc.file_path)
        if doc.parse_result_path and os.path.exists(doc.parse_result_path):
            shutil.rmtree(doc.parse_result_path, ignore_errors=True)
    except Exception:
        pass

    db.delete(doc)
    db.commit()
    return {"message": "Document deleted"}


@router.get("/{doc_id}/preview")
def get_document_preview(doc_id: str, db: Session = Depends(get_db)):
    """Return parsed document content as structured blocks for preview."""
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    # Try read from saved parse result first
    if doc.parse_result_path:
        content_path = Path(doc.parse_result_path) / "content.json"
        if content_path.exists():
            with open(content_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            content_list = []
            for block in data.get("content_list", []):
                normalized = dict(block)
                if "page_idx" in normalized and "page" not in normalized:
                    normalized["page"] = normalized.pop("page_idx")
                content_list.append(normalized)
            return {
                "doc_id": doc_id,
                "original_name": doc.original_name,
                "page_count": doc.page_count,
                "content_list": content_list,
            }

    # Fallback: reconstruct from document_chunks
    from app.core.database import DocumentChunk
    chunks = (
        db.query(DocumentChunk)
        .filter(DocumentChunk.document_id == doc_id)
        .order_by(DocumentChunk.page, DocumentChunk.chunk_index)
        .all()
    )

    # Group by page
    pages: dict = {}
    for chunk in chunks:
        page_num = chunk.page or 0
        if page_num not in pages:
            pages[page_num] = []
        pages[page_num].append({
            "type": chunk.chunk_type or "text",
            "text": chunk.text,
            "bbox": json.loads(chunk.bbox) if chunk.bbox else None,
            "is_financial_table": chunk.is_financial_table,
        })

    # Convert to content_list format
    content_list = []
    for page_num in sorted(pages.keys()):
        content_list.append({
            "type": "page_header",
            "page": page_num,
            "text": f"第 {page_num} 页",
        })
        for block in pages[page_num]:
            content_list.append({
                "type": "table" if block["is_financial_table"] else (block["type"] or "text"),
                "page": page_num,
                "text": block["text"],
                "bbox": block["bbox"],
            })

    return {
        "doc_id": doc_id,
        "original_name": doc.original_name,
        "page_count": doc.page_count,
        "content_list": content_list,
    }


async def _parse_document_async(doc_id: str, file_path: str, original_name: str):
    """Background task: parse document using MinerU, chunk, embed, and store in vector DB."""
    import asyncio
    from app.core.database import SessionLocal
    from app.services.parser import parse_document
    from app.services.embedder import BGEEmbedder
    from app.services.vector_store import VectorStore
    from app.services.chunker import SmartChunker

    db = SessionLocal()
    try:
        doc = db.query(Document).filter(Document.id == doc_id).first()
        if not doc:
            return

        doc.status = "parsing"
        doc.parse_progress = 10
        db.commit()

        # Parse with MinerU or fallback
        parse_result = await parse_document(file_path, doc_id)

        doc.parse_progress = 50
        db.commit()

        # Update metadata
        metadata = parse_result.get("metadata", {})
        doc.page_count = parse_result.get("page_count", 0)
        doc.metadata_json = json.dumps(metadata)

        # Save parse result
        result_dir = PARSED_DIR / doc_id
        result_dir.mkdir(parents=True, exist_ok=True)
        with open(result_dir / "content.json", "w", encoding="utf-8") as f:
            json.dump(parse_result, f, ensure_ascii=False, indent=2)
        doc.parse_result_path = str(result_dir)

        doc.parse_progress = 70
        db.commit()

        # Chunk
        chunker = SmartChunker()
        chunks = chunker.chunk(parse_result, doc_id, original_name)

        # Save chunks to DB
        from app.core.database import DocumentChunk
        for i, chunk in enumerate(chunks):
            db_chunk = DocumentChunk(
                id=f"{doc_id}_chunk_{i}",
                document_id=doc_id,
                chunk_index=i,
                chunk_type=chunk.metadata.get("chunk_type", "text"),
                text=chunk.text,
                page=chunk.metadata.get("page", 0),
                bbox=json.dumps(chunk.metadata.get("bbox")) if chunk.metadata.get("bbox") else None,
                is_financial_table=chunk.metadata.get("is_financial_table", False)
            )
            db.add(db_chunk)

        doc.parse_progress = 85
        db.commit()

        # Embed and store in vector DB
        embedder = BGEEmbedder()
        vector_store = VectorStore()

        texts = [c.text for c in chunks]
        if texts:
            embeddings = embedder.encode(texts)
            vector_store.add_chunks(chunks, embeddings)

        doc.status = "completed"
        doc.parse_progress = 100
        db.commit()

    except Exception as e:
        doc = db.query(Document).filter(Document.id == doc_id).first()
        if doc:
            doc.status = "failed"
            doc.metadata_json = json.dumps({"error": str(e)})
            db.commit()
    finally:
        db.close()
