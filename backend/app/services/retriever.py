import re
import jieba
from typing import List, Dict, Any, Optional
from collections import defaultdict

from app.services.embedder import BGEEmbedder
from app.services.vector_store import VectorStore
from app.core.config import settings


class BM25Index:
    """Simple in-memory BM25 index."""

    def __init__(self):
        self.documents = {}
        self.doc_texts = {}
        self.doc_metas = {}
        self.doc_freqs = defaultdict(int)
        self.doc_lengths = {}
        self.avg_doc_length = 0
        self.total_docs = 0
        self.k1 = 1.5
        self.b = 0.75

    def add_document(self, doc_id: str, text: str, metadata: Dict[str, Any] = None):
        tokens = list(jieba.cut(text))
        self.documents[doc_id] = tokens
        self.doc_texts[doc_id] = text
        self.doc_metas[doc_id] = metadata or {}
        self.doc_lengths[doc_id] = len(tokens)
        unique_tokens = set(tokens)
        for token in unique_tokens:
            self.doc_freqs[token] += 1
        self._update_stats()

    def _update_stats(self):
        self.total_docs = len(self.documents)
        if self.total_docs > 0:
            self.avg_doc_length = sum(self.doc_lengths.values()) / self.total_docs

    def search(self, query: str, top_k: int = 20) -> List[Dict[str, Any]]:
        query_tokens = list(jieba.cut(query))
        scores = defaultdict(float)

        for doc_id, tokens in self.documents.items():
            score = self._bm25_score(query_tokens, doc_id, tokens)
            if score > 0:
                scores[doc_id] = score

        sorted_results = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        results = []
        for doc_id, score in sorted_results[:top_k]:
            results.append({
                "id": doc_id,
                "score": score,
                "text": self.doc_texts.get(doc_id, ""),
                "metadata": self.doc_metas.get(doc_id, {})
            })
        return results

    def _bm25_score(self, query_tokens: List[str], doc_id: str, doc_tokens: List[str]) -> float:
        score = 0.0
        doc_len = self.doc_lengths[doc_id]
        if doc_len == 0:
            return 0.0

        for token in query_tokens:
            tf = doc_tokens.count(token)
            if tf == 0:
                continue

            df = self.doc_freqs.get(token, 0)
            idf = max(0, self.total_docs - df + 0.5) / (df + 0.5)
            idf = max(0, idf)

            denom = tf + self.k1 * (1 - self.b + self.b * doc_len / self.avg_doc_length)
            score += idf * (tf * (self.k1 + 1)) / denom if denom > 0 else 0

        return score


class QueryAnalyzer:
    """Analyze user queries for intent and entity extraction."""

    def analyze(self, query: str) -> Dict[str, Any]:
        info = {
            "original_query": query,
            "companies": self._extract_companies(query),
            "years": self._extract_years(query),
            "intent": self._classify_intent(query),
            "rewritten_query": query
        }
        return info

    def _extract_companies(self, query: str) -> List[str]:
        company_map = {
            "茅台": ["贵州茅台", "600519"],
            "五粮液": ["五粮液", "000858"],
            "宁德时代": ["宁德时代", "300750"],
            "比亚迪": ["比亚迪", "002594"],
            "招商银行": ["招商银行", "600036"],
            "中芯国际": ["中芯国际", "688981"],
            "北方华创": ["北方华创", "002371"],
            "海光": ["海光信息", "688041"],
            "寒武纪": ["寒武纪", "688256"],
        }
        found = []
        for short_name, aliases in company_map.items():
            if short_name in query:
                found.extend(aliases)
        return list(set(found))

    def _extract_years(self, query: str) -> List[str]:
        years = re.findall(r'(20\d{2})', query)
        return list(set(years))

    def _classify_intent(self, query: str) -> str:
        financial_keywords = ["营收", "利润", "净利润", "毛利率", "ROE", "资产负债率", "收入", "资产"]
        risk_keywords = ["风险", "挑战", "不确定性", "威胁"]
        comparison_keywords = ["对比", "比较", "vs", "和", "与", "哪家"]

        if any(kw in query for kw in comparison_keywords):
            return "comparison"
        if any(kw in query for kw in financial_keywords):
            return "financial_data"
        if any(kw in query for kw in risk_keywords):
            return "risk_analysis"
        return "general"


class HybridRetriever:
    """Hybrid retriever combining vector search + BM25 + RRF fusion."""

    # Patterns for low-quality / noisy content
    NOISE_PATTERNS = [
        r"免责声明",
        r"版权所有",
        r"请务必阅读正文之后的",
        r"^\s*证券研究报告",
        r"^\s*公司深度研究",
        r"^\s*东吴证券研究所",
        r"^[^\n]{2,40}年度报告全文\s*\n\s*\d+\s*\n",
        r"^[^\n]{2,40}季度报告\s*\n\s*\d+\s*\n",
        r"^[^\n]{2,40}董事会\s*\n\s*\d{4}\s*年\d+\s*月\d+\s*日",
        r"^\s*图\s*\d+[：:．.]",
        r"^\s*\d+\s*/\s*\d+\s*\n",
        r"^\s*目录\s*\n",
        r"^\s*备查文件目录",
        r"^\s*第一节重要提示、目录和释义",
        r"内容目录",
        r"图表目录",
        r"数据来源：",
        r"新时代课后题",
        r"北京大学.*可实习",
        r"^\s*提示.*风险",
        r"^\s*\d+\.\s*风险提示\s*\.{5,}",
        r"^\s*\d+\.\s*\.{5,}",
        r"\.{10,}",  # Any text with 10+ consecutive dots (TOC lines)
        r"^\s*[^\n]{0,30}\s+-?\d+%\s+-?\d+%\s+-?\d+%",  # Stock chart data
        r"^《.*?\(\d{6}\)》",  # Research report cover titles
        r"^《.*?》\s*$",  # Pure book/article titles
    ]

    # Chunk type weights in RRF fusion
    TYPE_WEIGHTS = {
        "table": 1.2,
        "text": 1.0,
        "title": 0.3,
        "image": 0.3,
    }

    def __init__(self):
        self.embedder = BGEEmbedder()
        self.vector_store = VectorStore()
        self.bm25_index = BM25Index()
        self.analyzer = QueryAnalyzer()
        self._bm25_built = False
        self._noise_regex = [re.compile(p) for p in self.NOISE_PATTERNS]

    def _rebuild_bm25(self):
        """Force rebuild BM25 index with latest filter logic."""
        self.bm25_index = BM25Index()
        self._bm25_built = False
        self._ensure_bm25()

    # Irrelevant document names to filter out entirely
    BLOCKED_DOC_PATTERNS = [
        r"课后题",
        r"北京大学.*实习",
        r"简历",
        r"郝文欣",
    ]

    def _is_low_quality(self, text: str, metadata: Dict[str, Any]) -> bool:
        """Filter out low-quality / noisy chunks."""
        if not text or len(text.strip()) < 15:
            return True

        doc_name = metadata.get("doc_name", "")
        chunk_type = metadata.get("chunk_type", "text")

        # Filter entire documents by name
        for pattern in self.BLOCKED_DOC_PATTERNS:
            if re.search(pattern, doc_name, re.I):
                return True

        # All existing title chunks are low-quality (old format from before fix)
        if chunk_type == "title":
            return True

        # Filter image chunks that are just placeholders
        if chunk_type == "image" and len(text.strip()) < 30:
            return True

        # Filter noise patterns
        for regex in self._noise_regex:
            if regex.search(text):
                return True

        # Filter chart captions (e.g. "## 10 / 45 图11：xxx")
        if re.search(r"[图表fig]\s*\d+[：:\.]", text, re.I):
            return True

        # Filter doc-name page-header noise (e.g. "北方华创2025年年度报告全文\n6\n")
        if re.match(r"^[^\n]{2,30}年度报告全文\s*\n\s*\d+\s*\n", text):
            return True

        return False

    def _ensure_bm25(self):
        """Lazy build BM25 index from current ChromaDB data."""
        if self._bm25_built:
            return

        try:
            if self.vector_store._collection:
                all_data = self.vector_store._collection.get(
                    include=["documents", "metadatas"]
                )
                if all_data and all_data.get("ids"):
                    for i, doc_id in enumerate(all_data["ids"]):
                        text = all_data["documents"][i] if all_data.get("documents") else ""
                        metadata = all_data["metadatas"][i] if all_data.get("metadatas") else {}
                        # Skip low-quality chunks in BM25 index
                        if not self._is_low_quality(text, metadata):
                            self.bm25_index.add_document(doc_id, text, metadata)
            self._bm25_built = True
        except Exception as e:
            print(f"BM25 build failed: {e}")

    def retrieve(self, query: str, filters: Optional[Dict[str, Any]] = None, top_k: int = 5) -> List[Dict[str, Any]]:
        query_info = self.analyzer.analyze(query)

        # Stage 1: Vector search
        query_emb = self.embedder.encode_query(query)
        vector_results = self.vector_store.search(query_emb, filters, top_k=settings.VECTOR_TOP_K)

        # Filter low-quality from vector results + apply similarity threshold
        vector_results = [
            r for r in vector_results
            if r.get("score", 0) > 0.25  # similarity threshold
            and not self._is_low_quality(r.get("text", ""), r.get("metadata", {}))
        ]

        # Stage 2: BM25 search (rebuild to apply latest filters)
        self._rebuild_bm25()
        keyword_results = self.bm25_index.search(query, top_k=settings.BM25_TOP_K)

        # Stage 3: RRF fusion with type weighting
        fused = self._reciprocal_rank_fusion(vector_results, keyword_results)

        # Stage 4: Deduplicate by content similarity
        fused = self._deduplicate(fused)

        # Stage 5: Filter by company name if query mentions one
        fused = self._filter_by_company(fused, query_info.get("companies", []))

        # Stage 6: Return top_k
        return fused[:top_k]

    def _reciprocal_rank_fusion(
        self,
        vector_results: List[Dict],
        keyword_results: List[Dict],
        k: int = 60
    ) -> List[Dict]:
        scores = defaultdict(float)
        result_map = {}

        # Vector scores (boosted by type weight)
        for rank, result in enumerate(vector_results):
            doc_id = result["id"]
            meta = result.get("metadata", {})
            weight = self.TYPE_WEIGHTS.get(meta.get("chunk_type", "text"), 1.0)
            scores[doc_id] += weight * 1.0 / (k + rank + 1)
            result_map[doc_id] = result

        # Keyword scores (boosted by type weight)
        for rank, result in enumerate(keyword_results):
            doc_id = result["id"]
            meta = result.get("metadata", {})
            weight = self.TYPE_WEIGHTS.get(meta.get("chunk_type", "text"), 1.0)
            scores[doc_id] += weight * 1.0 / (k + rank + 1)
            if doc_id not in result_map:
                result_map[doc_id] = result

        # Sort by score
        sorted_results = sorted(scores.items(), key=lambda x: x[1], reverse=True)

        final = []
        for doc_id, score in sorted_results:
            r = result_map[doc_id].copy()
            r["rrf_score"] = score
            final.append(r)

        return final

    def _deduplicate(self, results: List[Dict], min_chars: int = 30) -> List[Dict]:
        """Remove near-duplicate chunks based on text overlap."""
        unique = []
        seen_texts = []
        for r in results:
            text = r.get("text", "")
            is_dup = False
            for seen in seen_texts:
                # Check if one contains the other (substring)
                if text in seen or seen in text:
                    is_dup = True
                    break
                # Check overlap ratio
                shorter, longer = (text, seen) if len(text) < len(seen) else (seen, text)
                if len(shorter) > min_chars:
                    overlap = 0
                    for i in range(len(shorter) - min_chars + 1):
                        if shorter[i:i+min_chars] in longer:
                            overlap += 1
                    if overlap > len(shorter) * 0.6 / min_chars:
                        is_dup = True
                        break
            if not is_dup:
                unique.append(r)
                seen_texts.append(text)
        return unique

    def _enforce_diversity(self, results: List[Dict], max_per_doc: int = 2) -> List[Dict]:
        """Limit number of chunks per document to ensure diversity (by doc_name)."""
        doc_counts = defaultdict(int)
        diverse = []
        for r in results:
            doc_name = r.get("metadata", {}).get("doc_name", "")
            if doc_counts[doc_name] < max_per_doc:
                diverse.append(r)
                doc_counts[doc_name] += 1
        return diverse

    def _filter_by_company(self, results: List[Dict], query_companies: List[str]) -> List[Dict]:
        """If query mentions a company, boost chunks that mention that company."""
        if not query_companies:
            return results
        # Build a set of company aliases to match
        company_aliases = set(query_companies)
        # Also add short forms
        for name in list(query_companies):
            if len(name) > 4:
                company_aliases.add(name[:4])

        boosted = []
        for r in results:
            text = r.get("text", "")
            doc_name = r.get("metadata", {}).get("doc_name", "")
            combined = text + " " + doc_name
            if any(alias in combined for alias in company_aliases):
                boosted.append(r)
        return boosted if boosted else results
