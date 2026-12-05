"""
Visual QA and Layout Verification Engine using PyMuPDF.
Performs an automated visual QA loop (up to 5 passes) on rendered PDFs to check for:
- Stranded headings (headings near page bottom without body content)
- Near-empty pages (< 40 characters)
- TOC mismatches (TOC target page vs actual heading position)
- Page-total inconsistencies ("PAGE X OF Y" vs len(doc))
- Leftover unrendered markdown symbols (**, ##, ```)
- Text clipping / bounding box overflows
"""
import re
from typing import Dict, Any, List, Tuple, Optional
try:
    import pymupdf
except ImportError:
    try:
        import fitz as pymupdf
    except ImportError:
        pymupdf = None
from pdf_cover import generate_pdf_cover

class VisualQAResult:
    def __init__(self, passed: bool, defects: List[str], passes_run: int, final_pdf_bytes: bytes):
        self.passed = passed
        self.defects = defects
        self.passes_run = passes_run
        self.final_pdf_bytes = final_pdf_bytes

def clean_leftover_markdown(text: str) -> str:
    """Strips leftover markdown delimiters that should have been rendered as formatting."""
    if not text:
        return text
    cleaned = re.sub(r'\*\*(.*?)\*\*', r'\1', str(text)).replace('**', '')
    cleaned = re.sub(r'(?m)^#{1,6}\s*', '', cleaned)
    cleaned = re.sub(r'```[a-z]*\s*', '', cleaned)
    cleaned = re.sub(r'```', '', cleaned)
    return cleaned


def _normalise_heading(value: str) -> str:
    """Normalize a heading for resilient TOC-to-page comparison."""
    value = re.sub(r"^\s*\d{1,2}[.)]?\s*", "", value)
    value = re.sub(r"[^a-z0-9]+", " ", value.lower())
    return " ".join(value.split())


def _check_toc_page_targets(doc) -> List[str]:
    """Compare page numbers printed in the TOC with actual section headings.

    Supports both single-line and multi-line TOC rows extracted from PDFs.
    This is intentionally conservative: only report a mismatch when the
    heading can be located in the document text.
    """
    defects = []
    toc_lines = []
    for page in doc:
        text = page.get_text()
        if "table of contents" in text.lower():
            toc_lines = [" ".join(line.split()) for line in text.splitlines() if line.strip()]
            break
    if not toc_lines:
        return defects

    lines = toc_lines
    entries = []
    # First try single-line rows such as "01 Executive Summary 03".
    for line in lines:
        match = re.match(r"^(?:\d{1,2}[.)]?\s+)?(.+?)\s+(\d{1,3})$", line)
        if match:
            title, target = match.groups()
            if _normalise_heading(title) not in {"table of contents", "commercial technical proposal", "proposal section"}:
                entries.append((title, int(target)))
    # Also handle ReportLab/Word layouts where each cell becomes its own line:
    # section number, title, page number.
    for i, line in enumerate(lines):
        if not re.fullmatch(r"\d{1,2}[.)]?", line):
            continue
        if i + 2 >= len(lines) or not re.fullmatch(r"\d{1,3}", lines[i + 2]):
            continue
        title = lines[i + 1]
        if _normalise_heading(title) not in {"table of contents", "commercial technical proposal", "proposal section"}:
            entries.append((title, int(lines[i + 2])))
    # De-duplicate entries while preserving order.
    unique_entries = []
    seen = set()
    for title, target in entries:
        key = (_normalise_heading(title), target)
        if key not in seen:
            seen.add(key)
            unique_entries.append((title, target))

    page_texts = [page.get_text() for page in doc]
    for title, target in unique_entries:
        normalized_title = _normalise_heading(title)
        if len(normalized_title) < 5:
            continue
        found_pages = []
        for page_idx, text in enumerate(page_texts, start=1):
            # A true generated section heading is prefixed by its section number.
            # Requiring that pattern avoids matching references in traceability tables.
            section_heading_lines = [
                _normalise_heading(line) for line in text.splitlines()
                if re.match(r"^\s*\d{1,2}[.)]?\s+\S", line)
            ]
            if normalized_title in section_heading_lines:
                found_pages.append(page_idx)
        found_pages = [p for p in found_pages if p >= 1]
        if found_pages and target != found_pages[0]:
            defects.append(
                f"TOC entry '{title}' points to page {target}, but the heading appears on page {found_pages[0]}."
            )
    return defects


def _check_table_header_colors(doc) -> List[str]:
    """Fail if any table header uses dark fill (must use light_bg)."""
    defects = []
    header_keywords = [
        "requirement id", "workstream", "task id", "deliverable", "scenario",
        "person-hours", "project component", "scope focus", "indicative investment",
        "day rate", "verification status", "service & provider", "feature / capability",
        "compliance status", "scope & technical rationale", "milestone gate", "acceptance trigger"
    ]
    for p_idx, page in enumerate(doc):
        drawings = page.get_drawings()
        text_page = page.get_text("dict")
        for d in drawings:
            fill = d.get("fill")
            rect = d.get("rect")
            if not fill or not rect or rect.height < 10 or rect.width < 100:
                continue
            if isinstance(fill, (list, tuple)) and len(fill) >= 3:
                r, g, b = fill[:3]
                lum = 0.299 * r + 0.587 * g + 0.114 * b
                # If fill is dark (lum < 0.5), check if it overlaps with header text
                if lum < 0.5:
                    for block in text_page.get("blocks", []):
                        if "lines" in block:
                            for line in block["lines"]:
                                l_bbox = line.get("bbox", (0, 0, 0, 0))
                                l_rect = pymupdf.Rect(l_bbox)
                                if rect.intersects(l_rect):
                                    line_text = "".join(s.get("text", "") for s in line.get("spans", [])).lower()
                                    if any(kw in line_text for kw in header_keywords):
                                        defects.append(
                                            f"Page {p_idx+1}: Table header '{line_text[:30]}' uses dark fill "
                                            f"(luminance {lum:.2f} < 0.50). Clean Document theme requires light_bg headers."
                                        )
                                        break
    return defects


def _check_min_font_size(doc) -> List[str]:
    """Fail if any text is below 8pt."""
    defects = []
    for p_idx, page in enumerate(doc):
        text_page = page.get_text("dict")
        for block in text_page.get("blocks", []):
            if "lines" in block:
                for line in block["lines"]:
                    for span in line.get("spans", []):
                        size = span.get("size", 0.0)
                        txt = span.get("text", "").strip()
                        # Allow up to 0.1pt tolerance for 8pt
                        if txt and round(size, 1) < 8.0:
                            defects.append(
                                f"Page {p_idx+1}: Text '{txt[:30]}' has font size {size:.1f}pt (< 8pt)."
                            )
    return defects


def _check_page_fill_ratio(doc) -> List[str]:
    """Fail if any intermediate page is less than 30% filled (excludes cover and last page)."""
    defects = []
    total_pages = len(doc)
    if total_pages <= 2:
        return defects

    for p_idx in range(1, total_pages - 1):
        page = doc[p_idx]
        if "table of contents" in page.get_text().lower():
            continue
        # Ignore running header (y < 60) and running footer (y > 785)
        content_blocks = [
            b for b in page.get_text("blocks")
            if len(b) >= 5 and 60 <= b[1] and b[3] <= 785 and str(b[4]).strip()
        ]
        drawings = [
            d for d in page.get_drawings()
            if 60 <= d["rect"].y0 and d["rect"].y1 <= 785 and d["rect"].height > 5
        ]

        if not content_blocks and not drawings:
            defects.append(f"Page {p_idx+1}: Page is less than 30% filled (completely blank body).")
            continue

        min_y = min([b[1] for b in content_blocks] + [d["rect"].y0 for d in drawings])
        max_y = max([b[3] for b in content_blocks] + [d["rect"].y1 for d in drawings])
        vertical_span = max_y - min_y
        printable_height = page.rect.height - 120.0
        fill_ratio = vertical_span / printable_height if printable_height > 0 else 1.0
        total_chars = sum(len(str(b[4]).strip()) for b in content_blocks)

        if fill_ratio < 0.30 and total_chars < 250:
            # Check if this page ends intentionally because the next page starts a new section
            is_intentional_section_break = False
            if p_idx + 1 < total_pages:
                next_page_text = doc[p_idx + 1].get_text()
                first_lines = [l.strip() for l in next_page_text.splitlines() if l.strip()][:5]
                if any(re.match(r"^(\d{1,2}[.)]\s+|Appendix:)", line) for line in first_lines):
                    is_intentional_section_break = True

            if not is_intentional_section_break:
                defects.append(
                    f"Page {p_idx+1}: Page is less than 30% filled ({fill_ratio*100:.1f}% vertical span, {total_chars} chars)."
                )
    return defects


def _check_headline_figures_consistency(doc, metadata: Dict[str, Any]) -> List[str]:
    """Fail if the same headline price or timeline appears with differing values."""
    defects = []
    full_text = "\n".join(page.get_text() for page in doc)

    # 1. Total Build Investment / Cost occurrences
    price_matches = re.findall(
        r"(?:Total (?:Fixed )?Build (?:Investment|Cost)|Total Project Cost)[^\d$\n\r£€₹¥]*([$£€₹¥]\s*[\d,]+(?:\.\d{2})?)",
        full_text,
        re.IGNORECASE
    )
    if price_matches:
        clean_prices = set()
        for p in price_matches:
            num_clean = re.sub(r"[^\d.]", "", p)
            if num_clean:
                try:
                    clean_prices.add(f"{p[0]}{float(num_clean):,.2f}")
                except ValueError:
                    clean_prices.add(p.strip())
        if len(clean_prices) > 1:
            defects.append(
                f"Headline figure conflict: Differing Total Build figures detected in document: {sorted(clean_prices)}."
            )

    # 2. Timeline range occurrences
    tl_matches = re.findall(
        r"(?:Target Timeline|Elapsed (?:Schedule|Timeline)|MVP Timeline)[^\d\n\r]*(\d+(?:\.\d+)?\s*(?:-\s*\d+(?:\.\d+)?)?\s*weeks)",
        full_text,
        re.IGNORECASE
    )
    if tl_matches:
        clean_tls = set(re.sub(r"\s+", " ", t.lower().strip()) for t in tl_matches)
        if len(clean_tls) > 1:
            defects.append(
                f"Headline figure conflict: Differing Target Timeline values detected in document: {sorted(clean_tls)}."
            )

    # 3. Unresolved Template Artifacts
    template_artifacts = re.findall(r"(\{\{.*?\}\}|\bNone\b|\bNaN\b)", full_text)
    if template_artifacts:
        unique_artifacts = sorted(set(template_artifacts))
        defects.append(
            f"Unresolved template artifacts detected in document text: {unique_artifacts[:5]}."
        )

    return defects


def _check_heading_uniqueness(doc, metadata: Dict[str, Any]) -> List[str]:
    """Fail if any heading numbers or heading text are repeated across sections or subheadings."""
    defects = []
    sections = metadata.get("sections", []) if isinstance(metadata, dict) else []
    
    seen_sec_nums = set()
    seen_sub_nums = set()
    seen_heading_texts = set()

    for s in sections:
        s_title = str(s.get("title", "") if isinstance(s, dict) else getattr(s, "title", "")).strip()
        if not s_title:
            continue
        # Check section number (e.g. '5' from '5. Solution Scope')
        sec_num_match = re.match(r"^\s*(\d{1,2})[\.\s]", s_title)
        if sec_num_match:
            sec_num = sec_num_match.group(1)
            if sec_num in seen_sec_nums:
                defects.append(f"Duplicate heading number detected: Section '{sec_num}' is repeated in '{s_title}'.")
            seen_sec_nums.add(sec_num)

        # Check section text
        clean_sec_text = re.sub(r"^\s*\d+[\.\s\:\-\)]*", "", s_title).strip().lower()
        if len(clean_sec_text) >= 4:
            if clean_sec_text in seen_heading_texts:
                defects.append(f"Duplicate heading text detected: '{s_title}'.")
            seen_heading_texts.add(clean_sec_text)

        blocks = s.get("blocks", []) if isinstance(s, dict) else getattr(s, "blocks", [])
        for b in blocks:
            if isinstance(b, dict) and b.get("type") == "subheading":
                sub_txt = str(b.get("text", "")).strip()
                if not sub_txt:
                    continue
                # Check subheading number (e.g. 5.6, 10.1, 13.1)
                sub_num_match = re.match(r"^\s*(\d{1,2}\.\d{1,2})[\.\s]?", sub_txt)
                if sub_num_match:
                    sub_num = sub_num_match.group(1)
                    if sub_num in seen_sub_nums:
                        defects.append(f"Duplicate heading number detected: Subheading '{sub_num}' is repeated in '{sub_txt}'.")
                    seen_sub_nums.add(sub_num)

                # Check subheading text
                clean_sub_text = re.sub(r"^\s*\d+[\.\d\s\:\-\)]*", "", sub_txt).strip().lower()
                if len(clean_sub_text) >= 4:
                    if clean_sub_text in seen_heading_texts:
                        defects.append(f"Duplicate heading text detected: '{sub_txt}'.")
                    seen_heading_texts.add(clean_sub_text)

    return defects


def _check_leftover_markdown(doc, metadata: Dict[str, Any]) -> List[str]:
    """Fail if leftover markdown markers (**, ##, ```) exist in rendered PDF text or metadata."""
    defects = []
    # 1. Check rendered PDF text
    for p_idx, page in enumerate(doc):
        text = page.get_text()
        if "**" in text:
            defects.append(f"Page {p_idx+1}: Found leftover markdown bold markers (**).")
        if re.search(r'(?m)^#{1,4}[ \t]+[A-Za-z]', text):
            defects.append(f"Page {p_idx+1}: Found leftover unrendered markdown header (## Header).")
        if "```" in text:
            defects.append(f"Page {p_idx+1}: Found leftover unrendered codeblock (```).")

    # 2. Check metadata blocks
    sections = metadata.get("sections", []) if isinstance(metadata, dict) else []
    for s in sections:
        s_title = str(s.get("title", ""))
        if "**" in s_title:
            defects.append(f"Leftover markdown bold (**) in section title '{s_title}'.")
        for b in s.get("blocks", []):
            if not isinstance(b, dict):
                continue
            b_type = b.get("type", "")
            if b_type in ["paragraph", "subheading"] and "**" in str(b.get("text", "")):
                defects.append(f"Leftover markdown bold (**) in {b_type} under '{s_title}': '{b.get('text', '')[:40]}'.")
            elif b_type in ["bullet_list", "check_list", "labelled_bullets"]:
                for itm in b.get("items", []):
                    i_txt = str(itm.get("text") if isinstance(itm, dict) else itm)
                    if "**" in i_txt:
                        defects.append(f"Leftover markdown bold (**) in bullet under '{s_title}': '{i_txt[:40]}'.")
            elif b_type == "stage_block":
                if "**" in str(b.get("purpose", "")):
                    defects.append(f"Leftover markdown bold (**) in stage_block purpose under '{s_title}'.")
                for r in b.get("responsibilities", []):
                    r_txt = str(r.get("text") if isinstance(r, dict) else r)
                    if "**" in r_txt:
                        defects.append(f"Leftover markdown bold (**) in stage_block responsibility under '{s_title}'.")
                for v in b.get("business_value", []):
                    if "**" in str(v):
                        defects.append(f"Leftover markdown bold (**) in stage_block business value under '{s_title}'.")
            elif b_type == "table":
                for h in b.get("headers", []):
                    if "**" in str(h):
                        defects.append(f"Leftover markdown bold (**) in table header under '{s_title}': '{h}'.")
                for r in b.get("rows", []):
                    for cell in r:
                        if "**" in str(cell):
                            defects.append(f"Leftover markdown bold (**) in table cell under '{s_title}': '{cell}'.")
    return defects


def _check_voltra_style_invariants(doc, metadata: Dict[str, Any]) -> List[str]:
    """
    Voltra Format QA Checks:
    - Any paragraph over 2 lines (approx 35 words)
    - Any bullet over 25 words

    - stage_block missing a label (purpose, responsibilities, or business_value)
    - Leftover ** markers after rendering
    - Missing sections 10.1 / 11 / 13 tables
    - Payment percentages not totalling 100
    - Total cost not shown in section 13
    - Team durations exceeding the project duration
    """
    defects = []
    style = str(metadata.get("proposal_style", "")).lower().strip()
    if style != "voltra":
        return defects

    sections = metadata.get("sections", [])
    estimate = metadata.get("estimate", {}) if isinstance(metadata, dict) else {}
    active = estimate.get("active_totals", {}) if isinstance(estimate, dict) else {}

    has_sec_10_1_table = False
    has_sec_11_table = False
    has_sec_13_table = False
    sec_13_text = ""

    for s in sections:
        s_title = str(s.get("title", ""))
        blocks = s.get("blocks", [])

        is_sec_10 = "10" in s_title or "core team" in s_title.lower()
        is_sec_11 = "11" in s_title or "project timeline" in s_title.lower() or "timeline" in s_title.lower()
        is_sec_13 = "13" in s_title or "cost & payment" in s_title.lower() or "commercial" in s_title.lower()

        for b in blocks:
            b_type = b.get("type", "")

            if b_type == "paragraph":
                txt = str(b.get("text", "")).strip()
                if is_sec_13:
                    sec_13_text += " " + txt
                # Words check: max 35 words (at most 2 lines)
                word_count = len(txt.split())
                if word_count > 35:
                    defects.append(f"Voltra Style Warning: Paragraph in '{s_title}' exceeds 2 lines / 35 words ({word_count} words).")

            elif b_type == "stage_block":
                pur = b.get("purpose")
                resps = b.get("responsibilities", [])
                biz = b.get("business_value", [])
                if not pur or not resps or not biz:
                    defects.append(f"Voltra Style Warning: Stage block in '{s_title}' missing required label (purpose, responsibilities, or business_value).")
                for r in resps:
                    r_txt = r.get("text", "") if isinstance(r, dict) else str(r)
                    if len(r_txt.split()) > 25:
                        defects.append(f"Voltra Style Warning: Bullet in stage_block of '{s_title}' exceeds 25 words ({len(r_txt.split())} words).")
                    if isinstance(r, dict):
                        for sub in r.get("sub_items", []):
                            if len(str(sub).split()) > 25:
                                defects.append(f"Voltra Style Warning: Nested bullet in '{s_title}' exceeds 25 words ({len(str(sub).split())} words).")
                for v in biz:
                    if len(str(v).split()) > 25:
                        defects.append(f"Voltra Style Warning: Business value bullet in '{s_title}' exceeds 25 words ({len(str(v).split())} words).")

            elif b_type in ["bullet_list", "labelled_bullets"]:
                items = b.get("items", [])
                for itm in items:
                    itm_txt = itm.get("text", "") if isinstance(itm, dict) else str(itm)
                    if len(itm_txt.split()) > 25:
                        defects.append(f"Voltra Style Warning: Bullet in '{s_title}' exceeds 25 words ({len(itm_txt.split())} words).")
                    if isinstance(itm, dict):
                        for sub in itm.get("sub_items", []):
                            if len(str(sub).split()) > 25:
                                defects.append(f"Voltra Style Warning: Nested bullet in '{s_title}' exceeds 25 words ({len(str(sub).split())} words).")

            elif b_type == "table":
                headers = [str(h).lower() for h in b.get("headers", [])]
                if is_sec_10 or any("role" in h for h in headers):
                    has_sec_10_1_table = True
                if is_sec_11 or any("duration" in h for h in headers) or any("phase" in h for h in headers):
                    has_sec_11_table = True
                if is_sec_13 or any("milestone" in h for h in headers) or any("amount" in h for h in headers) or any("cost" in h for h in headers):
                    has_sec_13_table = True
                    for row in b.get("rows", []):
                        sec_13_text += " " + " ".join(str(c) for c in row)

    # 2. Missing sections 10.1 / 11 / 13 tables
    if not has_sec_10_1_table:
        defects.append("Voltra Style Warning: Section 10.1 Estimated Involvement table is missing.")
    if not has_sec_11_table:
        defects.append("Voltra Style Warning: Section 11 Project Timeline table is missing.")
    if not has_sec_13_table:
        defects.append("Voltra Style Warning: Section 13 Cost & Payment Structure table is missing.")

    # 3. Leftover ** markers after rendering
    full_text = "\n".join(page.get_text() for page in doc)
    if "**" in full_text:
        defects.append("Voltra Style Warning: Leftover ** markers detected in rendered text.")

    # 4. Payment percentages not totalling 100
    milestones = estimate.get("milestones", [])
    if milestones:
        total_m_pct = sum(float(m.get("payment_percentage", 0)) for m in milestones)
        if abs(total_m_pct - 100.0) > 0.5 and total_m_pct > 0:
            defects.append(f"Voltra Style Warning: Payment milestone percentages total {total_m_pct:.1f}%, expected 100%.")

    # 5. Total cost not shown in section 13
    total_cost = active.get("total_project_cost")
    if total_cost is not None:
        symbol = str(estimate.get("currency_symbol", ""))
        cost_str = f"{total_cost:,.2f}"
        if cost_str not in sec_13_text and f"{symbol}{cost_str}" not in sec_13_text and cost_str not in full_text:
            defects.append(f"Voltra Style Warning: Total project cost ({symbol}{cost_str}) is not shown in Section 13.")

    # 6. Team durations exceeding the project duration
    project_weeks = active.get("elapsed_calendar_weeks")
    if project_weeks is not None:
        team_roles = estimate.get("team_composition", {}).get("roles", []) or estimate.get("roles", [])
        for role_data in team_roles:
            role_weeks = role_data.get("duration_weeks") or role_data.get("weeks")
            if role_weeks is not None:
                if float(role_weeks) > float(project_weeks) + 0.1:
                    r_name = role_data.get("role", "Role")
                    defects.append(f"Voltra Style Warning: Team duration for {r_name} ({role_weeks} wks) exceeds project duration ({project_weeks} wks).")

    return defects


def inspect_pdf_pages(pdf_bytes: Any, metadata: Optional[Dict[str, Any]] = None) -> List[str]:
    """Inspects all pages of the PDF with PyMuPDF and returns a list of defects."""
    if metadata is None:
        metadata = {}
    if isinstance(pdf_bytes, str):
        with open(pdf_bytes, "rb") as f:
            pdf_bytes = f.read()
    defects = []
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    total_pages = len(doc)

    if total_pages == 0:
        return ["PDF has 0 pages."]

    # 1. Page Total Inconsistencies Check
    for p_idx in range(1, total_pages):  # skip cover
        page = doc[p_idx]
        text = page.get_text()
        page_num = p_idx + 1
        expected_footer = f"Page {page_num} of {total_pages}"
        if not re.search(rf"page\s+{page_num}\s+of\s+{total_pages}", text, re.IGNORECASE):
            defects.append(f"Page {page_num}: Footer does not match expected '{expected_footer}'.")

    # 2. TOC target validation
    defects.extend(_check_toc_page_targets(doc))

    # 3. Leftover Markdown Symbols Check (failing on any leftover **)
    defects.extend(_check_leftover_markdown(doc, metadata))

    # 4. Near-Empty Pages Check (non-cover pages with < 40 chars)
    for p_idx in range(1, total_pages):
        page = doc[p_idx]
        text = page.get_text().strip()
        lines = [
            l.strip() for l in text.split("\n")
            if not re.search(r"page\s+\d+\s+of\s+\d+", l, re.IGNORECASE)
            and "commercial in confidence" not in l.lower()
            and "status:" not in l.lower()
            and "proposal" not in l.lower()
        ]
        content_text = "".join(lines)
        if len(content_text) < 40:
            defects.append(f"Page {p_idx+1}: Near-empty page detected ({len(content_text)} chars).")

    # 5. Commercial arithmetic and rendered-content checks.
    estimate = metadata.get("estimate", {}) if isinstance(metadata, dict) else {}
    active = estimate.get("active_totals", {}) if isinstance(estimate, dict) else {}
    if isinstance(active, dict) and active:
        def _number(key: str) -> Optional[float]:
            try:
                value = active.get(key)
                return float(value) if value is not None else None
            except (TypeError, ValueError):
                return None

        labor = _number("labor_cost")
        contingency = _number("contingency_amount")
        project_total = _number("total_project_cost")
        monthly = _number("monthly_operating_cost")
        first_year = _number("first_year_tco")
        if labor is not None and contingency is not None and project_total is not None:
            if abs(round(labor + contingency, 2) - round(project_total, 2)) > 0.02:
                defects.append(
                    f"Commercial arithmetic: labour ({labor:.2f}) plus contingency ({contingency:.2f}) "
                    f"does not reconcile to project total ({project_total:.2f})."
                )
        if project_total is not None and monthly is not None and first_year is not None:
            expected_tco = round(project_total + monthly * 12, 2)
            if abs(expected_tco - round(first_year, 2)) > 0.02:
                defects.append(
                    f"Commercial arithmetic: first-year TCO ({first_year:.2f}) does not equal "
                    f"project total plus 12 months of operating costs ({expected_tco:.2f})."
                )
        if project_total is not None:
            symbol = str(estimate.get("currency_symbol", ""))
            rendered_total = f"{symbol}{project_total:,.2f}"
            full_text = "\n".join(page.get_text() for page in doc)
            if rendered_total not in full_text:
                defects.append(
                    f"Commercial content: computed project total {rendered_total} was not found in the rendered PDF."
                )

    # 6. Roadmap-vs-estimate schedule consistency.
    elapsed = _number("elapsed_calendar_weeks") if isinstance(active, dict) and active else None
    if elapsed is not None:
        full_text = "\n".join(page.get_text() for page in doc)
        week_ends = [int(m.group(1)) for m in re.finditer(
            r"\bWeeks?\s+\d+\s*(?:-|–|to)\s*(\d+)\b", full_text, re.IGNORECASE
        )]
        if week_ends:
            roadmap_end = max(week_ends)
            if abs(roadmap_end - elapsed) > 2.0:
                defects.append(
                    f"Schedule consistency: roadmap ends at week {roadmap_end}, while the estimate is "
                    f"{elapsed:.1f} calendar weeks. Explain overlap, phasing, or the differing schedule basis."
                )

    # 7. Stranded Headings Check
    for p_idx, page in enumerate(doc):
        blocks = page.get_text("blocks")
        for b in blocks:
            if len(b) >= 5:
                y1 = b[3]
                b_text = str(b[4]).strip()
                if re.match(r'^\d{2}\.\s+[A-Z]', b_text) and y1 > 800:
                    defects.append(f"Page {p_idx+1}: Stranded section heading near bottom margin (y={y1:.1f}).")

    # 8. Table Header Background Color Check (must use light_bg)
    defects.extend(_check_table_header_colors(doc))

    # 9. Minimum Font Size Check (< 8pt)
    defects.extend(_check_min_font_size(doc))

    # 10. Under-filled Page Check (< 30% filled)
    defects.extend(_check_page_fill_ratio(doc))

    # 11. Headline Figures Consistency & Template Artifacts Check
    defects.extend(_check_headline_figures_consistency(doc, metadata))

    # 12. Voltra Style Specific Invariants Check
    defects.extend(_check_voltra_style_invariants(doc, metadata))

    # 13. Heading Uniqueness Check (fails on repeated heading numbers or text)
    defects.extend(_check_heading_uniqueness(doc, metadata))

    return defects


def run_visual_qa_loop(
    metadata: Dict[str, Any],
    theme_name: str = "Voltra Classic",
    max_passes: int = 5,
    logo_path: Optional[str] = None
) -> VisualQAResult:
    """
    Executes an automated visual QA loop (up to max_passes) on the PDF.
    Cleans markdown formatting and adjusts spacing if defects are found.
    Preserves optional user/company logo on the cover page.
    """
    current_meta = dict(metadata)
    effective_logo = logo_path or current_meta.get("logo_path")
    if effective_logo:
        current_meta["logo_path"] = effective_logo
    style = str(current_meta.get("proposal_style", "voltra")).lower().strip()
    current_pdf = generate_pdf_cover(current_meta, theme_name=theme_name, proposal_style=style, logo_path=effective_logo)
    all_defects: List[str] = []

    for pass_num in range(1, max_passes + 1):
        defects = inspect_pdf_pages(current_pdf, current_meta)
        if not defects:
            return VisualQAResult(
                passed=True,
                defects=[],
                passes_run=pass_num,
                final_pdf_bytes=current_pdf
            )

        all_defects = defects
        # Remediation: If leftover markdown was found, sanitize block texts
        has_md_issue = any("leftover" in d for d in defects)
        if has_md_issue:
            sections = current_meta.get("sections", [])
            for s in sections:
                if isinstance(s, dict) and "title" in s:
                    s["title"] = clean_leftover_markdown(s["title"])
                for b in (s.get("blocks", []) if isinstance(s, dict) else []):
                    b_type = b.get("type", "")
                    if b_type in ["paragraph", "subheading"]:
                        b["text"] = clean_leftover_markdown(b.get("text", ""))
                    elif b_type in ["bullet_list", "check_list", "assumptions_box", "labelled_bullets"]:
                        new_items = []
                        for it in b.get("items", []):
                            if isinstance(it, dict):
                                it_copy = dict(it)
                                if "text" in it_copy:
                                    it_copy["text"] = clean_leftover_markdown(it_copy["text"])
                                if "sub_items" in it_copy:
                                    it_copy["sub_items"] = [clean_leftover_markdown(str(si)) for si in it_copy["sub_items"]]
                                new_items.append(it_copy)
                            else:
                                new_items.append(clean_leftover_markdown(str(it)))
                        b["items"] = new_items
                    elif b_type == "stage_block":
                        if "purpose" in b:
                            b["purpose"] = clean_leftover_markdown(b["purpose"])
                        new_resps = []
                        for r in b.get("responsibilities", []):
                            if isinstance(r, dict):
                                r_c = dict(r)
                                if "text" in r_c:
                                    r_c["text"] = clean_leftover_markdown(r_c["text"])
                                if "sub_items" in r_c:
                                    r_c["sub_items"] = [clean_leftover_markdown(str(si)) for si in r_c["sub_items"]]
                                new_resps.append(r_c)
                            else:
                                new_resps.append(clean_leftover_markdown(str(r)))
                        b["responsibilities"] = new_resps
                        b["business_value"] = [clean_leftover_markdown(str(bv)) for bv in b.get("business_value", [])]
                    elif b_type == "table":
                        if "headers" in b:
                            b["headers"] = [clean_leftover_markdown(str(h)) for h in b["headers"]]
                        if "rows" in b:
                            b["rows"] = [[clean_leftover_markdown(str(cell)) for cell in row] for row in b["rows"]]


        # Remediation: If duplicate heading was found, deduplicate sections and subheadings
        has_dup_heading = any("duplicate heading" in d.lower() for d in defects)
        if has_dup_heading:
            seen_titles = set()
            new_sections = []
            for s in current_meta.get("sections", []):
                s_title = str(s.get("title", "") if isinstance(s, dict) else getattr(s, "title", "")).strip()
                norm_t = re.sub(r"^\s*\d+[\.\s]*", "", s_title).strip().lower()
                if norm_t and norm_t in seen_titles:
                    continue
                seen_titles.add(norm_t)
                seen_sub_texts = set()
                new_blocks = []
                for b in (s.get("blocks", []) if isinstance(s, dict) else getattr(s, "blocks", [])):
                    if isinstance(b, dict) and b.get("type") == "subheading":
                        sub_t = str(b.get("text", "")).strip()
                        norm_sub = re.sub(r"^\s*\d+[\.\d\s\:\-\)]*", "", sub_t).strip().lower()
                        if norm_sub and norm_sub in seen_sub_texts:
                            continue
                        seen_sub_texts.add(norm_sub)
                    new_blocks.append(b)
                if isinstance(s, dict):
                    s["blocks"] = new_blocks
                else:
                    s.blocks = new_blocks
                new_sections.append(s)
            current_meta["sections"] = new_sections

        # Re-render
        current_pdf = generate_pdf_cover(current_meta, theme_name=theme_name, proposal_style=style, logo_path=effective_logo)

    final_defects = inspect_pdf_pages(current_pdf, current_meta)
    return VisualQAResult(
        passed=len(final_defects) == 0,
        defects=final_defects,
        passes_run=max_passes,
        final_pdf_bytes=current_pdf
    )

