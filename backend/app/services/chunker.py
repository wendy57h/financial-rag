import re
import json
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field


@dataclass
class Chunk:
    text: str
    metadata: Dict[str, Any] = field(default_factory=dict)


class SmartChunker:
    """Intelligent document chunker with type-aware strategies."""

    def __init__(
        self,
        text_chunk_size: int = 800,
        text_overlap: int = 100,
        title_context_size: int = 600
    ):
        self.text_chunk_size = text_chunk_size
        self.text_overlap = text_overlap
        self.title_context_size = title_context_size

    def chunk(self, parsed_doc: Dict[str, Any], doc_id: str, doc_name: str) -> List[Chunk]:
        content_list = parsed_doc.get("content_list", [])
        chunks = []
        pending_title = None  # Accumulate title to prepend to next text/table

        for block in content_list:
            block_type = block.get("type", "text")
            text = block.get("text", "")

            # Skip disclaimer / header noise
            if self._is_noise_block(text):
                continue

            if block_type == "title":
                # Skip chart captions (e.g. "图1：xxx")
                if self._is_chart_caption(text):
                    continue
                # Accumulate section title for next content block
                if pending_title:
                    pending_title += " / " + text
                else:
                    pending_title = text
                continue

            elif block_type == "table":
                chunk = self._chunk_table(block, doc_id, doc_name, pending_title)
                chunks.append(chunk)
                pending_title = None

            elif block_type == "text":
                # Prepend pending title to text before splitting
                full_text = text
                if pending_title:
                    full_text = pending_title + "\n" + text
                    pending_title = None
                sub_chunks = self._semantic_split(
                    text=full_text,
                    doc_id=doc_id,
                    doc_name=doc_name,
                    page=block.get("page_idx", 1)
                )
                chunks.extend(sub_chunks)

            elif block_type == "image":
                chunk = self._chunk_image(block, doc_id, doc_name, pending_title)
                if chunk:
                    chunks.append(chunk)
                pending_title = None

        return chunks

    # Noise patterns to filter out during chunking
    NOISE_PATTERNS = [
        r"免责声明", r"版权所有", r"请务必阅读正文之后的",
        r"证券研究报告[\s·]*公司深度研究", r"^\s*东吴证券研究所\s*$",
        r"^\s*\d+\s*/\s*\d+\s*$",
        r"^\s*数据来源：",
    ]

    def _is_noise_block(self, text: str) -> bool:
        """Check if a block is low-quality noise."""
        if not text or len(text.strip()) < 5:
            return True
        for pattern in self.NOISE_PATTERNS:
            if re.search(pattern, text):
                return True
        return False

    def _is_chart_caption(self, text: str) -> bool:
        """Check if title is a chart/figure caption (low info density)."""
        stripped = text.strip()
        # e.g. "图1：", "Figure 1:", "图表1："
        if re.match(r"^##?\s*[图表fig]\s*\d+[：:\.]", stripped, re.I):
            return True
        return False

    def _chunk_table(self, block: Dict, doc_id: str, doc_name: str, title: str = None) -> Chunk:
        """Table: keep entire table as one chunk."""
        table_md = block.get("text", "")
        prefix = f"## {title}\n" if title else ""
        return Chunk(
            text=f"{prefix}## 表格\n{table_md}",
            metadata={
                "doc_id": doc_id,
                "doc_name": doc_name,
                "chunk_type": "table",
                "page": block.get("page_idx", 1),
                "bbox": json.dumps(block.get("bbox")) if block.get("bbox") else None,
                "is_financial_table": self._is_financial_table(table_md)
            }
        )

    def _semantic_split(self, text: str, doc_id: str, doc_name: str, page: int = 1) -> List[Chunk]:
        """Split text by sentence boundaries with overlap."""
        if not text or not text.strip():
            return []

        sentences = self._split_to_sentences(text)
        if not sentences:
            return []

        chunks = []
        current_chunk = []
        current_length = 0

        for sentence in sentences:
            sent_length = len(sentence)

            if current_length + sent_length > self.text_chunk_size and current_chunk:
                chunk_text = "".join(current_chunk).strip()
                if chunk_text:
                    chunks.append(Chunk(
                        text=chunk_text,
                        metadata={
                            "doc_id": doc_id,
                            "doc_name": doc_name,
                            "chunk_type": "text",
                            "page": page
                        }
                    ))
                # Overlap
                overlap_text = "".join(current_chunk)[-self.text_overlap:]
                current_chunk = [overlap_text, sentence]
                current_length = len(overlap_text) + sent_length
            else:
                current_chunk.append(sentence)
                current_length += sent_length

        # Last chunk
        if current_chunk:
            chunk_text = "".join(current_chunk).strip()
            if chunk_text:
                chunks.append(Chunk(
                    text=chunk_text,
                    metadata={
                        "doc_id": doc_id,
                        "doc_name": doc_name,
                        "chunk_type": "text",
                        "page": page
                    }
                ))

        return chunks

    def _chunk_image(self, block: Dict, doc_id: str, doc_name: str, title: str = None) -> Optional[Chunk]:
        text = block.get('text', '')
        if not text or len(text.strip()) < 10:
            return None
        prefix = f"## {title}\n" if title else ""
        return Chunk(
            text=f"{prefix}## 图片/图表\n{text}",
            metadata={
                "doc_id": doc_id,
                "doc_name": doc_name,
                "chunk_type": "image",
                "page": block.get("page_idx", 1)
            }
        )

    def _split_to_sentences(self, text: str) -> List[str]:
        """Split Chinese/English mixed text into sentences."""
        # Match sentence endings in Chinese and English
        pattern = r'([^。！？.!?\n]+[。！？.!?\n]+)'
        sentences = re.findall(pattern, text)

        # Handle remaining text
        remaining = re.sub(pattern, '', text)
        if remaining.strip():
            sentences.append(remaining.strip())

        # Also split by newlines for very long sentences
        result = []
        for sent in sentences:
            if len(sent) > self.text_chunk_size:
                # Split by newline or comma
                parts = re.split(r'([,，；;]\s*)', sent)
                current = ""
                for part in parts:
                    if len(current) + len(part) > self.text_chunk_size // 2 and current:
                        result.append(current)
                        current = part
                    else:
                        current += part
                if current:
                    result.append(current)
            else:
                result.append(sent)

        return result

    def _is_financial_table(self, table_md: str) -> bool:
        """Detect if a table is a financial statement."""
        financial_keywords = [
            "资产", "负债", "权益", "利润", "收入", "成本", "费用",
            "现金", "流量", "资产负债", "利润表", "现金流量表",
            "revenue", "profit", "asset", "liability", "equity",
            "income", "expense", "balance sheet", "cash flow"
        ]
        text_lower = table_md.lower()
        return any(kw in text_lower for kw in financial_keywords)
