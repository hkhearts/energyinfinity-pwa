"""Shared vector drawing utilities (SVG, PyMuPDF A3 PDF, and editable DXF) with ISO/IS engineering title blocks."""

from typing import List, Tuple
import xml.sax.saxutils as sax

from app.services.ei_logo import stamp_ei_logo
import ezdxf
import fitz  # PyMuPDF

# A3 Landscape dimensions in points (420mm x 297mm)
A3_W_PT = 1190.55
A3_H_PT = 841.89

# SVG A3 coordinate system (mm-scaled nicely: 1200 x 848)
SVG_W = 1200.0
SVG_H = 848.0


def esc(text: str) -> str:
    return sax.escape(str(text))


def svg_sheet_shell(
    *,
    drawing_no: str,
    title: str,
    project_id: str,
    revision_label: str,
    scale_text: str,
    location: str,
    status_stamp: str,
    generated_at: str,
    body_svg: str,
    legend_items: List[Tuple[str, str]],
) -> str:
    """Wrap vector drawing content in an A3 landscape SVG sheet with border, legend, and title block."""
    legend_svg = ""
    lx = 36.0
    ly = SVG_H - 110.0
    for idx, (color, label) in enumerate(legend_items[:6]):
        col = idx % 3
        row = idx // 3
        x = lx + col * 215
        y = ly + row * 22
        legend_svg += (
            f'<rect x="{x}" y="{y}" width="14" height="10" fill="{color}" stroke="#0f172a" stroke-width="0.8"/>'
            f'<text x="{x + 20}" y="{y + 9}" font-family="Helvetica, Arial, sans-serif" font-size="9.5" fill="#1e293b">{esc(label)}</text>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {SVG_W} {SVG_H}" width="100%" height="100%" style="background:#ffffff">
  <rect x="0" y="0" width="{SVG_W}" height="{SVG_H}" fill="#ffffff"/>
  <!-- Outer & Inner Engineering Sheet Borders -->
  <rect x="14" y="14" width="{SVG_W - 28}" height="{SVG_H - 28}" fill="none" stroke="#0f172a" stroke-width="2"/>
  <rect x="22" y="22" width="{SVG_W - 44}" height="{SVG_H - 44}" fill="none" stroke="#334155" stroke-width="0.8"/>

  <!-- Main Drawing Area Header Strip -->
  <rect x="22" y="22" width="{SVG_W - 44}" height="32" fill="#f1f5f9" stroke="#334155" stroke-width="0.8"/>
  <text x="36" y="42" font-family="Helvetica, Arial, sans-serif" font-size="13" font-weight="bold" fill="#065f46">SOLARIQ ENGINEERING</text>
  <text x="210" y="42" font-family="Helvetica, Arial, sans-serif" font-size="12" font-weight="bold" fill="#0f172a">{esc(title)}</text>
  <text x="{SVG_W - 36}" y="42" text-anchor="end" font-family="Helvetica, Arial, sans-serif" font-size="10" fill="#991b1b" font-weight="bold">{esc(status_stamp)}</text>

  <!-- Content -->
  {body_svg}

  <!-- Bottom Legend + Title Block -->
  <line x1="22" y1="{SVG_H - 126}" x2="{SVG_W - 22}" y2="{SVG_H - 126}" stroke="#0f172a" stroke-width="1.2"/>
  <text x="36" y="{SVG_H - 114}" font-family="Helvetica, Arial, sans-serif" font-size="9" font-weight="bold" fill="#475569">LEGEND / NOTES</text>
  {legend_svg}
  <text x="36" y="{SVG_H - 44}" font-family="Helvetica, Arial, sans-serif" font-size="8.5" fill="#475569">
    All dimensions in metres (m) unless noted. Preliminary engineering output — verify site conditions &amp; obtain qualified PE review before construction.
  </text>

  <!-- Title Block Box -->
  <rect x="{SVG_W - 470}" y="{SVG_H - 126}" width="448" height="104" fill="#f8fafc" stroke="#0f172a" stroke-width="1.2"/>
  <line x1="{SVG_W - 470}" y1="{SVG_H - 94}" x2="{SVG_W - 22}" y2="{SVG_H - 94}" stroke="#334155" stroke-width="0.8"/>
  <line x1="{SVG_W - 470}" y1="{SVG_H - 58}" x2="{SVG_W - 22}" y2="{SVG_H - 58}" stroke="#334155" stroke-width="0.8"/>
  <line x1="{SVG_W - 250}" y1="{SVG_H - 94}" x2="{SVG_W - 250}" y2="{SVG_H - 22}" stroke="#334155" stroke-width="0.8"/>
  <line x1="{SVG_W - 120}" y1="{SVG_H - 94}" x2="{SVG_W - 120}" y2="{SVG_H - 22}" stroke="#334155" stroke-width="0.8"/>

  <text x="{SVG_W - 460}" y="{SVG_H - 106}" font-family="Helvetica, Arial, sans-serif" font-size="11.5" font-weight="bold" fill="#0f172a">{esc(title)}</text>
  <text x="{SVG_W - 460}" y="{SVG_H - 80}" font-family="Helvetica, Arial, sans-serif" font-size="7.5" fill="#64748b">PROJECT ID</text>
  <text x="{SVG_W - 460}" y="{SVG_H - 66}" font-family="Helvetica, Arial, sans-serif" font-size="10.5" font-weight="bold" fill="#0f172a">{esc(project_id)}</text>

  <text x="{SVG_W - 240}" y="{SVG_H - 80}" font-family="Helvetica, Arial, sans-serif" font-size="7.5" fill="#64748b">DRAWING NO.</text>
  <text x="{SVG_W - 240}" y="{SVG_H - 66}" font-family="Helvetica, Arial, sans-serif" font-size="10.5" font-weight="bold" fill="#065f46">{esc(drawing_no)}</text>

  <text x="{SVG_W - 110}" y="{SVG_H - 80}" font-family="Helvetica, Arial, sans-serif" font-size="7.5" fill="#64748b">REV</text>
  <text x="{SVG_W - 110}" y="{SVG_H - 66}" font-family="Helvetica, Arial, sans-serif" font-size="10.5" font-weight="bold" fill="#0f172a">{esc(revision_label)}</text>

  <text x="{SVG_W - 460}" y="{SVG_H - 45}" font-family="Helvetica, Arial, sans-serif" font-size="7.5" fill="#64748b">LOCATION / SITE</text>
  <text x="{SVG_W - 460}" y="{SVG_H - 32}" font-family="Helvetica, Arial, sans-serif" font-size="9" fill="#1e293b">{esc(location[:38])}</text>

  <text x="{SVG_W - 240}" y="{SVG_H - 45}" font-family="Helvetica, Arial, sans-serif" font-size="7.5" fill="#64748b">SCALE</text>
  <text x="{SVG_W - 240}" y="{SVG_H - 32}" font-family="Helvetica, Arial, sans-serif" font-size="9.5" fill="#1e293b">{esc(scale_text)}</text>

  <text x="{SVG_W - 110}" y="{SVG_H - 45}" font-family="Helvetica, Arial, sans-serif" font-size="7.5" fill="#64748b">DATE</text>
  <text x="{SVG_W - 110}" y="{SVG_H - 32}" font-family="Helvetica, Arial, sans-serif" font-size="8.5" fill="#1e293b">{esc(generated_at[:10])}</text>
</svg>'''


def svgs_to_a3_pdf_bytes(svgs: List[str]) -> bytes:
    """Convert a list of A3 SVG drawing sheets cleanly into a crisp multi-page A3 Landscape PDF using PyMuPDF."""
    out_doc = fitz.open()
    for svg_str in svgs:
        svg_doc = fitz.open(stream=svg_str.encode("utf-8"), filetype="svg")
        temp_pdf_bytes = svg_doc.convert_to_pdf()
        svg_doc.close()
        temp_pdf = fitz.open("pdf", temp_pdf_bytes)
        page = out_doc.new_page(width=A3_W_PT, height=A3_H_PT)
        page.show_pdf_page(fitz.Rect(0, 0, A3_W_PT, A3_H_PT), temp_pdf, 0)
        # Stamp ENERGY INFINITY vector logo crisply in the top-left drawing header
        stamp_ei_logo(page, fitz.Rect(26, 24, 52, 50))
        temp_pdf.close()
    pdf_bytes = out_doc.tobytes(deflate=True)
    out_doc.close()
    return pdf_bytes


def new_dxf_document():
    """Create a metric R2010 DXF document with standard SolarIQ engineering layers."""
    doc = ezdxf.new("R2010")
    doc.units = ezdxf.units.M
    layers = [
        ("BORDER", 7),
        ("TITLEBLOCK", 3),
        ("ROOF_OUTLINE", 8),
        ("OBSTRUCTIONS", 1),
        ("PV_PANELS", 5),
        ("DC_CABLES", 1),
        ("AC_CABLES", 3),
        ("EARTHING", 3),
        ("RAILS", 4),
        ("TEXT", 7),
        ("DIMENSIONS", 2),
    ]
    for name, color in layers:
        if name not in doc.layers:
            doc.layers.add(name=name, color=color)
    return doc


def draw_dxf_border_and_title(msp, title: str, drawing_no: str, project_id: str, revision_label: str, w: float = 420.0, h: float = 297.0):
    msp.add_lwpolyline([(5, 5), (w - 5, 5), (w - 5, h - 5), (5, h - 5)], close=True, dxfattribs={"layer": "BORDER"})
    msp.add_lwpolyline([(w - 150, 5), (w - 5, 5), (w - 5, 38), (w - 150, 38)], close=True, dxfattribs={"layer": "TITLEBLOCK"})
    msp.add_text(f"SOLARIQ — {title}", dxfattribs={"layer": "TEXT", "height": 4.2, "insert": (w - 146, 30)})
    msp.add_text(f"PROJECT: {project_id}  |  DWG: {drawing_no}  |  {revision_label}", dxfattribs={"layer": "TEXT", "height": 3.0, "insert": (w - 146, 20)})
    msp.add_text("PRELIMINARY — VERIFY BEFORE CONSTRUCTION", dxfattribs={"layer": "TEXT", "height": 2.6, "insert": (w - 146, 11)})
