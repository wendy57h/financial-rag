# 金融文档智能问答系统方案（Web UI + 文件管理版）

## 1. 产品定位

一个带 Web 界面的金融文档智能问答系统，支持**大规模文件管理**和**精准问答**。

**核心场景：**
- 研究员上传数百份年报/研报，系统统一管理
- 通过自然语言提问，获取带原文出处的精准答案
- 支持跨文档对比、时间线追踪、数据提取

**与联网大模型的区别：**
- 处理的是你自己的私有文档（内部报告、未公开数据）
- 表格数字精确可追溯，不幻觉
- 一次部署，后续查询免费

---

## 2. 系统架构

```
┌──────────────────────────────────────────────────────────────────────┐
│                         前端 (React Web UI)                           │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌──────────┐ │
│  │  文件管理器   │  │  问答聊天页   │  │  文档预览页   │  │ 系统设置 │ │
│  │  (文件夹/标签)│  │  (类ChatGPT) │  │  (原文高亮)   │  │         │ │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘  └────┬─────┘ │
└─────────┼─────────────────┼─────────────────┼───────────────┼───────┘
          │                 │                 │               │
          └─────────────────┼─────────────────┘               │
                            │ HTTP                            │
┌───────────────────────────┼─────────────────────────────────┼───────┐
│                      后端 API (FastAPI)                      │       │
│                                                              │       │
│  文件管理模块:                                                │       │
│  POST   /files/upload       → 批量/单文件上传                  │       │
│  GET    /files              → 文件列表(分页/筛选/搜索)         │       │
│  POST   /files/:id/move     → 移动到其他文件夹                 │       │
│  POST   /files/:id/tags     → 添加标签                        │       │
│  DELETE /files/:id          → 删除(连带向量和解析结果)         │       │
│  GET    /folders            → 文件夹树                        │       │
│  POST   /folders            → 创建文件夹                      │       │
│                                                              │       │
│  解析处理模块:                                                │       │
│  ┌──────────┐ → ┌──────────┐ → ┌──────────┐ → ┌──────────┐  │       │
│  │ 接收文件  │ → │ MinerU   │ → │ 智能分块  │ → │ 向量化   │  │       │
│  │ 存本地   │ → │ 解析     │ → │ +元数据  │ → │ 入库     │  │       │
│  └──────────┘   └──────────┘   └──────────┘   └──────────┘  │       │
│         ↑                                                    │       │
│  ┌──────┴──────┐  后台任务队列 (解析异步执行)                 │       │
│  │  Celery/   │                                              │       │
│  │  APScheduler│                                              │       │
│  └─────────────┘                                              │       │
│                                                              │       │
│  问答模块 (RAG):                                              │       │
│  POST /query  → 查询理解 → 混合检索 → 重排序 → LLM生成 → 返回答案 │       │
│                                                              │       │
└──────────────────────────────┬───────────────────────────────┘       │
                               │                                        │
        ┌──────────────────────┼──────────────────────┐                 │
        │                      │                      │                 │
┌───────▼──────┐     ┌─────────▼──────────┐   ┌─────▼──────┐          │
│   ChromaDB   │     │    PostgreSQL      │   │  文件存储   │          │
│   向量库     │     │    元数据库        │   │  (本地盘)  │          │
│              │     │                    │   │            │          │
│ - chunk向量  │     │ - 文档/文件夹/标签  │   │ - 原始PDF  │          │
│ - 索引       │     │ - 解析状态/进度    │   │ - 解析结果 │          │
│ - 相似度检索 │     │ - 用户查询日志     │   │ - 提取图片 │          │
└──────────────┘     │ - 系统配置        │   └────────────┘          │
                     └──────────────────┘                             │
┌─────────────────────────────────────────────────────────────────────┘
│
│ 外部依赖:
│   - MinerU 解析引擎 (本地已部署)
│   - 国产大模型 API (DeepSeek/通义/智谱)
│   - Embedding 模型 (BGE-large-zh, 本地运行)
└──────────────────────────────────────────────────────────────────────
```

---

## 3. 技术选型

| 层级 | 组件 | 选型 | 说明 |
|------|------|------|------|
| **前端** | React + TailwindCSS | 开发中 | 文件管理器 + 聊天界面 |
| **后端框架** | FastAPI | 生产级 | 异步高性能，自动文档 |
| **文档解析** | MinerU v3.1.13 | 已部署 | Pipeline后端(CPU) |
| **任务队列** | APScheduler / Celery | 异步 | 文档解析不阻塞API |
| **向量库** | ChromaDB | 单机 | 千级文档够用，零配置 |
| **Embedding** | BGE-large-zh-v1.5 | 本地 | 中文金融语义好 |
| **元数据库** | PostgreSQL | 关系型 | 文档/文件夹/标签管理 |
| **大模型** | DeepSeek / 通义千问 | API | 兼容OpenAI格式 |
| **检索框架** | 自研混合检索 | 组合 | 向量+BM25+重排序 |
| **缓存** | Redis | 可选 | 热点查询缓存 |

---

## 4. 文件管理系统设计

### 4.1 数据模型

```python
# 文件夹
class Folder(BaseModel):
    id: str
    name: str                    # "白酒行业"
    parent_id: str | None        # 父文件夹ID，支持嵌套
    path: str                    # "/行业研究/白酒行业"
    created_at: datetime

# 文档
class Document(BaseModel):
    id: str
    filename: str                # "贵州茅台2024年报.pdf"
    original_name: str           # 用户上传时的原始文件名
    folder_id: str | None        # 所属文件夹
    tags: list[str]              # ["白酒", "年报", "2024"]
    status: str                  # pending / parsing / completed / failed
    parse_progress: int          # 0-100
    page_count: int
    file_size: int               # bytes
    file_path: str               # 本地存储路径
    parse_result_path: str       # MinerU解析结果路径
    metadata: dict               # {company:"贵州茅台", stock_code:"600519"...}
    created_at: datetime
    updated_at: datetime

# 标签
class Tag(BaseModel):
    id: str
    name: str
    color: str                   # UI展示颜色
    doc_count: int               # 关联文档数
```

### 4.2 文件夹结构示例

```
📁 我的文档
├── 📁 行业研究
│   ├── 📁 白酒
│   │   ├── 贵州茅台2024年报.pdf
│   │   ├── 五粮液2024年报.pdf
│   │   └── 白酒行业深度研报.pdf
│   ├── 📁 新能源
│   │   ├── 宁德时代2024年报.pdf
│   │   └── 比亚迪2024年报.pdf
│   └── 📁 半导体
│       └── 中芯国际2024年报.pdf
├── 📁 个股跟踪
│   ├── 招商银行2024年报.pdf
│   └── 招商银行2024半年报.pdf
├── 📁 券商研报
│   ├── 白酒行业Q1点评.pdf
│   └── 新能源策略报告.pdf
└── 📄 未分类
    └── 某招股书.pdf
```

### 4.3 文件列表 API

```python
@app.get("/api/files")
async def list_files(
    folder_id: str | None = None,      # 按文件夹筛选
    tags: list[str] | None = None,     # 按标签筛选
    doc_type: str | None = None,       # 年报/研报/季报
    status: str | None = None,         # 解析状态
    keyword: str | None = None,        # 文件名搜索
    sort_by: str = "created_at",       # 排序字段
    sort_order: str = "desc",          # asc/desc
    page: int = 1,
    page_size: int = 20
):
    """分页查询文件列表，支持多条件组合筛选"""
```

### 4.4 批量操作

```python
@app.post("/api/files/batch-move")
async def batch_move(file_ids: list[str], target_folder_id: str):
    """批量移动文件到指定文件夹"""

@app.post("/api/files/batch-tag")
async def batch_tag(file_ids: list[str], tag_names: list[str]):
    """批量添加/移除标签"""

@app.delete("/api/files/batch")
async def batch_delete(file_ids: list[str]):
    """批量删除文件（连带删除向量和解析结果）"""
```

### 4.5 拖拽上传设计

```
支持场景:
1. 单文件上传 → 直接开始解析
2. 多文件批量上传 → 加入队列，逐个解析，显示进度
3. 拖拽文件夹上传 → 保持文件夹结构，递归上传所有支持格式的文件
4. 拖拽到指定文件夹 → 上传到该文件夹下

上传队列界面:
┌──────────────────────────────────────────────┐
│ 📤 上传队列 (5/12 完成)                        │
├──────────────────────────────────────────────┤
│ ✅ 贵州茅台2024年报.pdf       [解析完成] 2.1MB │
│ ✅ 宁德时代2024年报.pdf       [解析完成] 1.8MB │
│ ⏳ 比亚迪2024半年报.pdf       [解析中...] 1.5MB │
│ ⏳ 招商银行2024年报.pdf       [等待中]   2.0MB │
│ ⏳ 白酒行业研报.pdf           [等待中]   0.8MB │
│ ...                                          │
└──────────────────────────────────────────────┘
```

---

## 5. RAG 技术方案（详细）

### 5.1 文档解析流程

```python
def parse_document(file_path: str, doc_id: str) -> ParsedResult:
    """
    完整解析流程
    """
    # Step 1: MinerU 解析
    result = mineru.parse(file_path, backend="pipeline")

    # Step 2: 提取元数据（用规则+LLM）
    metadata = extract_metadata(result)
    # {
    #   "company_name": "贵州茅台",
    #   "stock_code": "600519.SH",
    #   "doc_type": "annual_report",
    #   "report_period": "2024-12-31",
    #   "industry": "白酒"
    # }

    # Step 3: 保存解析结果
    save_parse_result(doc_id, result, metadata)

    return ParsedResult(content=result, metadata=metadata)
```

### 5.2 智能分块策略

分块是 RAG 效果的关键。不同内容类型采用不同策略：

| 内容类型 | 分块策略 | Chunk 大小 | 原因 |
|---------|---------|-----------|------|
| **普通文本段落** | 语义窗口切分 | 300-500 tokens，重叠 50 tokens | 保持语义完整，避免句子截断 |
| **表格** | **整表作为一个 chunk** | 不限制 | 拆散后无法理解表格数据 |
| **财务三大表** | 整表 + 表头上下文 | 不限制 | 数字必须有表头说明 |
| **章节标题** | 标题 + 下属前2段 | 300 tokens | 保留上下文关系 |
| **图片/图表** | 图注 + OCR文本 + 文中引用 | 200 tokens | 多模态信息聚合 |
| **公式** | 公式 + surrounding 文本 | 200 tokens | 保留数学上下文 |

```python
class SmartChunker:
    def chunk(self, parsed_doc: ParsedDoc, doc_id: str, doc_name: str) -> list[Chunk]:
        chunks = []

        for block in parsed_doc.content_list:
            if block.type == "table":
                # 表格：整表保留
                chunk = self._chunk_table(block, doc_id, doc_name)
                chunks.append(chunk)

            elif block.type == "text":
                # 文本：按语义窗口切分
                sub_chunks = self._semantic_split(
                    text=block.text,
                    chunk_size=400,
                    overlap=50,
                    doc_id=doc_id,
                    doc_name=doc_name,
                    page=block.page_idx
                )
                chunks.extend(sub_chunks)

            elif block.type == "image":
                # 图片：图注 + 描述
                chunk = self._chunk_image(block, doc_id, doc_name)
                chunks.append(chunk)

            elif block.type == "title":
                # 标题：带上下文
                chunk = self._chunk_title(block, doc_id, doc_name)
                chunks.append(chunk)

        return chunks

    def _chunk_table(self, block, doc_id, doc_name) -> Chunk:
        """表格分块：整表保留"""
        table_md = block.to_markdown_table()

        return Chunk(
            text=f"## 表格\n{table_md}",
            metadata={
                "doc_id": doc_id,
                "doc_name": doc_name,
                "chunk_type": "table",
                "page": block.page_idx,
                "bbox": block.bbox,
                # 标记是否为财务表格（用于检索加权）
                "is_financial_table": self._is_financial_table(table_md)
            }
        )

    def _semantic_split(self, text, chunk_size, overlap, doc_id, doc_name, page) -> list[Chunk]:
        """语义分片：按句子边界切分"""
        chunks = []
        sentences = self._split_to_sentences(text)

        current_chunk = []
        current_length = 0

        for sentence in sentences:
            sent_length = len(sentence)

            if current_length + sent_length > chunk_size and current_chunk:
                # 保存当前chunk
                chunks.append(Chunk(
                    text="".join(current_chunk),
                    metadata={
                        "doc_id": doc_id,
                        "doc_name": doc_name,
                        "chunk_type": "text",
                        "page": page
                    }
                ))
                # 保留重叠部分
                overlap_text = "".join(current_chunk)[-overlap:]
                current_chunk = [overlap_text, sentence]
                current_length = len(overlap_text) + sent_length
            else:
                current_chunk.append(sentence)
                current_length += sent_length

        # 最后一个chunk
        if current_chunk:
            chunks.append(Chunk(
                text="".join(current_chunk),
                metadata={"doc_id": doc_id, "doc_name": doc_name, "chunk_type": "text", "page": page}
            ))

        return chunks
```

### 5.3 Embedding 与向量化

```python
from sentence_transformers import SentenceTransformer

class BGEEmbedder:
    def __init__(self, model_name: str = "BAAI/bge-large-zh-v1.5"):
        self.model = SentenceTransformer(model_name)

    def encode(self, texts: list[str]) -> list[list[float]]:
        """批量编码文本"""
        # BGE 模型需要加上指令前缀以获得更好效果
        instruction = "为这个句子生成表示以用于检索相关文章："
        texts_with_instruction = [instruction + t for t in texts]
        embeddings = self.model.encode(texts_with_instruction, normalize_embeddings=True)
        return embeddings.tolist()

    def encode_query(self, query: str) -> list[float]:
        """查询语句使用不同的指令"""
        instruction = "为这个查询生成表示以用于检索相关文章："
        embedding = self.model.encode(instruction + query, normalize_embeddings=True)
        return embedding.tolist()
```

### 5.4 向量存储（ChromaDB）

```python
import chromadb
from chromadb.config import Settings

class VectorStore:
    def __init__(self, persist_dir: str):
        self.client = chromadb.Client(Settings(
            persist_directory=persist_dir,
            anonymized_telemetry=False
        ))
        self.collection = self.client.get_or_create_collection(
            name="financial_docs",
            metadata={"hnsw:space": "cosine"}  # 余弦相似度
        )

    def add_chunks(self, chunks: list[Chunk], embeddings: list[list[float]]):
        """批量添加文档片段"""
        ids = [f"{c.metadata['doc_id']}_{i}" for i, c in enumerate(chunks)]
        texts = [c.text for c in chunks]
        metadatas = [c.metadata for c in chunks]

        self.collection.add(
            ids=ids,
            documents=texts,
            embeddings=embeddings,
            metadatas=metadatas
        )

    def search(
        self,
        query_embedding: list[float],
        filters: dict | None = None,
        top_k: int = 20
    ) -> list[dict]:
        """向量相似度检索"""
        where_clause = self._build_filter(filters)

        results = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
            where=where_clause,
            include=["documents", "metadatas", "distances"]
        )

        return self._format_results(results)

    def delete_by_doc(self, doc_id: str):
        """删除某文档的所有片段"""
        self.collection.delete(where={"doc_id": doc_id})
```

### 5.5 混合检索策略

纯向量检索在金融场景有局限，采用**三阶段混合检索**：

```
用户查询
    │
    ▼
┌──────────────┐
│  查询理解     │  ← 识别意图、提取实体（公司名、时间、指标）
│  Query理解   │
└──────┬───────┘
       │
       ▼
┌──────────────┐     ┌──────────────┐
│  向量检索     │     │  关键词检索   │
│  (语义相似度) │     │  (BM25)      │
│  Top 20      │     │  Top 20      │
└──────┬───────┘     └──────┬───────┘
       │                    │
       └────────┬───────────┘
                ▼
       ┌────────────────┐
       │  RRF 融合排序   │  ← Reciprocal Rank Fusion
       │  合并去重        │
       └───────┬────────┘
               ▼
       ┌────────────────┐
       │  重排序模型     │  ← Cross-Encoder 精排
       │  Rerank Top 10 │
       └───────┬────────┘
               ▼
       ┌────────────────┐
       │  元数据过滤     │  ← 按公司名、报告期等精确过滤
       │  Top 5-8      │
       └───────┬────────┘
               ▼
            返回结果
```

```python
class HybridRetriever:
    def __init__(self):
        self.vector_store = VectorStore()
        self.bm25_index = BM25Index()          # 关键词索引
        self.reranker = CrossEncoderReranker()  # 重排序模型

    def retrieve(self, query: str, filters: dict = None, top_k: int = 5) -> list[dict]:
        # Stage 1: 查询理解
        query_info = self._analyze_query(query)
        # {intent: "financial_data", entities: {company: "贵州茅台", year: "2024", metric: "净利润"}}

        # Stage 2a: 向量检索
        query_emb = self.embedder.encode_query(query)
        vector_results = self.vector_store.search(query_emb, filters, top_k=20)

        # Stage 2b: 关键词检索（BM25）
        keyword_results = self.bm25_index.search(query, top_k=20)

        # Stage 3: RRF 融合
        fused = self._reciprocal_rank_fusion(vector_results, keyword_results, k=60)

        # Stage 4: 重排序
        reranked = self.reranker.rerank(query, fused, top_k=15)

        # Stage 5: 元数据过滤 + 返回
        final = self._apply_filters(reranked, filters)[:top_k]

        return final

    def _reciprocal_rank_fusion(self, vector_results, keyword_results, k=60):
        """RRF 融合排序算法"""
        scores = {}

        for rank, result in enumerate(vector_results):
            doc_id = result["id"]
            scores[doc_id] = scores.get(doc_id, 0) + 1 / (k + rank + 1)

        for rank, result in enumerate(keyword_results):
            doc_id = result["id"]
            scores[doc_id] = scores.get(doc_id, 0) + 1 / (k + rank + 1)

        # 按分数排序
        sorted_results = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        return [self._get_result_by_id(doc_id) for doc_id, _ in sorted_results]
```

### 5.6 查询理解（Query Understanding）

```python
class QueryAnalyzer:
    """理解用户查询，提取关键信息用于检索优化"""

    def analyze(self, query: str) -> QueryInfo:
        info = QueryInfo(original_query=query)

        # 1. 提取公司名称（关键词匹配 + 模糊匹配）
        info.companies = self._extract_companies(query)

        # 2. 提取时间/报告期
        info.years = self._extract_years(query)
        info.periods = self._extract_periods(query)

        # 3. 识别查询意图
        info.intent = self._classify_intent(query)
        # intents: financial_data, risk_analysis, management_view,
        #          comparison, trend, definition, general

        # 4. 重写查询（扩展同义词，标准化术语）
        info.rewritten_query = self._rewrite_query(query)

        # 5. 如果是比较类查询，拆分为多个子查询
        if info.intent == "comparison" and len(info.companies) >= 2:
            info.sub_queries = self._split_comparison(query, info.companies)

        return info

    def _extract_companies(self, query: str) -> list[str]:
        """从查询中提取公司名称"""
        # 匹配常见简称和全称
        company_map = {
            "茅台": ["贵州茅台", "600519"],
            "宁德时代": ["宁德时代", "300750"],
            "比亚迪": ["比亚迪", "002594"],
            # ... 从数据库动态加载
        }

        found = []
        for short_name, aliases in company_map.items():
            if short_name in query:
                found.extend(aliases)

        return list(set(found))

    def _classify_intent(self, query: str) -> str:
        """分类查询意图"""
        financial_keywords = ["营收", "利润", "净利润", "毛利率", "ROE", "资产负债率"]
        risk_keywords = ["风险", "挑战", "不确定性", "威胁"]
        comparison_keywords = ["对比", "比较", "vs", "和", "与"]

        if any(kw in query for kw in comparison_keywords) and len(self._extract_companies(query)) >= 2:
            return "comparison"
        if any(kw in query for kw in financial_keywords):
            return "financial_data"
        if any(kw in query for kw in risk_keywords):
            return "risk_analysis"

        return "general"
```

### 5.7 答案生成（Prompt 工程）

```python
SYSTEM_PROMPT = """你是一位严谨的金融分析师。请基于提供的文档片段回答用户问题。

核心原则：
1. **数字精确**：涉及财务数据时，必须使用文档中的原始数字，不得编造或近似
2. **区分事实与观点**：
   - 事实："2024年净利润862.28亿元"
   - 观点："管理层认为未来增长将放缓"
3. **不足时明确说明**：如果文档片段不足以回答，说"根据现有资料无法确认"
4. **比较分析用表格**：涉及多公司/多年份对比时，用Markdown表格呈现
5. **标注来源**：每个关键数据后标注 [来源: 文档名, 第X页]
6. **不扩展猜测**：不要基于文档内容做推测，只陈述文档中的信息

回答格式：
[直接回答]

[如有对比，用表格]

📎 信息来源：
- [文档名] 第X页: [相关原文片段]
"""

async def generate_answer(query: str, chunks: list[dict], llm_client: LLMClient) -> str:
    # 构建上下文
    context_parts = []
    for i, chunk in enumerate(chunks):
        meta = chunk["metadata"]
        header = f"【片段{i+1} | {meta['doc_name']} 第{meta['page']}页 | 类型:{meta['chunk_type']}】"
        context_parts.append(f"{header}\n{chunk['text']}")

    context = "\n\n---\n\n".join(context_parts)

    # 构建消息
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"以下是从金融文档中检索到的相关内容：\n\n{context}\n\n---\n\n用户问题：{query}\n\n请用中文回答："}
    ]

    # 调用LLM
    answer = await llm_client.chat(messages, temperature=0.3, max_tokens=2500)

    return answer
```

### 5.8 效果评估体系

```python
# tests/evaluation.py

EVALUATION_DATASET = [
    {
        "query": "贵州茅台2024年净利润是多少？",
        "expected_answer_contains": ["862.28", "净利润"],
        "expected_sources": ["贵州茅台2024年报"],
        "required_precision": "exact_number",
        "category": "财务数据提取"
    },
    {
        "query": "茅台和五粮液2024年毛利率分别是多少？",
        "expected_answer_contains": ["茅台", "五粮液", "毛利率"],
        "expected_sources": ["贵州茅台2024年报", "五粮液2024年报"],
        "required_format": "comparison_table",
        "category": "跨文档对比"
    },
    {
        "query": "这家公司面临的主要风险有哪些？",
        "expected_answer_contains": ["风险"],
        "min_source_count": 2,
        "category": "多片段聚合"
    },
    {
        "query": "董事长对AI业务有什么说法？",
        "expected_answer_contains": ["董事长", "AI"],
        "required_attribution": True,
        "category": "观点提取"
    }
]

def evaluate_system(retriever, generator, dataset: list[dict]) -> dict:
    """系统效果评估"""
    results = {
        "total": len(dataset),
        "retrieval_recall@5": 0,    # Top5是否包含正确答案
        "answer_accuracy": 0,        # 答案正确率
        "source_precision": 0,       # 来源准确性
        "avg_latency": 0,            # 平均响应时间
        "by_category": {}
    }

    for case in dataset:
        start = time.time()

        # 检索
        chunks = retriever.retrieve(case["query"])
        has_relevant = any(is_relevant(c, case) for c in chunks)

        # 生成答案
        answer = generator.generate(case["query"], chunks)
        latency = time.time() - start

        # 评估
        answer_correct = check_answer(answer, case)
        source_correct = check_sources(answer, case)

        # 统计...

    return results
```

---

## 6. Web UI 详细设计

### 6.1 页面一：文件管理器

```
┌─────────────────────────────────────────────────────────────────────┐
│ 📁 金融文档智能问答系统                              [问答] [设置]   │
├────────────────────┬────────────────────────────────────────────────┤
│                    │                                                │
│ 📁 文件夹           │  📄 文件列表 (12 篇文档)                        │
│                    │  ┌────────────────────────────────────────────┐│
│ 📂 全部文档 (12)   │  │ 🔍 搜索文件名...    [筛选 ▼] [排序 ▼]       ││
│ 📂 未分类 (3)      │  └────────────────────────────────────────────┘│
│                    │                                                │
│ 📁 行业研究 (5)    │  ┌────────────────────────────────────────────┐│
│   📂 白酒 (2)      │  │ ☑ │ 文件名           │ 类型 │ 页数 │ 状态  ││
│   📂 新能源 (2)    │  ├──┼─────────────────┼─────┼─────┼──────┤│
│   📂 半导体 (1)    │  │ ☑ │ 贵州茅台2024年报  │ 年报 │ 320 │ ✅   ││
│                    │  │ ☐ │ 宁德时代2024年报  │ 年报 │ 280 │ ✅   ││
│ 📁 个股跟踪 (2)    │  │ ☐ │ 比亚迪2024半年报  │ 季报 │ 85  │ ✅   ││
│                    │  │ ☐ │ 招商银行2024年报  │ 年报 │ 350 │ ✅   ││
│ 📁 券商研报 (2)    │  │ ☐ │ 白酒行业深度研报  │ 研报 │ 45  │ ✅   ││
│                    │  │ ☐ │ ...              │     │     │      ││
│ 📁 我的标签         │  └────────────────────────────────────────────┘│
│   🏷️ 白酒 (2)      │                                                │
│   🏷️ 2024 (5)      │  [全选] [批量删除] [批量移动] [批量标签]        │
│   🏷️ 新能源 (2)    │                                                │
│                    │  ◀ 1 2 3 ... 10 ▶                              │
│                    │                                                │
│ [+ 新建文件夹]      │                                                │
│                    │                                                │
└────────────────────┴────────────────────────────────────────────────┘

拖拽上传区域（全页面支持拖拽）:
┌─────────────────────────────────────────────────────────────────────┐
│                                                                     │
│           📂 拖拽文件到此处上传                                      │
│                                                                     │
│           或点击选择文件    支持 PDF / DOCX / PPTX / XLSX            │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

### 6.2 页面二：问答聊天

```
┌─────────────────────────────────────────────────────────────────────┐
│ 📄 金融文档问答                          [📁 文件管理] [⚙️ 设置]     │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  💬 已加载 12 篇文档，覆盖 5 家公司、3 个行业                       │
│                                                                     │
│  🤖 你可以这样提问：                                                │
│     • "贵州茅台2024年净利润是多少？"                                │
│     • "对比茅台和五粮液的毛利率"                                    │
│     • "白酒行业有哪些主要风险？"                                    │
│                                                                     │
├─────────────────────────────────────────────────────────────────────┤
│ 聊天区域                                                            │
│                                                                     │
│  ┌───────────────────────────────────────────────────────────────┐  │
│  │ 贵州茅台2024年净利润是多少？                                     │  │
│  └───────────────────────────────────────────────────────────────┘  │
│                                                                     │
│  贵州茅台2024年实现净利润 **862.28亿元**，同比增长 **15.38%**。      │
│                                                                     │
│  📎 来源：                                                          │
│  ┌───────────────────────────────────────────────────────────────┐  │
│  │ 📄 贵州茅台2024年报.pdf                                         │  │
│  │    第45页 - 第三节 管理层讨论与分析                              │  │
│  │    "2024年，公司实现营业总收入...净利润862.28亿元..."            │  │
│  │    [在原文中高亮显示]                                            │  │
│  └───────────────────────────────────────────────────────────────┘  │
│                                                                     │
├─────────────────────────────────────────────────────────────────────┤
│  ┌───────────────────────────────────────────────────────────────┐  │
│  │ 在哪些文档中提到了风险？                                         │  │
│  └───────────────────────────────────────────────────────────────┘  │
│                                                                     │
│  根据已上传文档，以下风险被多次提及：                                │
│                                                                     │
│  | 风险类型 | 提及次数 | 来源文档 |                                │
│  |----------|---------|----------|                                │
│  | 宏观经济波动 | 5 | 茅台年报、五粮液年报... |                    │
│  | 政策监管变化 | 4 | 茅台年报、中芯国际年报... |                   │
│  | 原材料价格波动 | 3 | 宁德时代年报、比亚迪年报... |               │
│                                                                     │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  🔍 [输入问题...                   ] [文档范围 ▼] [发送]           │
│                                                                     │
│       文档范围: 全部文档 ▼                                         │
│       ├─ 全部文档                                                  │
│       ├─ 贵州茅台2024年报                                          │
│       ├─ 宁德时代2024年报                                          │
│       └─ 白酒行业研报                                              │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

---

## 7. API 完整设计

### 7.1 文件管理 API

```python
# 文件夹
POST   /api/folders              # 创建文件夹
GET    /api/folders              # 获取文件夹树
PUT    /api/folders/:id          # 重命名文件夹
DELETE /api/folders/:id          # 删除文件夹（移动子文件到未分类）

# 文件
POST   /api/files/upload         # 上传文件（支持多文件）
POST   /api/files/batch-upload   # 批量上传（zip/多文件）
GET    /api/files                # 文件列表（分页/筛选）
GET    /api/files/:id            # 文件详情
GET    /api/files/:id/preview    # 文件预览（PDF.js）
GET    /api/files/:id/parse-status  # 查询解析状态
PUT    /api/files/:id/move       # 移动到其他文件夹
PUT    /api/files/:id/tags       # 添加/移除标签
DELETE /api/files/:id            # 删除文件
DELETE /api/files/batch          # 批量删除

# 标签
GET    /api/tags                 # 所有标签列表
POST   /api/tags                 # 创建标签
DELETE /api/tags/:id             # 删除标签

# 统计
GET    /api/stats/overview       # 系统概览（文档数/公司数/存储量）
GET    /api/stats/company-list   # 已覆盖公司列表
```

### 7.2 问答 API

```python
POST /api/query                  # 单次问答
POST /api/query/stream           # 流式问答（SSE）
POST /api/query/batch            # 批量问答
GET  /api/query/history          # 查询历史

# Query 参数
{
    "query": "贵州茅台2024年净利润？",
    "doc_ids": ["doc_001", "doc_002"],     # 限定文档（可选）
    "folder_id": "folder_001",             # 限定文件夹（可选）
    "top_k": 5,                           # 检索片段数
    "stream": false                       # 是否流式返回
}

# Response
{
    "answer": "贵州茅台2024年实现净利润862.28亿元...",
    "sources": [
        {
            "doc_id": "doc_001",
            "doc_name": "贵州茅台2024年报.pdf",
            "page": 45,
            "section": "第三节 管理层讨论与分析",
            "highlight": "2024年，公司实现营业总收入...",
            "score": 0.95,
            "bbox": [100, 200, 500, 400]     # 页面坐标，用于前端高亮
        }
    ],
    "query_info": {
        "intent": "financial_data",
        "entities": {"company": "贵州茅台", "year": "2024", "metric": "净利润"},
        "retrieval_time_ms": 320,
        "llm_time_ms": 1500
    }
}
```

---

## 8. Demo 文件推荐

### 8.1 半导体/硬科技行业推荐组合（20-30份）

以下是一份**聚焦半导体和硬科技行业**的文档清单，涵盖产业链上下游，适合展示跨公司对比、产业链分析、技术路线判断等能力。

```
📁 晶圆代工
├── 中芯国际（688981）2024年度报告.pdf       (350页)  ← 大陆代工龙头
├── 中芯国际（688981）2024年半年报.pdf       (150页)
├── 华虹公司（688347）2024年度报告.pdf       (300页)  ← 特色工艺代工
└── 台积电研究报告（中文）.pdf               (40页)   ← 全球对比视角

📁 半导体设备
├── 北方华创（002371）2024年度报告.pdf       (280页)  ← 设备平台型龙头
├── 北方华创（002371）2024年一季报.pdf       (35页)
├── 中微公司（688012）2024年度报告.pdf       (260页)  ← 刻蚀设备
├── 拓荆科技（688072）2024年度报告.pdf       (240页)  ← 薄膜沉积
└── 半导体设备行业深度报告.pdf               (60页)   ← 国产替代逻辑

📁 芯片设计
├── 韦尔股份（603501）2024年度报告.pdf       (290页)  ← CIS图像传感器
├── 兆易创新（603986）2024年度报告.pdf       (270页)  ← 存储MCU
├── 海光信息（688041）2024年度报告.pdf       (250页)  ← CPU/DCU
├── 寒武纪（688256）2024年度报告.pdf         (220页)  ← AI芯片
├── 澜起科技（688008）2024年度报告.pdf       (230页)  ← 内存接口芯片
└── AI芯片行业研究报告.pdf                   (50页)   ← 算力需求分析

📁 封测与材料
├── 长电科技（600584）2024年度报告.pdf       (260页)  ← 封测龙头
├── 通富微电（002156）2024年度报告.pdf       (250页)  ← 先进封装
├── 沪硅产业（688126）2024年度报告.pdf       (240页)  ← 大硅片
└── 半导体材料行业研究报告.pdf               (45页)

📁 行业宏观与策略
├── 半导体行业2025年度策略报告.pdf           (80页)   ← 景气度判断
├── 国产替代深度报告.pdf                     (70页)   ← 产业链梳理
├── 先进封装专题研究报告.pdf                 (55页)   ← Chiplet/CoWoS
├── 半导体设备零部件行业报告.pdf             (50页)
└── 美国芯片法案对中国半导体影响分析.pdf     (40页)

📁 美股映射（中文研报覆盖）
├── 英伟达产业链研究报告.pdf                 (45页)   ← GPU/算力
├── 台积电深度研究报告.pdf                   (50页)   ← 全球代工
└── 美股半导体行业季度跟踪.pdf               (35页)
```

### 8.2 按能力展示分类

| 想展示的能力 | 推荐上传的文档 | 示例提问 |
|-------------|--------------|---------|
| **财务数据提取** | 5-8家年报 | "中芯国际2024年毛利率是多少？同比变化？" |
| **跨公司对比** | 中芯+华虹+台积电研报 | "对比三家晶圆代工的毛利率和产能利用率" |
| **产业链上下游分析** | 设备+材料+代工+设计年报 | "半导体设备国产化率目前到什么水平？" |
| **技术路线判断** | AI芯片研报+寒武纪+海光年报 | "国产AI芯片的技术路线有什么区别？" |
| **行业景气度** | 年度策略+季报+行业跟踪 | "半导体行业目前处于周期什么位置？" |
| **政策影响分析** | 芯片法案分析+国产替代报告 | "美国制裁对国内半导体设备公司有什么影响？" |
| **管理层观点** | 各公司年报管理层讨论章节 | "北方华创对2025年订单预期怎么看？" |
| **表格密集问答** | 半年报/季报 | "各公司2024年Q3营收环比增速排名？" |

### 8.3 下载路径

**年报/财报（最权威）：**
1. 巨潮资讯网 www.cninfo.com.cn
   - 搜索股票代码如 "688981" → 公司公告 → 定期报告 → 下载PDF
2. 上交所/深交所官网
   - 搜公司名称 → 信息披露 → 定期报告

**券商研报：**
1. 东方财富网 data.eastmoney.com/report
   - 搜索 "半导体" → 行业研报/个股研报 → 筛选深度报告（20页以上）
2. Wind/Choice（如有机构账号）
   - 搜索关键词导出PDF
3. 券商研究所公众号/官网（中金、中信、华泰等）
   - 定期发布免费深度报告

**推荐关键词搜索（东方财富研报频道）：**
- "半导体行业深度"
- "国产替代"
- "先进封装"
- "AI芯片"
- "半导体设备"
- "存储周期"

### 8.4 原有通用推荐（跨行业）

以下组合适合展示**跨行业对比**能力：

```
📁 白酒行业
├── 贵州茅台2024年度报告.pdf      (300页)  ← 最推荐，数据完整
├── 贵州茅台2023年度报告.pdf      (280页)  ← 跨年对比
├── 贵州茅台2024年一季报.pdf      (50页)   ← 季报，数据密集
├── 五粮液2024年度报告.pdf        (290页)  ← 可与茅台对比
└── 白酒行业深度研报.pdf          (45页)   ← 券商观点

📁 新能源
├── 宁德时代2024年度报告.pdf      (280页)
├── 宁德时代2024年半年报.pdf      (120页)
├── 比亚迪2024年度报告.pdf        (350页)  ← 业务多元
├── 比亚迪2024年一季报.pdf        (40页)
└── 新能源行业策略报告.pdf        (60页)

📁 金融
├── 招商银行2024年度报告.pdf      (350页)  ← 银行业
└── 招商银行2024年半年报.pdf      (150页)
```

```
📁 白酒行业
├── 贵州茅台2024年度报告.pdf      (300页)  ← 最推荐，数据完整
├── 贵州茅台2023年度报告.pdf      (280页)  ← 跨年对比
├── 贵州茅台2024年一季报.pdf      (50页)   ← 季报，数据密集
├── 五粮液2024年度报告.pdf        (290页)  ← 可与茅台对比
└── 白酒行业深度研报.pdf          (45页)   ← 券商观点

📁 新能源
├── 宁德时代2024年度报告.pdf      (280页)
├── 宁德时代2024年半年报.pdf      (120页)
├── 比亚迪2024年度报告.pdf        (350页)  ← 业务多元
├── 比亚迪2024年一季报.pdf        (40页)
└── 新能源行业策略报告.pdf        (60页)

📁 半导体
├── 中芯国际2024年度报告.pdf      (320页)
└── 半导体行业研究报告.pdf        (50页)

📁 金融
├── 招商银行2024年度报告.pdf      (350页)  ← 银行业
└── 招商银行2024年半年报.pdf      (150页)

📁 招股书（展示复杂文档解析）
└── 某科技公司IPO招股书.pdf       (500页)
```

### 8.2 下载来源

| 来源 | 网址 | 说明 |
|------|------|------|
| **巨潮资讯网** | www.cninfo.com.cn | 最权威，搜股票代码→公告→定期报告 |
| **上交所** | www.sse.com.cn | 搜索"贵州茅台"→公司公告 |
| **深交所** | www.szse.cn | 同上 |
| **东方财富** | data.eastmoney.com | 研报下载（需注册） |

### 8.3 演示提问设计

**效果最好的提问类型：**

| 类型 | 示例 | 展示能力 |
|------|------|---------|
| 精确数字 | "茅台2024年ROE是多少？" | 表格数据提取精度 |
| 跨年对比 | "茅台近三年净利润变化趋势？" | 跨文档关联 |
| 跨公司对比 | "对比茅台和五粮液的毛利率" | 多文档对比 |
| 管理层观点 | "董事长对白酒行业的看法？" | 非结构化文本理解 |
| 风险汇总 | "这些公司面临什么共同风险？" | 多文档聚合 |
| 行业分析 | "白酒行业竞争格局如何？" | 研报+年报综合 |
| 表格数据 | "各公司2024年营收和利润对比" | 表格问答 |

---

## 9. 部署方案

### 9.1 开发环境

```bash
# 1. 启动后端
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 配置环境变量
cat > .env << EOF
LLM_API_KEY=your-api-key
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_MODEL=deepseek-chat
DATABASE_URL=sqlite:///data/app.db
CHROMA_PERSIST_DIR=./data/chroma_db
EOF

uvicorn main:app --reload --port 8000

# 2. 启动前端（另开终端）
cd frontend
npm install
npm run dev
```

### 9.2 生产部署（Docker Compose）

```yaml
# docker-compose.yml
version: '3.8'

services:
  backend:
    build: ./backend
    ports:
      - "8000:8000"
    volumes:
      - ./data:/app/data
      - /Users/moonshot/Desktop/wendy/workspace/mineru:/app/mineru
    environment:
      - LLM_API_KEY=${LLM_API_KEY}
      - LLM_BASE_URL=${LLM_BASE_URL}
      - LLM_MODEL=${LLM_MODEL}
      - DATABASE_URL=postgresql://user:pass@postgres:5432/finrag
      - CHROMA_PERSIST_DIR=/app/data/chroma
      - MINERU_VENV=/app/mineru/.venv
    depends_on:
      - postgres
      - redis

  frontend:
    build: ./frontend
    ports:
      - "80:80"
    depends_on:
      - backend

  postgres:
    image: postgres:15
    environment:
      POSTGRES_DB: finrag
      POSTGRES_USER: finrag
      POSTGRES_PASSWORD: ${DB_PASSWORD}
    volumes:
      - pgdata:/var/lib/postgresql/data

  redis:
    image: redis:7-alpine
    volumes:
      - redisdata:/data

  # 可选：ChromaDB 独立服务
  chromadb:
    image: chromadb/chroma:latest
    volumes:
      - chromadata:/chroma/chroma

volumes:
  pgdata:
  redisdata:
  chromadata:
```

---

## 10. 实施路线图

| 阶段 | 时间 | 交付物 |
|------|------|--------|
| **Week 1** | 基础架构 | FastAPI骨架 + MinerU接入 + ChromaDB + 文件上传API |
| **Week 2** | 文件管理 | 文件夹/标签系统 + 批量操作 + 文件列表UI |
| **Week 3** | RAG核心 | 分块策略 + Embedding + 混合检索 + 重排序 |
| **Week 4** | 问答系统 | LLM接入 + Prompt优化 + 流式输出 + 来源追溯 |
| **Week 5** | Web UI | React前端 + 上传页 + 聊天页 + 文档预览 |
| **Week 6** | 优化测试 | 评估测试 + 性能优化 + Demo准备 |

---

## 11. 成本估算

| 项目 | 成本 | 说明 |
|------|------|------|
| Embedding模型 | 免费 | BGE-large-zh 本地运行 |
| 向量库 | 免费 | ChromaDB 单机 |
| 数据库 | 免费 | SQLite 起步 |
| 大模型API | ~¥0.001-0.005/次 | DeepSeek/通义，按token计费 |
| 服务器 | ~¥200-500/月 | 云服务器 4核8G |
| **月均总成本** | **¥200-800** | 取决于查询量 |
