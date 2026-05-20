# 金融文档智能问答系统 (Financial RAG)

基于 FastAPI + React + ChromaDB + MinerU 的本地金融文档 RAG 问答系统。上传 PDF 财报/研报，即可通过自然语言问答快速提取关键数据。

## 功能亮点

- **文件管理**: 文件夹管理、标签分类、批量操作、拖拽上传
- **文档解析**: 集成 MinerU 高精度解析 PDF（表格/图片/标题识别），自动 fallback 到 PyMuPDF
- **智能分块**: 表格整表保留、文本语义切分、图片/标题特殊处理
- **混合检索**: 向量检索 (BGE) + BM25 关键词检索 + RRF 融合排序
- **问答系统**: SSE 流式输出、来源追溯、文档范围限定
- **本地持久化**: SQLite 元数据 + ChromaDB 向量库，数据不丢失

## 效果演示

```
用户: 北方华创2024年营收是多少？

系统:
┌─ 信息来源 (5)
│  ├─ 北方华创2024年年度报告.pdf 第15页 98%
│  ├─ 北方华创2024年年度报告.pdf 第120页 95%
│  └─ ...
│
└─ 北方华创2024年实现营业收入298.38亿元，
   同比增长35.36% [来源: 北方华创2024年年度报告, 第15页]
```

## 技术栈

| 层级 | 技术 |
|------|------|
| 前端 | React 18 + TailwindCSS + Vite |
| 后端 | FastAPI + SQLAlchemy + SQLite |
| 向量库 | ChromaDB |
| Embedding | BAAI/bge-large-zh-v1.5 |
| 解析引擎 | MinerU 3.1 + PyMuPDF fallback |
| LLM | DeepSeek / 通义千问 / 月之暗面 (OpenAI-compatible) |

## 快速开始

### 前置要求

- Python 3.9+（**主服务**，用于 FastAPI 后端）
- **Python 3.12**（**MinerU 解析服务专用**）
- Node.js 18+
- 一个 LLM API 密钥（DeepSeek / 通义千问 / 月之暗面均可）

### 1. 克隆项目

```bash
git clone https://github.com/wendy57h/financial-rag.git
cd financial-rag
```

> 注：`mineru/` 和 `mineru_venv/` 因体积过大未包含在仓库中，需单独安装（见步骤3）。

### 2. 配置 LLM API 密钥

创建 `backend/.env` 文件：

```bash
# 示例：使用 DeepSeek
cp backend/.env.example backend/.env
```

编辑 `backend/.env`：

```env
# 必填：LLM API 密钥
LLM_API_KEY=sk-xxxxxxxxxxxxxxxx

# 可选：自定义模型（留空使用 provider 默认）
# deepseek / kimi / kimi-code
LLM_PROVIDER=deepseek

# 可选：自定义 base_url 和模型名
# LLM_BASE_URL=https://api.deepseek.com/v1
# LLM_MODEL=deepseek-chat
```

支持的 provider：

| Provider | 默认 base_url | 默认模型 |
|----------|---------------|----------|
| `deepseek` | https://api.deepseek.com/v1 | deepseek-chat |
| `kimi` | https://api.moonshot.cn/v1 | kimi-k2.6 |
| `kimi-code` | https://api.kimi.com/coding/v1 | kimi-for-coding |

### 3. 安装并启动 MinerU 解析服务（必须）

**MinerU 是必需的依赖**，用于高精度 PDF 解析（表格、图片、标题识别）。一键安装：

```bash
./setup-mineru.sh
```

此脚本会自动：
1. 检查 Python 3.12 是否已安装
2. 克隆 MinerU 官方仓库
3. 创建 Python 3.12 虚拟环境并安装依赖
4. 启动 MinerU 服务（端口 55556）

> 首次运行需要几分钟下载安装。后续启动直接运行 `./setup-mineru.sh` 即可。
>
> 主服务会自动检测 MinerU 是否运行。如果未启动，系统会 fallback 到 PyMuPDF，但表格和图片识别精度会显著降低。

### 4. 启动主服务

**方式一：一键启动（推荐开发用）**

```bash
./start.sh
```

**方式二：手动启动（前后端分离）**

```bash
# 终端 1：后端
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# 终端 2：前端
cd frontend
npm install
npm run dev
```

### 5. 访问

- 前端: http://localhost:5173
- 后端 API: http://localhost:8000
- API 文档: http://localhost:8000/docs

## Docker 部署

```bash
# 配置环境变量
cp backend/.env.example backend/.env
# 编辑 backend/.env 填入 LLM_API_KEY

# 启动
docker-compose up -d
```

访问 http://localhost:5173

## 使用流程

1. **上传文档**: 在"文件管理"页面上传 PDF 财报/研报，支持批量上传
2. **等待解析**: 系统自动解析、分块、向量化（右侧会显示解析进度）
3. **开始问答**: 切换到"智能问答"页面，输入问题即可

## 项目结构

```
finance-rag/
├── backend/              # FastAPI 后端
│   ├── app/
│   │   ├── main.py       # 入口
│   │   ├── routers/      # API 路由
│   │   │   ├── files.py      # 文件管理
│   │   │   ├── query.py      # 问答流式接口
│   │   │   └── folders.py    # 文件夹管理
│   │   └── services/     # RAG 核心服务
│   │       ├── retriever.py  # 混合检索 (向量+BM25+RRF)
│   │       ├── chunker.py    # 智能分块
│   │       ├── parser.py     # PDF 解析
│   │       ├── embedder.py   # BGE 嵌入
│   │       └── llm.py        # LLM 客户端
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/             # React 前端
│   ├── src/
│   │   ├── pages/
│   │   │   ├── FileManager.tsx  # 文件管理
│   │   │   └── Chat.tsx         # 智能问答
│   │   └── api/client.ts        # API 客户端
│   ├── package.json
│   └── Dockerfile
├── data/                 # 本地数据（自动创建）
│   ├── uploads/          # 上传的原始文件
│   ├── parsed/           # 解析结果
│   └── chroma_db/        # 向量数据库
├── mineru/               # MinerU 解析引擎源码
├── mineru_venv/          # MinerU 运行环境
├── start.sh              # 一键启动脚本
└── docker-compose.yml
```

## 配置说明

所有配置通过 `backend/.env` 文件管理：

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `LLM_API_KEY` | LLM API 密钥 | 必填 |
| `LLM_PROVIDER` | 提供商 | `deepseek` |
| `LLM_BASE_URL` | 自定义 API 地址 | 按 provider 自动选择 |
| `LLM_MODEL` | 自定义模型名 | 按 provider 自动选择 |
| `EMBEDDING_DEVICE` | 嵌入设备 | `cpu` |
| `DEBUG` | 调试模式 | `true` |

## 常见问题

**Q: 为什么解析结果里没有图片和表格？**

A: 确保 MinerU 服务已启动（`python -m mineru.cli.fast_api --port 55556`）。如果 MinerU 不可用，系统会自动 fallback 到 PyMuPDF，但表格检测可能不完整。

**Q: 可以支持英文文档吗？**

A: 可以，BGE-large-zh-v1.5 支持中英双语。MinerU 的 `lang_list` 默认配置为 `ch`，如需解析英文文档可在 `backend/app/services/parser.py` 中修改。

**Q: 向量数据库可以换吗？**

A: 当前使用 ChromaDB。如需替换，只需修改 `backend/app/services/vector_store.py` 中的实现，保持 `add_chunks` / `search` / `delete_by_doc` 接口即可。

**Q: 部署到服务器后前端访问不了后端？**

A: 修改 `frontend/src/api/client.ts` 中的 `API_BASE` 为实际后端地址，然后重新构建。

## License

MIT
