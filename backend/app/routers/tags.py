import uuid
from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.core.database import get_db, Tag, Document
from app.models import TagCreate, TagResponse

router = APIRouter()


@router.post("", response_model=TagResponse)
def create_tag(data: TagCreate, db: Session = Depends(get_db)):
    existing = db.query(Tag).filter(Tag.name == data.name).first()
    if existing:
        raise HTTPException(status_code=400, detail="Tag already exists")
    tag = Tag(
        id=str(uuid.uuid4()),
        name=data.name,
        color=data.color
    )
    db.add(tag)
    db.commit()
    db.refresh(tag)
    doc_count = db.query(func.count(Document.id)).join(Document.tags).filter(
        Tag.id == tag.id
    ).scalar() or 0
    return TagResponse(id=tag.id, name=tag.name, color=tag.color, doc_count=doc_count, created_at=tag.created_at)


@router.get("", response_model=List[TagResponse])
def list_tags(db: Session = Depends(get_db)):
    tags = db.query(Tag).all()
    result = []
    for tag in tags:
        doc_count = db.query(func.count(Document.id)).join(Document.tags).filter(
            Tag.id == tag.id
        ).scalar() or 0
        result.append(TagResponse(
            id=tag.id, name=tag.name, color=tag.color,
            doc_count=doc_count, created_at=tag.created_at
        ))
    return result


@router.delete("/{tag_id}")
def delete_tag(tag_id: str, db: Session = Depends(get_db)):
    tag = db.query(Tag).filter(Tag.id == tag_id).first()
    if not tag:
        raise HTTPException(status_code=404, detail="Tag not found")
    db.delete(tag)
    db.commit()
    return {"message": "Tag deleted"}
