# -*- coding: utf-8 -*-
from __future__ import annotations

import os

from app.qtcompat import QImage, QPixmap

try:
    import fitz
except ImportError:
    fitz = None

MAX_PDF_BYTES = 20 * 1024 * 1024
PDF_MAGIC = b"%PDF-"


class PdfError(Exception):
    def __init__(self, message: str) -> None:
        super(PdfError, self).__init__(message)
        self.message = message


def render_pdf_pages(path: str, max_pages: int = 8) -> list:
    if not path or not os.path.isfile(path):
        raise PdfError("找不到这个文件。")
    if os.path.getsize(path) > MAX_PDF_BYTES:
        raise PdfError("PDF 超过 20MB，换一份小一点的。")
    with open(path, "rb") as handle:
        head = handle.read(5)
    if head != PDF_MAGIC:
        raise PdfError("这不是 PDF。")
    if fitz is None:
        raise PdfError("这份程序少了 PDF 组件，换新包。")
    try:
        doc = fitz.open(path)
    except Exception:
        raise PdfError("PDF 打不开，可能坏了或加密了。")
    pages = []
    file_pages = 0
    try:
        file_pages = len(doc)
        total = min(file_pages, max_pages)
        if total <= 0:
            raise PdfError("这份 PDF 是空的。")
        for index in range(total):
            page = doc.load_page(index)
            pix = page.get_pixmap(matrix=fitz.Matrix(1.8, 1.8), alpha=False)
            image = QImage(
                pix.samples,
                pix.width,
                pix.height,
                pix.stride,
                QImage.Format_RGB888,
            )
            if image.isNull():
                continue
            pages.append(QPixmap.fromImage(image.copy()))
    finally:
        doc.close()
    if not pages:
        raise PdfError("PDF 里没有能看的页面。")
    return pages, file_pages
