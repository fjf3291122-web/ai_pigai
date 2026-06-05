"""PDF 转图片（语文/作业 PDF 批改）。"""
from __future__ import annotations

import logging
import tempfile
import uuid
from pathlib import Path

logger = logging.getLogger(__name__)


def pdf_to_images(pdf_path: str | Path, *, dpi: int = 200) -> list[Path]:
    """
    将 PDF 每页渲染为 PNG，返回临时文件路径列表（调用方负责清理）。
    优先 PyMuPDF；不可用时抛出 ImportError。
    """
    path = Path(pdf_path)
    if not path.is_file():
        raise FileNotFoundError(str(path))

    try:
        import fitz  # PyMuPDF
    except ImportError as exc:
        raise ImportError("请安装 pymupdf：pip install pymupdf") from exc

    out_dir = Path(tempfile.gettempdir()) / f"ch_pdf_{uuid.uuid4().hex}"
    out_dir.mkdir(parents=True, exist_ok=True)
    images: list[Path] = []
    zoom = dpi / 72.0
    matrix = fitz.Matrix(zoom, zoom)

    doc = fitz.open(str(path))
    try:
        for i in range(len(doc)):
            page = doc.load_page(i)
            pix = page.get_pixmap(matrix=matrix, alpha=False)
            out = out_dir / f"page_{i + 1:03d}.png"
            pix.save(str(out))
            images.append(out)
    finally:
        doc.close()

    if not images:
        raise ValueError(f"PDF 无有效页面：{path.name}")
    logger.info("PDF %s 渲染 %d 页", path.name, len(images))
    return images
