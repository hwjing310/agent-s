"""文档解析与分块：把 md/txt/PDF 变成带来源位置的片段。"""
import hashlib
from pathlib import Path

MAX_BYTES = 20 * 1024 * 1024
MAX_PDF_PAGES = 100


def load_pages(path):
    """返回按物理页排列的文本；文本文件视为单页。"""
    path = Path(path)
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("练习文件不能超过20MB")
    if path.suffix.lower() in {".md", ".txt"}:
        pages = [path.read_text(encoding="utf-8-sig")]
    elif path.suffix.lower() == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(path)
        if reader.is_encrypted or len(reader.pages) > MAX_PDF_PAGES:
            raise ValueError("请使用未加密且不超过100页的PDF")
        pages = [page.extract_text() or "" for page in reader.pages]
    else:
        raise ValueError("仅支持md、txt和文本型PDF")
    # 空白或扫描件页面先拦下，避免索引里混入空片段
    if not pages or any(not text.strip() for text in pages):
        raise ValueError("存在空白或不可提取文本的页面，请检查或先做OCR")
    return [text.replace("\r\n", "\n").replace("\x00", "").strip()
            for text in pages]


def make_chunks(pages, source, size=400, overlap=60):
    """按固定字符窗口切块，ref 由来源+位置+文本派生，内容不变则编号稳定。"""
    if not 0 <= overlap < size:
        raise ValueError("必须满足0 <= overlap < size")
    chunks = []
    for page, text in enumerate(pages, 1):
        for start in range(0, len(text), size - overlap):
            end = min(start + size, len(text))
            part = text[start:end]
            if part.strip():
                identity = f"{source}|{page}|{start}|{end}|{part}"
                ref = hashlib.sha256(identity.encode()).hexdigest()[:16]
                chunks.append({"ref": ref, "text": part,
                               "source": source, "page": page,
                               "start": start, "end": end})
            if end == len(text):
                break
    if not chunks:
        raise ValueError("文档没有可索引内容")
    return chunks
