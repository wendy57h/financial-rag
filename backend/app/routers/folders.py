import uuid
from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.core.database import get_db
from app.core.database import Folder, Document
from app.models import FolderCreate, FolderUpdate, FolderResponse, FolderTreeResponse

router = APIRouter()


def _build_folder_tree(db: Session, parent_id: str = None) -> List[FolderTreeResponse]:
    folders = db.query(Folder).filter(Folder.parent_id == parent_id).all()
    result = []
    for f in folders:
        doc_count = db.query(func.count(Document.id)).filter(
            Document.folder_id == f.id
        ).scalar() or 0
        result.append(FolderTreeResponse(
            id=f.id,
            name=f.name,
            path=f.path or f.name,
            doc_count=doc_count,
            children=_build_folder_tree(db, f.id)
        ))
    return result


def _update_path(db: Session, folder: Folder, commit: bool = True):
    if folder.parent_id:
        parent = db.query(Folder).filter(Folder.id == folder.parent_id).first()
        folder.path = f"{parent.path}/{folder.name}" if parent else folder.name
    else:
        folder.path = folder.name
    if commit:
        db.commit()
    # Recursively update children paths
    children = getattr(folder, 'children', None) or []
    for child in children:
        _update_path(db, child, commit=False)
    if not commit:
        db.commit()


@router.post("", response_model=FolderResponse)
def create_folder(data: FolderCreate, db: Session = Depends(get_db)):
    folder_id = str(uuid.uuid4())
    folder = Folder(
        id=folder_id,
        name=data.name,
        parent_id=data.parent_id
    )
    db.add(folder)
    db.commit()
    db.refresh(folder)
    _update_path(db, folder, commit=True)
    doc_count = db.query(func.count(Document.id)).filter(
        Document.folder_id == folder.id
    ).scalar() or 0
    return FolderResponse(
        id=folder.id,
        name=folder.name,
        parent_id=folder.parent_id,
        path=folder.path,
        created_at=folder.created_at,
        doc_count=doc_count
    )


@router.get("", response_model=List[FolderTreeResponse])
def list_folders(db: Session = Depends(get_db)):
    return _build_folder_tree(db, None)


@router.put("/{folder_id}", response_model=FolderResponse)
def update_folder(folder_id: str, data: FolderUpdate, db: Session = Depends(get_db)):
    folder = db.query(Folder).filter(Folder.id == folder_id).first()
    if not folder:
        raise HTTPException(status_code=404, detail="Folder not found")
    if data.name is not None:
        folder.name = data.name
    if data.parent_id is not None:
        folder.parent_id = data.parent_id
    db.commit()
    db.refresh(folder)
    _update_path(db, folder)
    doc_count = db.query(func.count(Document.id)).filter(
        Document.folder_id == folder.id
    ).scalar() or 0
    return FolderResponse(
        id=folder.id,
        name=folder.name,
        parent_id=folder.parent_id,
        path=folder.path,
        created_at=folder.created_at,
        doc_count=doc_count
    )


@router.delete("/{folder_id}")
def delete_folder(folder_id: str, db: Session = Depends(get_db)):
    folder = db.query(Folder).filter(Folder.id == folder_id).first()
    if not folder:
        raise HTTPException(status_code=404, detail="Folder not found")
    # Move documents to unclassified (no folder)
    db.query(Document).filter(Document.folder_id == folder_id).update(
        {Document.folder_id: None}
    )
    db.delete(folder)
    db.commit()
    return {"message": "Folder deleted"}
