import io
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

OCR_WARNING_AR = "نتائج التعرف الضوئي (OCR) مساعدة ولا تُعدّ نصاً مؤكداً دون مراجعة المحامي للأصل."
LOW_CONFIDENCE_THRESHOLD = 0.75


def preprocess_image_for_ocr(image_bytes: bytes) -> tuple[bytes, dict[str, Any]]:
    """Apply grayscale enhancement, contrast normalization, and deskew angle check using PIL/OpenCV."""
    from PIL import Image, ImageOps, ImageFilter

    img = Image.open(io.BytesIO(image_bytes))
    orig_size = img.size
    gray = ImageOps.grayscale(img)
    enhanced = ImageOps.autocontrast(gray).filter(ImageFilter.SHARPEN)

    skew_angle = 0.0
    try:
        import cv2
        import numpy as np

        arr = np.array(enhanced)
        _, thresh = cv2.threshold(arr, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
        coords = np.column_stack(np.where(thresh > 0))
        if len(coords) > 20:
            angle = cv2.minAreaRect(coords)[-1]
            if angle < -45:
                angle = -(90 + angle)
            else:
                angle = -angle
            if 0.5 < abs(angle) < 25.0:
                skew_angle = round(float(angle), 2)
                (h, w) = arr.shape[:2]
                M = cv2.getRotationMatrix2D((w // 2, h // 2), skew_angle, 1.0)
                rotated = cv2.warpAffine(arr, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
                enhanced = Image.fromarray(rotated)
    except Exception:
        pass

    out_buf = io.BytesIO()
    enhanced.save(out_buf, format="PNG")
    return out_buf.getvalue(), {
        "original_size": list(orig_size),
        "deskew_angle_deg": skew_angle,
        "enhanced": True,
    }


def extract_legal_entities(text: str) -> dict[str, list[str]]:
    """Extract case numbers, dates, legal article numbers, and party cues (Arabic & English)."""
    if not text:
        return {"case_numbers": [], "dates": [], "legal_articles": [], "parties": []}

    case_numbers = sorted(
        set(
            re.findall(
                r"(?:قضية\s*رقم|رقم\s*القضية|Case\s*No\.?)\s*[:\-]?\s*([0-9A-Za-z/\-]{3,32})",
                text,
                flags=re.IGNORECASE,
            )
        )
    )
    dates = sorted(
        set(
            re.findall(
                r"\b(?:\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{2,4})\b",
                text,
            )
        )
    )
    legal_articles = sorted(
        set(
            re.findall(
                r"(?:المادة|مادة|Article)\s*\(?([0-9٠-٩]{1,4})\)?",
                text,
                flags=re.IGNORECASE,
            )
        )
    )
    parties = sorted(
        set(
            m.strip()
            for m in re.findall(
                r"(?:المدعي|المدعى عليه|المتهم|الشاهد|الموكل|الخصم)\s*[:\-]\s*([^\n،.]{2,60})",
                text,
            )
        )
    )
    return {
        "case_numbers": case_numbers,
        "dates": dates,
        "legal_articles": legal_articles,
        "parties": parties,
    }


def run_local_ocr_or_extract(file_path: str, file_extension: str) -> dict[str, Any]:
    """Extract embedded PDF text or run local Tesseract OCR if available; never fabricate text."""
    path = Path(file_path)
    ext = file_extension.lower()

    if ext == ".pdf":
        try:
            from pypdf import PdfReader

            reader = PdfReader(str(path))
            pages_text = [(p.extract_text() or "").strip() for p in reader.pages]
            joined = "\n\n".join(t for t in pages_text if t)
            if joined:
                entities = extract_legal_entities(joined)
                return {
                    "status": "COMPLETED",
                    "engine": "pypdf_native_text",
                    "text": joined,
                    "confidence_score": 0.98,
                    "requires_manual_review": False,
                    "warning": OCR_WARNING_AR,
                    "entities": entities,
                }
        except Exception:
            pass

    if ext in (".png", ".jpg", ".jpeg", ".tif", ".tiff"):
        raw_bytes = path.read_bytes()
        processed_png, prep_meta = preprocess_image_for_ocr(raw_bytes)
        tesseract_bin = shutil.which("tesseract")
        if tesseract_bin:
            proc = subprocess.run(
                [tesseract_bin, "stdin", "stdout", "-l", "ara+eng", "--psm", "6"],
                input=processed_png,
                capture_output=True,
                timeout=30,
            )
            extracted = proc.stdout.decode("utf-8", errors="ignore").strip()
            conf = 0.80 if len(extracted) > 20 else 0.45
            return {
                "status": "COMPLETED",
                "engine": "tesseract_local",
                "text": extracted,
                "confidence_score": conf,
                "requires_manual_review": conf < LOW_CONFIDENCE_THRESHOLD,
                "warning": OCR_WARNING_AR,
                "preprocessing": prep_meta,
                "entities": extract_legal_entities(extracted),
            }
        return {
            "status": "NEEDS_LOCAL_OCR_ENGINE",
            "engine": "preprocess_only",
            "text": "",
            "confidence_score": 0.0,
            "requires_manual_review": True,
            "warning": "تم تحسين الصورة مسبقاً؛ يرجى تثبيت محرك Tesseract/PaddleOCR المحلي لاستخراج النص، ومراجعة الأصل يدوياً.",
            "preprocessing": prep_meta,
            "entities": extract_legal_entities(""),
        }

    return {
        "status": "UNSUPPORTED_FOR_OCR",
        "engine": "none",
        "text": "",
        "confidence_score": 0.0,
        "requires_manual_review": True,
        "warning": OCR_WARNING_AR,
        "entities": extract_legal_entities(""),
    }
