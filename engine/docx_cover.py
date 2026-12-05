"""
Dynamic Block-Based DOCX Proposal Generator using python-docx.
Supports:
- All 15 block types (paragraph, subheading, bullet_list, check_list, card_grid,
  callout, table, risk_row, phase_card, milestone_card, flow_diagram, kv_pairs,
  assumptions_box, signature_block, glossary)
- Dynamic page layout driven by content
- Repeating table headers (w:tblHeader) and cell text wrapping
- Headings keep-with-next to avoid orphan headings
- Styled cover page with auto-scaling title
- Five visual themes
"""
import io
import os
import re
from typing import Dict, Any, List, Tuple, Optional
try:
    from docx import Document
    from docx.shared import Inches, Pt, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
    from docx.oxml import OxmlElement, parse_xml
    from docx.oxml.ns import qn, nsdecls
except ImportError:
    Document = Inches = Pt = RGBColor = WD_ALIGN_PARAGRAPH = WD_TABLE_ALIGNMENT = WD_ALIGN_VERTICAL = OxmlElement = parse_xml = qn = nsdecls = None

from themes import get_theme, ThemeColors
from financials import build_timeline_diagram_data
from pdf_cover import compute_dynamic_col_widths, is_numeric_column, sanitize_table_cell_text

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


def set_cell_background(cell, hex_color: str):
    """Sets background shading of a docx table cell."""
    tcPr = cell._element.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color.lstrip("#")}"/>')
    tcPr.append(shd)

def set_cell_margins(cell, top=100, bottom=100, left=150, right=150):
    """Sets cell padding in dxa (1 pt = 20 dxa)."""
    tcPr = cell._element.get_or_add_tcPr()
    tcMar = parse_xml(
        f'<w:tcMar {nsdecls("w")}>'
        f'<w:top w:w="{top}" w:type="dxa"/>'
        f'<w:bottom w:w="{bottom}" w:type="dxa"/>'
        f'<w:left w:w="{left}" w:type="dxa"/>'
        f'<w:right w:w="{right}" w:type="dxa"/>'
        f'</w:tcMar>'
    )
    tcPr.append(tcMar)

def set_repeat_header(row):
    """Marks a table row to repeat as header across page splits."""
    trPr = row._tr.get_or_add_trPr()
    trPr.append(parse_xml(f'<w:tblHeader {nsdecls("w")}/>'))

def set_row_cant_split(row):
    """Prevents a table row from awkwardly breaking across page splits."""
    trPr = row._tr.get_or_add_trPr()
    trPr.append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))

def set_cell_valign_top(cell):
    """Ensures vertical alignment of a cell is top."""
    tcPr = cell._element.get_or_add_tcPr()
    tcPr.append(parse_xml(f'<w:vAlign {nsdecls("w")} w:val="top"/>'))

def compute_docx_col_widths(headers: List[str], rows: List[List[Any]], total_width_inches: float = 6.5) -> List[float]:
    """
    Computes proportional column widths in inches based on content volume, word lengths, and column roles.
    Distributes across total_width_inches (default 6.5 inches / 9360 dxa) without awkward word splits.
    """
    num_cols = max(1, len(headers) if headers else (len(rows[0]) if rows else 1))
    if num_cols == 1:
        return [total_width_inches]

    total_pt = total_width_inches * 72.0
    pt_widths = compute_dynamic_col_widths(headers, rows, total_pt)
    inch_widths = [round(w / 72.0, 3) for w in pt_widths]
    diff = round(total_width_inches - sum(inch_widths), 3)
    inch_widths[-1] = round(inch_widths[-1] + diff, 3)
    return inch_widths

def set_table_borders(table, border_color_hex: str):
    """Sets 0.5pt (sz='4') subtle borders for docx table."""
    color = border_color_hex.lstrip('#')
    tblPr = table._element.xpath('w:tblPr')
    if tblPr:
        borders = parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            f'<w:top w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
            f'<w:bottom w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
            f'<w:left w:val="none"/>'
            f'<w:right w:val="none"/>'
            f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
            f'<w:insideV w:val="none"/>'
            f'</w:tblBorders>'
        )
        tblPr[0].append(borders)

def set_callout_borders(cell, border_color_hex: str):
    """Sets 3pt (sz='24') left border and no other borders on callout cell."""
    color = border_color_hex.lstrip('#')
    tcPr = cell._element.get_or_add_tcPr()
    borders = parse_xml(
        f'<w:tcBorders {nsdecls("w")}>'
        f'<w:top w:val="none"/>'
        f'<w:left w:val="single" w:sz="24" w:space="0" w:color="{color}"/>'
        f'<w:bottom w:val="none"/>'
        f'<w:right w:val="none"/>'
        f'</w:tcBorders>'
    )
    tcPr.append(borders)

def add_top_border_to_paragraph(p, border_color_hex: str):
    """Adds a 0.5pt rule above paragraph."""
    color = border_color_hex.lstrip('#')
    pPr = p._element.get_or_add_pPr()
    pBdr = parse_xml(
        f'<w:pBdr {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="4" w:space="6" w:color="{color}"/>'
        f'</w:pBdr>'
    )
    pPr.append(pBdr)

def render_docx_block(
    doc: Document,
    block: Dict[str, Any],
    theme: ThemeColors,
    pr_rgb: RGBColor,
    sr_rgb: RGBColor,
    ar_rgb: RGBColor,
    dark_rgb: RGBColor,
    muted_rgb: RGBColor
):
    """Renders a single block from the supported block types into python-docx elements."""
    b_type = block.get("type", "paragraph")

    if b_type == "paragraph":
        txt = str(block.get("text", ""))
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(6)
        p.paragraph_format.line_spacing = 1.15
        run = p.add_run(txt)
        run.font.name = 'Calibri'
        run.font.size = Pt(11.5)
        run.font.color.rgb = dark_rgb

    elif b_type == "subheading":
        txt = str(block.get("text", ""))
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(10)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.keep_with_next = True
        run = p.add_run(txt)
        run.font.name = 'Arial'
        run.font.size = Pt(12)
        run.font.bold = True
        run.font.color.rgb = pr_rgb

    elif b_type == "bullet_list":
        items = block.get("items", [])
        for itm in items:
            p = doc.add_paragraph(style='List Bullet')
            p.paragraph_format.space_before = Pt(1)
            p.paragraph_format.space_after = Pt(2)
            run = p.add_run(str(itm))
            run.font.name = 'Calibri'
            run.font.size = Pt(11.5)
            run.font.color.rgb = dark_rgb

    elif b_type == "check_list":
        items = block.get("items", [])
        for itm in items:
            if isinstance(itm, dict):
                txt = str(itm.get("text", ""))
                checked = itm.get("checked", True)
            else:
                txt = str(itm)
                checked = True
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(1)
            p.paragraph_format.space_after = Pt(2)
            box_run = p.add_run("[✓] " if checked else "[ ] ")
            box_run.font.name = 'Calibri'
            box_run.font.bold = True
            box_run.font.color.rgb = ar_rgb
            txt_run = p.add_run(txt)
            txt_run.font.name = 'Calibri'
            txt_run.font.size = Pt(11.5)
            txt_run.font.color.rgb = dark_rgb

    elif b_type == "callout":
        title = block.get("title", "")
        txt = str(block.get("text", ""))
        tbl = doc.add_table(rows=1, cols=1)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tbl.autofit = False
        tbl.columns[0].width = Inches(6.5)

        cell = tbl.rows[0].cells[0]
        set_cell_background(cell, theme.tint)
        set_callout_borders(cell, theme.accent)
        set_cell_margins(cell, top=140, bottom=140, left=180, right=180)

        p = cell.paragraphs[0]
        p.paragraph_format.space_after = Pt(2)
        if title:
            r_title = p.add_run(f"{title}\n")
            r_title.font.name = 'Arial'
            r_title.font.bold = True
            r_title.font.size = Pt(10.5)
            r_title.font.color.rgb = pr_rgb

        r_text = p.add_run(txt)
        r_text.font.name = 'Calibri'
        r_text.font.size = Pt(10.5)
        r_text.font.color.rgb = dark_rgb

        p_sp = doc.add_paragraph()
        p_sp.paragraph_format.space_before = Pt(0)
        p_sp.paragraph_format.space_after = Pt(6)

    elif b_type == "table":
        headers = block.get("headers", [])
        rows = block.get("rows", [])
        if headers or rows:
            cols_count = max(1, len(headers) if headers else len(rows[0]))
            tbl = doc.add_table(rows=0, cols=cols_count)
            tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
            tbl.autofit = False
            set_table_borders(tbl, theme.border)

            col_widths = compute_docx_col_widths(headers, rows, total_width_inches=6.5)
            for idx, col in enumerate(tbl.columns):
                if idx < len(col_widths):
                    col.width = Inches(col_widths[idx])

            # Detect numeric / currency columns
            col_is_num = [is_numeric_column(headers[c] if c < len(headers) else "", rows, c) for c in range(cols_count)]

            # Font size and padding based on column count
            if cols_count >= 6:
                pad_t, pad_b, pad_l, pad_r = 70, 70, 90, 90
                hdr_font_sz, body_font_sz = 8.5, 8.0
            elif cols_count >= 4:
                pad_t, pad_b, pad_l, pad_r = 80, 80, 110, 110
                hdr_font_sz, body_font_sz = 9.0, 8.5
            else:
                pad_t, pad_b, pad_l, pad_r = 100, 100, 130, 130
                hdr_font_sz, body_font_sz = 9.5, 9.0

            if headers:
                hdr_row = tbl.add_row()
                set_repeat_header(hdr_row)
                set_row_cant_split(hdr_row)
                for idx, h in enumerate(headers[:cols_count]):
                    cell = hdr_row.cells[idx]
                    cell.width = Inches(col_widths[idx])
                    set_cell_valign_top(cell)
                    set_cell_background(cell, theme.light_bg)
                    set_cell_margins(cell, top=pad_t + 20, bottom=pad_b + 20, left=pad_l, right=pad_r)
                    p = cell.paragraphs[0]
                    p.paragraph_format.space_after = Pt(0)
                    if col_is_num[idx]:
                        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                    else:
                        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                    run = p.add_run(sanitize_table_cell_text(str(h)))
                    run.font.name = 'Arial'
                    run.font.bold = True
                    run.font.size = Pt(hdr_font_sz)
                    run.font.color.rgb = dark_rgb

            for r_idx, r in enumerate(rows):
                row = tbl.add_row()
                set_row_cant_split(row)
                is_total = any("total" in str(val).lower() for val in r)
                bg_col = theme.tint if is_total else "#FFFFFF"
                for c_idx, val in enumerate(r[:cols_count]):
                    cell = row.cells[c_idx]
                    cell.width = Inches(col_widths[c_idx])
                    set_cell_valign_top(cell)
                    set_cell_background(cell, bg_col)
                    set_cell_margins(cell, top=pad_t, bottom=pad_b, left=pad_l, right=pad_r)
                    p = cell.paragraphs[0]
                    p.paragraph_format.space_after = Pt(0)
                    if col_is_num[c_idx]:
                        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                    else:
                        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                    run = p.add_run(sanitize_table_cell_text(str(val)))
                    run.font.name = 'Calibri'
                    run.font.bold = is_total
                    run.font.size = Pt(body_font_sz)
                    run.font.color.rgb = dark_rgb

            p_sp = doc.add_paragraph()
            p_sp.paragraph_format.space_after = Pt(6)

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
                tbl = doc.add_table(rows=1, cols=2)
                tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
                set_table_borders(tbl, theme.border)
                set_repeat_header(tbl.rows[0])
                for idx, h in enumerate(["Item / Capability", "Description"]):
                    c = tbl.rows[0].cells[idx]
                    set_cell_background(c, theme.light_bg)
                    set_cell_margins(c, top=120, bottom=120, left=120, right=120)
                    p = c.paragraphs[0]
                    r = p.add_run(h)
                    r.font.name = 'Arial'
                    r.font.bold = True
                    r.font.size = Pt(9)
                    r.font.color.rgb = dark_rgb

                for card in cards:
                    row = tbl.add_row()
                    title = card["title"]
                    badge = card["badge"]
                    desc = card["description"]

                    c1, c2 = row.cells[0], row.cells[1]
                    set_cell_margins(c1, top=120, bottom=120, left=120, right=120)
                    set_cell_margins(c2, top=120, bottom=120, left=120, right=120)

                    p1 = c1.paragraphs[0]
                    r1 = p1.add_run(title)
                    r1.font.name = 'Calibri'
                    r1.font.bold = True
                    r1.font.size = Pt(9)
                    if badge:
                        r1b = p1.add_run(f" [{badge}]")
                        r1b.font.name = 'Calibri'
                        r1b.font.italic = True
                        r1b.font.size = Pt(8.5)
                        r1b.font.color.rgb = ar_rgb

                    p2 = c2.paragraphs[0]
                    r2 = p2.add_run(desc)
                    r2.font.name = 'Calibri'
                    r2.font.size = Pt(9)
                    r2.font.color.rgb = dark_rgb
            else:
                # Plain two-column simple table
                tbl = doc.add_table(rows=0, cols=2)
                tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
                set_table_borders(tbl, theme.border)
                for i in range(0, len(cards), 2):
                    row = tbl.add_row()
                    for idx, c in enumerate(cards[i:i+2]):
                        cell = row.cells[idx]
                        set_cell_margins(cell, top=120, bottom=120, left=120, right=120)
                        p = cell.paragraphs[0]
                        r_t = p.add_run(f"{c['title']} ")
                        r_t.font.name = 'Calibri'
                        r_t.font.bold = True
                        r_t.font.size = Pt(9.5)
                        r_t.font.color.rgb = dark_rgb
                        if c["badge"]:
                            r_b = p.add_run(f"[{c['badge']}]\n")
                            r_b.font.name = 'Calibri'
                            r_b.font.italic = True
                            r_b.font.size = Pt(8.5)
                            r_b.font.color.rgb = ar_rgb
                        else:
                            p.add_run("\n")
                        r_d = p.add_run(c["description"])
                        r_d.font.name = 'Calibri'
                        r_d.font.size = Pt(9)
                        r_d.font.color.rgb = dark_rgb

            p_sp = doc.add_paragraph()
            p_sp.paragraph_format.space_after = Pt(6)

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
            headers = ["Risk Description", "Impact Level", "Mitigation Strategy"]
            raw_rows = []
            for r in risks:
                raw_rows.append([r["risk"], str(r["impact"]).upper(), r["mitigation"]])
            col_widths = compute_docx_col_widths(headers, raw_rows, total_width_inches=6.5)

            tbl = doc.add_table(rows=1, cols=3)
            tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
            tbl.autofit = False
            set_table_borders(tbl, theme.border)
            set_repeat_header(tbl.rows[0])
            set_row_cant_split(tbl.rows[0])

            for idx, col in enumerate(tbl.columns):
                col.width = Inches(col_widths[idx])

            for i, h in enumerate(headers):
                c = tbl.rows[0].cells[i]
                c.width = Inches(col_widths[i])
                set_cell_valign_top(c)
                set_cell_background(c, theme.light_bg)
                set_cell_margins(c, top=100, bottom=100, left=110, right=110)
                p = c.paragraphs[0]
                r_h = p.add_run(h)
                r_h.font.name = 'Arial'
                r_h.font.bold = True
                r_h.font.size = Pt(9)
                r_h.font.color.rgb = dark_rgb

            for r in risks:
                row = tbl.add_row()
                set_row_cant_split(row)
                for idx, txt in enumerate([r["risk"], str(r["impact"]).upper(), r["mitigation"]]):
                    c = row.cells[idx]
                    c.width = Inches(col_widths[idx])
                    set_cell_valign_top(c)
                    set_cell_margins(c, top=80, bottom=80, left=110, right=110)
                    p = c.paragraphs[0]
                    run = p.add_run(sanitize_table_cell_text(str(txt)))
                    run.font.name = 'Calibri'
                    run.font.size = Pt(8.5)
                    run.font.color.rgb = dark_rgb

            p_sp = doc.add_paragraph()
            p_sp.paragraph_format.space_after = Pt(6)

    elif b_type == "flow_diagram":
        title = block.get("title", "")
        steps = block.get("steps", [])
        if title:
            p = doc.add_paragraph()
            p.paragraph_format.keep_with_next = True
            r = p.add_run(f"Process Diagram: {title}")
            r.font.name = 'Arial'
            r.font.bold = True
            r.font.size = Pt(11)
            r.font.color.rgb = pr_rgb

        if steps:
            chunk_size = 3
            for row_start in range(0, len(steps), chunk_size):
                chunk = steps[row_start:row_start + chunk_size]
                tbl = doc.add_table(rows=1, cols=len(chunk))
                tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
                set_table_borders(tbl, theme.border)
                for i, s in enumerate(chunk):
                    step_num = row_start + i + 1
                    c = tbl.rows[0].cells[i]
                    set_cell_background(c, theme.light_bg)
                    set_cell_margins(c, top=120, bottom=120, left=100, right=100)
                    p = c.paragraphs[0]
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    r_num = p.add_run(f"STEP {step_num}\n")
                    r_num.font.name = 'Arial'
                    r_num.font.bold = True
                    r_num.font.size = Pt(9)
                    r_num.font.color.rgb = ar_rgb

                    r_lbl = p.add_run(f"{s.get('label', '')}\n")
                    r_lbl.font.name = 'Arial'
                    r_lbl.font.bold = True
                    r_lbl.font.size = Pt(9)
                    r_lbl.font.color.rgb = pr_rgb

                    r_desc = p.add_run(s.get('description', ''))
                    r_desc.font.name = 'Calibri'
                    r_desc.font.size = Pt(8.5)
                    r_desc.font.color.rgb = dark_rgb

                p_sp = doc.add_paragraph()
                p_sp.paragraph_format.space_after = Pt(4)

    elif b_type == "architecture_diagram":
        title = block.get("title", "Solution Architecture Topology")
        desc = block.get("description", "")
        components = block.get("components", [])
        links = block.get("links", [])

        if title:
            p = doc.add_paragraph()
            p.paragraph_format.keep_with_next = True
            r = p.add_run(f"Architecture Topology: {title}")
            r.font.name = 'Arial'
            r.font.bold = True
            r.font.size = Pt(11)
            r.font.color.rgb = pr_rgb

        if desc:
            p_d = doc.add_paragraph()
            p_d.paragraph_format.space_after = Pt(4)
            r_d = p_d.add_run(desc)
            r_d.font.name = 'Calibri'
            r_d.font.size = Pt(9.5)
            r_d.font.color.rgb = muted_rgb

        if components:
            tbl = doc.add_table(rows=1, cols=4)
            tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
            set_table_borders(tbl, theme.border)
            set_repeat_header(tbl.rows[0])
            tbl.columns[0].width = Inches(1.5)
            tbl.columns[1].width = Inches(2.0)
            tbl.columns[2].width = Inches(1.8)
            tbl.columns[3].width = Inches(1.2)

            for i, h in enumerate(["Architecture Tier", "Component & Role", "Interactions & Protocols", "Scope Focus"]):
                c = tbl.rows[0].cells[i]
                set_cell_background(c, theme.light_bg)
                set_cell_margins(c, top=100, bottom=100, left=100, right=100)
                p = c.paragraphs[0]
                r = p.add_run(h)
                r.font.name = 'Arial'
                r.font.bold = True
                r.font.size = Pt(9)
                r.font.color.rgb = dark_rgb

            comp_map = {c.get("id"): c.get("name", c.get("id")) for c in components if c.get("id")}
            for c in components:
                cid = c.get("id", "")
                is_hi = c.get("highlight", False)
                bg_col = theme.tint if is_hi else "#FFFFFF"
                row = tbl.add_row()

                # Tier
                tier_txt = c.get("layer", "Core Tier")
                if c.get("cloud_hosted", True):
                    tier_txt += " (Cloud)"
                else:
                    tier_txt += " (Edge / External)"
                c0 = row.cells[0]
                set_cell_background(c0, bg_col)
                set_cell_margins(c0, top=100, bottom=100, left=100, right=100)
                p0 = c0.paragraphs[0]
                r0 = p0.add_run(tier_txt)
                r0.font.name = 'Calibri'
                r0.font.bold = is_hi
                r0.font.size = Pt(9)
                r0.font.color.rgb = dark_rgb

                # Component & Role
                c1 = row.cells[1]
                set_cell_background(c1, bg_col)
                set_cell_margins(c1, top=100, bottom=100, left=100, right=100)
                p1 = c1.paragraphs[0]
                r1_name = p1.add_run(f"{c.get('name', 'Component')}\n")
                r1_name.font.name = 'Arial'
                r1_name.font.bold = True
                r1_name.font.size = Pt(9)
                r1_name.font.color.rgb = ar_rgb if is_hi else pr_rgb
                r1_role = p1.add_run(c.get("role", ""))
                r1_role.font.name = 'Calibri'
                r1_role.font.size = Pt(8.5)
                r1_role.font.color.rgb = dark_rgb

                # Interactions
                related_links = []
                for lk in links:
                    if lk.get("from") == cid:
                        tgt = comp_map.get(lk.get("to"), lk.get("to", ""))
                        lbl = lk.get("label", "")
                        related_links.append(f"-> {tgt} ({lbl})" if lbl else f"-> {tgt}")
                    elif lk.get("to") == cid:
                        src = comp_map.get(lk.get("from"), lk.get("from", ""))
                        lbl = lk.get("label", "")
                        related_links.append(f"<- {src} ({lbl})" if lbl else f"<- {src}")
                c2 = row.cells[2]
                set_cell_background(c2, bg_col)
                set_cell_margins(c2, top=100, bottom=100, left=100, right=100)
                p2 = c2.paragraphs[0]
                r2 = p2.add_run("\n".join(related_links) if related_links else "Standard bus")
                r2.font.name = 'Calibri'
                r2.font.size = Pt(8.5)
                r2.font.color.rgb = muted_rgb

                # Focus
                c3 = row.cells[3]
                set_cell_background(c3, bg_col)
                set_cell_margins(c3, top=100, bottom=100, left=100, right=100)
                p3 = c3.paragraphs[0]
                focus_txt = "Primary Focus" if is_hi else "Standard"
                r3 = p3.add_run(focus_txt)
                r3.font.name = 'Calibri'
                r3.font.bold = is_hi
                r3.font.size = Pt(8.5)
                r3.font.color.rgb = ar_rgb if is_hi else muted_rgb

            p_sp = doc.add_paragraph()
            p_sp.paragraph_format.space_after = Pt(6)

    elif b_type == "timeline_diagram":
        title = block.get("title", "Delivery Timeline & Milestones Schedule")
        phases = block.get("phases", [])
        milestones = block.get("milestones", [])
        total_weeks = block.get("total_weeks")

        if not phases or not milestones:
            fallback_data = build_timeline_diagram_data(total_weeks=total_weeks)
            phases = phases or fallback_data.get("phases", [])
            milestones = milestones or fallback_data.get("milestones", [])

        if title:
            p = doc.add_paragraph()
            p.paragraph_format.keep_with_next = True
            r = p.add_run(f"Project Schedule: {title}")
            r.font.name = 'Arial'
            r.font.bold = True
            r.font.size = Pt(11)
            r.font.color.rgb = pr_rgb

        if phases:
            tbl = doc.add_table(rows=1, cols=3)
            tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
            set_table_borders(tbl, theme.border)
            set_repeat_header(tbl.rows[0])
            tbl.columns[0].width = Inches(2.2)
            tbl.columns[1].width = Inches(1.5)
            tbl.columns[2].width = Inches(2.8)

            for i, h in enumerate(["Phase Name", "Schedule Window", "Deliverables / Focus"]):
                c = tbl.rows[0].cells[i]
                set_cell_background(c, theme.light_bg)
                set_cell_margins(c, top=100, bottom=100, left=100, right=100)
                p = c.paragraphs[0]
                r = p.add_run(h)
                r.font.name = 'Arial'
                r.font.bold = True
                r.font.size = Pt(9)
                r.font.color.rgb = dark_rgb

            for ph in phases:
                row = tbl.add_row()
                c0, c1, c2 = row.cells[0], row.cells[1], row.cells[2]
                set_cell_margins(c0, top=100, bottom=100, left=100, right=100)
                set_cell_margins(c1, top=100, bottom=100, left=100, right=100)
                set_cell_margins(c2, top=100, bottom=100, left=100, right=100)

                p0 = c0.paragraphs[0]
                r0 = p0.add_run(ph.get("name", ""))
                r0.font.name = 'Arial'
                r0.font.bold = True
                r0.font.size = Pt(9)
                r0.font.color.rgb = pr_rgb

                p1 = c1.paragraphs[0]
                sw = ph.get("start_week", 0)
                ew = ph.get("end_week", 0)
                r1 = p1.add_run(f"Weeks {sw} - {ew} ({ew - sw} wks)")
                r1.font.name = 'Calibri'
                r1.font.size = Pt(8.5)
                r1.font.color.rgb = dark_rgb

                p2 = c2.paragraphs[0]
                r2 = p2.add_run(ph.get("description", ""))
                r2.font.name = 'Calibri'
                r2.font.size = Pt(8.5)
                r2.font.color.rgb = muted_rgb

            p_sp = doc.add_paragraph()
            p_sp.paragraph_format.space_after = Pt(4)

        if milestones:
            p_m = doc.add_paragraph()
            p_m.paragraph_format.keep_with_next = True
            r_m = p_m.add_run("Key Milestone Gates:")
            r_m.font.name = 'Arial'
            r_m.font.bold = True
            r_m.font.size = Pt(9.5)
            r_m.font.color.rgb = pr_rgb

            tbl_m = doc.add_table(rows=1, cols=3)
            tbl_m.alignment = WD_TABLE_ALIGNMENT.CENTER
            set_table_borders(tbl_m, theme.border)
            set_repeat_header(tbl_m.rows[0])
            tbl_m.columns[0].width = Inches(2.2)
            tbl_m.columns[1].width = Inches(1.5)
            tbl_m.columns[2].width = Inches(2.8)

            for i, h in enumerate(["Milestone Gate", "Target Timing", "Sign-Off Criteria"]):
                c = tbl_m.rows[0].cells[i]
                set_cell_background(c, theme.light_bg)
                set_cell_margins(c, top=100, bottom=100, left=100, right=100)
                p = c.paragraphs[0]
                r = p.add_run(h)
                r.font.name = 'Arial'
                r.font.bold = True
                r.font.size = Pt(9)
                r.font.color.rgb = dark_rgb

            for m in milestones:
                row = tbl_m.add_row()
                is_golive = m.get("is_golive", False)
                bg_col = theme.tint if is_golive else "#FFFFFF"
                for idx, cell in enumerate(row.cells):
                    set_cell_background(cell, bg_col)
                    set_cell_margins(cell, top=100, bottom=100, left=100, right=100)

                p0 = row.cells[0].paragraphs[0]
                r0 = p0.add_run(m.get("name", ""))
                r0.font.name = 'Arial'
                r0.font.bold = True
                r0.font.size = Pt(9)
                r0.font.color.rgb = ar_rgb if is_golive else pr_rgb

                p1 = row.cells[1].paragraphs[0]
                r1 = p1.add_run(f"Week {m.get('week', 0)}")
                r1.font.name = 'Calibri'
                r1.font.bold = is_golive
                r1.font.size = Pt(8.5)
                r1.font.color.rgb = ar_rgb if is_golive else dark_rgb

                p2 = row.cells[2].paragraphs[0]
                crit = "MVP Go-Live & Client Acceptance" if is_golive else "Phase sign-off deliverable approved"
                r2 = p2.add_run(crit)
                r2.font.name = 'Calibri'
                r2.font.size = Pt(8.5)
                r2.font.color.rgb = dark_rgb

            p_sp = doc.add_paragraph()
            p_sp.paragraph_format.space_after = Pt(6)

    elif b_type == "phase_card":
        phases = block.get("phases", [])
        if phases:
            headers = ["Phase & Duration", "Core Focus & Deliverables"]
            raw_rows = []
            for p in phases:
                p_name = p.get("phase", "")
                dur = p.get("duration", "")
                title = f"{p_name} ({dur})" if dur else p_name
                focus = p.get("focus", "")
                delivs = p.get("deliverables", [])
                focus_desc = f"Focus: {focus}"
                if delivs:
                    focus_desc += " Deliverables: " + " • ".join(delivs)
                raw_rows.append([title, focus_desc])

            col_widths = compute_docx_col_widths(headers, raw_rows, total_width_inches=6.5)

            tbl = doc.add_table(rows=1, cols=2)
            tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
            tbl.autofit = False
            set_table_borders(tbl, theme.border)
            set_repeat_header(tbl.rows[0])
            set_row_cant_split(tbl.rows[0])

            for idx, col in enumerate(tbl.columns):
                col.width = Inches(col_widths[idx])

            for i, h in enumerate(headers):
                c = tbl.rows[0].cells[i]
                c.width = Inches(col_widths[i])
                set_cell_valign_top(c)
                set_cell_background(c, theme.light_bg)
                set_cell_margins(c, top=100, bottom=100, left=110, right=110)
                p = c.paragraphs[0]
                r = p.add_run(h)
                r.font.name = 'Arial'
                r.font.bold = True
                r.font.size = Pt(9)
                r.font.color.rgb = dark_rgb

            for p in phases:
                row = tbl.add_row()
                set_row_cant_split(row)
                c1, c2 = row.cells[0], row.cells[1]
                c1.width = Inches(col_widths[0])
                c2.width = Inches(col_widths[1])
                set_cell_valign_top(c1)
                set_cell_valign_top(c2)
                set_cell_margins(c1, top=80, bottom=80, left=110, right=110)
                set_cell_margins(c2, top=80, bottom=80, left=110, right=110)

                p1 = c1.paragraphs[0]
                r_ph = p1.add_run(f"{sanitize_table_cell_text(p.get('phase', ''))}\n")
                r_ph.font.name = 'Arial'
                r_ph.font.bold = True
                r_ph.font.size = Pt(9.5)
                r_ph.font.color.rgb = pr_rgb
                if p.get("duration"):
                    r_dur = p1.add_run(f"({sanitize_table_cell_text(p.get('duration'))})")
                    r_dur.font.name = 'Calibri'
                    r_dur.font.size = Pt(8.5)
                    r_dur.font.color.rgb = muted_rgb

                p2 = c2.paragraphs[0]
                r_foc = p2.add_run(f"Focus: {sanitize_table_cell_text(p.get('focus', ''))}")
                r_foc.font.name = 'Calibri'
                r_foc.font.size = Pt(8.5)
                r_foc.font.color.rgb = dark_rgb
                delivs = p.get("deliverables", [])
                if delivs:
                    clean_delivs = [sanitize_table_cell_text(d) for d in delivs]
                    r_del = p2.add_run(f"\nDeliverables: {' • '.join(clean_delivs)}")
                    r_del.font.name = 'Calibri'
                    r_del.font.size = Pt(8.5)
                    r_del.font.color.rgb = muted_rgb

            p_sp = doc.add_paragraph()
            p_sp.paragraph_format.space_after = Pt(6)

    elif b_type == "milestone_card":
        milestones = block.get("milestones", [])
        if milestones:
            headers = ["Milestone Gate", "Allocation", "Sign-Off Deliverable"]
            raw_rows = []
            for m in milestones:
                name = m.get("milestone", "")
                pct = str(m.get("percentage", ""))
                trig = m.get("trigger", m.get("trigger_deliverable", ""))
                raw_rows.append([name, f"{pct}%" if pct else "", trig])

            col_widths = compute_docx_col_widths(headers, raw_rows, total_width_inches=6.5)

            tbl = doc.add_table(rows=1, cols=3)
            tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
            tbl.autofit = False
            set_table_borders(tbl, theme.border)
            set_repeat_header(tbl.rows[0])
            set_row_cant_split(tbl.rows[0])

            for idx, col in enumerate(tbl.columns):
                col.width = Inches(col_widths[idx])

            for i, h in enumerate(headers):
                c = tbl.rows[0].cells[i]
                c.width = Inches(col_widths[i])
                set_cell_valign_top(c)
                set_cell_background(c, theme.light_bg)
                set_cell_margins(c, top=100, bottom=100, left=110, right=110)
                p = c.paragraphs[0]
                if i == 1:
                    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                r = p.add_run(h)
                r.font.name = 'Arial'
                r.font.bold = True
                r.font.size = Pt(9)
                r.font.color.rgb = dark_rgb

            for m in milestones:
                row = tbl.add_row()
                set_row_cant_split(row)
                is_total = "total" in str(m.get("milestone", "")).lower()
                bg_col = theme.tint if is_total else "#FFFFFF"
                for idx, txt in enumerate([m.get("milestone", ""), f"{m.get('percentage', '')}%", m.get("trigger", m.get("trigger_deliverable", ""))]):
                    c = row.cells[idx]
                    c.width = Inches(col_widths[idx])
                    set_cell_valign_top(c)
                    set_cell_background(c, bg_col)
                    set_cell_margins(c, top=80, bottom=80, left=110, right=110)
                    p = c.paragraphs[0]
                    if idx == 1:
                        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                    run = p.add_run(sanitize_table_cell_text(str(txt)))
                    run.font.name = 'Calibri'
                    run.font.bold = is_total
                    run.font.size = Pt(8.5)
                    run.font.color.rgb = dark_rgb

            p_sp = doc.add_paragraph()
            p_sp.paragraph_format.space_after = Pt(6)

    elif b_type == "kv_pairs":
        items = block.get("items", [])
        if items:
            headers = ["Parameter / Metric", "Specification & Details"]
            raw_rows = [[itm.get("key", ""), itm.get("value", "")] for itm in items]
            col_widths = compute_docx_col_widths(headers, raw_rows, total_width_inches=6.5)

            tbl = doc.add_table(rows=0, cols=2)
            tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
            tbl.autofit = False
            set_table_borders(tbl, theme.border)

            for idx, col in enumerate(tbl.columns):
                col.width = Inches(col_widths[idx])

            for itm in items:
                row = tbl.add_row()
                set_row_cant_split(row)
                c1, c2 = row.cells[0], row.cells[1]
                c1.width = Inches(col_widths[0])
                c2.width = Inches(col_widths[1])
                set_cell_valign_top(c1)
                set_cell_valign_top(c2)
                set_cell_background(c1, theme.light_bg)
                set_cell_margins(c1, top=80, bottom=80, left=110, right=110)
                set_cell_margins(c2, top=80, bottom=80, left=110, right=110)

                p1 = c1.paragraphs[0]
                r1 = p1.add_run(sanitize_table_cell_text(str(itm.get("key", ""))))
                r1.font.name = 'Arial'
                r1.font.bold = True
                r1.font.size = Pt(8.5)
                r1.font.color.rgb = dark_rgb

                p2 = c2.paragraphs[0]
                r2 = p2.add_run(sanitize_table_cell_text(str(itm.get("value", ""))))
                r2.font.name = 'Calibri'
                r2.font.size = Pt(8.5)
                r2.font.color.rgb = dark_rgb

            p_sp = doc.add_paragraph()
            p_sp.paragraph_format.space_after = Pt(6)

    elif b_type == "assumptions_box":
        title = block.get("title", "Commercial & Technical Assumptions")
        items = block.get("items", [])
        tbl = doc.add_table(rows=1, cols=1)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        set_table_borders(tbl, theme.border)
        tbl.columns[0].width = Inches(6.5)
        c = tbl.rows[0].cells[0]
        set_cell_background(c, theme.light_bg)
        set_cell_margins(c, top=120, bottom=120, left=140, right=140)

        p = c.paragraphs[0]
        r_head = p.add_run(f"{title}\n")
        r_head.font.name = 'Arial'
        r_head.font.bold = True
        r_head.font.size = Pt(10)
        r_head.font.color.rgb = pr_rgb

        for itm in items:
            r_itm = p.add_run(f"• {itm}\n")
            r_itm.font.name = 'Calibri'
            r_itm.font.size = Pt(9.5)
            r_itm.font.color.rgb = dark_rgb

        p_sp = doc.add_paragraph()
        p_sp.paragraph_format.space_after = Pt(6)

    elif b_type == "signature_block":
        v_sign = block.get("vendor_signoff", "Authorized Vendor Signatory")
        c_sign = block.get("client_signoff", "Authorized Client Representative")
        status_note = block.get("status_note", "Subject to client formal onboarding.")

        tbl = doc.add_table(rows=2, cols=2)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        set_table_borders(tbl, theme.border)
        tbl.columns[0].width = Inches(3.25)
        tbl.columns[1].width = Inches(3.25)

        for col_idx, (role_hdr, name_val) in enumerate([("FOR CLIENT", c_sign), ("FOR VENDOR", v_sign)]):
            c_hdr = tbl.rows[0].cells[col_idx]
            set_cell_background(c_hdr, theme.light_bg)
            set_cell_margins(c_hdr, top=100, bottom=100, left=120, right=120)
            p_h = c_hdr.paragraphs[0]
            r = p_h.add_run(role_hdr)
            r.font.name = 'Arial'
            r.font.bold = True
            r.font.size = Pt(9.5)
            r.font.color.rgb = dark_rgb

            c_body = tbl.rows[1].cells[col_idx]
            set_cell_margins(c_body, top=100, bottom=100, left=120, right=120)
            p_b = c_body.paragraphs[0]
            r_b = p_b.add_run(f"Signature: ___________________________\nName: {name_val}\nDate: _______________________________")
            r_b.font.name = 'Calibri'
            r_b.font.size = Pt(9)
            r_b.font.color.rgb = dark_rgb

        p_note = doc.add_paragraph()
        p_note.paragraph_format.space_before = Pt(4)
        p_note.paragraph_format.space_after = Pt(8)
        r_n = p_note.add_run(f"Status Notice: {status_note}")
        r_n.font.name = 'Calibri'
        r_n.font.italic = True
        r_n.font.size = Pt(8.5)
        r_n.font.color.rgb = muted_rgb

    elif b_type == "glossary":
        terms = block.get("terms", [])
        if terms:
            headers = ["Defined Term", "Definition & Operational Context"]
            raw_rows = [[tm.get("term", ""), tm.get("definition", "")] for tm in terms]
            col_widths = compute_docx_col_widths(headers, raw_rows, total_width_inches=6.5)

            tbl = doc.add_table(rows=1, cols=2)
            tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
            tbl.autofit = False
            set_table_borders(tbl, theme.border)
            set_repeat_header(tbl.rows[0])
            set_row_cant_split(tbl.rows[0])

            for idx, col in enumerate(tbl.columns):
                col.width = Inches(col_widths[idx])

            for i, h in enumerate(headers):
                c = tbl.rows[0].cells[i]
                c.width = Inches(col_widths[i])
                set_cell_valign_top(c)
                set_cell_background(c, theme.light_bg)
                set_cell_margins(c, top=100, bottom=100, left=110, right=110)
                p = c.paragraphs[0]
                r = p.add_run(h)
                r.font.name = 'Arial'
                r.font.bold = True
                r.font.size = Pt(9)
                r.font.color.rgb = dark_rgb

            for tm in terms:
                row = tbl.add_row()
                set_row_cant_split(row)
                c1, c2 = row.cells[0], row.cells[1]
                c1.width = Inches(col_widths[0])
                c2.width = Inches(col_widths[1])
                set_cell_valign_top(c1)
                set_cell_valign_top(c2)
                set_cell_margins(c1, top=80, bottom=80, left=110, right=110)
                set_cell_margins(c2, top=80, bottom=80, left=110, right=110)

                p1 = c1.paragraphs[0]
                r1 = p1.add_run(sanitize_table_cell_text(str(tm.get("term", ""))))
                r1.font.name = 'Arial'
                r1.font.bold = True
                r1.font.size = Pt(8.5)
                r1.font.color.rgb = dark_rgb

                p2 = c2.paragraphs[0]
                r2 = p2.add_run(sanitize_table_cell_text(str(tm.get("definition", ""))))
                r2.font.name = 'Calibri'
                r2.font.size = Pt(8.5)
                r2.font.color.rgb = dark_rgb

            p_sp = doc.add_paragraph()
            p_sp.paragraph_format.space_after = Pt(6)

def generate_docx_classic(metadata: Dict[str, Any], theme_name: str = "Clean Document") -> bytes:
    """
    Generates an editable, dynamic DOCX proposal document using clean document styling (Classic Style).
    """
    theme = get_theme(theme_name)
    pr, pg, pb = theme.hex_to_rgb_255(theme.primary)
    sr, sg, sb = theme.hex_to_rgb_255(theme.secondary)
    ar, ag, ab = theme.hex_to_rgb_255(theme.accent)
    mr, mg, mb = theme.hex_to_rgb_255(theme.text_muted)
    dr, dg, db = theme.hex_to_rgb_255(theme.text_dark)

    pr_rgb = RGBColor(pr, pg, pb)
    sr_rgb = RGBColor(sr, sg, sb)
    ar_rgb = RGBColor(ar, ag, ab)
    muted_rgb = RGBColor(mr, mg, mb)
    dark_rgb = RGBColor(dr, dg, db)

    doc = Document()

    # Set page margins (A4 standard: 8.27 x 11.69 inches)
    section = doc.sections[0]
    section.page_width = Inches(8.27)
    section.page_height = Inches(11.69)
    section.top_margin = Inches(0.8)
    section.bottom_margin = Inches(0.8)
    section.left_margin = Inches(0.8)
    section.right_margin = Inches(0.8)

    # Footer: Commercial in confidence left, page number right
    footer = section.footer
    footer_p = footer.paragraphs[0]
    footer_p.text = ""
    f_run1 = footer_p.add_run("Commercial in confidence\t\tPage ")
    f_run1.font.name = 'Calibri'
    f_run1.font.size = Pt(8.5)
    f_run1.font.color.rgb = muted_rgb
    f_elem = parse_xml(r'<w:fldSimple %s w:instr="PAGE"/>' % nsdecls('w'))
    footer_p._p.append(f_elem)

    # =========================================================================
    # 1. CLEAN DOCUMENT COVER HEADER & OVERVIEW
    # =========================================================================
    title = str(metadata.get("proposal_title") or "Technical & Commercial Proposal")
    client = str(metadata.get("client_name") or "[Client]")
    vendor = str(metadata.get("vendor_name") or "[Our Company]")
    version = str(metadata.get("version") or "1.0")
    valid_for = str(metadata.get("valid_for") or "30 Days")
    date_str = str(metadata.get("date") or "")
    exec_pitch = str(metadata.get("executive_pitch") or "")

    # Title (24pt bold)
    p_title = doc.add_paragraph()
    p_title.paragraph_format.space_before = Pt(12)
    p_title.paragraph_format.space_after = Pt(4)
    p_title.paragraph_format.keep_with_next = True
    title_run = p_title.add_run(title)
    title_run.font.name = 'Arial'
    title_run.font.bold = True
    title_run.font.color.rgb = pr_rgb
    title_run.font.size = Pt(24)

    # Metadata line
    p_meta = doc.add_paragraph()
    p_meta.paragraph_format.space_before = Pt(0)
    p_meta.paragraph_format.space_after = Pt(14)
    p_meta.paragraph_format.keep_with_next = True
    meta_parts = [f"Prepared for: {client}", f"Prepared by: {vendor}"]
    if date_str:
        meta_parts.append(f"Date: {date_str}")
    meta_parts.extend([f"Version: {version}", f"Valid for: {valid_for}"])
    r_meta = p_meta.add_run(" | ".join(meta_parts))
    r_meta.font.name = 'Calibri'
    r_meta.font.italic = True
    r_meta.font.size = Pt(9.5)
    r_meta.font.color.rgb = muted_rgb

    # Executive Overview Callout
    if exec_pitch:
        tbl_pitch = doc.add_table(rows=1, cols=1)
        tbl_pitch.alignment = WD_TABLE_ALIGNMENT.CENTER
        tbl_pitch.autofit = False
        tbl_pitch.columns[0].width = Inches(6.5)
        c_pitch = tbl_pitch.rows[0].cells[0]
        set_cell_background(c_pitch, theme.tint)
        set_callout_borders(c_pitch, theme.accent)
        set_cell_margins(c_pitch, top=140, bottom=140, left=180, right=180)
        p_pt = c_pitch.paragraphs[0]
        p_pt.paragraph_format.space_after = Pt(2)
        r_ph = p_pt.add_run("Executive Summary & Engagement Context\n")
        r_ph.font.name = 'Arial'
        r_ph.font.bold = True
        r_ph.font.size = Pt(10.5)
        r_ph.font.color.rgb = pr_rgb
        r_pb = p_pt.add_run(exec_pitch)
        r_pb.font.name = 'Calibri'
        r_pb.font.size = Pt(10)
        r_pb.font.color.rgb = dark_rgb

    # Key Engagement Metadata Table on Cover Page
    status_str = str(metadata.get("status") or "Draft for Client Review")
    prop_id = str(metadata.get("proposal_id") or "PROP-2026-001")
    tbl_meta = doc.add_table(rows=4, cols=4)
    tbl_meta.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl_meta, theme.border)
    tbl_meta.columns[0].width = Inches(1.4)
    tbl_meta.columns[1].width = Inches(1.85)
    tbl_meta.columns[2].width = Inches(1.4)
    tbl_meta.columns[3].width = Inches(1.85)

    meta_rows_docx = [
        ("Client Organization", client, "Proposal Reference", prop_id),
        ("Proposing Entity", vendor, "Document Version", f"v{version}"),
        ("Effective Date", date_str if date_str else "Current", "Commercial Validity", valid_for),
        ("Review Status", status_str, "Delivery Model", "Fixed-Price Milestone Gates"),
    ]
    for r_idx, (h1, v1, h2, v2) in enumerate(meta_rows_docx):
        r = tbl_meta.rows[r_idx]
        for c_idx, (hdr, val) in enumerate([(h1, v1), (h2, v2)]):
            cell_h = r.cells[c_idx * 2]
            cell_v = r.cells[c_idx * 2 + 1]
            set_cell_background(cell_h, theme.light_bg)
            set_cell_margins(cell_h, top=80, bottom=80, left=100, right=100)
            set_cell_margins(cell_v, top=80, bottom=80, left=100, right=100)

            ph = cell_h.paragraphs[0]
            rh = ph.add_run(hdr)
            rh.font.name = 'Arial'
            rh.font.bold = True
            rh.font.size = Pt(8.5)
            rh.font.color.rgb = dark_rgb

            pv = cell_v.paragraphs[0]
            rv = pv.add_run(val)
            rv.font.name = 'Calibri'
            rv.font.size = Pt(8.5)
            rv.font.color.rgb = dark_rgb

    # END OF PAGE 1 (Cover Page is strictly separate)
    doc.add_page_break()

    # =========================================================================
    # 2. SEPARATE TABLE OF CONTENTS (Page 2)
    # =========================================================================
    sections = metadata.get("sections", [])
    if len(sections) > 0:
        p_toc_head = doc.add_paragraph()
        p_toc_head.paragraph_format.space_before = Pt(14)
        p_toc_head.paragraph_format.space_after = Pt(6)
        p_toc_head.paragraph_format.keep_with_next = True
        r_th = p_toc_head.add_run("Table of Contents")
        r_th.font.name = 'Arial'
        r_th.font.bold = True
        r_th.font.size = Pt(14)
        r_th.font.color.rgb = pr_rgb

        tbl_toc = doc.add_table(rows=1, cols=2)
        tbl_toc.alignment = WD_TABLE_ALIGNMENT.CENTER
        set_table_borders(tbl_toc, theme.border)
        set_repeat_header(tbl_toc.rows[0])
        tbl_toc.columns[0].width = Inches(1.0)
        tbl_toc.columns[1].width = Inches(5.5)

        c0, c1 = tbl_toc.rows[0].cells[0], tbl_toc.rows[0].cells[1]
        for c, h in [(c0, "#"), (c1, "Proposal Section")]:
            set_cell_background(c, theme.light_bg)
            set_cell_margins(c, top=80, bottom=80, left=100, right=100)
            p = c.paragraphs[0]
            r = p.add_run(h)
            r.font.name = 'Arial'
            r.font.bold = True
            r.font.size = Pt(9)
            r.font.color.rgb = dark_rgb

        for idx, s in enumerate(sections):
            row = tbl_toc.add_row()
            c_num, c_name = row.cells[0], row.cells[1]
            set_cell_margins(c_num, top=60, bottom=60, left=100, right=100)
            set_cell_margins(c_name, top=60, bottom=60, left=100, right=100)

            p_n = c_num.paragraphs[0]
            rn = p_n.add_run(f"{idx+1:02d}")
            rn.font.name = 'Calibri'
            rn.font.bold = True
            rn.font.size = Pt(9)
            rn.font.color.rgb = dark_rgb

            raw_title = str(s.get("title", ""))
            # Strip redundant section number from title column so it appears only once in the # column
            clean_display_title = re.sub(r'^\s*\d+[\s\.\:\-\)]+\s*', '', raw_title) or raw_title
            p_m = c_name.paragraphs[0]
            rm = p_m.add_run(clean_display_title)
            rm.font.name = 'Calibri'
            rm.font.bold = True
            rm.font.size = Pt(9)
            rm.font.color.rgb = dark_rgb

        # END OF PAGE 2 (Table of Contents page is strictly separate)
        doc.add_page_break()

    # =========================================================================
    # 3. DYNAMIC SECTIONS & BLOCKS (Each section starts on a new page)
    # =========================================================================
    for i, s in enumerate(sections):
        if i > 0:
            p_spacer = doc.add_paragraph()
            p_spacer.paragraph_format.space_before = Pt(14)
            p_spacer.paragraph_format.space_after = Pt(0)

        s_title = s.get("title", f"Section {i+1}")
        p_sec = doc.add_paragraph()
        p_sec.paragraph_format.space_before = Pt(10)
        p_sec.paragraph_format.space_after = Pt(8)
        p_sec.paragraph_format.keep_with_next = True
        add_top_border_to_paragraph(p_sec, theme.border)

        r_sh = p_sec.add_run(f"{i+1:02d}. {s_title}")
        r_sh.font.name = 'Arial'
        r_sh.font.bold = True
        r_sh.font.size = Pt(17.0)
        r_sh.font.color.rgb = pr_rgb

        blocks = s.get("blocks", [])
        for blk in blocks:
            if isinstance(blk, dict) and blk.get("type") in ("subheading", "paragraph"):
                if is_duplicate_section_heading(blk.get("text", ""), s_title):
                    continue
            render_docx_block(
                doc=doc,
                block=blk,
                theme=theme,
                pr_rgb=pr_rgb,
                sr_rgb=sr_rgb,
                ar_rgb=ar_rgb,
                dark_rgb=dark_rgb,
                muted_rgb=muted_rgb
            )

    # Save to buffer
    buffer = io.BytesIO()
    doc.save(buffer)
    docx_bytes = buffer.getvalue()
    return docx_bytes


# =============================================================================
# VOLTRA FORMAT RENDERER
# Matches templates/voltra_reference.docx in structure, styling, bullets & tables
# =============================================================================

def parse_bold_runs(text: str) -> List[Tuple[str, bool]]:
    """
    Parses **bold** markdown tags into (text_slice, is_bold).
    Strips unmatched ** markers if odd number of ** occur.
    """
    if not text:
        return []
    s = str(text)
    # Handle unmatched **: if count is odd, remove trailing **
    if s.count("**") % 2 == 1:
        last_idx = s.rfind("**")
        s = s[:last_idx] + s[last_idx + 2:]

    parts = s.split("**")
    result = []
    for idx, part in enumerate(parts):
        if not part:
            continue
        is_bold = (idx % 2 == 1)
        result.append((part, is_bold))
    return result


def add_voltra_text_runs(
    paragraph,
    text: str,
    default_font: str = "Calibri",
    default_size_pt: float = 11.5,
    default_color: Optional[RGBColor] = None,
    default_bold: bool = False
):
    """
    Appends runs to a paragraph with markdown **bold** parsing,
    unmatched ** stripping, and yellow highlight for unverified estimates.
    """
    parsed = parse_bold_runs(text)
    if not parsed:
        return
    for chunk, is_bold in parsed:
        run = paragraph.add_run(chunk)
        run.font.name = default_font
        run.font.size = Pt(default_size_pt)
        if default_color is not None:
            run.font.color.rgb = default_color
        run.bold = default_bold or is_bold

        # Highlight placeholders and unverified values in yellow
        if any(marker in chunk for marker in [
            "[Unverified Estimate]",
            "to be confirmed",
            "[To be confirmed]"
        ]):
            rPr = run._r.get_or_add_rPr()
            rPr.append(parse_xml(f'<w:highlight {nsdecls("w")} w:val="yellow"/>'))


def add_voltra_bullet(
    doc: Document,
    text: str,
    level: int = 0,
    default_font: str = "Calibri",
    default_size_pt: float = 11.5
):
    """
    Adds a bullet paragraph using List Paragraph style with numPr (numId=47)
    and specified nesting level (0 or 1).
    """
    try:
        p = doc.add_paragraph(style="List Paragraph")
    except Exception:
        p = doc.add_paragraph(style="List Bullet")

    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(2.5)

    pPr = p._p.get_or_add_pPr()
    # Add or update numPr
    numPr = pPr.find(qn('w:numPr'))
    if numPr is None:
        new_numPr = parse_xml(f'<w:numPr {nsdecls("w")}><w:ilvl w:val="{level}"/><w:numId w:val="47"/></w:numPr>')
        pPr.append(new_numPr)
    else:
        ilvl = numPr.find(qn('w:ilvl'))
        if ilvl is not None:
            ilvl.set(qn('w:val'), str(level))
        else:
            numPr.append(parse_xml(f'<w:ilvl {nsdecls("w")} w:val="{level}"/>'))

    add_voltra_text_runs(p, text, default_font=default_font, default_size_pt=default_size_pt)
    return p


def add_voltra_heading(
    doc: Document,
    text: str,
    level: int,
    bookmark_id: int
):
    """
    Adds a section or subsection heading wrapped in bookmarks for Word TOC resolution.
    Heading 2 = Top-level section (16pt bold #0F4761)
    Heading 3 = Subsection (14pt bold #0F4761)
    Heading 4 = Sub-subsection (12pt bold #0F4761)
    """
    style_name = f"Heading {level}"
    try:
        p = doc.add_paragraph(style=style_name)
    except Exception:
        p = doc.add_paragraph()

    p.paragraph_format.keep_with_next = True
    if level == 2:
        p.paragraph_format.space_before = Pt(14)
        p.paragraph_format.space_after = Pt(6)
        font_sz = 17.5
    elif level == 3:
        p.paragraph_format.space_before = Pt(10)
        p.paragraph_format.space_after = Pt(4)
        font_sz = 15.0
    else:
        p.paragraph_format.space_before = Pt(8)
        p.paragraph_format.space_after = Pt(2)
        font_sz = 13.0

    bm_name = f"_Toc{bookmark_id}"
    bm_start = parse_xml(f'<w:bookmarkStart {nsdecls("w")} w:id="{bookmark_id}" w:name="{bm_name}"/>')
    bm_end = parse_xml(f'<w:bookmarkEnd {nsdecls("w")} w:id="{bookmark_id}"/>')

    p._p.append(bm_start)
    add_voltra_text_runs(
        p,
        text,
        default_font="Aptos Display",
        default_size_pt=font_sz,
        default_color=RGBColor(15, 71, 97),
        default_bold=True
    )
    p._p.append(bm_end)
    return p


def render_voltra_table(
    doc: Document,
    headers: List[str],
    rows: List[List[Any]],
    is_cost_or_timeline: bool = False
):
    """
    Renders a table according to Voltra design specifications:
    - Header fill #DAE9F7 with bold text
    - Repeating header row (w:tblHeader)
    - Thin borders (sz='12')
    - Body rows white (#FFFFFF) with thin borders
    - Totals rows bold
    - Cells containing unverified items shaded in yellow #FFD000
    - Column widths distributed across page width
    """
    if not headers and not rows:
        return

    num_cols = len(headers) if headers else (len(rows[0]) if rows else 1)
    num_rows = (1 if headers else 0) + len(rows)
    tbl = doc.add_table(rows=num_rows, cols=num_cols)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False

    # Repeat header row
    if headers:
        set_repeat_header(tbl.rows[0])

    # Borders: top, bottom, left, right, insideH thin sz="12", insideV none
    tblPr = tbl._element.xpath('w:tblPr')
    if tblPr:
        borders = parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            f'<w:top w:val="single" w:sz="12" w:space="0" w:color="000000"/>'
            f'<w:bottom w:val="single" w:sz="12" w:space="0" w:color="000000"/>'
            f'<w:left w:val="single" w:sz="12" w:space="0" w:color="000000"/>'
            f'<w:right w:val="single" w:sz="12" w:space="0" w:color="000000"/>'
            f'<w:insideH w:val="single" w:sz="12" w:space="0" w:color="000000"/>'
            f'<w:insideV w:val="none"/>'
            f'</w:tblBorders>'
        )
        tblPr[0].append(borders)

    # Compute content-aware dynamic column widths
    col_widths = compute_docx_col_widths(headers, rows, total_width_inches=6.5)

    # Balanced padding and font sizes based on column density
    if num_cols >= 6:
        pad_t, pad_b, pad_l, pad_r = 70, 70, 90, 90
        hdr_font_sz, body_font_sz = 8.5, 8.0
    elif num_cols >= 4:
        pad_t, pad_b, pad_l, pad_r = 80, 80, 110, 110
        hdr_font_sz, body_font_sz = 9.0, 8.5
    else:
        pad_t, pad_b, pad_l, pad_r = 100, 100, 130, 130
        hdr_font_sz, body_font_sz = 9.5, 9.0

    col_is_num = [is_numeric_column(headers[c] if c < len(headers) else "", rows, c) for c in range(num_cols)]

    for idx, col in enumerate(tbl.columns):
        if idx < len(col_widths):
            col.width = Inches(col_widths[idx])

    curr_row_idx = 0
    if headers:
        hdr_row = tbl.rows[curr_row_idx]
        set_row_cant_split(hdr_row)
        for c_idx, h_text in enumerate(headers[:num_cols]):
            cell = hdr_row.cells[c_idx]
            cell.width = Inches(col_widths[c_idx])
            set_cell_valign_top(cell)
            set_cell_background(cell, "DAE9F7")
            set_cell_margins(cell, top=pad_t + 20, bottom=pad_b + 20, left=pad_l, right=pad_r)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            if col_is_num[c_idx]:
                p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            else:
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            add_voltra_text_runs(
                p,
                sanitize_table_cell_text(str(h_text or "")),
                default_font="Calibri",
                default_size_pt=hdr_font_sz,
                default_bold=True
            )
        curr_row_idx += 1

    for r_idx, row_vals in enumerate(rows):
        row = tbl.rows[curr_row_idx]
        curr_row_idx += 1
        set_row_cant_split(row)
        is_total_row = (r_idx == len(rows) - 1 and is_cost_or_timeline) or any("total" in str(v).lower() for v in row_vals)
        for c_idx, val in enumerate(row_vals[:num_cols]):
            cell = row.cells[c_idx]
            cell.width = Inches(col_widths[c_idx])
            set_cell_valign_top(cell)
            val_str = str(val if val is not None else "")

            # Highlight unverified estimates with yellow shading
            if any(marker in val_str for marker in [
                "[Unverified Estimate]",
                "to be confirmed"
            ]):
                set_cell_background(cell, "FFD000")
            elif is_total_row:
                set_cell_background(cell, "EEF5FB")
            else:
                set_cell_background(cell, "FFFFFF")

            set_cell_margins(cell, top=pad_t, bottom=pad_b, left=pad_l, right=pad_r)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            if col_is_num[c_idx]:
                p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            else:
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            add_voltra_text_runs(
                p,
                sanitize_table_cell_text(val_str),
                default_font="Calibri",
                default_size_pt=body_font_sz,
                default_bold=is_total_row
            )

    p_sp = doc.add_paragraph()
    p_sp.paragraph_format.space_after = Pt(6)


def create_voltra_toc_sdt(doc: Document, toc_entries: List[Tuple[str, int, int, int]]):
    """
    Constructs a true Word Table of Contents field (TOC \\o "1-9" \\z \\u \\h)
    inside an SDT gallery block, with dot leader tabs at pos=9360 and pre-filled page numbers.
    """
    p_head = doc.add_paragraph()
    p_head.paragraph_format.keep_with_next = True
    p_head.paragraph_format.space_before = Pt(14)
    p_head.paragraph_format.space_after = Pt(10)
    r_th = p_head.add_run("Table of Contents")
    r_th.font.name = "Aptos Display"
    r_th.font.size = Pt(16)
    r_th.font.bold = True
    r_th.font.color.rgb = RGBColor(15, 71, 97)

    sdt = OxmlElement('w:sdt')
    sdtPr = parse_xml(
        f'<w:sdtPr {nsdecls("w")}>'
        f'<w:rPr><w:rStyle w:val="Hyperlink"/></w:rPr>'
        f'<w:docPartObj><w:docPartGallery w:val="Table of Contents"/><w:docPartUnique/></w:docPartObj>'
        f'</w:sdtPr>'
    )
    sdt.append(sdtPr)
    sdtContent = OxmlElement('w:sdtContent')

    for idx, (title, level, bm_id, page_num) in enumerate(toc_entries):
        style_val = "TOC2" if level <= 2 else "TOC3"
        clean_title = (
            str(title or "")
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
        )

        p_xml = (
            f'<w:p {nsdecls("w")}>'
            f'<w:pPr>'
            f'<w:pStyle w:val="{style_val}"/>'
            f'<w:tabs><w:tab w:val="right" w:leader="dot" w:pos="9360"/></w:tabs>'
            f'<w:rPr><w:rStyle w:val="Hyperlink"/></w:rPr>'
            f'</w:pPr>'
        )
        if idx == 0:
            p_xml += (
                f'<w:r><w:fldChar w:fldCharType="begin"/></w:r>'
                f'<w:r><w:instrText xml:space="preserve">TOC \\o "1-9" \\z \\u \\h</w:instrText></w:r>'
                f'<w:r><w:fldChar w:fldCharType="separate"/></w:r>'
            )

        p_xml += (
            f'<w:hyperlink w:anchor="_Toc{bm_id}">'
            f'<w:r><w:rPr><w:rStyle w:val="Hyperlink"/></w:rPr><w:t>{clean_title}</w:t></w:r>'
            f'<w:r><w:tab/></w:r>'
            f'<w:r><w:fldChar w:fldCharType="begin"/></w:r>'
            f'<w:r><w:instrText xml:space="preserve">PAGEREF _Toc{bm_id} \\h</w:instrText></w:r>'
            f'<w:r><w:fldChar w:fldCharType="separate"/></w:r>'
            f'<w:r><w:rPr><w:rStyle w:val="Hyperlink"/></w:rPr><w:t>{page_num}</w:t></w:r>'
            f'<w:r><w:fldChar w:fldCharType="end"/></w:r>'
            f'</w:hyperlink>'
        )

        if idx == len(toc_entries) - 1:
            p_xml += f'<w:r><w:fldChar w:fldCharType="end"/></w:r>'

        p_xml += '</w:p>'
        sdtContent.append(parse_xml(p_xml))

    sdt.append(sdtContent)
    doc._body._body.append(sdt)


def render_voltra_block(
    doc: Document,
    block: Dict[str, Any],
    bm_counter: List[int]
):
    """
    Renders a single content block matching the Voltra format specifications.
    """
    b_type = block.get("type", "paragraph")

    if b_type == "paragraph":
        txt = str(block.get("text", ""))
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(4)
        add_voltra_text_runs(p, txt)

    elif b_type == "subheading":
        txt = str(block.get("text", ""))
        bm_id = bm_counter[0]
        bm_counter[0] += 1
        # If subsection has 2 dots e.g. "5.1.1", use Heading 4, else Heading 3
        dot_count = len(re.findall(r'\b\d+\.\d+\.\d+\b', txt))
        lvl = 4 if dot_count > 0 else 3
        add_voltra_heading(doc, txt, level=lvl, bookmark_id=bm_id)

    elif b_type == "stage_block":
        # Labelled block pattern: Purpose (one line) / Key responsibilities / Business value
        purpose = str(block.get("purpose", ""))
        p_pur = doc.add_paragraph()
        p_pur.paragraph_format.space_before = Pt(4)
        p_pur.paragraph_format.space_after = Pt(2)
        add_voltra_text_runs(p_pur, f"**Purpose:** {purpose}")

        p_resp = doc.add_paragraph()
        p_resp.paragraph_format.space_before = Pt(3)
        p_resp.paragraph_format.space_after = Pt(2)
        add_voltra_text_runs(p_resp, "**Key responsibilities:**")

        responsibilities = block.get("responsibilities", [])
        for item in responsibilities:
            if isinstance(item, dict):
                p_item = str(item.get("text", ""))
                add_voltra_bullet(doc, p_item, level=0)
                for sub in item.get("sub_items", []):
                    add_voltra_bullet(doc, str(sub), level=1)
            else:
                add_voltra_bullet(doc, str(item), level=0)

        p_val = doc.add_paragraph()
        p_val.paragraph_format.space_before = Pt(3)
        p_val.paragraph_format.space_after = Pt(2)
        add_voltra_text_runs(p_val, "**Business value:**")

        biz_val = block.get("business_value", [])
        for val in biz_val:
            add_voltra_bullet(doc, str(val), level=0)

        p_end = doc.add_paragraph()
        p_end.paragraph_format.space_after = Pt(4)

    elif b_type == "labelled_bullets":
        label = str(block.get("label", ""))
        p_lbl = doc.add_paragraph()
        p_lbl.paragraph_format.space_before = Pt(3)
        p_lbl.paragraph_format.space_after = Pt(2)
        add_voltra_text_runs(p_lbl, f"**{label}**")

        items = block.get("items", [])
        for itm in items:
            if isinstance(itm, dict):
                add_voltra_bullet(doc, str(itm.get("text", "")), level=0)
                for sub in itm.get("sub_items", []):
                    add_voltra_bullet(doc, str(sub), level=1)
            else:
                add_voltra_bullet(doc, str(itm), level=0)

    elif b_type in ["bullet_list", "check_list", "assumptions_box"]:
        items = block.get("items", [])
        for itm in items:
            if isinstance(itm, dict):
                add_voltra_bullet(doc, str(itm.get("text", "")), level=0)
                for sub in itm.get("sub_items", []):
                    add_voltra_bullet(doc, str(sub), level=1)
            else:
                add_voltra_bullet(doc, str(itm), level=0)

    elif b_type == "table":
        headers = block.get("headers", [])
        rows = block.get("rows", [])
        render_voltra_table(doc, headers=headers, rows=rows)

    elif b_type == "risk_row":
        raw_risks = block.get("risks", [])
        headers = ["Identified Risk", "Impact Level", "Mitigation Strategy"]
        rows = []
        for r in raw_risks:
            if isinstance(r, dict):
                rows.append([
                    r.get("risk", ""),
                    r.get("impact", "Medium"),
                    r.get("mitigation", "")
                ])
            elif isinstance(r, (list, tuple)):
                rows.append(list(r))
            elif isinstance(r, str):
                rows.append([r, "Medium", ""])
        render_voltra_table(doc, headers=headers, rows=rows)

    elif b_type == "kv_pairs":
        pairs = block.get("pairs", {})
        if isinstance(pairs, dict):
            for k, v in pairs.items():
                p = doc.add_paragraph()
                p.paragraph_format.space_before = Pt(0)
                p.paragraph_format.space_after = Pt(2)
                add_voltra_text_runs(p, f"**{k}:** {v}")
        elif isinstance(pairs, list):
            for item in pairs:
                if isinstance(item, (list, tuple)) and len(item) >= 2:
                    p = doc.add_paragraph()
                    p.paragraph_format.space_before = Pt(0)
                    p.paragraph_format.space_after = Pt(2)
                    add_voltra_text_runs(p, f"**{item[0]}:** {item[1]}")

    elif b_type == "callout":
        title = block.get("title", "")
        txt = block.get("text", "")
        if title:
            p_t = doc.add_paragraph()
            p_t.paragraph_format.space_before = Pt(2)
            p_t.paragraph_format.space_after = Pt(1)
            add_voltra_text_runs(p_t, f"**{title}**")
        p_c = doc.add_paragraph()
        p_c.paragraph_format.space_before = Pt(0)
        p_c.paragraph_format.space_after = Pt(4)
        add_voltra_text_runs(p_c, txt)

    elif b_type == "glossary":
        terms = block.get("terms", [])
        headers = ["Term", "Definition"]
        rows = []
        for tm in terms:
            if isinstance(tm, dict):
                rows.append([tm.get("term", ""), tm.get("definition", "")])
            elif isinstance(tm, (list, tuple)) and len(tm) >= 2:
                rows.append([tm[0], tm[1]])
        render_voltra_table(doc, headers=headers, rows=rows)

    else:
        # Graceful fallback for remaining types (card_grid, milestone_card, etc.)
        txt = str(block.get("text", block.get("title", "")))
        if txt:
            p = doc.add_paragraph()
            add_voltra_text_runs(p, txt)


def generate_docx_voltra(
    metadata: Dict[str, Any],
    theme_name: str = "Voltra Classic",
    page_size: str = "Letter",
    logo_path: Optional[str] = None
) -> bytes:
    """
    Renders a proposal matching the visual design, structure, and styles of
    templates/voltra_reference.docx:
    - Base document opened from templates/voltra_reference.docx (keeping sectPr, styles, numbering)
    - Body cleared completely (never shipping reference text)
    - US Letter or A4 with 1-inch margins
    - Cover page: Title sz=40 Aptos Display Bold, Subtitle sz=28 Aptos Display, Client/Industry/Vendor/Date
    - Real Table of Contents field (w:sdt with TOC \\o "1-9" \\z \\u \\h and bookmarks)
    - w:updateFields enabled in settings.xml
    - Labelled blocks (stage_block, labelled_bullets)
    - Tables with #DAE9F7 header fill, repeating header rows, thin borders
    - Yellow shading #FFD000 for placeholders and unverified values
    - Non-negotiable arithmetic purely in Python
    """
    # 1. Open reference document base or create empty Document
    ref_candidates = [
        os.path.join(os.path.dirname(__file__), "templates", "voltra_reference.docx"),
        os.path.join("templates", "voltra_reference.docx"),
    ]
    ref_path = None
    for cand in ref_candidates:
        if os.path.exists(cand):
            ref_path = cand
            break

    if ref_path:
        doc = Document(ref_path)
        # Clear body while strictly keeping sectPr and styles/numbering
        body_elm = doc._body._body
        for child in list(body_elm):
            if child.tag.endswith('sectPr'):
                continue
            body_elm.remove(child)
    else:
        doc = Document()

    # 2. Add w:updateFields to settings so Word refreshes TOC on open
    try:
        settings = doc.settings._element
        if settings.find(qn('w:updateFields')) is None:
            settings.append(parse_xml(f'<w:updateFields {nsdecls("w")} w:val="true"/>'))
    except Exception:
        pass

    # 3. Configure Page Setup (Letter or A4, 1-inch margins)
    section = doc.sections[0]
    if str(page_size).upper() == "A4":
        section.page_width = Inches(8.27)
        section.page_height = Inches(11.69)
    else:
        section.page_width = Inches(8.5)
        section.page_height = Inches(11.0)

    section.top_margin = Inches(1.0)
    section.bottom_margin = Inches(1.0)
    section.left_margin = Inches(1.0)
    section.right_margin = Inches(1.0)

    # 4. Cover Page Layout
    # Optional user logo: insert if user-provided file exists, otherwise omit entirely.
    # Invariant: NEVER ship the template's original image.
    effective_logo = logo_path or metadata.get("logo_path")
    if not effective_logo:
        for cand in ["logo.png", "logo.jpg", "logo.jpeg", "assets/logo.png", os.path.join(os.path.dirname(__file__), "assets", "logo.png")]:
            if os.path.exists(cand):
                effective_logo = cand
                break
    if effective_logo and os.path.exists(effective_logo):
        p_logo = doc.add_paragraph()
        p_logo.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p_logo.add_run().add_picture(effective_logo, width=Inches(2.2))
        p_sp_after_logo = doc.add_paragraph()
        p_sp_after_logo.paragraph_format.space_after = Pt(24)
    else:
        # Spacer paragraphs to position title on cover page
        for _ in range(5):
            doc.add_paragraph()

    title_text = str(
        metadata.get("proposal_title")
        or metadata.get("title")
        or "Technical & Commercial Proposal"
    )
    subtitle_text = str(
        metadata.get("subtitle")
        or "AI-Powered Automation & Systems Architecture"
    )
    client_name = str(metadata.get("client_name") or metadata.get("client") or "[Client]")
    industry_name = str(
        metadata.get("industry")
        or metadata.get("client_industry")
        or "[To be verified]"
    )
    vendor_name = str(metadata.get("vendor_name") or metadata.get("vendor") or "[Vendor Organization]")
    date_str = str(
        metadata.get("date")
        or metadata.get("today_date")
        or "Current"
    )

    # Document Title: 20pt bold Aptos Display in #0F4761
    p_title = doc.add_paragraph()
    p_title.paragraph_format.space_before = Pt(12)
    p_title.paragraph_format.space_after = Pt(4)
    p_title.paragraph_format.keep_with_next = True
    r_t = p_title.add_run(title_text)
    r_t.font.name = "Aptos Display"
    r_t.font.size = Pt(20)
    r_t.font.bold = True
    r_t.font.color.rgb = RGBColor(15, 71, 97)

    # Document Subtitle: 14pt Aptos Display in #156082
    p_sub = doc.add_paragraph()
    p_sub.paragraph_format.space_before = Pt(2)
    p_sub.paragraph_format.space_after = Pt(18)
    p_sub.paragraph_format.keep_with_next = True
    r_s = p_sub.add_run(subtitle_text)
    r_s.font.name = "Aptos Display"
    r_s.font.size = Pt(14)
    r_s.font.color.rgb = RGBColor(21, 96, 130)

    # Spacers before metadata block
    for _ in range(4):
        doc.add_paragraph()

    # Metadata Block: Client / Industry / Prepared by / Date with bold labels
    meta_items = [
        ("Client:", client_name),
        ("Industry:", industry_name),
        ("Prepared by:", vendor_name),
        ("Date:", date_str)
    ]
    for label, val in meta_items:
        p_m = doc.add_paragraph()
        p_m.paragraph_format.space_before = Pt(0)
        p_m.paragraph_format.space_after = Pt(3)
        add_voltra_text_runs(
            p_m,
            f"**{label}** {val}",
            default_font="Calibri",
            default_size_pt=11.0,
            default_color=RGBColor(38, 38, 38)
        )

    # END OF COVER PAGE
    doc.add_page_break()

    # 5. Build Pre-calculated TOC & Bookmark Registry
    sections = metadata.get("sections", [])
    toc_entries: List[Tuple[str, int, int, int]] = []
    bm_counter = [1000]

    # Pre-calculate estimated page positions for TOC entries
    # Cover = Page 1, TOC = Page 2, Section 1 begins on Page 3
    est_page = 3
    for s_idx, s in enumerate(sections):
        s_title = str(s.get("title", f"Section {s_idx + 1}"))
        bm_id = bm_counter[0]
        bm_counter[0] += 1
        toc_entries.append((s_title, 2, bm_id, est_page))

        # Check for subheadings inside section to include in TOC
        for b in s.get("blocks", []):
            if b.get("type") == "subheading":
                sub_txt = str(b.get("text", ""))
                sub_bm_id = bm_counter[0]
                bm_counter[0] += 1
                toc_entries.append((sub_txt, 3, sub_bm_id, est_page))

        # Major sections start on fresh pages
        est_page += 1

    # Render Table of Contents (Page 2)
    create_voltra_toc_sdt(doc, toc_entries)
    doc.add_page_break()

    # 6. Render Dynamic Numbered Sections (Pages 3+)
    # Reset bm_counter to match TOC bookmark IDs
    bm_counter = [1000]

    for s_idx, s in enumerate(sections):
        if s_idx > 0:
            p_spacer = doc.add_paragraph()
            p_spacer.paragraph_format.space_before = Pt(14)
            p_spacer.paragraph_format.space_after = Pt(0)

        s_title = str(s.get("title", f"Section {s_idx + 1}"))
        bm_id = bm_counter[0]
        bm_counter[0] += 1

        # Add section top-level heading
        add_voltra_heading(doc, s_title, level=2, bookmark_id=bm_id)

        blocks = s.get("blocks", [])
        for blk in blocks:
            if isinstance(blk, dict) and blk.get("type") in ("subheading", "paragraph"):
                if is_duplicate_section_heading(blk.get("text", ""), s_title):
                    continue
            render_voltra_block(doc, blk, bm_counter)

    # Save to buffer
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def generate_docx_cover(
    metadata: Dict[str, Any],
    theme_name: str = "Voltra Classic",
    proposal_style: str = "voltra",
    page_size: str = "Letter",
    logo_path: Optional[str] = None
) -> bytes:
    """
    Primary DOCX Generator dispatcher.
    Defaults to Voltra Format matching templates/voltra_reference.docx.
    Retains classic generator under proposal_style="classic".
    """
    style = str(
        proposal_style
        or metadata.get("proposal_style", "voltra")
    ).lower().strip()

    effective_logo = logo_path or metadata.get("logo_path")

    if style == "classic":
        return generate_docx_classic(metadata, theme_name=theme_name)
    else:
        return generate_docx_voltra(
            metadata=metadata,
            theme_name=theme_name,
            page_size=page_size,
            logo_path=effective_logo
        )

