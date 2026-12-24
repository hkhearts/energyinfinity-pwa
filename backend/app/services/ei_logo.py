"""Shared ENERGY INFINITY logo helper for PyMuPDF PDF reports and SVG drawing headers."""

from pathlib import Path
from typing import Optional
import fitz

_LOGO_CACHE: Optional[bytes] = None


def load_ei_logo_svg() -> str:
    """Load frontend/public/logo-energy-infinity.svg relative to backend package."""
    candidates = [
        Path(__file__).resolve().parents[3] / "frontend" / "public" / "logo-energy-infinity.svg",
        Path(__file__).resolve().parents[2] / "assets" / "logo-energy-infinity.svg",
    ]
    for p in candidates:
        if p.exists():
            return p.read_text(encoding="utf-8")
    # Fallback inline minimalist mark (never fails)
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
        '<rect x="2" y="2" width="60" height="60" rx="16" fill="#F0F9FF" stroke="#0EA5E9" stroke-width="3"/>'
        '<circle cx="22" cy="20" r="6" fill="#F59E0B"/>'
        '<line x1="43" y1="24" x2="43" y2="52" stroke="#0F172A" stroke-width="3"/>'
        '<circle cx="43" cy="24" r="3" fill="#10B981"/>'
        '</svg>'
    )


def get_ei_logo_pdf_bytes() -> bytes:
    """Convert the ENERGY INFINITY SVG logo once to vector PDF bytes for crisp embedding."""
    global _LOGO_CACHE
    if _LOGO_CACHE is not None:
        return _LOGO_CACHE
    svg_str = load_ei_logo_svg()
    svg_doc = fitz.open(stream=svg_str.encode("utf-8"), filetype="svg")
    _LOGO_CACHE = svg_doc.convert_to_pdf()
    svg_doc.close()
    return _LOGO_CACHE


def stamp_ei_logo(page: fitz.Page, rect: fitz.Rect) -> None:
    """Draw the ENERGY INFINITY vector logo crisply inside `rect` on any PyMuPDF page."""
    try:
        logo_pdf = fitz.open("pdf", get_ei_logo_pdf_bytes())
        page.show_pdf_page(rect, logo_pdf, 0)
        logo_pdf.close()
    except Exception:
        # Never fail report export because of logo stamping
        pass
