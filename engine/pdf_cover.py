def is_duplicate_section_heading(block_text: str, section_title: str) -> bool:
    """Returns True if a block text simply repeats the section heading."""
    if not block_text or not section_title:
        return False
    clean_block = re.sub(r'[\*\#\_]', '', str(block_text)).replace('&', 'and').strip()
    clean_sec = re.sub(r'[\*\#\_]', '', str(section_title)).replace('&', 'and').strip()
    norm_block = re.sub(r'^\s*\d+[\s\.\:\-\)]+\s*', '', clean_block).strip().lower()
    norm_sec = re.sub(r'^\s*\d+[\s\.\:\-\)]+\s*', '', clean_sec).strip().lower()
    alpha_block = re.sub(r'[^a-z0-9]', '', norm_block)
    alpha_sec = re.sub(r'[^a-z0-9]', '', norm_sec)
    return bool(alpha_block and alpha_block == alpha_sec)

"""
Dynamic Block-Based PDF Generator using ReportLab.
Features:
- Pure block-based content model supporting all 15 block types
- Dynamic page count driven by content (no fixed page limits)
- Two-pass render for exact dynamic TOC page references and 'PAGE X OF Y'
- Keep-with-next heading protection to prevent stranded headers
- Auto-shrinking cover text with clean wrapping
- Vector flow diagrams using ReportLab Drawing primitives
- Repeating table headers (repeatRows=1) and cell text wrapping
- Unicode punctuation and currency support (’ “ ” £ € $)
- Preserves all 5 visual themes
"""
import io
import os
import re
import textwrap
from typing import Dict, Any, List, Tuple, Optional
try:
    import pymupdf
except ImportError:
    try:
        import fitz as pymupdf
    except ImportError:
        pymupdf = None
try:
    from reportlab.lib.pagesizes import A4, letter
    from reportlab.lib import colors
    from reportlab.pdfgen import canvas
    from reportlab.platypus import (
        SimpleDocTemplate,
        Paragraph,
        Spacer,
        Table,
        TableStyle,
        PageBreak,
        KeepTogether,
        Flowable,
        Image
    )
    from reportlab.graphics.shapes import Drawing, Rect, String, Line, Polygon, Group
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
except ImportError:
    A4 = letter = None
    colors = canvas = SimpleDocTemplate = Paragraph = Spacer = Table = TableStyle = PageBreak = KeepTogether = Flowable = Image = None
    Drawing = Rect = String = Line = Polygon = Group = getSampleStyleSheet = ParagraphStyle = inch = pdfmetrics = TTFont = None
    class Flowable: pass
    class DummyCanvas: pass
    canvas = type('canvas', (), {'Canvas': DummyCanvas})



from themes import get_theme, ThemeColors
from proposal_formats import PROPOSAL_FORMATS, get_format_config, normalize_proposal_format, ProposalFormatConfig

_FONTS_REGISTERED = False
BODY_FONT = "Helvetica"
BODY_FONT_BOLD = "Helvetica-Bold"
HEADING_FONT = "Helvetica-Bold"

def register_voltra_fonts():
    global _FONTS_REGISTERED, BODY_FONT, BODY_FONT_BOLD, HEADING_FONT
    if _FONTS_REGISTERED:
        return
    # Check for Calibri on Windows, then Carlito on Linux, fallback to Helvetica
    cal_paths = [
        ("Calibri", "C:/Windows/Fonts/calibri.ttf", "Calibri-Bold", "C:/Windows/Fonts/calibrib.ttf"),
        ("Carlito", "/usr/share/fonts/truetype/croscore/Carlito-Regular.ttf", "Carlito-Bold", "/usr/share/fonts/truetype/croscore/Carlito-Bold.ttf")
    ]
    for reg_name, reg_p, bold_name, bold_p in cal_paths:
        if os.path.exists(reg_p) and os.path.exists(bold_p):
            try:
                pdfmetrics.registerFont(TTFont(reg_name, reg_p))
                pdfmetrics.registerFont(TTFont(bold_name, bold_p))
                BODY_FONT = reg_name
                BODY_FONT_BOLD = bold_name
                HEADING_FONT = bold_name
                break
            except Exception:
                pass
    _FONTS_REGISTERED = True



class SectionPageMarker(Flowable):
    """Zero-height marker that records the actual page a section starts on."""
    def __init__(self, section_key: str, page_map: Dict[str, int]):
        super().__init__()
        self.section_key = section_key
        self.page_map = page_map
        self.width = 0
        self.height = 0

    def draw(self):
        self.page_map[self.section_key] = self.canv.getPageNumber()


class NumberedCanvas(canvas.Canvas):
    """
    Two-pass canvas to dynamically compute total pages and render running footer
    ('Commercial in confidence' left, 'Page X of Y' right) on all pages.
    """
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_footer(num_pages)
            canvas.Canvas.showPage(self)
        canvas.Canvas.save(self)

    def draw_footer(self, total_pages: int):
        self.saveState()
        font_name = BODY_FONT if ("_FONTS_REGISTERED" in globals() and BODY_FONT) else "Helvetica"
        self.setFont(font_name, 8)
        self.setFillColor(colors.HexColor("#5B6470"))

        page_w = self._pagesize[0]
        page_h = self._pagesize[1]
        margin = getattr(self.__class__, "margin_x", 40.0)
        right_x = page_w - margin
        self.setStrokeColor(colors.HexColor("#D9DDE3"))
        self.setLineWidth(0.5)

        # Running header on pages 2+
        header_txt = getattr(self.__class__, "header_title", "")
        if self._pageNumber > 1 and header_txt:
            self.line(margin, page_h - 32, right_x, page_h - 32)
            self.drawString(margin, page_h - 25, header_txt[:60])
            doc_class = getattr(self.__class__, "doc_classification", "PROPOSAL")
            self.drawRightString(right_x, page_h - 25, doc_class)

        # Footer (Bottom of page): 0.5pt thin border rule, left label, right Page X of Y
        self.line(margin, 42, right_x, 42)
        flabel = getattr(self.__class__, "footer_label", "Commercial in confidence")
        self.drawString(margin, 30, flabel)
        page_str = f"Page {self._pageNumber} of {total_pages}"
        self.drawRightString(right_x, 30, page_str)
        self.restoreState()

try:
    from reportlab.pdfbase.pdfmetrics import stringWidth
except ImportError:
    def stringWidth(text, fontName, fontSize):
        return len(str(text)) * fontSize * 0.5
from financials import build_timeline_diagram_data

def escape_xml(text: Any) -> str:
    """Escapes special characters for ReportLab Paragraphs while preserving unicode symbols."""
    s = str(text or "")
    s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return s

def format_markdown_for_pdf(text: Any) -> str:
    """
    Parses markdown **bold** into <b>bold</b> for ReportLab Paragraphs.
    Strips unmatched ** markers, escapes XML characters, and highlights unverified figures.
    """
    s = str(text if text is not None else "")
    if not s:
        return ""
    if s.count("**") % 2 == 1:
        last_idx = s.rfind("**")
        s = s[:last_idx] + s[last_idx + 2:]

    parts = s.split("**")
    out = []
    for idx, part in enumerate(parts):
        esc = escape_xml(part)
        if idx % 2 == 1:
            out.append(f"<b>{esc}</b>")
        else:
            out.append(esc)
    formatted = "".join(out)
    for marker in ["[Unverified Estimate]", "to be confirmed"]:
        if marker in formatted:
            formatted = formatted.replace(marker, f"<font backColor='#FFD000'>{marker}</font>")
    return formatted


def wrap_text_by_width(text: str, max_width: float, font_name: str = "Helvetica", font_size: float = 8.0) -> List[str]:
    """Wraps text using font metric measured width (never by character count)."""
    words = str(text or "").split()
    if not words:
        return []
    lines = []
    current_line = []
    for word in words:
        candidate = " ".join(current_line + [word])
        if stringWidth(candidate, font_name, font_size) <= max_width:
            current_line.append(word)
        else:
            if current_line:
                lines.append(" ".join(current_line))
                current_line = [word]
            else:
                lines.append(word)
                current_line = []
    if current_line:
        lines.append(" ".join(current_line))
    return lines

def create_flow_diagram_vector(steps: List[Dict[str, Any]], primary_color: colors.Color, width: float = 515) -> Drawing:
    """Render flow steps wrapping into rows of 3 with fonts >= 8pt."""
    if not steps:
        return Drawing(width, 10)

    clean_steps = steps[:6]
    num_steps = len(clean_steps)
    cols = min(3, num_steps)
    rows_count = (num_steps + 2) // 3

    col_gap = 15.0
    row_gap = 20.0
    step_width = (width - ((cols - 1) * col_gap)) / cols
    step_height = 58.0
    header_height = 20.0

    total_height = rows_count * step_height + (rows_count - 1) * row_gap + 15.0
    d = Drawing(width, total_height)

    for i, step in enumerate(clean_steps):
        row_idx = i // 3
        col_idx = i % 3

        x = col_idx * (step_width + col_gap)
        y = total_height - ((row_idx + 1) * step_height + row_idx * row_gap)

        label = str(step.get("label", f"Step {i+1}")).strip()
        desc = str(step.get("description", "")).strip()

        d.add(Rect(x, y, step_width, step_height, rx=4, ry=4, fillColor=colors.HexColor("#F4F5F7"), strokeColor=colors.HexColor("#D9DDE3"), strokeWidth=0.5))
        d.add(Rect(x, y + step_height - header_height, step_width, header_height, rx=4, ry=4, fillColor=colors.HexColor("#F4F5F7"), strokeColor=colors.HexColor("#D9DDE3"), strokeWidth=0.5))

        label_wrapped = wrap_text_by_width(f"{i+1}. {label}", step_width - 12.0, font_name="Helvetica-Bold", font_size=8.5)
        if label_wrapped:
            d.add(String(x + 6, y + step_height - 14, label_wrapped[0], fontName="Helvetica-Bold", fontSize=8.5, fillColor=primary_color))

        desc_wrapped = wrap_text_by_width(desc, step_width - 12.0, font_name="Helvetica", font_size=8.0)
        for d_idx, d_line in enumerate(desc_wrapped[:2]):
            d.add(String(x + 6, y + step_height - header_height - 12 - (d_idx * 10), d_line, fontName="Helvetica", fontSize=8.0, fillColor=colors.HexColor("#5B6470")))

        if i < num_steps - 1:
            next_row = (i + 1) // 3
            if next_row == row_idx:
                ax1 = x + step_width + 1
                ax2 = ax1 + col_gap - 2
                ay = y + (step_height / 2.0)
                d.add(Line(ax1, ay, ax2, ay, strokeColor=primary_color, strokeWidth=1.0))
                d.add(Polygon(points=[ax2, ay, ax2 - 4, ay + 3, ax2 - 4, ay - 3], fillColor=primary_color, strokeColor=primary_color))
            else:
                ax = x + (step_width / 2.0)
                ay1 = y - 1
                ay2 = ay1 - row_gap + 2
                d.add(Line(ax, ay1, ax, ay2, strokeColor=primary_color, strokeWidth=1.0))
                d.add(Polygon(points=[ax, ay2, ax - 3, ay2 + 4, ax + 3, ay2 + 4], fillColor=primary_color, strokeColor=primary_color))

    return d

def normalize_architecture_diagram(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Normalizes architecture diagram data from LLM synthesis:
    - Guarantees exactly ONE component is marked with 'highlight': True.
    - If multiple components have highlight=True (e.g. found 4), keeps only the primary cloud/central component and unsets the rest.
    - If zero components have highlight=True, marks the primary cloud component as highlighted.
    - Ensures each component has a valid unique 'id' and 'name'.
    - Maps 'layer', 'cloud_hosted', 'is_external' to 'zone' if 'zone' is not explicitly set.
    - Sanitizes links to only reference existing component IDs.
    """
    if not isinstance(data, dict):
        return data

    components = data.get("components")
    if not isinstance(components, list) or not components:
        # Fallback default architecture topology
        components = [
            {"id": "client_app", "name": "Client Application / Web Portal", "zone": "external_left", "highlight": False},
            {"id": "api_gateway", "name": "Secure API Gateway & Auth", "zone": "cloud", "highlight": True},
            {"id": "core_engine", "name": "Core Application Service", "zone": "cloud", "highlight": False},
            {"id": "data_store", "name": "Relational & Document Database", "zone": "external_right", "highlight": False},
        ]
        links = [
            {"from": "client_app", "to": "api_gateway", "label": "HTTPS / TLS 1.3"},
            {"from": "api_gateway", "to": "core_engine", "label": "Internal RPC"},
            {"from": "core_engine", "to": "data_store", "label": "Encrypted SQL"},
        ]
        data["components"] = components
        data["links"] = links
        return data

    # 1. Assign IDs, names, and zones if missing
    comp_ids = set()
    for i, c in enumerate(components):
        if not isinstance(c, dict):
            continue
        cid = str(c.get("id") or "").strip()
        if not cid:
            cid = f"comp_{i+1}"
            c["id"] = cid
        comp_ids.add(cid)
        if not c.get("name"):
            c["name"] = f"Component {i+1}"
        if "zone" not in c:
            if c.get("is_external"):
                c["zone"] = "external_left" if i == 0 else "external_right"
            else:
                c["zone"] = "cloud"

    # 2. Normalize highlights: exactly one must be True
    highlighted_comps = [c for c in components if isinstance(c, dict) and bool(c.get("highlight"))]
    if len(highlighted_comps) == 1:
        pass
    elif len(highlighted_comps) > 1:
        # Multiple highlighted (e.g., found 4): select the primary cloud component
        primary_comp = None
        for c in highlighted_comps:
            if c.get("zone") == "cloud" or c.get("cloud_hosted"):
                primary_comp = c
                break
        if not primary_comp:
            primary_comp = highlighted_comps[0]

        for c in components:
            if isinstance(c, dict):
                c["highlight"] = (c is primary_comp)
    else:
        # Zero highlighted: select the first cloud component or the first component
        target = None
        for c in components:
            if isinstance(c, dict) and (c.get("zone") == "cloud" or c.get("cloud_hosted")):
                target = c
                break
        if not target and components:
            target = components[0]
        if isinstance(target, dict):
            target["highlight"] = True

    # 3. Sanitize links to only reference existing component IDs
    raw_links = data.get("links", [])
    valid_links = []
    if isinstance(raw_links, list):
        for lk in raw_links:
            if not isinstance(lk, dict):
                continue
            src = lk.get("from")
            dst = lk.get("to")
            if src in comp_ids and dst in comp_ids and src != dst:
                valid_links.append(lk)
    data["links"] = valid_links

    return data


def validate_architecture_diagram(data: Dict[str, Any]):
    """Validates architecture diagram block: components, unknown links, exactly one highlight."""
    components = data.get("components", [])
    if not components or not isinstance(components, list):
        raise ValueError("Architecture diagram validation error: 'components' list is empty or missing")

    comp_ids = set()
    highlight_count = 0
    for c in components:
        cid = c.get("id")
        if not cid:
            raise ValueError("Architecture diagram validation error: component missing required 'id'")
        comp_ids.add(cid)
        if c.get("highlight"):
            highlight_count += 1

    if highlight_count != 1:
        raise ValueError(
            f"Architecture diagram validation error: expected exactly one highlighted component, found {highlight_count}"
        )

    links = data.get("links", [])
    for link in links:
        src = link.get("from")
        dst = link.get("to")
        if src not in comp_ids:
            raise ValueError(f"Architecture diagram validation error: unknown link source id '{src}'")
        if dst not in comp_ids:
            raise ValueError(f"Architecture diagram validation error: unknown link target id '{dst}'")


def create_architecture_diagram_vector(data: Dict[str, Any], theme_colors: Dict[str, colors.Color], width: float = 515) -> Drawing:
    """
    Renders an architecture diagram:
    - Rounded container (rx 8, 0.75pt border) labelled with cloud zone
    - Cloud components stacked inside
    - External components left/right of container
    - Straight arrows with arrowheads in gaps only
    - Edge labels above lines
    - Exactly ONE highlighted component (accent border 1.5pt + tint fill)
    - Name 9.5pt bold, lines 8pt muted (all >= 8pt)
    - Wrap text by measured width (stringWidth)
    """
    normalize_architecture_diagram(data)
    validate_architecture_diagram(data)

    components = data.get("components", [])
    links = data.get("links", [])

    left_comps = [c for c in components if c.get("zone") == "external_left"]
    cloud_comps = [c for c in components if c.get("zone") == "cloud" or c.get("zone") not in ("external_left", "external_right")]
    right_comps = [c for c in components if c.get("zone") == "external_right"]

    comp_h = 44.0
    comp_gap = 10.0

    cloud_comps_h = len(cloud_comps) * (comp_h + comp_gap) - comp_gap if cloud_comps else comp_h
    container_pad_top = 24.0
    container_pad_bot = 12.0
    cloud_box_h = cloud_comps_h + container_pad_top + container_pad_bot

    left_comps_h = len(left_comps) * (comp_h + comp_gap) - comp_gap if left_comps else 0
    right_comps_h = len(right_comps) * (comp_h + comp_gap) - comp_gap if right_comps else 0

    total_h = max(cloud_box_h, left_comps_h, right_comps_h) + 20.0
    d = Drawing(width, total_h)

    ext_w = 115.0
    gap = 35.0
    cloud_x = ext_w + gap
    cloud_w = width - (2 * ext_w) - (2 * gap)
    right_x = cloud_x + cloud_w + gap

    cloud_y = (total_h - cloud_box_h) / 2.0
    d.add(Rect(cloud_x, cloud_y, cloud_w, cloud_box_h, rx=8, ry=8, strokeColor=theme_colors["border"], strokeWidth=0.75, fillColor=theme_colors["light_bg"]))
    d.add(String(cloud_x + 12, cloud_y + cloud_box_h - 16, "Cloud Services & Infrastructure", fontName="Helvetica-Bold", fontSize=8.5, fillColor=theme_colors["text_muted"]))

    comp_coords: Dict[str, Tuple[float, float, float, float]] = {}

    inner_w = cloud_w - 24.0
    inner_x = cloud_x + 12.0
    for i, c in enumerate(cloud_comps):
        cy = cloud_y + container_pad_bot + (len(cloud_comps) - 1 - i) * (comp_h + comp_gap)
        comp_coords[c["id"]] = (inner_x, cy, inner_w, comp_h)

    start_ly = cloud_y + (cloud_box_h - left_comps_h) / 2.0 if left_comps_h else cloud_y
    for i, c in enumerate(left_comps):
        ly = start_ly + (len(left_comps) - 1 - i) * (comp_h + comp_gap)
        comp_coords[c["id"]] = (5.0, ly, ext_w, comp_h)

    start_ry = cloud_y + (cloud_box_h - right_comps_h) / 2.0 if right_comps_h else cloud_y
    for i, c in enumerate(right_comps):
        ry = start_ry + (len(right_comps) - 1 - i) * (comp_h + comp_gap)
        comp_coords[c["id"]] = (right_x, ry, ext_w, comp_h)

    for c in components:
        cid = c["id"]
        x, y, w, h = comp_coords[cid]
        is_hl = bool(c.get("highlight"))

        fill_col = theme_colors["tint"] if is_hl else colors.white
        border_col = theme_colors["accent"] if is_hl else theme_colors["border"]
        border_w = 1.5 if is_hl else 0.5

        d.add(Rect(x, y, w, h, rx=4, ry=4, fillColor=fill_col, strokeColor=border_col, strokeWidth=border_w))

        c_name = c.get("name", cid)
        wrapped_name = wrap_text_by_width(c_name, w - 12.0, font_name="Helvetica-Bold", font_size=9.5)
        name_str = wrapped_name[0] if wrapped_name else c_name
        d.add(String(x + 6, y + h - 13, name_str, fontName="Helvetica-Bold", fontSize=9.5, fillColor=theme_colors["text_dark"]))

        lines = c.get("lines", [])[:2]
        for l_idx, l_text in enumerate(lines):
            wrapped_line = wrap_text_by_width(l_text, w - 12.0, font_name="Helvetica", font_size=8.0)
            if wrapped_line:
                d.add(String(x + 6, y + h - 25 - (l_idx * 9), wrapped_line[0], fontName="Helvetica", fontSize=8.0, fillColor=theme_colors["text_muted"]))

    for link in links:
        src_id = link.get("from")
        dst_id = link.get("to")
        lbl = link.get("label", "")
        if src_id not in comp_coords or dst_id not in comp_coords:
            continue
        sx, sy, sw, sh = comp_coords[src_id]
        dx, dy, dw, dh = comp_coords[dst_id]

        if sx < dx:
            x1 = sx + sw
            x2 = dx
            y_mid = (sy + (sh / 2.0) + dy + (dh / 2.0)) / 2.0
            d.add(Line(x1 + 2, y_mid, x2 - 2, y_mid, strokeColor=theme_colors["secondary"], strokeWidth=1.0))
            d.add(Polygon(points=[x2 - 2, y_mid, x2 - 6, y_mid + 3, x2 - 6, y_mid - 3], fillColor=theme_colors["secondary"], strokeColor=theme_colors["secondary"]))
            if lbl:
                w_lbl = stringWidth(lbl, "Helvetica", 8.0)
                d.add(String(((x1 + x2) - w_lbl) / 2.0, y_mid + 3, lbl, fontName="Helvetica", fontSize=8.0, fillColor=theme_colors["text_muted"]))
        elif sx > dx:
            x1 = sx
            x2 = dx + dw
            y_mid = (sy + (sh / 2.0) + dy + (dh / 2.0)) / 2.0
            d.add(Line(x1 - 2, y_mid, x2 + 2, y_mid, strokeColor=theme_colors["secondary"], strokeWidth=1.0))
            d.add(Polygon(points=[x2 + 2, y_mid, x2 + 6, y_mid + 3, x2 + 6, y_mid - 3], fillColor=theme_colors["secondary"], strokeColor=theme_colors["secondary"]))
            if lbl:
                w_lbl = stringWidth(lbl, "Helvetica", 8.0)
                d.add(String(((x1 + x2) - w_lbl) / 2.0, y_mid + 3, lbl, fontName="Helvetica", fontSize=8.0, fillColor=theme_colors["text_muted"]))

    return d

def create_timeline_diagram_vector(data: Dict[str, Any], theme_colors: Dict[str, colors.Color], width: float = 515) -> Drawing:
    """
    Renders a mathematical timeline diagram derived from Python estimate:
    - Time axis to scale
    - Ticks every 4 weeks ("Start", "Wk 4"...)
    - Phases = rounded bars labelled "Wk a to b" (or "Wk n" if one week)
    - Milestones = diamonds labelled "End of wk n"
    - ONLY the go-live milestone uses the accent colour
    - Row names at left, widths measured using stringWidth
    """
    phases = data.get("phases", [])
    milestones = data.get("milestones", [])
    total_weeks = max(4.0, float(data.get("total_weeks", 12.0)))

    all_names = [p.get("name", "") for p in phases] + [m.get("name", "") for m in milestones]
    max_label_w = max([stringWidth(n, "Helvetica", 8.5) for n in all_names] or [100.0])
    label_w = min(150.0, max(115.0, max_label_w + 12.0))

    axis_x = label_w
    axis_w = width - axis_x - 15.0
    scale = axis_w / total_weeks

    num_rows = len(phases) + len(milestones)
    row_height = 24.0
    time_header_height = 25.0
    total_h = num_rows * row_height + time_header_height + 15.0
    d = Drawing(width, total_h)

    ticks = [0]
    curr = 4
    while curr <= int(total_weeks):
        ticks.append(curr)
        curr += 4
    if ticks[-1] < total_weeks and (total_weeks - ticks[-1]) >= 1.5:
        ticks.append(round(total_weeks, 1))

    for w_tick in ticks:
        tx = axis_x + (w_tick * scale)
        t_label = "Start" if w_tick == 0 else f"Wk {int(w_tick) if isinstance(w_tick, int) or w_tick.is_integer() else w_tick}"
        w_txt = stringWidth(t_label, "Helvetica-Bold", 8.0)
        d.add(String(tx - (w_txt / 2.0), total_h - 14, t_label, fontName="Helvetica-Bold", fontSize=8.0, fillColor=theme_colors["text_muted"]))
        d.add(Line(tx, total_h - 20, tx, 8, strokeColor=theme_colors["border"], strokeWidth=0.5))

    for i, p in enumerate(phases):
        ry = total_h - time_header_height - ((i + 1) * row_height)
        p_name = p.get("name", f"Phase {i+1}")
        d.add(String(5, ry + 4, p_name, fontName="Helvetica", fontSize=8.5, fillColor=theme_colors["text_dark"]))

        s_wk = float(p.get("start_week", 0.0))
        e_wk = float(p.get("end_week", s_wk + 1.0))
        bx = axis_x + (s_wk * scale)
        bw = max(24.0, (e_wk - s_wk) * scale)

        d.add(Rect(bx, ry, bw, 16, rx=4, ry=4, fillColor=theme_colors["light_bg"], strokeColor=theme_colors["primary"], strokeWidth=1.0))
        bar_label = f"Wk {s_wk:.0f} to {e_wk:.0f}" if (e_wk - s_wk) > 1.0 else (f"Wk {s_wk:.0f}" if s_wk == e_wk else f"Wk {s_wk:.0f}-{e_wk:.0f}")
        d.add(String(bx + 4, ry + 4, bar_label, fontName="Helvetica-Bold", fontSize=8.0, fillColor=theme_colors["primary"]))

    for j, m in enumerate(milestones):
        row_idx = len(phases) + j
        ry = total_h - time_header_height - ((row_idx + 1) * row_height)
        m_name = m.get("name", f"Milestone {j+1}")
        d.add(String(5, ry + 4, m_name, fontName="Helvetica", fontSize=8.5, fillColor=theme_colors["text_dark"]))

        m_wk = float(m.get("week", 1.0))
        mx = axis_x + (m_wk * scale)
        is_go_live = bool(m.get("is_go_live"))

        m_col = theme_colors["accent"] if is_go_live else theme_colors["primary"]
        d.add(Polygon(points=[mx, ry + 12, mx + 5, ry + 7, mx, ry + 2, mx - 5, ry + 7], fillColor=m_col, strokeColor=m_col))
        d_lbl = f"End of wk {m_wk:.0f}"
        d.add(String(mx + 8, ry + 4, d_lbl, fontName="Helvetica-Bold", fontSize=8.0, fillColor=m_col))

    return d

def sanitize_table_cell_text(text: Any) -> str:
    """
    Sanitizes table cell text for clean wrapping:
    - Inserts zero-width break opportunity after '/' or '_' in unbroken alphanumeric sequences
      (e.g., 'Architecture/Engineering' -> 'Architecture/\u200bEngineering') so long technical
      terms break naturally at slashes without splitting words awkwardly in the middle.
    - Preserves currency values and units intact.
    """
    if text is None:
        return ""
    s = str(text)
    # Allow break after slash in unbroken compound words like 'Client/Vendor' or 'L/M/H'
    s = re.sub(r'([A-Za-z0-9])\/([A-Za-z0-9])', lambda m: f"{m.group(1)}/\u200b{m.group(2)}", s)
    # Allow break after underscore in unbroken variable names like 'api_gateway'
    s = re.sub(r'([A-Za-z0-9])\_([A-Za-z0-9])', lambda m: f"{m.group(1)}_\u200b{m.group(2)}", s)
    return s


def is_numeric_column(header: str, rows: List[List[Any]], c_idx: int) -> bool:
    """Detects whether a table column is primarily numeric, currency, rate, or percentage."""
    vals = [str(r[c_idx]).strip() for r in rows if c_idx < len(r) and str(r[c_idx]).strip()]
    h_lower = str(header or "").lower()
    if not vals:
        return any(kw in h_lower for kw in ["cost", "rate", "price", "%", "fee", "budget", "amount", "total", "allocation"])

    num_matches = 0
    for v in vals:
        clean = v.replace("$", "").replace("£", "").replace("€", "").replace("%", "").replace(",", "").strip()
        clean = re.sub(r'\s*(?:days|hrs|weeks|d|h|hr|/d)\b', '', clean, flags=re.I)
        clean = re.sub(r'[\s\/]+', '', clean)
        try:
            float(clean)
            num_matches += 1
        except ValueError:
            pass

    if (num_matches / len(vals)) >= 0.5:
        return True
    return any(kw in h_lower for kw in ["cost", "rate", "price", "(%)", "( $ )", "($)", "(£)", "(€)", "fee ($)"])


def compute_dynamic_col_widths(headers: List[str], rows: List[List[Any]], total_width: float) -> List[float]:
    """
    Computes content-aware proportional column widths:
    - Guarantees minimum width based on the longest unbroken word in each column + padding so words never split mid-word.
    - Identifies short metric/code/status columns and keeps them compact.
    - Prioritizes descriptive narrative columns (scope, mitigation, deliverables, specifications) with extra width.
    - Fits exactly within total_width with zero overflow.
    """
    num_cols = max(1, len(headers) if headers else (len(rows[0]) if rows else 1))
    if num_cols == 1:
        return [total_width]

    # Baseline font size and horizontal padding based on column count
    font_size = 8.0 if num_cols >= 6 else (8.5 if num_cols >= 4 else 9.0)
    font_name = "Helvetica-Bold"
    pad_h = 9.0 if num_cols >= 6 else 10.0

    min_widths = []
    content_weights = []

    for c_idx in range(num_cols):
        h_str = str(headers[c_idx]) if c_idx < len(headers) else ""
        cell_strs = [str(r[c_idx]) for r in rows if c_idx < len(r)]

        # Collect tokens to measure the longest unbroken word
        all_tokens = []
        for text in [h_str] + cell_strs:
            tokens = re.findall(r'[^\s]+', str(text))
            for t in tokens:
                sub_toks = re.split(r'[\/]+', t)
                all_tokens.extend(sub_toks)

        # Longest word pixel width with stringWidth
        longest_word_w = 20.0
        if all_tokens:
            try:
                longest_word_w = max(stringWidth(t, font_name, font_size) for t in all_tokens if t)
            except Exception:
                longest_word_len = max((len(t) for t in all_tokens if t), default=5)
                longest_word_w = longest_word_len * (font_size * 0.6)

        # Minimum required width so words never break or get clipped
        required_min = longest_word_w + pad_h + 4.0

        # Character length statistics
        cell_lens = [len(s) for s in cell_strs]
        max_c = max(cell_lens, default=5)
        avg_c = (sum(cell_lens) / len(cell_lens)) if cell_lens else 5
        h_len = len(h_str)
        h_lower = h_str.lower()

        # Classify column role
        is_short_metric = (
            any(kw in h_lower for kw in ["id", "gate", "%", "days", "weeks", "rate", "cost", "status", "role", "phase", "scenario", "allocation", "target", "timing", "duration", "impact", "tier"])
            and max_c < 30
        )

        if is_short_metric:
            col_weight = max(required_min, max(h_len * 3.5, max_c * 3.2) + pad_h)
        else:
            base = max(required_min, (h_len * 2.5) + (avg_c * 4.0))
            if max_c > 40:
                base *= 1.8
            elif max_c > 20:
                base *= 1.3
            col_weight = base

        min_widths.append(required_min)
        content_weights.append(col_weight)

    total_min = sum(min_widths)
    if total_min >= total_width:
        # Scale min_widths proportionally to fit exactly within total_width
        scale = total_width / total_min
        widths = [round(w * scale, 1) for w in min_widths]
    else:
        remaining_w = total_width - total_min
        extra_weights = [max(0.1, content_weights[i] - min_widths[i]) for i in range(num_cols)]
        tot_extra = sum(extra_weights)
        widths = [round(min_widths[i] + (extra_weights[i] / tot_extra) * remaining_w, 1) for i in range(num_cols)]

    diff = round(total_width - sum(widths), 1)
    widths[-1] = round(widths[-1] + diff, 1)
    return widths

def render_block(
    block: Dict[str, Any],
    styles: Dict[str, ParagraphStyle],
    theme_colors: Dict[str, colors.Color],
    content_width: float = 515
) -> List[Any]:

    """Renders a single block from the supported block types into ReportLab flowables."""
    b_type = block.get("type", "paragraph")
    flowables = []

    if b_type == "paragraph":
        txt = format_markdown_for_pdf(block.get("text") or block.get("content", ""))
        flowables.append(Paragraph(txt, styles["Normal"]))
        flowables.append(Spacer(1, 4))

    elif b_type == "subheading":
        txt = format_markdown_for_pdf(block.get("text") or block.get("content", ""))
        p = Paragraph(txt, styles["Subheading"])
        flowables.append(p)
        flowables.append(Spacer(1, 4))

    elif b_type == "stage_block":
        purpose = str(block.get("purpose", ""))
        if purpose:
            flowables.append(Paragraph(f"<b>Purpose:</b> &nbsp; {format_markdown_for_pdf(purpose)}", styles["Normal"]))
            flowables.append(Spacer(1, 3))

        flowables.append(Paragraph("<b>Key responsibilities:</b>", styles["Normal"]))
        flowables.append(Spacer(1, 2))
        responsibilities = block.get("responsibilities", [])
        for item in responsibilities:
            if isinstance(item, dict):
                flowables.append(Paragraph(f"• &nbsp; {format_markdown_for_pdf(item.get('text', ''))}", styles["BulletItem"]))
                for sub in item.get("sub_items", []):
                    flowables.append(Paragraph(f"&nbsp; &nbsp; ○ &nbsp; {format_markdown_for_pdf(sub)}", styles.get("NestedBulletItem", styles["BulletItem"])))
            else:
                flowables.append(Paragraph(f"• &nbsp; {format_markdown_for_pdf(item)}", styles["BulletItem"]))
        flowables.append(Spacer(1, 3))

        biz_val = block.get("business_value", [])
        if biz_val:
            flowables.append(Paragraph("<b>Business value:</b>", styles["Normal"]))
            flowables.append(Spacer(1, 2))
            for val in biz_val:
                flowables.append(Paragraph(f"• &nbsp; {format_markdown_for_pdf(val)}", styles["BulletItem"]))
        flowables.append(Spacer(1, 6))

    elif b_type == "labelled_bullets":
        label = str(block.get("label", ""))
        if label:
            flowables.append(Paragraph(f"<b>{format_markdown_for_pdf(label)}</b>", styles["Normal"]))
            flowables.append(Spacer(1, 3))
        items = block.get("items", [])
        for itm in items:
            if isinstance(itm, dict):
                flowables.append(Paragraph(f"• &nbsp; {format_markdown_for_pdf(itm.get('text', ''))}", styles["BulletItem"]))
                for sub in itm.get("sub_items", []):
                    flowables.append(Paragraph(f"&nbsp; &nbsp; ○ &nbsp; {format_markdown_for_pdf(sub)}", styles.get("NestedBulletItem", styles["BulletItem"])))
            else:
                flowables.append(Paragraph(f"• &nbsp; {format_markdown_for_pdf(itm)}", styles["BulletItem"]))
        flowables.append(Spacer(1, 6))

    elif b_type == "bullet_list":
        items = block.get("items", [])
        for itm in items:
            if isinstance(itm, dict):
                flowables.append(Paragraph(f"• &nbsp; {format_markdown_for_pdf(itm.get('text', ''))}", styles["BulletItem"]))
                for sub in itm.get("sub_items", []):
                    flowables.append(Paragraph(f"&nbsp; &nbsp; ○ &nbsp; {format_markdown_for_pdf(sub)}", styles.get("NestedBulletItem", styles["BulletItem"])))
            else:
                flowables.append(Paragraph(f"• &nbsp; {format_markdown_for_pdf(itm)}", styles["BulletItem"]))
        flowables.append(Spacer(1, 6))

    elif b_type == "check_list":
        items = block.get("items", [])
        for itm in items:
            if isinstance(itm, dict):
                checked = itm.get("checked", True)
                txt = format_markdown_for_pdf(itm.get("text", ""))
            else:
                checked = True
                txt = format_markdown_for_pdf(itm)
            icon = "✓" if checked else "○"
            flowables.append(Paragraph(f"<b>[{icon}]</b> &nbsp; {txt}", styles["CheckItem"]))
        flowables.append(Spacer(1, 6))

    elif b_type == "callout":
        title = format_markdown_for_pdf(block.get("title", ""))
        txt = format_markdown_for_pdf(block.get("text", ""))

        content = []
        if title:
            content.append(Paragraph(f"<b>{title}</b>", styles["CalloutTitle"]))
            content.append(Spacer(1, 3))
        content.append(Paragraph(txt, styles["CalloutText"]))

        t = Table([[content]], colWidths=[content_width])
        t.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,-1), theme_colors["tint"]),
            ('LINELEFT', (0,0), (0,-1), 3.0, theme_colors["accent"]),
            ('TOPPADDING', (0,0), (-1,-1), 8),
            ('BOTTOMPADDING', (0,0), (-1,-1), 8),
            ('LEFTPADDING', (0,0), (-1,-1), 12),
            ('RIGHTPADDING', (0,0), (-1,-1), 12),
        ]))
        flowables.append(t)
        flowables.append(Spacer(1, 8))

    elif b_type == "table":
        headers = [format_markdown_for_pdf(h) for h in block.get("headers", [])]
        rows = block.get("rows", [])
        if headers or rows:
            num_cols = max(1, len(headers) if headers else (len(rows[0]) if rows else 1))
            col_widths = compute_dynamic_col_widths(headers, rows, content_width)

            # Balanced cell padding and compact font sizing based on column density
            pad_v = 6.0 if num_cols <= 3 else (5.0 if num_cols <= 5 else 4.5)
            pad_h = 6.0 if num_cols <= 3 else (5.0 if num_cols <= 5 else 4.5)
            is_compact = num_cols >= 6

            # Detect numeric / currency columns for right-alignment
            col_is_num = [is_numeric_column(headers[c] if c < len(headers) else "", rows, c) for c in range(num_cols)]

            table_data = []
            if headers:
                hdr_cells = []
                for c_idx, h in enumerate(headers[:num_cols]):
                    if is_compact:
                        h_style = styles["TableHeaderCompactRight"] if col_is_num[c_idx] else styles["TableHeaderCompact"]
                    else:
                        h_style = styles["TableHeaderRight"] if col_is_num[c_idx] else styles["TableHeader"]
                    h_clean = sanitize_table_cell_text(h)
                    hdr_cells.append(Paragraph(f"<b>{h_clean}</b>", h_style))
                table_data.append(hdr_cells)

            for r in rows:
                is_total_row = any("total" in str(c).lower() for c in r)
                row_cells = []
                for c_idx, c in enumerate(r[:num_cols]):
                    c_formatted = format_markdown_for_pdf(c)
                    c_clean = sanitize_table_cell_text(c_formatted)
                    is_num = col_is_num[c_idx] if c_idx < len(col_is_num) else False

                    if is_total_row:
                        if is_compact:
                            c_style = styles["TableTotalCellCompactRight"] if is_num else styles["TableTotalCellCompact"]
                        else:
                            c_style = styles["TableTotalCellRight"] if is_num else styles["TableTotalCell"]
                        row_cells.append(Paragraph(f"<b>{c_clean}</b>", c_style))
                    else:
                        if is_compact:
                            c_style = styles["TableCellCompactRight"] if is_num else styles["TableCellCompact"]
                        else:
                            c_style = styles["TableCellRight"] if is_num else styles["TableCell"]
                        row_cells.append(Paragraph(c_clean, c_style))
                table_data.append(row_cells)

            t = Table(table_data, colWidths=col_widths, repeatRows=1)

            t_cmds = [
                ('BACKGROUND', (0,0), (-1,0), theme_colors.get("tint", theme_colors["light_bg"])),
                ('LINEBELOW', (0,0), (-1,0), 1.0, theme_colors["primary"]),
                ('GRID', (0,0), (-1,-1), 0.5, theme_colors["border"]),
                ('TOPPADDING', (0,0), (-1,-1), pad_v),
                ('BOTTOMPADDING', (0,0), (-1,-1), pad_v),
                ('LEFTPADDING', (0,0), (-1,-1), pad_h),
                ('RIGHTPADDING', (0,0), (-1,-1), pad_h),
                ('VALIGN', (0,0), (-1,-1), 'TOP'),
            ]

            # Right align numeric columns
            for c_idx, is_num in enumerate(col_is_num):
                if is_num:
                    t_cmds.append(('ALIGN', (c_idx, 0), (c_idx, -1), 'RIGHT'))

            start_row = 1 if headers else 0
            for idx, r in enumerate(rows):
                if any("total" in str(c).lower() for c in r):
                    t_cmds.append(('BACKGROUND', (0, start_row + idx), (-1, start_row + idx), theme_colors["tint"]))
                    t_cmds.append(('LINEABOVE', (0, start_row + idx), (-1, start_row + idx), 1.0, theme_colors["primary"]))
                for c_idx, c in enumerate(r):
                    if any(marker in str(c) for marker in ["[Unverified Estimate]", "to be confirmed"]):
                        t_cmds.append(('BACKGROUND', (c_idx, start_row + idx), (c_idx, start_row + idx), colors.HexColor('#FFD000')))
            t.setStyle(TableStyle(t_cmds))
            flowables.append(t)
            flowables.append(Spacer(1, 8))

    elif b_type == "card_grid":
        raw_cards = block.get("cards", [])
        cards = []
        for c in raw_cards:
            if isinstance(c, dict):
                cards.append({
                    "title": str(c.get("title", "")),
                    "description": str(c.get("description", "")),
                    "badge": str(c.get("badge", "")) if c.get("badge") else ""
                })
            elif isinstance(c, (list, tuple)):
                cards.append({
                    "title": str(c[0]) if len(c) > 0 else "",
                    "description": str(c[1]) if len(c) > 1 else "",
                    "badge": str(c[2]) if len(c) > 2 else ""
                })
            elif isinstance(c, str):
                cards.append({
                    "title": c,
                    "description": "",
                    "badge": ""
                })

        if cards:
            if len(cards) > 3:
                # Plain table fallback for more than 3 cards
                t_data = [[
                    Paragraph("<b>Item / Capability</b>", styles["TableHeader"]),
                    Paragraph("<b>Description</b>", styles["TableHeader"])
                ]]
                for c in cards:
                    title = escape_xml(c["title"])
                    desc = escape_xml(c["description"])
                    badge = escape_xml(c["badge"])
                    item_str = f"<b>{title}</b>"
                    if badge:
                        item_str += f" <font color='{theme_colors['accent'].hexval()}'><i>[{badge}]</i></font>"
                    t_data.append([
                        Paragraph(item_str, styles["TableCell"]),
                        Paragraph(desc, styles["TableCell"])
                    ])
                t = Table(t_data, colWidths=[content_width * 0.35, content_width * 0.65], repeatRows=1)
                t.setStyle(TableStyle([
                    ('BACKGROUND', (0,0), (-1,0), theme_colors["light_bg"]),
                    ('GRID', (0,0), (-1,-1), 0.5, theme_colors["border"]),
                    ('TOPPADDING', (0,0), (-1,-1), 6),
                    ('BOTTOMPADDING', (0,0), (-1,-1), 6),
                    ('LEFTPADDING', (0,0), (-1,-1), 6),
                    ('RIGHTPADDING', (0,0), (-1,-1), 6),
                    ('VALIGN', (0,0), (-1,-1), 'TOP'),
                ]))
                flowables.append(t)
            else:
                # Plain two-column or simple table (not boxed cards)
                t_data = []
                for i in range(0, len(cards), 2):
                    row_cells = []
                    for c in cards[i:i+2]:
                        title = escape_xml(c["title"])
                        desc = escape_xml(c["description"])
                        badge = escape_xml(c["badge"])
                        cell_content = [Paragraph(f"<b>{title}</b>", styles["TableCell"])]
                        if badge:
                            cell_content.append(Paragraph(f"<font color='{theme_colors['accent'].hexval()}'><i>[{badge}]</i></font>", styles["TableCell"]))
                        cell_content.append(Spacer(1, 2))
                        cell_content.append(Paragraph(desc, styles["TableCell"]))
                        row_cells.append(cell_content)
                    if len(row_cells) == 1:
                        row_cells.append("")
                    t_data.append(row_cells)
                t = Table(t_data, colWidths=[content_width/2, content_width/2])
                t.setStyle(TableStyle([
                    ('GRID', (0,0), (-1,-1), 0.5, theme_colors["border"]),
                    ('TOPPADDING', (0,0), (-1,-1), 6),
                    ('BOTTOMPADDING', (0,0), (-1,-1), 6),
                    ('LEFTPADDING', (0,0), (-1,-1), 6),
                    ('RIGHTPADDING', (0,0), (-1,-1), 6),
                    ('VALIGN', (0,0), (-1,-1), 'TOP'),
                ]))
                flowables.append(t)
            flowables.append(Spacer(1, 8))

    elif b_type == "risk_row":
        raw_risks = block.get("risks", [])
        risks = []
        for r in raw_risks:
            if isinstance(r, dict):
                risks.append({
                    "risk": str(r.get("risk", "")),
                    "impact": str(r.get("impact", "Medium")),
                    "mitigation": str(r.get("mitigation", ""))
                })
            elif isinstance(r, (list, tuple)):
                risks.append({
                    "risk": str(r[0]) if len(r) > 0 else "",
                    "impact": str(r[1]) if len(r) > 1 else "Medium",
                    "mitigation": str(r[2]) if len(r) > 2 else ""
                })
            elif isinstance(r, str):
                risks.append({
                    "risk": r,
                    "impact": "Medium",
                    "mitigation": ""
                })

        if risks:
            headers = ["Identified Risk", "Impact Level", "Mitigation Strategy"]
            raw_rows = []
            for r in risks:
                raw_rows.append([r["risk"], str(r["impact"]).upper(), r["mitigation"]])
            col_widths = compute_dynamic_col_widths(headers, raw_rows, content_width)

            t_data = [[
                Paragraph("<b>Identified Risk</b>", styles["TableHeader"]),
                Paragraph("<b>Impact Level</b>", styles["TableHeader"]),
                Paragraph("<b>Mitigation Strategy</b>", styles["TableHeader"])
            ]]
            for r in risks:
                desc = sanitize_table_cell_text(escape_xml(r["risk"]))
                impact = str(r["impact"]).upper()
                mit = sanitize_table_cell_text(escape_xml(r["mitigation"]))
                imp_color = "#DC2626" if "HIGH" in impact else "#F59E0B" if "MED" in impact else "#10B981"
                t_data.append([
                    Paragraph(desc, styles["TableCell"]),
                    Paragraph(f"<font color='{imp_color}'><b>{impact}</b></font>", styles["TableCell"]),
                    Paragraph(mit, styles["TableCell"])
                ])
            t = Table(t_data, colWidths=col_widths, repeatRows=1)
            t.setStyle(TableStyle([
                ('BACKGROUND', (0,0), (-1,0), theme_colors.get("tint", theme_colors["light_bg"])),
                ('LINEBELOW', (0,0), (-1,0), 1.0, theme_colors["primary"]),
                ('GRID', (0,0), (-1,-1), 0.5, theme_colors["border"]),
                ('TOPPADDING', (0,0), (-1,-1), 5),
                ('BOTTOMPADDING', (0,0), (-1,-1), 5),
                ('LEFTPADDING', (0,0), (-1,-1), 5),
                ('RIGHTPADDING', (0,0), (-1,-1), 5),
                ('VALIGN', (0,0), (-1,-1), 'TOP'),
            ]))
            flowables.append(t)
            flowables.append(Spacer(1, 8))

    elif b_type == "flow_diagram":
        title = escape_xml(block.get("title", ""))
        steps = block.get("steps", [])
        if title:
            flowables.append(Paragraph(f"<b>{title}</b>", styles["Subheading"]))
            flowables.append(Spacer(1, 3))
        if steps:
            flowables.append(create_flow_diagram_vector(steps, theme_colors["primary"], width=content_width))
            flowables.append(Spacer(1, 8))

    elif b_type == "architecture_diagram":
        title = escape_xml(block.get("title", ""))
        if title:
            flowables.append(Paragraph(f"<b>{title}</b>", styles["Subheading"]))
            flowables.append(Spacer(1, 4))
        d = create_architecture_diagram_vector(block, theme_colors, width=content_width)
        flowables.append(d)
        flowables.append(Spacer(1, 8))

    elif b_type == "timeline_diagram":
        t_data = block
        if not block.get("phases") and not block.get("milestones"):
            t_data = build_timeline_diagram_data(total_weeks=block.get("total_weeks"))
        title = escape_xml(t_data.get("title", block.get("title", "")))
        if title:
            flowables.append(Paragraph(f"<b>{title}</b>", styles["Subheading"]))
            flowables.append(Spacer(1, 4))
        d = create_timeline_diagram_vector(t_data, theme_colors, width=content_width)
        flowables.append(d)
        flowables.append(Spacer(1, 8))

    elif b_type == "phase_card":
        phases = block.get("phases", [])
        if phases:
            headers = ["Phase & Duration", "Core Focus & Deliverables"]
            raw_rows = []
            for p in phases:
                p_name = escape_xml(p.get("phase", ""))
                dur = escape_xml(p.get("duration", ""))
                phase_title = f"{p_name} ({dur})" if dur else p_name
                focus = escape_xml(p.get("focus", ""))
                delivs = p.get("deliverables", [])
                focus_desc = f"Focus: {focus}"
                if delivs:
                    focus_desc += " Deliverables: " + " • ".join([escape_xml(d) for d in delivs])
                raw_rows.append([phase_title, focus_desc])

            col_widths = compute_dynamic_col_widths(headers, raw_rows, content_width)

            t_data = [[
                Paragraph("<b>Phase & Duration</b>", styles["TableHeader"]),
                Paragraph("<b>Core Focus & Deliverables</b>", styles["TableHeader"])
            ]]
            for p in phases:
                p_name = escape_xml(p.get("phase", ""))
                dur = escape_xml(p.get("duration", ""))
                focus = escape_xml(p.get("focus", ""))
                delivs = p.get("deliverables", [])
                phase_title = f"<b>{sanitize_table_cell_text(p_name)}</b>"
                if dur:
                    phase_title += f"<br/><font color='{theme_colors['text_muted'].hexval()}'>({sanitize_table_cell_text(dur)})</font>"
                focus_desc = f"<b>Focus:</b> {sanitize_table_cell_text(focus)}"
                if delivs:
                    clean_delivs = [sanitize_table_cell_text(escape_xml(d)) for d in delivs]
                    focus_desc += "<br/><b>Deliverables:</b> " + " • ".join(clean_delivs)
                t_data.append([
                    Paragraph(phase_title, styles["TableCell"]),
                    Paragraph(focus_desc, styles["TableCell"])
                ])
            t = Table(t_data, colWidths=col_widths, repeatRows=1)
            t.setStyle(TableStyle([
                ('BACKGROUND', (0,0), (-1,0), theme_colors.get("tint", theme_colors["light_bg"])),
                ('LINEBELOW', (0,0), (-1,0), 1.0, theme_colors["primary"]),
                ('GRID', (0,0), (-1,-1), 0.5, theme_colors["border"]),
                ('TOPPADDING', (0,0), (-1,-1), 5),
                ('BOTTOMPADDING', (0,0), (-1,-1), 5),
                ('LEFTPADDING', (0,0), (-1,-1), 5),
                ('RIGHTPADDING', (0,0), (-1,-1), 5),
                ('VALIGN', (0,0), (-1,-1), 'TOP'),
            ]))
            flowables.append(t)
            flowables.append(Spacer(1, 8))

    elif b_type == "milestone_card":
        milestones = block.get("milestones", [])
        if milestones:
            headers = ["Milestone Gate", "Allocation", "Deliverable Trigger"]
            raw_rows = []
            for m in milestones:
                name = escape_xml(m.get("milestone", ""))
                pct = str(m.get("percentage", ""))
                trig = escape_xml(m.get("trigger", m.get("trigger_deliverable", "")))
                raw_rows.append([name, f"{pct}%" if pct else "", trig])

            col_widths = compute_dynamic_col_widths(headers, raw_rows, content_width)

            m_data = [[
                Paragraph("<b>Milestone Gate</b>", styles["TableHeader"]),
                Paragraph("<b>Allocation</b>", styles["TableHeaderRight"]),
                Paragraph("<b>Deliverable Trigger</b>", styles["TableHeader"])
            ]]
            t_cmds = [
                ('BACKGROUND', (0,0), (-1,0), theme_colors.get("tint", theme_colors["light_bg"])),
                ('LINEBELOW', (0,0), (-1,0), 1.0, theme_colors["primary"]),
                ('GRID', (0,0), (-1,-1), 0.5, theme_colors["border"]),
                ('ALIGN', (1,0), (1,-1), 'RIGHT'),
                ('TOPPADDING', (0,0), (-1,-1), 5),
                ('BOTTOMPADDING', (0,0), (-1,-1), 5),
                ('LEFTPADDING', (0,0), (-1,-1), 5),
                ('RIGHTPADDING', (0,0), (-1,-1), 5),
                ('VALIGN', (0,0), (-1,-1), 'TOP'),
            ]
            for idx, m in enumerate(milestones):
                name = sanitize_table_cell_text(escape_xml(m.get("milestone", "")))
                pct = str(m.get("percentage", "")).strip()
                trig = sanitize_table_cell_text(escape_xml(m.get("trigger", m.get("trigger_deliverable", ""))))
                is_total = "total" in name.lower()
                c_style = styles["TableTotalCell"] if is_total else styles["TableCell"]
                c_style_r = styles["TableTotalCellRight"] if is_total else styles["TableCellRight"]
                m_data.append([
                    Paragraph(f"<b>{name}</b>" if is_total else name, c_style),
                    Paragraph(f"<b>{pct}%</b>" if pct else "", c_style_r),
                    Paragraph(trig, c_style)
                ])
                if is_total:
                    t_cmds.append(('BACKGROUND', (0, idx + 1), (-1, idx + 1), theme_colors["tint"]))
                    t_cmds.append(('LINEABOVE', (0, idx + 1), (-1, idx + 1), 1.0, theme_colors["primary"]))
            t = Table(m_data, colWidths=col_widths, repeatRows=1)
            t.setStyle(TableStyle(t_cmds))
            flowables.append(t)
            flowables.append(Spacer(1, 8))

    elif b_type == "kv_pairs":
        items = block.get("items", [])
        if items:
            headers = ["Parameter / Metric", "Specification & Details"]
            raw_rows = [[escape_xml(itm.get("key", "")), escape_xml(itm.get("value", ""))] for itm in items]
            col_widths = compute_dynamic_col_widths(headers, raw_rows, content_width)

            kv_data = []
            for itm in items:
                k = sanitize_table_cell_text(escape_xml(itm.get("key", "")))
                v = sanitize_table_cell_text(escape_xml(itm.get("value", "")))
                kv_data.append([
                    Paragraph(f"<b>{k}</b>", styles["TableCell"]),
                    Paragraph(v, styles["TableCell"])
                ])
            t = Table(kv_data, colWidths=col_widths)
            t.setStyle(TableStyle([
                ('GRID', (0,0), (-1,-1), 0.5, theme_colors["border"]),
                ('BACKGROUND', (0,0), (0,-1), theme_colors["light_bg"]),
                ('TOPPADDING', (0,0), (-1,-1), 5),
                ('BOTTOMPADDING', (0,0), (-1,-1), 5),
                ('LEFTPADDING', (0,0), (-1,-1), 5),
                ('RIGHTPADDING', (0,0), (-1,-1), 5),
                ('VALIGN', (0,0), (-1,-1), 'TOP'),
            ]))
            flowables.append(t)
            flowables.append(Spacer(1, 8))

    elif b_type == "assumptions_box":
        title = escape_xml(block.get("title", "Commercial & Technical Assumptions"))
        items = block.get("items", [])
        content = [Paragraph(f"<b>{title}</b>", styles["CalloutTitle"]), Spacer(1, 3)]
        for itm in items:
            content.append(Paragraph(f"• {escape_xml(itm)}", styles["BulletItem"]))
        t = Table([[content]], colWidths=[content_width])
        t.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,-1), theme_colors["light_bg"]),
            ('BOX', (0,0), (-1,-1), 0.5, theme_colors["border"]),
            ('TOPPADDING', (0,0), (-1,-1), 8),
            ('BOTTOMPADDING', (0,0), (-1,-1), 8),
            ('LEFTPADDING', (0,0), (-1,-1), 10),
            ('RIGHTPADDING', (0,0), (-1,-1), 10),
        ]))
        flowables.append(t)
        flowables.append(Spacer(1, 8))

    elif b_type == "signature_block":
        v_sign = escape_xml(block.get("vendor_signoff", "Authorized Proposer Signatory"))
        c_sign = escape_xml(block.get("client_signoff", "Client Representative Acceptance"))
        status_note = escape_xml(block.get("status_note", "Subject to client formal onboarding and execution."))

        sig_table_data = [
            [Paragraph(f"<b>FOR CLIENT:</b>", styles["TableCell"]), Paragraph(f"<b>FOR VENDOR:</b>", styles["TableCell"])],
            [Paragraph(f"Signature: __________________________<br/>Name: {c_sign}<br/>Date: ______________________________", styles["TableCell"]),
             Paragraph(f"Signature: __________________________<br/>Name: {v_sign}<br/>Date: ______________________________", styles["TableCell"])],
        ]
        t = Table(sig_table_data, colWidths=[content_width/2, content_width/2])
        t.setStyle(TableStyle([
            ('BOX', (0,0), (-1,-1), 0.5, theme_colors["border"]),
            ('LINEBEFORE', (1,0), (1,-1), 0.5, theme_colors["border"]),
            ('TOPPADDING', (0,0), (-1,-1), 8),
            ('BOTTOMPADDING', (0,0), (-1,-1), 8),
            ('LEFTPADDING', (0,0), (-1,-1), 6),
            ('RIGHTPADDING', (0,0), (-1,-1), 6),
        ]))
        flowables.append(t)
        flowables.append(Spacer(1, 4))
        flowables.append(Paragraph(f"<i>Status Notice: {status_note}</i>", styles["Footnote"]))
        flowables.append(Spacer(1, 8))

    elif b_type == "glossary":
        terms = block.get("terms", [])
        if terms:
            headers = ["Defined Term", "Definition & Context"]
            raw_rows = [[escape_xml(tm.get("term", "")), escape_xml(tm.get("definition", ""))] for tm in terms]
            col_widths = compute_dynamic_col_widths(headers, raw_rows, content_width)

            g_data = [[Paragraph("<b>Defined Term</b>", styles["TableHeader"]), Paragraph("<b>Definition & Context</b>", styles["TableHeader"])]]
            for tm in terms:
                k = sanitize_table_cell_text(escape_xml(tm.get("term", "")))
                v = sanitize_table_cell_text(escape_xml(tm.get("definition", "")))
                g_data.append([Paragraph(f"<b>{k}</b>", styles["TableCell"]), Paragraph(v, styles["TableCell"])])
            t = Table(g_data, colWidths=col_widths, repeatRows=1)
            t.setStyle(TableStyle([
                ('BACKGROUND', (0,0), (-1,0), theme_colors.get("tint", theme_colors["light_bg"])),
                ('LINEBELOW', (0,0), (-1,0), 1.0, theme_colors["primary"]),
                ('GRID', (0,0), (-1,-1), 0.5, theme_colors["border"]),
                ('TOPPADDING', (0,0), (-1,-1), 5),
                ('BOTTOMPADDING', (0,0), (-1,-1), 5),
                ('LEFTPADDING', (0,0), (-1,-1), 5),
                ('RIGHTPADDING', (0,0), (-1,-1), 5),
                ('VALIGN', (0,0), (-1,-1), 'TOP'),
            ]))
            flowables.append(t)
            flowables.append(Spacer(1, 8))

    return flowables

def build_pdf_story(
    metadata: Dict[str, Any],
    theme_colors: Dict[str, colors.Color],
    styles: Dict[str, ParagraphStyle],
    show_toc: bool = False,
    toc_page_map: Optional[Dict[str, int]] = None,
    section_page_recorder: Optional[Dict[str, int]] = None,
    proposal_style: str = "voltra",
    content_width: float = 468.0,
    logo_path: Optional[str] = None
) -> List[Any]:
    story = []
    style_choice = str(proposal_style or metadata.get("proposal_style", "voltra")).lower().strip()
    format_cfg = get_format_config(style_choice)

    title = str(
        metadata.get("proposal_title")
        or metadata.get("title")
        or "Technical & Commercial Proposal"
    )
    subtitle = str(
        metadata.get("subtitle")
        or "AI-Powered Automation & Systems Architecture"
    )
    client = str(metadata.get("client_name") or metadata.get("client") or "[Client]")
    industry = str(
        metadata.get("industry")
        or metadata.get("client_industry")
        or "[To be verified]"
    )
    vendor = str(metadata.get("vendor_name") or metadata.get("vendor") or "[Our Company]")
    version = str(metadata.get("version") or "1.0")
    valid_for = str(metadata.get("valid_for") or "30 Days")
    date_str = str(metadata.get("date") or metadata.get("today_date") or "")
    status_str = str(metadata.get("status") or "Draft for Client Review")
    prop_id = str(metadata.get("proposal_id") or "PROP-2026-001")

    # Resolve logo path from direct parameter, metadata dictionary, or local asset discovery
    effective_logo_path = logo_path or metadata.get("logo_path")
    if not effective_logo_path:
        for cand in ["logo.png", "logo.jpg", "logo.jpeg", "assets/logo.png", os.path.join(os.path.dirname(__file__), "assets", "logo.png")]:
            if os.path.exists(cand):
                effective_logo_path = cand
                break

    # =========================================================================
    # 1. COVER PAGE (Page 1) - Formatted according to selected template
    # =========================================================================
    format_id = format_cfg.id
    
    if format_id == "formal_report":
        # Voltra Formal Layout
        if effective_logo_path and os.path.exists(effective_logo_path):
            story.append(Image(effective_logo_path, width=2.2 * inch, height=0.9 * inch, kind='proportional'))
            story.append(Spacer(1, 30))
        else:
            story.append(Spacer(1, 75))

        story.append(Paragraph(format_markdown_for_pdf(title), styles["CoverTitleVoltra"]))
        story.append(Spacer(1, 8))
        story.append(Paragraph(format_markdown_for_pdf(subtitle), styles["CoverSubtitleVoltra"]))
        story.append(Spacer(1, 55))

        meta_rows_voltra = [
            ("Client:", client),
            ("Industry:", industry),
            ("Prepared by:", vendor),
            ("Date:", date_str if date_str else "Current")
        ]
        for lbl, v in meta_rows_voltra:
            story.append(Paragraph(f"<b>{lbl}</b> &nbsp; {escape_xml(v)}", styles["Normal"]))
            story.append(Spacer(1, 4))
        story.append(PageBreak())

    elif format_id == "simple_clean":
        # Simple and Clean Layout: airy whitespace, subtle lines
        if effective_logo_path and os.path.exists(effective_logo_path):
            story.append(Image(effective_logo_path, width=2.0 * inch, height=0.8 * inch, kind='proportional'))
            story.append(Spacer(1, 35))
        else:
            story.append(Spacer(1, 55))

        story.append(Paragraph(escape_xml(title), styles["CoverTitle"]))
        story.append(Spacer(1, 10))
        story.append(Paragraph(escape_xml(subtitle), styles["CoverSubtitleVoltra"]))
        story.append(Spacer(1, 20))

        # Subtle clean hairline divider
        d_clean_rule = Drawing(content_width, 1)
        d_clean_rule.add(Line(0, 0, content_width, 0, strokeColor=theme_colors["border"], strokeWidth=0.75))
        story.append(d_clean_rule)
        story.append(Spacer(1, 24))

        meta_rows_clean = [
            ("Client Organization", client),
            ("Industry Sector", industry),
            ("Prepared by", vendor),
            ("Date of Issue", date_str if date_str else "Current"),
            ("Document Reference", prop_id),
            ("Proposal Validity", valid_for)
        ]
        clean_tbl_data = []
        for i in range(0, len(meta_rows_clean), 2):
            r1_l, r1_v = meta_rows_clean[i]
            r2_l, r2_v = meta_rows_clean[i+1] if i+1 < len(meta_rows_clean) else ("", "")
            clean_tbl_data.append([
                Paragraph(f"<b>{r1_l}:</b>", styles["TableHeader"]),
                Paragraph(escape_xml(r1_v), styles["TableCell"]),
                Paragraph(f"<b>{r2_l}:</b>" if r2_l else "", styles["TableHeader"]),
                Paragraph(escape_xml(r2_v) if r2_v else "", styles["TableCell"])
            ])
        t_clean = Table(clean_tbl_data, colWidths=[content_width*0.22, content_width*0.28, content_width*0.22, content_width*0.28])
        t_clean.setStyle(TableStyle([
            ('VALIGN', (0,0), (-1,-1), 'TOP'),
            ('TOPPADDING', (0,0), (-1,-1), 6),
            ('BOTTOMPADDING', (0,0), (-1,-1), 6),
            ('LEFTPADDING', (0,0), (-1,-1), 4),
            ('RIGHTPADDING', (0,0), (-1,-1), 4),
        ]))
        story.append(t_clean)
        story.append(PageBreak())

    elif format_id == "modern_business":
        # Modern Business Layout: bold brand styling, pill badge, dynamic card
        if effective_logo_path and os.path.exists(effective_logo_path):
            story.append(Image(effective_logo_path, width=2.2 * inch, height=0.9 * inch, kind='proportional'))
            story.append(Spacer(1, 20))
        else:
            story.append(Spacer(1, 40))

        story.append(Paragraph(f"<font color='{theme_colors['secondary'].hexval()}'><b>STRATEGIC BUSINESS &amp; SYSTEMS PROPOSAL</b></font>", styles["CoverMetaLine"]))
        story.append(Spacer(1, 8))
        story.append(Paragraph(escape_xml(title), styles["CoverTitle"]))
        story.append(Spacer(1, 8))
        story.append(Paragraph(escape_xml(subtitle), styles["CoverSubtitleVoltra"]))
        story.append(Spacer(1, 14))

        # Dynamic accent bar
        d_mod_rule = Drawing(content_width, 3)
        d_mod_rule.add(Line(0, 0, content_width * 0.45, 0, strokeColor=theme_colors["accent"], strokeWidth=2.5))
        story.append(d_mod_rule)
        story.append(Spacer(1, 20))

        exec_pitch = str(metadata.get("executive_pitch") or "")
        if exec_pitch:
            p_content = [
                Paragraph("<b>Executive Engagement Brief</b>", styles["CalloutTitle"]),
                Spacer(1, 3),
                Paragraph(escape_xml(exec_pitch), styles["CalloutText"])
            ]
            t_pitch = Table([[p_content]], colWidths=[content_width])
            t_pitch.setStyle(TableStyle([
                ('BACKGROUND', (0,0), (-1,-1), theme_colors["tint"]),
                ('LINELEFT', (0,0), (0,0), 3.5, theme_colors["secondary"]),
                ('TOPPADDING', (0,0), (-1,-1), 10),
                ('BOTTOMPADDING', (0,0), (-1,-1), 10),
                ('LEFTPADDING', (0,0), (-1,-1), 14),
                ('RIGHTPADDING', (0,0), (-1,-1), 14),
            ]))
            story.append(t_pitch)
            story.append(Spacer(1, 16))

        mod_meta_data = [
            [Paragraph("<b>Target Client</b>", styles["TableHeader"]), Paragraph(escape_xml(client), styles["TableCell"]),
             Paragraph("<b>Engagement Ref</b>", styles["TableHeader"]), Paragraph(escape_xml(prop_id), styles["TableCell"])],
            [Paragraph("<b>Service Provider</b>", styles["TableHeader"]), Paragraph(escape_xml(vendor), styles["TableCell"]),
             Paragraph("<b>Issue Date</b>", styles["TableHeader"]), Paragraph(escape_xml(date_str) if date_str else "Current", styles["TableCell"])],
            [Paragraph("<b>Commercial Terms</b>", styles["TableHeader"]), Paragraph("Milestone-Based Fixed Scope", styles["TableCell"]),
             Paragraph("<b>Validity Period</b>", styles["TableHeader"]), Paragraph(escape_xml(valid_for), styles["TableCell"])],
        ]
        t_mod = Table(mod_meta_data, colWidths=[content_width*0.22, content_width*0.28, content_width*0.22, content_width*0.28])
        t_mod.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,-1), theme_colors["light_bg"]),
            ('GRID', (0,0), (-1,-1), 0.5, theme_colors["border"]),
            ('TOPPADDING', (0,0), (-1,-1), 7),
            ('BOTTOMPADDING', (0,0), (-1,-1), 7),
            ('LEFTPADDING', (0,0), (-1,-1), 8),
            ('RIGHTPADDING', (0,0), (-1,-1), 8),
            ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ]))
        story.append(t_mod)
        story.append(PageBreak())

    elif format_id == "minimalist":
        # Minimalist Layout: stark clean typography, maximum whitespace
        story.append(Spacer(1, 60))
        if effective_logo_path and os.path.exists(effective_logo_path):
            story.append(Image(effective_logo_path, width=1.8 * inch, height=0.75 * inch, kind='proportional'))
            story.append(Spacer(1, 24))

        story.append(Paragraph("<font color='#71717A'>PROJECT PROPOSAL</font>", styles["CoverMetaLine"]))
        story.append(Spacer(1, 10))
        story.append(Paragraph(escape_xml(title), styles["CoverTitle"]))
        story.append(Spacer(1, 8))
        story.append(Paragraph(escape_xml(subtitle), styles["CoverSubtitleVoltra"]))
        story.append(Spacer(1, 30))

        d_min_rule = Drawing(content_width, 1)
        d_min_rule.add(Line(0, 0, content_width, 0, strokeColor=colors.HexColor("#E4E4E7"), strokeWidth=0.75))
        story.append(d_min_rule)
        story.append(Spacer(1, 28))

        min_meta = f"<b>Client:</b> {escape_xml(client)} &nbsp;|&nbsp; <b>Vendor:</b> {escape_xml(vendor)} &nbsp;|&nbsp; <b>Date:</b> {escape_xml(date_str) if date_str else 'Current'} &nbsp;|&nbsp; <b>Ref:</b> {escape_xml(prop_id)}"
        story.append(Paragraph(min_meta, styles["Normal"]))
        story.append(PageBreak())

    elif format_id == "detailed_technical":
        # Detailed Technical Proposal: Engineering dossier style
        if effective_logo_path and os.path.exists(effective_logo_path):
            story.append(Image(effective_logo_path, width=2.2 * inch, height=0.9 * inch, kind='proportional'))
            story.append(Spacer(1, 15))
        else:
            story.append(Spacer(1, 30))

        story.append(Paragraph(f"<font color='{theme_colors['primary'].hexval()}'><b>[ENGINEERING DOSSIER &bull; ARCHITECTURE SPECIFICATION]</b></font>", styles["CoverMetaLine"]))
        story.append(Spacer(1, 6))
        story.append(Paragraph(escape_xml(title), styles["CoverTitle"]))
        story.append(Spacer(1, 6))
        story.append(Paragraph(escape_xml(subtitle), styles["CoverSubtitleVoltra"]))
        story.append(Spacer(1, 12))

        # Technical Dual Rule
        d_tech_rule = Drawing(content_width, 4)
        d_tech_rule.add(Line(0, 3, content_width, 3, strokeColor=theme_colors["primary"], strokeWidth=1.5))
        d_tech_rule.add(Line(0, 0, content_width, 0, strokeColor=theme_colors["accent"], strokeWidth=0.75))
        story.append(d_tech_rule)
        story.append(Spacer(1, 16))

        tech_meta_data = [
            [Paragraph("<b>Target Client</b>", styles["TableHeader"]), Paragraph(escape_xml(client), styles["TableCell"]),
             Paragraph("<b>System Spec ID</b>", styles["TableHeader"]), Paragraph(escape_xml(prop_id), styles["TableCell"])],
            [Paragraph("<b>Engineering Entity</b>", styles["TableHeader"]), Paragraph(escape_xml(vendor), styles["TableCell"]),
             Paragraph("<b>Baseline Version</b>", styles["TableHeader"]), Paragraph(f"v{escape_xml(version)} (Draft)", styles["TableCell"])],
            [Paragraph("<b>Deployment Scope</b>", styles["TableHeader"]), Paragraph(f"{escape_xml(industry)} Cloud Systems", styles["TableCell"]),
             Paragraph("<b>Delivery Window</b>", styles["TableHeader"]), Paragraph(escape_xml(valid_for), styles["TableCell"])],
            [Paragraph("<b>Governance Model</b>", styles["TableHeader"]), Paragraph("Deterministic PERT Gates", styles["TableCell"]),
             Paragraph("<b>QA Classification</b>", styles["TableHeader"]), Paragraph("Verified Automated", styles["TableCell"])]
        ]
        t_tech = Table(tech_meta_data, colWidths=[content_width*0.22, content_width*0.28, content_width*0.22, content_width*0.28])
        t_tech.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (0,-1), theme_colors["tint"]),
            ('BACKGROUND', (2,0), (2,-1), theme_colors["tint"]),
            ('GRID', (0,0), (-1,-1), 0.5, theme_colors["border"]),
            ('TOPPADDING', (0,0), (-1,-1), 5),
            ('BOTTOMPADDING', (0,0), (-1,-1), 5),
            ('LEFTPADDING', (0,0), (-1,-1), 7),
            ('RIGHTPADDING', (0,0), (-1,-1), 7),
            ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ]))
        story.append(t_tech)
        story.append(PageBreak())

    else:
        # Default: Professional Corporate Cover Layout
        if effective_logo_path and os.path.exists(effective_logo_path):
            story.append(Image(effective_logo_path, width=2.2 * inch, height=0.9 * inch, kind='proportional'))
            story.append(Spacer(1, 18))
        else:
            story.append(Spacer(1, 35))

        # Top Executive Brand Rule
        d_corp_top = Drawing(content_width, 3)
        d_corp_top.add(Line(0, 0, content_width, 0, strokeColor=theme_colors["primary"], strokeWidth=2.0))
        story.append(d_corp_top)
        story.append(Spacer(1, 14))

        story.append(Paragraph(escape_xml(title), styles["CoverTitle"]))
        story.append(Spacer(1, 8))
        story.append(Paragraph(escape_xml(subtitle), styles["CoverSubtitleVoltra"]))
        story.append(Spacer(1, 14))

        meta_parts = [f"Prepared for: {escape_xml(client)}", f"Prepared by: {escape_xml(vendor)}"]
        if date_str:
            meta_parts.append(f"Date: {escape_xml(date_str)}")
        meta_parts.extend([f"Version: {escape_xml(version)}", f"Valid for: {escape_xml(valid_for)}"])
        meta_line = " | ".join(meta_parts)
        story.append(Paragraph(f"<i>{meta_line}</i>", styles["CoverMetaLine"]))
        story.append(Spacer(1, 14))

        # Executive Overview Callout Box (if executive_pitch or summary exists)
        exec_pitch = str(metadata.get("executive_pitch") or "")
        if exec_pitch:
            pitch_content = [
                Paragraph("<b>Executive Summary &amp; Engagement Context</b>", styles["CalloutTitle"]),
                Spacer(1, 4),
                Paragraph(escape_xml(exec_pitch), styles["CalloutText"])
            ]
            pitch_tbl = Table([[pitch_content]], colWidths=[content_width])
            pitch_tbl.setStyle(TableStyle([
                ('BACKGROUND', (0,0), (-1,-1), theme_colors["tint"]),
                ('LINELEFT', (0,0), (0,0), 3.0, theme_colors["accent"]),
                ('TOPPADDING', (0,0), (-1,-1), 9),
                ('BOTTOMPADDING', (0,0), (-1,-1), 9),
                ('LEFTPADDING', (0,0), (-1,-1), 12),
                ('RIGHTPADDING', (0,0), (-1,-1), 12),
            ]))
            story.append(pitch_tbl)
            story.append(Spacer(1, 16))

        # Key Engagement Metadata Table
        meta_card_data = [
            [
                Paragraph("<b>Client Organization</b>", styles["TableHeader"]),
                Paragraph(escape_xml(client), styles["TableCell"]),
                Paragraph("<b>Proposal Reference</b>", styles["TableHeader"]),
                Paragraph(escape_xml(prop_id), styles["TableCell"])
            ],
            [
                Paragraph("<b>Proposing Entity</b>", styles["TableHeader"]),
                Paragraph(escape_xml(vendor), styles["TableCell"]),
                Paragraph("<b>Document Version</b>", styles["TableHeader"]),
                Paragraph(f"v{escape_xml(version)}", styles["TableCell"])
            ],
            [
                Paragraph("<b>Effective Date</b>", styles["TableHeader"]),
                Paragraph(escape_xml(date_str) if date_str else "Current", styles["TableCell"]),
                Paragraph("<b>Commercial Validity</b>", styles["TableHeader"]),
                Paragraph(escape_xml(valid_for), styles["TableCell"])
            ],
            [
                Paragraph("<b>Review Status</b>", styles["TableHeader"]),
                Paragraph(escape_xml(status_str), styles["TableCell"]),
                Paragraph("<b>Delivery Model</b>", styles["TableHeader"]),
                Paragraph("Fixed-Price Milestone Gates", styles["TableCell"])
            ]
        ]
        meta_card_table = Table(
            meta_card_data,
            colWidths=[content_width * 0.22, content_width * 0.28, content_width * 0.22, content_width * 0.28]
        )
        meta_card_table.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (0,-1), theme_colors["light_bg"]),
            ('BACKGROUND', (2,0), (2,-1), theme_colors["light_bg"]),
            ('GRID', (0,0), (-1,-1), 0.5, theme_colors["border"]),
            ('TOPPADDING', (0,0), (-1,-1), 6),
            ('BOTTOMPADDING', (0,0), (-1,-1), 6),
            ('LEFTPADDING', (0,0), (-1,-1), 8),
            ('RIGHTPADDING', (0,0), (-1,-1), 8),
            ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ]))
        story.append(meta_card_table)
        story.append(PageBreak())

    # =========================================================================
    # 2. TABLE OF CONTENTS (Page 2)
    # =========================================================================
    sections = metadata.get("sections", [])
    if show_toc and len(sections) > 0:
        story.append(Spacer(1, 15))
        story.append(Paragraph("Table of Contents", styles.get("SectionHeadingVoltra", styles["SectionHeading"])))
        story.append(Spacer(1, 4))
        d_toc_rule = Drawing(content_width, 1)
        d_toc_rule.add(Line(0, 0, content_width, 0, strokeColor=theme_colors["border"], strokeWidth=0.5))
        story.append(d_toc_rule)
        story.append(Spacer(1, 12))

        toc_data = [[
            Paragraph("<b>#</b>", styles["TableHeader"]),
            Paragraph("<b>Proposal Section</b>", styles["TableHeader"]),
            Paragraph("<b>Page</b>", styles["TableHeader"])
        ]]

        for i, s in enumerate(sections):
            raw_title = str(s.get("title", f"Section {i+1}"))
            # Strip redundant section number from title column so it appears only once in the # column
            clean_display_title = re.sub(r'^\s*\d+[\s\.\:\-\)]+\s*', '', raw_title) or raw_title
            s_title = format_markdown_for_pdf(clean_display_title)
            p_num = toc_page_map.get(raw_title, i + 3) if toc_page_map else (i + 3)
            num_str = f"{i+1:02d}"
            toc_data.append([
                Paragraph(f"<b>{num_str}</b>", styles["TableCell"]),
                Paragraph(f"<b>{s_title}</b>", styles["TableCell"]),
                Paragraph(f"<b>{p_num:02d}</b>", styles["TableCell"])
            ])

        toc_table = Table(toc_data, colWidths=[35, content_width - 75, 40], repeatRows=1)
        toc_table.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,0), theme_colors.get("tint", theme_colors["light_bg"])),
            ('GRID', (0,0), (-1,-1), 0.5, theme_colors["border"]),
            ('TOPPADDING', (0,0), (-1,-1), 5),
            ('BOTTOMPADDING', (0,0), (-1,-1), 5),
            ('LEFTPADDING', (0,0), (-1,-1), 8),
            ('RIGHTPADDING', (0,0), (-1,-1), 8),
        ]))
        story.append(toc_table)
        story.append(PageBreak())

    # =========================================================================
    # 3. DYNAMIC SECTIONS & BLOCKS (Pages 3+)
    # =========================================================================
    for i, s in enumerate(sections):
        if i > 0:
            story.append(Spacer(1, 14))

        raw_title = str(s.get("title", f"Section {i+1}"))
        s_title = format_markdown_for_pdf(raw_title)

        if style_choice == "voltra":
            story.append(Spacer(1, 10))
            heading_p = Paragraph(s_title, styles.get("SectionHeadingVoltra", styles["SectionHeading"]))
            story.append(heading_p)
            if section_page_recorder is not None:
                story.append(SectionPageMarker(raw_title, section_page_recorder))
            story.append(Spacer(1, 8))
        else:
            story.append(Spacer(1, 10))
            d_rule = Drawing(content_width, 1)
            d_rule.add(Line(0, 0, content_width, 0, strokeColor=theme_colors["border"], strokeWidth=0.5))
            story.append(d_rule)
            story.append(Spacer(1, 6))

            heading_p = Paragraph(f"{i+1:02d}. {s_title}", styles["SectionHeading"])
            story.append(heading_p)
            if section_page_recorder is not None:
                story.append(SectionPageMarker(raw_title, section_page_recorder))
            story.append(Spacer(1, 8))

        blocks = s.get("blocks", [])
        for blk in blocks:
            # Skip blocks that duplicate the section heading
            if isinstance(blk, dict) and blk.get("type") in ("subheading", "paragraph"):
                if is_duplicate_section_heading(blk.get("text", ""), raw_title):
                    continue
            b_flowables = render_block(blk, styles, theme_colors, content_width=content_width)
            story.extend(b_flowables)

    return story


def generate_pdf_cover(
    metadata: Dict[str, Any],
    theme_name: str = "Voltra Classic",
    proposal_style: str = "voltra",
    page_size: str = "Letter",
    logo_path: Optional[str] = None
) -> bytes:
    """
    Renders an authoritative, dynamic proposal PDF.
    Defaults to Voltra Format (matching templates/voltra_reference.docx).
    Preserves Classic format under proposal_style="classic".
    """
    style_choice = normalize_proposal_format(proposal_style or metadata.get("proposal_style", "professional_corporate"))
    format_cfg = get_format_config(style_choice)
    register_voltra_fonts()

    # Determine theme: if user explicitly passed a non-default theme, respect it; otherwise use format's default theme
    chosen_theme = theme_name
    if not chosen_theme or chosen_theme == "Voltra Classic":
        if format_cfg.id != "formal_report":
            chosen_theme = format_cfg.default_theme
        else:
            chosen_theme = "Voltra Classic"

    theme = get_theme(chosen_theme)
    pr, pg, pb = theme.hex_to_rgb(theme.primary)
    sr, sg, sb = theme.hex_to_rgb(theme.secondary)
    ar, ag, ab = theme.hex_to_rgb(theme.accent)

    theme_colors = {
        "primary": colors.Color(pr, pg, pb),
        "secondary": colors.Color(sr, sg, sb),
        "accent": colors.Color(ar, ag, ab),
        "light_bg": colors.HexColor(theme.light_bg),
        "border": colors.HexColor(theme.border),
        "tint": colors.HexColor(theme.tint),
        "text_dark": colors.HexColor(theme.text_dark),
        "text_muted": colors.HexColor(theme.text_muted)
    }

    # Font names
    body_f = BODY_FONT
    bold_f = BODY_FONT_BOLD
    head_f = HEADING_FONT

    styles = {
        "Normal": ParagraphStyle('Norm', fontName=body_f, fontSize=format_cfg.body_font_size, leading=format_cfg.body_leading, textColor=theme_colors["text_dark"]),
        "Subheading": ParagraphStyle('Sub', fontName=bold_f, fontSize=format_cfg.h2_font_size, leading=format_cfg.h2_leading, textColor=theme_colors["primary"], keepWithNext=True),
        "SectionHeading": ParagraphStyle('SecHead', fontName=bold_f, fontSize=format_cfg.h1_font_size, leading=format_cfg.h1_leading, textColor=theme_colors["primary"], keepWithNext=True),
        "SectionHeadingVoltra": ParagraphStyle('SecHeadV', fontName=head_f, fontSize=format_cfg.h1_font_size, leading=format_cfg.h1_leading, textColor=theme_colors["primary"], keepWithNext=True),
        "BulletItem": ParagraphStyle('Bullet', fontName=body_f, fontSize=format_cfg.body_font_size, leading=format_cfg.body_leading, textColor=theme_colors["text_dark"]),
        "NestedBulletItem": ParagraphStyle('NestedBullet', fontName=body_f, fontSize=format_cfg.body_font_size - 0.5, leading=format_cfg.body_leading - 1.0, textColor=theme_colors["text_dark"], leftIndent=16),
        "CheckItem": ParagraphStyle('Check', fontName=body_f, fontSize=format_cfg.body_font_size, leading=format_cfg.body_leading, textColor=colors.HexColor("#065F46")),
        "CalloutTitle": ParagraphStyle('CallTitle', fontName=bold_f, fontSize=format_cfg.body_font_size + 1.0, leading=format_cfg.body_leading, textColor=theme_colors["text_dark"]),
        "CalloutText": ParagraphStyle('CallText', fontName=body_f, fontSize=format_cfg.body_font_size, leading=format_cfg.body_leading, textColor=theme_colors["text_dark"]),
        "TableHeader": ParagraphStyle('TblHead', fontName=bold_f, fontSize=9.0, leading=12.0, textColor=theme_colors["text_dark"]),
        "TableHeaderRight": ParagraphStyle('TblHeadR', fontName=bold_f, fontSize=9.0, leading=12.0, alignment=2, textColor=theme_colors["text_dark"]),
        "TableHeaderCompact": ParagraphStyle('TblHeadC', fontName=bold_f, fontSize=8.5, leading=11.0, textColor=theme_colors["text_dark"]),
        "TableHeaderCompactRight": ParagraphStyle('TblHeadCR', fontName=bold_f, fontSize=8.5, leading=11.0, alignment=2, textColor=theme_colors["text_dark"]),
        "TableCell": ParagraphStyle('TblCell', fontName=body_f, fontSize=8.5, leading=11.5, textColor=theme_colors["text_dark"]),
        "TableCellRight": ParagraphStyle('TblCellR', fontName=body_f, fontSize=8.5, leading=11.5, alignment=2, textColor=theme_colors["text_dark"]),
        "TableCellCompact": ParagraphStyle('TblCellC', fontName=body_f, fontSize=8.0, leading=10.5, textColor=theme_colors["text_dark"]),
        "TableCellCompactRight": ParagraphStyle('TblCellCR', fontName=body_f, fontSize=8.0, leading=10.5, alignment=2, textColor=theme_colors["text_dark"]),
        "TableTotalCell": ParagraphStyle('TblTotCell', fontName=bold_f, fontSize=9.0, leading=12.0, textColor=theme_colors["text_dark"]),
        "TableTotalCellRight": ParagraphStyle('TblTotCellR', fontName=bold_f, fontSize=9.0, leading=12.0, alignment=2, textColor=theme_colors["text_dark"]),
        "TableTotalCellCompact": ParagraphStyle('TblTotCellC', fontName=bold_f, fontSize=8.0, leading=10.5, textColor=theme_colors["text_dark"]),
        "TableTotalCellCompactRight": ParagraphStyle('TblTotCellCR', fontName=bold_f, fontSize=8.0, leading=10.5, alignment=2, textColor=theme_colors["text_dark"]),
        "CoverTitle": ParagraphStyle('CovTitle', fontName=bold_f, fontSize=24, leading=28, textColor=theme_colors["primary"], keepWithNext=True),
        "CoverTitleVoltra": ParagraphStyle('CovTitleV', fontName=head_f, fontSize=21, leading=25, textColor=theme_colors["primary"], keepWithNext=True),
        "CoverSubtitleVoltra": ParagraphStyle('CovSubV', fontName=head_f, fontSize=14.5, leading=18.5, textColor=theme_colors["secondary"], keepWithNext=True),
        "CoverMetaLine": ParagraphStyle('CovMeta', fontName=body_f, fontSize=10.0, leading=14.0, textColor=theme_colors["text_muted"], keepWithNext=True),
        "Footnote": ParagraphStyle('Ftn', fontName=body_f, fontSize=8.5, leading=11.0, textColor=theme_colors["text_muted"])
    }

    # Page size and margins
    if str(page_size).upper() == "A4":
        p_size = A4
    else:
        p_size = letter

    l_margin = format_cfg.margin_lr
    r_margin = format_cfg.margin_lr
    t_margin = format_cfg.margin_tb
    b_margin = format_cfg.margin_tb

    content_w = p_size[0] - l_margin - r_margin

    effective_logo = logo_path or metadata.get("logo_path")

    def _build_pdf(
        show_toc: bool = False,
        toc_page_map: Optional[Dict[str, int]] = None,
        section_page_recorder: Optional[Dict[str, int]] = None
    ) -> bytes:
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=p_size,
            leftMargin=l_margin,
            rightMargin=r_margin,
            topMargin=t_margin,
            bottomMargin=b_margin
        )
        story = build_pdf_story(
            metadata,
            theme_colors,
            styles,
            show_toc=show_toc,
            toc_page_map=toc_page_map,
            section_page_recorder=section_page_recorder,
            proposal_style=style_choice,
            content_width=content_w,
            logo_path=effective_logo
        )
        # Configure NumberedCanvas metadata for running header & footer
        NumberedCanvas.footer_label = format_cfg.footer_label
        NumberedCanvas.header_title = str(metadata.get("proposal_title") or metadata.get("title") or "Proposal")
        NumberedCanvas.doc_classification = format_cfg.badge.upper()
        NumberedCanvas.margin_x = l_margin

        doc.build(story, canvasmaker=NumberedCanvas)
        return buffer.getvalue()

    sections = metadata.get("sections", [])
    if len(sections) > 0:
        actual_section_pages: Dict[str, int] = {}
        _build_pdf(show_toc=True, section_page_recorder=actual_section_pages)
        pdf_bytes = _build_pdf(show_toc=True, toc_page_map=actual_section_pages)
    else:
        pdf_bytes = _build_pdf(show_toc=False)

    return pdf_bytes

