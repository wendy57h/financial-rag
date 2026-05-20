import os
from typing import List, Dict, Any, Optional
import chromadb
from chromadb.config import Settings

from app.core.config import settings
from app.services.chunker import Chunk


class VectorStore:
    """ChromaDB vector store for document chunks."""

    def __init__(self, persist_dir: str = None, collection_name: str = None):
        self.persist_dir = persist_dir or settings.CHROMA_PERSIST_DIR
        self.collection_name = collection_name or settings.CHROMA_COLLECTION_NAME
        self._client = None
        self._collection = None
        self._init()

    def _init(self):
        try:
            self._client = chromadb.PersistentClient(
                path=self.persist_dir,
                settings=Settings(anonymized_telemetry=False)
            )
            self._collection = self._client.get_or_create_collection(
                name=self.collection_name,
                metadata={"hnsw:space": "cosine"}
            )
            print(f"ChromaDB initialized at {self.persist_dir}")
        except Exception as e:
            print(f"ChromaDB init failed: {e}")
            self._client = None
            self._collection = None

    def add_chunks(self, chunks: List[Chunk], embeddings: List[List[float]]):
        if not self._collection or not chunks:
            return

        ids = []
        documents = []
        metadatas = []
        valid_embeddings = []

        for i, (chunk, emb) in enumerate(zip(chunks, embeddings)):
            chunk_id = f"{chunk.metadata.get('doc_id', 'unknown')}_{i}"
            ids.append(chunk_id)
            documents.append(chunk.text)
            # ChromaDB requires string metadata values
            meta = {
                k: str(v) if v is not None else ""
                for k, v in chunk.metadata.items()
            }
            metadatas.append(meta)
            valid_embeddings.append(emb)

        if ids:
            self._collection.add(
                ids=ids,
                documents=documents,
                embeddings=valid_embeddings,
                metadatas=metadatas
            )

    def search(
        self,
        query_embedding: List[float],
        filters: Optional[Dict[str, Any]] = None,
        top_k: int = 20
    ) -> List[Dict[str, Any]]:
        if not self._collection:
            return []

        where_clause = self._build_where(filters)

        try:
            results = self._collection.query(
                query_embeddings=[query_embedding],
                n_results=top_k,
                where=where_clause,
                include=["documents", "metadatas", "distances"]
            )
        except Exception as e:
            print(f"ChromaDB query failed: {e}")
            # Retry without where clause
            results = self._collection.query(
                query_embeddings=[query_embedding],
                n_results=top_k,
                include=["documents", "metadatas", "distances"]
            )

        return self._format_results(results)

    def delete_by_doc(self, doc_id: str):
        if not self._collection:
            return
        try:
            self._collection.delete(where={"doc_id": doc_id})
        except Exception as e:
            print(f"Delete failed: {e}")

    def _build_where(self, filters: Optional[Dict[str, Any]]) -> Optional[Dict]:
        conditions = []

        # Always exclude low-quality chunk types at DB level
        conditions.append({"chunk_type": {"$ne": "title"}})
        conditions.append({"chunk_type": {"$ne": "image"}})

        if filters:
            if filters.get("doc_ids"):
                doc_ids = filters["doc_ids"]
                if isinstance(doc_ids, list) and len(doc_ids) == 1:
                    conditions.append({"doc_id": doc_ids[0]})
                elif isinstance(doc_ids, list):
                    conditions.append({"doc_id": {"$in": doc_ids}})

            if filters.get("folder_id"):
                conditions.append({"folder_id": filters["folder_id"]})

        if len(conditions) == 1:
            return conditions[0]
        return {"$and": conditions}

    def _format_results(self, results: Dict) -> List[Dict[str, Any]]:
        formatted = []
        if not results or not results.get("ids"):
            return formatted

        ids = results["ids"][0]
        documents = results.get("documents", [[]])[0] or []
        metadatas = results.get("metadatas", [[]])[0] or []
        distances = results.get("distances", [[]])[0] or []

        for i, doc_id in enumerate(ids):
            # Convert distance to similarity score (cosine distance -> similarity)
            distance = distances[i] if i < len(distances) else 1.0
            score = 1.0 - distance  # For cosine distance

            formatted.append({
                "id": doc_id,
                "text": documents[i] if i < len(documents) else "",
                "metadata": metadatas[i] if i < len(metadatas) else {},
                "score": max(0.0, score)
            })

        return formatted
