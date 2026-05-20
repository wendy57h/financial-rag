import os
import numpy as np
from typing import List

class BGEEmbedder:
    """BGE-large-zh-v1.5 embedding model wrapper."""

    def __init__(self, model_name: str = None, device: str = None):
        self.model_name = model_name or os.environ.get("EMBEDDING_MODEL", "BAAI/bge-large-zh-v1.5")
        self.device = device or os.environ.get("EMBEDDING_DEVICE", "cpu")
        self._model = None
        self._load_model()

    def _load_model(self):
        try:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.model_name, device=self.device)
            print(f"Loaded embedding model: {self.model_name}")
        except Exception as e:
            print(f"Failed to load embedding model: {e}")
            self._model = None

    def encode(self, texts: List[str]) -> List[List[float]]:
        """Batch encode texts with instruction prefix."""
        if not self._model:
            # Return zero embeddings as fallback
            dim = 1024
            return [[0.0] * dim for _ in texts]

        instruction = "为这个句子生成表示以用于检索相关文章："
        texts_with_instruction = [instruction + t for t in texts]

        embeddings = self._model.encode(
            texts_with_instruction,
            normalize_embeddings=True,
            batch_size=16,
            show_progress_bar=False
        )
        return embeddings.tolist()

    def encode_query(self, query: str) -> List[float]:
        """Encode a query with query-specific instruction."""
        if not self._model:
            return [0.0] * 1024

        instruction = "为这个查询生成表示以用于检索相关文章："
        embedding = self._model.encode(
            instruction + query,
            normalize_embeddings=True
        )
        return embedding.tolist()

    @property
    def dimension(self) -> int:
        if self._model:
            return self._model.get_sentence_embedding_dimension()
        return 1024
