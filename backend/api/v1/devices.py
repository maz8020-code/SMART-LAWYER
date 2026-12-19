from fastapi import APIRouter, Depends, HTTPException, status
import httpx
from pydantic import BaseModel, Field
from typing import Literal
from backend.models.core import User, UserSession
from backend.security.rbac import get_current_user

router = APIRouter(prefix="/devices", tags=["Scanners & Printers (Canon / Sharp / Epson)"])

DEVICE_HELPER_URL = "http://127.0.0.1:8766"
SUPPORTED_VENDORS = ("Canon", "Sharp", "Epson")


class ScanProfileRequest(BaseModel):
    device_id: str
    case_id: str
    dpi: Literal[150, 200, 300, 600] = 300
    color_mode: Literal["COLOR", "GRAYSCALE", "BW"] = "GRAYSCALE"
    duplex: bool = False
    paper_size: Literal["A4", "LEGAL", "LETTER"] = "A4"
    multipage_pdf: bool = True


class PrintJobRequest(BaseModel):
    printer_name: str
    document_id: str
    paper_size: Literal["A4", "LEGAL", "LETTER"] = "A4"
    orientation: Literal["PORTRAIT", "LANDSCAPE"] = "PORTRAIT"
    copies: int = Field(default=1, ge=1, le=50)


@router.get("/discover")
def discover_devices(current: tuple[User, UserSession] = Depends(get_current_user)):
    """Query local Windows Device Helper for WIA/TWAIN/eSCL scanners and Windows printers."""
    _user, _ = current
    try:
        r = httpx.get(f"{DEVICE_HELPER_URL}/api/devices", timeout=2.5)
        r.raise_for_status()
        return r.json()
    except Exception:
        return {
            "helper_connected": False,
            "supported_vendors": list(SUPPORTED_VENDORS),
            "supported_protocols": ["WIA 2.0", "TWAIN", "eSCL", "WSD", "Windows Print Spooler"],
            "scanners": [],
            "printers": [],
            "notice": "وسيط أجهزة Windows (SmartLawyer.DeviceHelper) غير مشغّل حالياً على هذا الجهاز؛ يرجى تشغيله على Windows لاكتشاف ماسحات وطابعات Canon وSharp وEpson. لا يُفترض أن كل طراز يدعم جميع البروتوكولات.",
        }


@router.post("/scan/validate")
def validate_scan_profile(
    payload: ScanProfileRequest,
    current: tuple[User, UserSession] = Depends(get_current_user),
):
    _user, _ = current
    return {
        "valid": True,
        "profile": payload.model_dump(),
        "output_format": "PDF" if payload.multipage_pdf else "PNG",
        "note": "سيتم حفظ الملف الممسوح مباشرة في القضية المحددة كأصل غير قابل للتعديل مع بصمة SHA-256.",
    }
