from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.core.database import get_db, Document
from app.models import StatsOverview

router = APIRouter()


@router.get("/overview", response_model=StatsOverview)
def get_overview(db: Session = Depends(get_db)):
    total = db.query(func.count(Document.id)).scalar() or 0
    pending = db.query(func.count(Document.id)).filter(Document.status == "pending").scalar() or 0
    completed = db.query(func.count(Document.id)).filter(Document.status == "completed").scalar() or 0
    total_size = db.query(func.sum(Document.file_size)).scalar() or 0

    # Count chunks
    from app.core.database import DocumentChunk
    total_chunks = db.query(func.count(DocumentChunk.id)).scalar() or 0

    # Extract companies from metadata
    companies = set()
    docs = db.query(Document).filter(Document.status == "completed").all()
    for doc in docs:
        import json
        try:
            meta = json.loads(doc.metadata_json or "{}")
            if meta.get("company_name"):
                companies.add(meta.get("company_name"))
        except Exception:
            pass

    return StatsOverview(
        total_documents=total,
        total_companies=len(companies),
        total_storage_bytes=total_size,
        total_chunks=total_chunks,
        pending_count=pending,
        completed_count=completed
    )


@router.get("/company-list")
def get_company_list(db: Session = Depends(get_db)):
    docs = db.query(Document).filter(Document.status == "completed").all()
    companies = {}
    for doc in docs:
        import json
        try:
            meta = json.loads(doc.metadata_json or "{}")
            name = meta.get("company_name")
            if name:
                if name not in companies:
                    companies[name] = {
                        "name": name,
                        "stock_code": meta.get("stock_code"),
                        "doc_count": 0
                    }
                companies[name]["doc_count"] += 1
        except Exception:
            pass
    return list(companies.values())
