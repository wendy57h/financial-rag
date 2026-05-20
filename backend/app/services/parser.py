import os
import re
import json
import asyncio
import fitz  # PyMuPDF
from pathlib import Path
from typing import Dict, List, Any, Tuple, Optional

from app.core.config import PARSED_DIR


async def parse_document(file_path: str, doc_id: str) -> Dict[str, Any]:
    """
    Parse a PDF document. Tries MinerU first, falls back to PyMuPDF.
    Returns structured content with text blocks, tables, images, and metadata.
    """
    ext = Path(file_path).suffix.lower()
    if ext != ".pdf":
        return await _parse_text_file(file_path, doc_id)

    # Try MinerU first
    try:
        result = await _parse_with_mineru(file_path, doc_id)
        if result and result.get("content_list"):
            return result
    except Exception as e:
        print(f"MinerU parse failed for {file_path}: {e}, falling back to PyMuPDF")

    # Fallback to PyMuPDF with enhanced extraction
    return await _parse_with_pymupdf(file_path, doc_id)


MINERU_API_URL = "http://127.0.0.1:55556"


async def _parse_with_mineru(file_path: str, doc_id: str) -> Dict[str, Any]:
    """Parse using MinerU standalone API server."""
    import httpx
    import shutil

    file_path_obj = Path(file_path)
    if not file_path_obj.exists():
        return None

    # Check API health
    try:
        health = httpx.get(f"{MINERU_API_URL}/health", timeout=5).json()
        if health.get("status") != "healthy":
            print("MinerU API not healthy, falling back to PyMuPDF")
            return None
    except Exception as e:
        print(f"MinerU API unreachable ({e}), falling back to PyMuPDF")
        return None

    try:
        # Submit task
        with open(file_path, "rb") as f:
            files = {"files": (file_path_obj.name, f, "application/pdf")}
            data = {
                "lang_list": "ch",
                "backend": "pipeline",
                "parse_method": "auto",
                "return_md": "true",
                "return_content_list": "true",
                "return_images": "true",
                "table_enable": "true",
                "formula_enable": "true",
            }
            resp = httpx.post(f"{MINERU_API_URL}/tasks", files=files, data=data, timeout=30)
            resp.raise_for_status()
            submit = resp.json()

        task_id = submit["task_id"]

        # Poll for completion (longer timeout for queued tasks)
        status = "pending"
        for _ in range(600):  # max 600s
            resp = httpx.get(f"{MINERU_API_URL}/tasks/{task_id}", timeout=10)
            status_data = resp.json()
            status = status_data.get("status", "")
            if status in ("finished", "completed", "failed"):
                break
            await asyncio.sleep(1)

        if status == "failed":
            print(f"MinerU task failed: {status_data.get('error')}")
            return None

        if status not in ("finished", "completed"):
            print("MinerU task timed out")
            return None

        # Download result
        resp = httpx.get(f"{MINERU_API_URL}/tasks/{task_id}/result", timeout=30)
        resp.raise_for_status()
        result_data = resp.json()

        # Parse result
        results = result_data.get("results", {})
        doc_result = list(results.values())[0] if results else {}

        page_count = 0
        try:
            doc = fitz.open(file_path)
            page_count = len(doc)
            doc.close()
        except Exception:
            pass

        # Build content_list from MinerU output
        raw_cl = doc_result.get("content_list", [])
        if isinstance(raw_cl, str):
            raw_cl = json.loads(raw_cl)

        md_content = doc_result.get("md_content", "")
        images_base64 = doc_result.get("images", {})
        content_list = _normalize_mineru_content_list(raw_cl, doc_id, md_content, images_base64)

        metadata = extract_metadata_from_content(content_list)
        metadata["parser"] = "mineru"

        return {
            "doc_id": doc_id,
            "content_list": content_list,
            "md_content": md_content,
            "page_count": page_count,
            "metadata": metadata
        }

    except Exception as e:
        print(f"MinerU error: {e}")
        return None


NOISE_TEXT_PATTERNS = [
    r"免责声明",
    r"版权所有",
    r"请务必阅读正文之后的",
    r"^\s*证券研究报告\s*[·\s]*公司深度研究",
    r"^\s*东吴证券研究所\s*$",
    r"^\s*\d+\s*/\s*\d+\s*$",
]


def _is_noise_text(text: str) -> bool:
    """Check if text block is low-quality noise."""
    if not text or len(text.strip()) < 5:
        return True
    for pattern in NOISE_TEXT_PATTERNS:
        if re.search(pattern, text):
            return True
    return False


def _normalize_mineru_content_list(raw_list: List[Dict], doc_id: str, md_content: str, images_base64: Dict[str, str] = None) -> List[Dict[str, Any]]:
    """Convert MinerU content_list to our block format. Save images from base64."""
    import base64
    blocks = []
    img_dir = PARSED_DIR / doc_id / "images"
    img_dir.mkdir(parents=True, exist_ok=True)

    # Save images from base64 data
    saved_images: Dict[str, str] = {}  # basename -> local filename
    if images_base64:
        for filename, b64_data in images_base64.items():
            try:
                # Parse data URI: data:image/jpeg;base64,xxxx
                if b64_data.startswith("data:"):
                    _, b64 = b64_data.split(";base64,", 1)
                else:
                    b64 = b64_data
                img_bytes = base64.b64decode(b64)
                local_path = img_dir / filename
                with open(local_path, "wb") as f:
                    f.write(img_bytes)
                saved_images[filename] = f"/api/files/parsed/{doc_id}/images/{filename}"
            except Exception as e:
                print(f"Failed to save image {filename}: {e}")

    def resolve_img_url(img_path: str) -> Optional[str]:
        """Map MinerU img_path to local URL."""
        if not img_path:
            return None
        basename = Path(img_path).name
        return saved_images.get(basename)

    for item in raw_list:
        block_type = item.get("type", "text")
        page = item.get("page_idx", 0) + 1  # MinerU uses 0-based

        # Skip header/footer/page_number for preview cleanliness
        if block_type in ("header", "footer", "page_number"):
            continue

        text = item.get("text", "")

        # Skip disclaimer / boilerplate noise (only for text/title blocks)
        if block_type in ("text", "title", "paragraph") and _is_noise_text(text):
            continue

        if block_type == "image":
            img_path = item.get("img_path", "")
            img_url = resolve_img_url(img_path)
            blocks.append({
                "type": "image",
                "text": item.get("text", ""),
                "page_idx": page,
                "page": page,
                "image_url": img_url,
                "img_path": img_path,
                "caption": item.get("image_caption", []),
                "footnote": item.get("image_footnote", []),
            })
        elif block_type == "table":
            table_html = item.get("table_body", "")
            table_text = item.get("text", "")
            if table_html:
                table_text_for_embed = _html_table_to_text(table_html)
            else:
                table_text_for_embed = table_text
            blocks.append({
                "type": "table",
                "text": table_text_for_embed or table_html,
                "html": table_html,
                "page_idx": page,
                "page": page,
                "bbox": item.get("bbox"),
                "caption": item.get("table_caption", []),
                "footnote": item.get("table_footnote", []),
            })
        elif block_type in ("chart",):
            img_path = item.get("img_path", "")
            img_url = resolve_img_url(img_path)
            blocks.append({
                "type": "image",
                "text": item.get("text", ""),
                "page_idx": page,
                "page": page,
                "image_url": img_url,
                "img_path": img_path,
            })
        elif block_type == "title":
            blocks.append({
                "type": "title",
                "text": item.get("text", ""),
                "page_idx": page,
                "page": page,
            })
        else:
            blocks.append({
                "type": "text",
                "text": item.get("text", ""),
                "page_idx": page,
                "page": page,
            })

    return blocks


def _html_table_to_text(html: str) -> str:
    """Convert simple HTML table to markdown-like text for embedding."""
    try:
        import re
        # Remove HTML tags, keep text with separators
        text = re.sub(r'<\/?table>', '', html)
        text = re.sub(r'<\/?tr>', '\n', text)
        text = re.sub(r'<\/?td>', ' | ', text)
        text = re.sub(r'<\/?th>', ' | ', text)
        text = re.sub(r'\n\s*\n', '\n', text)
        return text.strip()
    except Exception:
        return html


def _extract_images_from_page(doc: fitz.Document, page_num: int, doc_id: str) -> List[Dict[str, Any]]:
    """Extract images from a PDF page using PyMuPDF."""
    images = []
    page = doc[page_num]
    img_list = page.get_images(full=True)

    # Create images directory for this doc
    img_dir = PARSED_DIR / doc_id / "images"
    img_dir.mkdir(parents=True, exist_ok=True)

    for img_index, img in enumerate(img_list):
        xref = img[0]
        try:
            base_image = doc.extract_image(xref)
            if not base_image:
                continue
            image_bytes = base_image["image"]
            ext = base_image["ext"]

            # Skip tiny images (likely icons/decorations)
            if len(image_bytes) < 2048:
                continue

            img_filename = f"page_{page_num + 1}_img_{img_index + 1}.{ext}"
            img_path = img_dir / img_filename
            with open(img_path, "wb") as f:
                f.write(image_bytes)

            # Get image bbox on page
            bbox = None
            for block in page.get_text("dict")["blocks"]:
                if block.get("type") == 1:  # image block
                    bbox = block.get("bbox")
                    break

            images.append({
                "type": "image",
                "text": f"![Image](images/{img_filename})",
                "page_idx": page_num + 1,
                "image_path": str(img_path.relative_to(PARSED_DIR / doc_id)),
                "image_url": f"/api/files/parsed/{doc_id}/images/{img_filename}",
                "bbox": bbox,
            })
        except Exception as e:
            print(f"Image extraction error: {e}")
            continue

    return images


def _extract_tables_from_page(doc: fitz.Document, page_num: int) -> List[Dict[str, Any]]:
    """Extract tables from a PDF page using PyMuPDF."""
    tables = []
    page = doc[page_num]

    try:
        found_tables = page.find_tables()
        if found_tables and found_tables.tables:
            for tidx, table in enumerate(found_tables.tables):
                try:
                    df = table.to_pandas()
                    if df.empty:
                        continue
                    # Skip tables that are too small
                    if len(df) < 2 or len(df.columns) < 2:
                        continue
                    # Convert to markdown
                    md_table = df.to_markdown(index=False)
                    tables.append({
                        "type": "table",
                        "text": md_table,
                        "page_idx": page_num + 1,
                        "bbox": list(table.bbox) if table.bbox else None,
                    })
                except Exception as e:
                    print(f"Table extraction error on page {page_num}: {e}")
                    continue
    except Exception:
        pass

    return tables


def _smart_text_split(text: str, page_num: int) -> List[Dict[str, Any]]:
    """Split page text into logical blocks (titles, paragraphs)."""
    blocks = []
    lines = text.split('\n')

    current_para = ""
    for line in lines:
        stripped = line.strip()
        if not stripped:
            if current_para.strip():
                blocks.append(current_para.strip())
                current_para = ""
            continue

        # Detect title lines — be conservative to avoid false positives
        is_title = (
            stripped.startswith('#') or
            re.match(r'^[一二三四五六七八九十]+[、.．]', stripped) or
            re.match(r'^\([\d一二三四五六七八九十]+\)', stripped) or
            re.match(r'^[（(]?\d+[）)]?[、.．\s]', stripped) or
            re.match(r'^第[一二三四五六七八九十\d]+章[、.．\s]', stripped) or
            re.match(r'^第[一二三四五六七八九十\d]+节[、.．\s]', stripped) or
            (len(stripped) < 30 and re.match(r'^[\u4e00-\u9fa5]{2,8}[：:]', stripped))
        )

        if is_title and current_para.strip():
            blocks.append(current_para.strip())
            current_para = stripped
        elif is_title:
            if current_para.strip():
                blocks.append(current_para.strip())
            current_para = stripped
        else:
            current_para += ' ' + stripped if current_para else stripped

    if current_para.strip():
        blocks.append(current_para.strip())

    result = []
    for b in blocks:
        if not b.strip():
            continue
        btype = "title" if (
            b.startswith('#') or
            (len(b) < 60 and not b.endswith(('。', '；', '，', '.', ';', ','))) or
            re.match(r'^[一二三四五六七八九十]+[、.．]', b) or
            re.match(r'^\([\d一二三四五六七八九十]+\)', b)
        ) else "text"
        result.append({
            "type": btype,
            "text": b,
            "page_idx": page_num + 1,
        })

    return result


async def _parse_with_pymupdf(file_path: str, doc_id: str) -> Dict[str, Any]:
    """Parse using PyMuPDF with image and table extraction."""
    doc = fitz.open(file_path)
    content_list = []
    page_count = len(doc)

    for page_num in range(page_count):
        page = doc[page_num]
        page_items = []  # items on this page in reading order

        # 1. Extract text with structure
        text = page.get_text()
        if text.strip():
            text_blocks = _smart_text_split(text, page_num)
            page_items.extend(text_blocks)

        # 2. Extract tables
        tables = _extract_tables_from_page(doc, page_num)
        page_items.extend(tables)

        # 3. Extract images
        images = _extract_images_from_page(doc, page_num, doc_id)
        page_items.extend(images)

        # Sort by vertical position if we have bbox info, otherwise keep order
        def sort_key(item):
            bbox = item.get("bbox")
            if bbox and len(bbox) >= 4:
                return bbox[1]  # top y coordinate
            return 0

        page_items.sort(key=sort_key)
        content_list.extend(page_items)

    doc.close()

    metadata = extract_metadata_from_content(content_list)
    metadata["parser"] = "pymupdf"

    # Build simple markdown from content_list
    md_lines = []
    for block in content_list:
        btype = block.get("type", "text")
        text = block.get("text", "")
        if btype == "title":
            md_lines.append(f"## {text}")
        elif btype == "table":
            md_lines.append(text)
        elif btype == "image":
            md_lines.append(text)
        else:
            md_lines.append(text)
    md_content = "\n\n".join(md_lines)

    return {
        "doc_id": doc_id,
        "content_list": content_list,
        "md_content": md_content,
        "page_count": page_count,
        "metadata": metadata
    }


async def _parse_text_file(file_path: str, doc_id: str) -> Dict[str, Any]:
    """Parse plain text files."""
    with open(file_path, "r", encoding="utf-8") as f:
        text = f.read()

    content_list = []
    for i, para in enumerate(text.split('\n\n')):
        if para.strip():
            content_list.append({
                "type": "text",
                "text": para.strip(),
                "page_idx": 1
            })

    return {
        "doc_id": doc_id,
        "content_list": content_list,
        "md_content": text,
        "page_count": 1,
        "metadata": {"parser": "text", "doc_type": "text"}
    }


def _markdown_to_blocks(md_text: str) -> List[Dict[str, Any]]:
    """Convert markdown text to content blocks."""
    blocks = []
    lines = md_text.split('\n')
    current_block = {"type": "text", "text": "", "page_idx": 1}

    for line in lines:
        stripped = line.strip()

        if stripped.startswith('#'):
            if current_block["text"]:
                blocks.append(current_block)
            current_block = {"type": "title", "text": stripped, "page_idx": 1}
        elif stripped.startswith('|'):
            if current_block["text"]:
                blocks.append(current_block)
            current_block = {"type": "table", "text": stripped, "page_idx": 1}
        elif stripped.startswith('!['):
            if current_block["text"]:
                blocks.append(current_block)
            current_block = {"type": "image", "text": stripped, "page_idx": 1}
        else:
            if current_block["type"] == "table" and stripped.startswith('|'):
                current_block["text"] += '\n' + stripped
            else:
                if current_block["type"] == "table":
                    blocks.append(current_block)
                    current_block = {"type": "text", "text": stripped, "page_idx": 1}
                elif current_block["type"] in ("title", "image"):
                    blocks.append(current_block)
                    current_block = {"type": "text", "text": stripped, "page_idx": 1}
                else:
                    current_block["text"] += '\n' + stripped if current_block["text"] else stripped

    if current_block["text"]:
        blocks.append(current_block)

    return blocks


def extract_metadata_from_content(content_list: List[Dict]) -> Dict[str, Any]:
    """Extract document metadata from parsed content."""
    all_text = ' '.join([b.get("text", "") for b in content_list[:20]])
    metadata = {
        "company_name": None,
        "stock_code": None,
        "doc_type": None,
        "report_period": None,
        "industry": None
    }

    # Extract stock code
    stock_patterns = [
        r'([\u4e00-\u9fa5]{2,8})\s*[（(]\s*(\d{6})\s*[)）]',
        r'(\d{6})\.([A-Z]{2})',
        r'股票代码[:：]\s*(\d{6})',
        r'证券代码[:：]\s*(\d{6})',
    ]
    for pattern in stock_patterns:
        match = re.search(pattern, all_text)
        if match:
            if len(match.groups()) >= 2 and match.group(2).isdigit():
                metadata["company_name"] = metadata["company_name"] or match.group(1)
                metadata["stock_code"] = match.group(2)
            else:
                metadata["stock_code"] = match.group(1)
            break

    # Extract company name from title
    title_text = ''
    for block in content_list[:5]:
        if block.get("type") == "title":
            title_text += block.get("text", "") + ' '

    company_patterns = [
        r'^#?\s*([\u4e00-\u9fa5]{2,8}(?:股份|集团|科技|软件|信息|生物|医药|银行|证券|保险|基金|信托)?有限公司?)',
        r'([\u4e00-\u9fa5]{2,8}(?:股份|集团|科技)?有限公司?)\s*\d{4}',
    ]
    for pattern in company_patterns:
        match = re.search(pattern, title_text)
        if match:
            metadata["company_name"] = metadata["company_name"] or match.group(1)
            break

    # Detect doc type
    doc_type_keywords = {
        "annual_report": ["年度报告", "年报", "Annual Report"],
        "semi_annual": ["半年度报告", "半年报", "Semi-Annual"],
        "quarterly": ["季度报告", "季报", "Quarterly"],
        "research_report": ["研究报告", "深度研究", "行业研究", "Research Report"],
        "prospectus": ["招股说明书", "招股", "Prospectus"],
    }
    for dtype, keywords in doc_type_keywords.items():
        if any(kw in all_text for kw in keywords):
            metadata["doc_type"] = dtype
            break

    # Extract year/period
    year_match = re.search(r'(20\d{2})\s*年', all_text)
    if year_match:
        metadata["report_period"] = year_match.group(1)

    return metadata
