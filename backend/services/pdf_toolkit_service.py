from __future__ import annotations

import io
from pypdf import PdfReader, PdfWriter


def parse_page_ranges(spec: str, total_pages: int) -> list[int]:
    """Parse 1-based page ranges like '1-3,5,7' into sorted unique 0-based indices."""
    cleaned = (spec or "").strip()
    if not cleaned:
        return list(range(total_pages))
    indices: list[int] = []
    seen: set[int] = set()
    for part in cleaned.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a_str, b_str = part.split("-", 1)
            a, b = int(a_str.strip()), int(b_str.strip())
            if a > b:
                a, b = b, a
            for p in range(a, b + 1):
                if 1 <= p <= total_pages and (p - 1) not in seen:
                    seen.add(p - 1)
                    indices.append(p - 1)
        else:
            p = int(part)
            if 1 <= p <= total_pages and (p - 1) not in seen:
                seen.add(p - 1)
                indices.append(p - 1)
    if not indices:
        raise ValueError("لم يتم تحديد أي صفحات صالحة ضمن نطاق الملف.")
    return indices


def merge_pdfs(pdf_blobs: list[bytes]) -> bytes:
    if len(pdf_blobs) < 2:
        raise ValueError("يرجى رفع ملفي PDF على الأقل للدمج.")
    writer = PdfWriter()
    for blob in pdf_blobs:
        reader = PdfReader(io.BytesIO(blob))
        for page in reader.pages:
            writer.add_page(page)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def split_pdf(pdf_bytes: bytes, pages_spec: str) -> bytes:
    reader = PdfReader(io.BytesIO(pdf_bytes))
    indices = parse_page_ranges(pages_spec, len(reader.pages))
    writer = PdfWriter()
    for idx in indices:
        writer.add_page(reader.pages[idx])
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def rotate_pdf(pdf_bytes: bytes, angle: int = 90, pages_spec: str = "") -> bytes:
    if angle not in (90, 180, 270, -90):
        raise ValueError("زاوية التدوير يجب أن تكون 90 أو 180 أو 270 درجة.")
    reader = PdfReader(io.BytesIO(pdf_bytes))
    target_indices = set(parse_page_ranges(pages_spec, len(reader.pages)))
    writer = PdfWriter()
    for idx, page in enumerate(reader.pages):
        if idx in target_indices:
            page.rotate(angle)
        writer.add_page(page)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def compress_pdf(pdf_bytes: bytes) -> bytes:
    reader = PdfReader(io.BytesIO(pdf_bytes))
    writer = PdfWriter()
    for page in reader.pages:
        page.compress_content_streams()
        writer.add_page(page)
    if reader.metadata:
        writer.add_metadata({k: str(v) for k, v in reader.metadata.items() if isinstance(k, str)})
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()
