import time
import json
import uuid
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sse_starlette.sse import EventSourceResponse

from app.core.database import get_db, QueryLog
from app.core.config import settings
from app.models import QueryRequest, QueryResponse, SourceInfo, QueryInfo

router = APIRouter()


@router.post("", response_model=QueryResponse)
async def query_documents(data: QueryRequest, db: Session = Depends(get_db)):
    start_time = time.time()

    from app.services.retriever import HybridRetriever
    from app.services.llm import LLMClient

    retriever = HybridRetriever()
    llm_client = LLMClient()

    # Build filters
    filters = {}
    if data.doc_ids:
        filters["doc_ids"] = data.doc_ids
    if data.folder_id:
        filters["folder_id"] = data.folder_id

    # Retrieve chunks
    retrieval_start = time.time()
    chunks = retriever.retrieve(data.query, filters=filters, top_k=data.top_k)
    retrieval_time = int((time.time() - retrieval_start) * 1000)

    # Generate answer
    llm_start = time.time()
    answer = await llm_client.generate_answer(data.query, chunks)
    llm_time = int((time.time() - llm_start) * 1000)

    # Build sources
    sources = []
    for c in chunks:
        meta = c.get("metadata", {})
        sources.append(SourceInfo(
            doc_id=meta.get("doc_id", ""),
            doc_name=meta.get("doc_name", ""),
            page=meta.get("page", 0),
            highlight=c.get("text", "")[:200],
            score=c.get("score", 0.0),
            bbox=json.loads(meta.get("bbox", "null")) if meta.get("bbox") else None
        ))

    # Query info
    query_info = QueryInfo(
        intent="general",
        entities={},
        retrieval_time_ms=retrieval_time,
        llm_time_ms=llm_time
    )

    # Log query
    log = QueryLog(
        id=str(uuid.uuid4()),
        query=data.query,
        answer=answer,
        sources=json.dumps([s.model_dump() for s in sources]),
        latency_ms=retrieval_time + llm_time
    )
    db.add(log)
    db.commit()

    return QueryResponse(
        answer=answer,
        sources=sources,
        query_info=query_info
    )


@router.get("/stream")
async def query_stream(
    query: str,
    doc_ids: Optional[str] = None,
    folder_id: Optional[str] = None,
    top_k: int = 5,
    db: Session = Depends(get_db)
):
    from app.services.retriever import HybridRetriever
    from app.services.llm import LLMClient

    retriever = HybridRetriever()
    llm_client = LLMClient()

    filters = {}
    if doc_ids:
        filters["doc_ids"] = doc_ids.split(",")
    if folder_id:
        filters["folder_id"] = folder_id

    chunks = retriever.retrieve(query, filters=filters, top_k=top_k)

    async def event_generator():
        # Send sources first (with highlight text and bbox)
        sources = []
        for c in chunks:
            meta = c.get("metadata", {})
            sources.append({
                "doc_id": meta.get("doc_id", ""),
                "doc_name": meta.get("doc_name", ""),
                "page": meta.get("page", 0),
                "score": c.get("score", 0.0),
                "highlight": c.get("text", "")[:200],
                "bbox": json.loads(meta.get("bbox", "null")) if meta.get("bbox") else None,
            })
        yield {"event": "sources", "data": json.dumps(sources)}

        # Stream answer
        async for token in llm_client.generate_answer_stream(query, chunks):
            yield {"event": "token", "data": token}

        yield {"event": "done", "data": "{}"}

    return EventSourceResponse(event_generator())


@router.get("/history")
def query_history(limit: int = 50, db: Session = Depends(get_db)):
    logs = db.query(QueryLog).order_by(QueryLog.created_at.desc()).limit(limit).all()
    return [
        {
            "id": log.id,
            "query": log.query,
            "answer": log.answer,
            "latency_ms": log.latency_ms,
            "created_at": log.created_at.isoformat()
        }
        for log in logs
    ]
