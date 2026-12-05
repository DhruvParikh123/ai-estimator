"""
Requirement Version Comparison PDF Report Generator
Generates an enterprise-grade PDF report comparing two document versions of a project.
Includes executive metrics, change tables with color indicators, impact analysis, and technical details.
"""

import io
import os
from datetime import datetime
from typing import Dict, Any, List

try:
    from reportlab.lib.pagesizes import letter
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
        HRFlowable,
    )
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import inch
except ImportError:
    letter = colors = SimpleDocTemplate = Paragraph = Spacer = Table = TableStyle = PageBreak = KeepTogether = HRFlowable = getSampleStyleSheet = ParagraphStyle = inch = None
    class DummyCanvas: pass
    canvas = type('canvas', (), {'Canvas': DummyCanvas})


class NumberedCanvas(canvas.Canvas):
    """Two-pass canvas for total page count and professional running footer."""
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
            self.draw_page_decorations(num_pages)
            canvas.Canvas.showPage(self)
        canvas.Canvas.save(self)

    def draw_page_decorations(self, page_count: int):
        self.saveState()
        self.setFont("Helvetica", 8)
        self.setFillColor(colors.HexColor("#64748B"))
        
        # Running top header (pages > 1)
        if self._pageNumber > 1:
            self.setStrokeColor(colors.HexColor("#CBD5E1"))
            self.setLineWidth(0.5)
            self.line(40, letter[1] - 40, letter[0] - 40, letter[1] - 40)
            self.drawString(40, letter[1] - 34, "Requirement Version Comparison & Impact Report")
            self.drawRightString(letter[0] - 40, letter[1] - 34, datetime.now().strftime("%B %d, %Y"))

        # Running bottom footer on all pages
        self.setStrokeColor(colors.HexColor("#CBD5E1"))
        self.setLineWidth(0.5)
        self.line(40, 42, letter[0] - 40, 42)
        
        self.drawString(40, 30, "AI Proposal Engine | Document Version Control & Traceability")
        self.drawRightString(letter[0] - 40, 30, f"Page {self._pageNumber} of {page_count}")
        self.restoreState()


def build_comparison_pdf_bytes(
    project_name: str,
    client_name: str,
    vendor_name: str,
    source_label: str,
    target_label: str,
    source_filename: str,
    target_filename: str,
    comparison_data: Dict[str, Any],
    ai_impact: Dict[str, Any],
) -> bytes:
    """Generates the PDF report as raw bytes."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        leftMargin=40,
        rightMargin=40,
        topMargin=50,
        bottomMargin=55,
    )

    styles = getSampleStyleSheet()

    # Brand Colors matching application theme
    PRIMARY_COLOR = colors.HexColor("#3A0F34")
    SECONDARY_COLOR = colors.HexColor("#27845B")
    TEXT_DARK = colors.HexColor("#1E293B")
    TEXT_MUTED = colors.HexColor("#64748B")
    BORDER_COLOR = colors.HexColor("#E2E8F0")

    # Change Status Colors
    COLOR_ADDED_BG = colors.HexColor("#DEF7EC")
    COLOR_ADDED_TXT = colors.HexColor("#03543F")
    COLOR_MOD_BG = colors.HexColor("#E1EFFE")
    COLOR_MOD_TXT = colors.HexColor("#1E429F")
    COLOR_REM_BG = colors.HexColor("#FDE8E8")
    COLOR_REM_TXT = colors.HexColor("#9B1C1C")
    COLOR_UNC_BG = colors.HexColor("#F3F4F6")
    COLOR_UNC_TXT = colors.HexColor("#374151")

    # Typography styles
    styles.add(ParagraphStyle(
        name="DocTitle",
        fontName="Helvetica-Bold",
        fontSize=20,
        leading=24,
        textColor=PRIMARY_COLOR,
    ))
    styles.add(ParagraphStyle(
        name="DocSubtitle",
        fontName="Helvetica",
        fontSize=11,
        leading=15,
        textColor=TEXT_MUTED,
    ))
    styles.add(ParagraphStyle(
        name="SectionHeader",
        fontName="Helvetica-Bold",
        fontSize=13,
        leading=17,
        textColor=PRIMARY_COLOR,
        spaceBefore=14,
        spaceAfter=6,
    ))
    styles.add(ParagraphStyle(
        name="CardTitle",
        fontName="Helvetica-Bold",
        fontSize=10,
        leading=13,
        textColor=PRIMARY_COLOR,
    ))
    styles.add(ParagraphStyle(
        name="CardBody",
        fontName="Helvetica",
        fontSize=9,
        leading=12,
        textColor=TEXT_DARK,
    ))
    styles.add(ParagraphStyle(
        name="TableCellText",
        fontName="Helvetica",
        fontSize=8,
        leading=10.5,
        textColor=TEXT_DARK,
    ))
    styles.add(ParagraphStyle(
        name="TableCellBold",
        fontName="Helvetica-Bold",
        fontSize=8,
        leading=10.5,
        textColor=TEXT_DARK,
    ))
    styles.add(ParagraphStyle(
        name="TableHead",
        fontName="Helvetica-Bold",
        fontSize=8.5,
        leading=11,
        textColor=colors.white,
    ))
    styles.add(ParagraphStyle(
        name="BadgeText",
        fontName="Helvetica-Bold",
        fontSize=7.5,
        leading=9,
        alignment=1,  # Center
    ))

    story = []

    # 1. Title Banner
    story.append(Paragraph("Requirement Version Comparison Report", styles["DocTitle"]))
    story.append(Spacer(1, 3))
    story.append(Paragraph(
        f"<b>Project:</b> {project_name} &nbsp;|&nbsp; <b>Client:</b> {client_name} &nbsp;|&nbsp; <b>Vendor:</b> {vendor_name}",
        styles["DocSubtitle"]
    ))
    story.append(Spacer(1, 8))
    story.append(HRFlowable(width="100%", thickness=1.5, color=PRIMARY_COLOR, spaceBefore=2, spaceAfter=12))

    # 2. Version Metadata Table
    ver_meta_data = [
        [
            Paragraph("<b>Comparison Scope:</b>", styles["TableCellBold"]),
            Paragraph(f"Baseline (<b>{source_label}</b>) vs Revised (<b>{target_label}</b>)", styles["TableCellText"]),
            Paragraph("<b>Generated Date:</b>", styles["TableCellBold"]),
            Paragraph(datetime.now().strftime("%Y-%m-%d %H:%M"), styles["TableCellText"]),
        ],
        [
            Paragraph("<b>Previous File:</b>", styles["TableCellBold"]),
            Paragraph(source_filename or "Baseline Requirement Document", styles["TableCellText"]),
            Paragraph("<b>Updated File:</b>", styles["TableCellBold"]),
            Paragraph(target_filename or "Revised Requirement Document", styles["TableCellText"]),
        ]
    ]
    t_meta = Table(ver_meta_data, colWidths=[100, 165, 95, 172])
    t_meta.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
        ("BOX", (0, 0), (-1, -1), 0.5, BORDER_COLOR),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER_COLOR),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(t_meta)
    story.append(Spacer(1, 14))

    # 3. KPI Metrics Summary Cards
    counts = comparison_data.get("counts", {})
    cost_impact = comparison_data.get("cost_impact", {})
    timeline = comparison_data.get("timeline_changes", {})

    metrics_data = [
        [
            Paragraph("<b>TOTAL REQS</b>", styles["BadgeText"]),
            Paragraph("<b>ADDED</b>", styles["BadgeText"]),
            Paragraph("<b>MODIFIED</b>", styles["BadgeText"]),
            Paragraph("<b>REMOVED</b>", styles["BadgeText"]),
            Paragraph("<b>UNCHANGED</b>", styles["BadgeText"]),
            Paragraph("<b>SCOPE DELTA</b>", styles["BadgeText"]),
        ],
        [
            Paragraph(f"<font size=14 color='#3A0F34'><b>{counts.get('total', 0)}</b></font>", styles["BadgeText"]),
            Paragraph(f"<font size=14 color='#03543F'><b>{counts.get('added', 0)}</b></font>", styles["BadgeText"]),
            Paragraph(f"<font size=14 color='#1E429F'><b>{counts.get('modified', 0)}</b></font>", styles["BadgeText"]),
            Paragraph(f"<font size=14 color='#9B1C1C'><b>{counts.get('removed', 0)}</b></font>", styles["BadgeText"]),
            Paragraph(f"<font size=14 color='#374151'><b>{counts.get('unchanged', 0)}</b></font>", styles["BadgeText"]),
            Paragraph(f"<font size=14 color='#3A0F34'><b>{counts.get('scope_change_pct', 0)}%</b></font>", styles["BadgeText"]),
        ]
    ]
    t_metrics = Table(metrics_data, colWidths=[88, 88, 88, 88, 88, 100])
    t_metrics.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EDE8EC")),
        ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#F8FAFC")),
        ("BOX", (0, 0), (-1, -1), 0.5, BORDER_COLOR),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER_COLOR),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
    ]))
    story.append(t_metrics)
    story.append(Spacer(1, 14))

    # 4. Executive Impact & Effort Overview
    story.append(Paragraph("Executive Change Synthesis & Project Impact", styles["SectionHeader"]))
    exec_summary_text = ai_impact.get("executive_summary", "")
    story.append(Paragraph(exec_summary_text, styles["CardBody"]))
    story.append(Spacer(1, 8))

    impact_box_data = [
        [
            Paragraph("<b>Labor Hours Impact:</b>", styles["TableCellBold"]),
            Paragraph(f"{cost_impact.get('additional_hours', 0):+.1f} Hours", styles["TableCellText"]),
            Paragraph("<b>Estimated Cost Delta:</b>", styles["TableCellBold"]),
            Paragraph(f"{cost_impact.get('formatted_cost_delta', '$0.00')}", styles["TableCellText"]),
            Paragraph("<b>Timeline Shift:</b>", styles["TableCellBold"]),
            Paragraph(f"{timeline.get('calendar_weeks_delta', 0.0):+.1f} Weeks", styles["TableCellText"]),
        ]
    ]
    t_impact_box = Table(impact_box_data, colWidths=[105, 75, 100, 75, 85, 90])
    t_impact_box.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F1F5F9")),
        ("BOX", (0, 0), (-1, -1), 0.5, PRIMARY_COLOR),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(t_impact_box)
    story.append(Spacer(1, 16))

    # 5. Detailed Requirement Comparison Table
    story.append(Paragraph("Requirement-by-Requirement Comparison Matrix", styles["SectionHeader"]))
    
    table_rows = [
        [
            Paragraph("Req ID", styles["TableHead"]),
            Paragraph(f"{source_label} Baseline Requirement", styles["TableHead"]),
            Paragraph(f"{target_label} Updated Requirement", styles["TableHead"]),
            Paragraph("Change Type", styles["TableHead"]),
            Paragraph("Scope / Dev Impact", styles["TableHead"]),
        ]
    ]

    all_items = comparison_data.get("all_items", [])
    row_styles = [
        ("BACKGROUND", (0, 0), (-1, 0), PRIMARY_COLOR),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BOX", (0, 0), (-1, -1), 0.5, BORDER_COLOR),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER_COLOR),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]

    for idx, item in enumerate(all_items, start=1):
        c_type = item["change_type"]
        
        # Color coding
        if c_type == "Added":
            bg = COLOR_ADDED_BG
            badge_color = COLOR_ADDED_TXT
        elif c_type == "Modified":
            bg = COLOR_MOD_BG
            badge_color = COLOR_MOD_TXT
        elif c_type == "Removed":
            bg = COLOR_REM_BG
            badge_color = COLOR_REM_TXT
        else:
            bg = COLOR_UNC_BG
            badge_color = COLOR_UNC_TXT

        row_styles.append(("BACKGROUND", (0, idx), (-1, idx), bg))

        prev_desc = item.get("previous_description", "—")
        if len(prev_desc) > 180:
            prev_desc = prev_desc[:177] + "..."
        
        upd_desc = item.get("updated_description", "—")
        if len(upd_desc) > 180:
            upd_desc = upd_desc[:177] + "..."

        impact_txt = item.get("diff_summary", "")
        if item.get("estimated_hours_delta"):
            impact_txt += f" ({item['estimated_hours_delta']:+}h)"

        table_rows.append([
            Paragraph(f"<b>{item.get('req_id', '')}</b>", styles["TableCellBold"]),
            Paragraph(prev_desc, styles["TableCellText"]),
            Paragraph(upd_desc, styles["TableCellText"]),
            Paragraph(f"<font color='{badge_color.hexval()}'><b>{c_type}</b></font>", styles["TableCellBold"]),
            Paragraph(impact_txt, styles["TableCellText"]),
        ])

    t_diff = Table(table_rows, colWidths=[55, 160, 160, 65, 92], repeatRows=1)
    t_diff.setStyle(TableStyle(row_styles))
    story.append(t_diff)
    story.append(Spacer(1, 16))

    # 6. AI-Powered Change Impact Deep Dive
    itemized = ai_impact.get("itemized_analyses", [])
    if itemized:
        story.append(KeepTogether([
            Paragraph("AI-Powered Change Impact Analysis", styles["SectionHeader"]),
            Paragraph("Systematic architectural and engineering consequence breakdown for identified requirement adjustments:", styles["DocSubtitle"]),
            Spacer(1, 6),
        ]))

        for item in itemized:
            confirmed = item.get("confirmed_change", {})
            estimated = item.get("ai_estimated_impact", {})
            c_type = item.get("change_type", "")

            badge_hex = "#03543F" if c_type == "Added" else ("#1E429F" if c_type == "Modified" else "#9B1C1C")

            detail_rows = [
                [
                    Paragraph(f"<font color='{badge_hex}'><b>[{c_type}] {item.get('req_id')}: {item.get('title')}</b></font>", styles["CardTitle"]),
                    Paragraph(f"<b>Est. Effort:</b> {estimated.get('engineering_hours', 0):+} hrs", styles["TableCellBold"]),
                ],
                [
                    Paragraph(f"<b>Confirmed Client Delta:</b> {confirmed.get('what_changed', '')}", styles["TableCellText"]),
                    Paragraph(f"<b>Timeline:</b> {estimated.get('timeline_impact', '')}", styles["TableCellText"]),
                ],
                [
                    Paragraph(f"<b>Why Important:</b> {estimated.get('why_important', '')}", styles["TableCellText"]),
                    Paragraph(f"<b>Affected Modules:</b> {', '.join(estimated.get('affected_modules', []))}", styles["TableCellText"]),
                ],
                [
                    Paragraph(f"<b>Architecture & Schema:</b> {estimated.get('architecture_modification', '')}", styles["TableCellText"]),
                    Paragraph(f"<b>Cost Delta:</b> {estimated.get('technical_financial_impact', '')}", styles["TableCellText"]),
                ],
            ]

            t_detail = Table(detail_rows, colWidths=[370, 162])
            t_detail.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ]))
            story.append(t_detail)
            story.append(Spacer(1, 8))

    # Build the document using the NumberedCanvas
    doc.build(story, canvasmaker=NumberedCanvas)
    return buffer.getvalue()
