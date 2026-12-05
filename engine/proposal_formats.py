"""
Proposal Formatting Styles and Layout Configurations.
Supports multiple distinct, executive proposal templates:
- Professional Corporate
- Simple and Clean
- Modern Business
- Minimalist
- Formal Report
- Detailed Technical Proposal
"""
from dataclasses import dataclass
from typing import Dict, Any, Optional, Tuple, List


@dataclass
class ProposalFormatConfig:
    id: str
    name: str
    badge: str
    icon: str
    description: str
    default_theme: str
    font_body: str
    font_heading: str
    body_font_size: float
    body_leading: float
    h1_font_size: float
    h1_leading: float
    h2_font_size: float
    h2_leading: float
    margin_lr: float
    margin_tb: float
    cover_style: str          # 'corporate', 'clean', 'modern', 'minimalist', 'formal', 'technical'
    table_style: str          # 'corporate', 'clean', 'modern', 'minimalist', 'formal', 'technical'
    accent_bar: bool
    footer_label: str
    preview_colors: List[str] # 3 hex colors for UI preview dots


PROPOSAL_FORMATS: Dict[str, ProposalFormatConfig] = {
    "professional_corporate": ProposalFormatConfig(
        id="professional_corporate",
        name="Professional Corporate",
        badge="Executive Standard",
        icon="🏢",
        description="Authoritative navy/slate corporate design, structured engagement metadata grid, clean executive lines, and formal classification styling.",
        default_theme="Executive Navy",
        font_body="Helvetica",
        font_heading="Helvetica-Bold",
        body_font_size=10.5,
        body_leading=15.5,
        h1_font_size=18.0,
        h1_leading=22.0,
        h2_font_size=13.5,
        h2_leading=17.5,
        margin_lr=45.0,
        margin_tb=48.0,
        cover_style="corporate",
        table_style="corporate",
        accent_bar=True,
        footer_label="CONFIDENTIAL & PROPRIETARY",
        preview_colors=["#0F172A", "#1E40AF", "#0284C7"]
    ),
    "simple_clean": ProposalFormatConfig(
        id="simple_clean",
        name="Simple and Clean",
        badge="Airy & Modern",
        icon="✨",
        description="Minimalist charcoal palette, generous whitespace, airy typography, clean horizontal rules, and high executive readability.",
        default_theme="Clean Document",
        font_body="Helvetica",
        font_heading="Helvetica-Bold",
        body_font_size=10.0,
        body_leading=16.0,
        h1_font_size=17.0,
        h1_leading=21.0,
        h2_font_size=13.0,
        h2_leading=17.0,
        margin_lr=52.0,
        margin_tb=52.0,
        cover_style="clean",
        table_style="clean",
        accent_bar=False,
        footer_label="Commercial in confidence",
        preview_colors=["#1F2328", "#5B6470", "#2F6FD1"]
    ),
    "modern_business": ProposalFormatConfig(
        id="modern_business",
        name="Modern Business",
        badge="Contemporary Tech",
        icon="🚀",
        description="Bold indigo and violet accents, modern typography, high contrast, and dynamic visual card styling.",
        default_theme="Cyber Obsidian",
        font_body="Helvetica",
        font_heading="Helvetica-Bold",
        body_font_size=10.5,
        body_leading=15.0,
        h1_font_size=18.5,
        h1_leading=23.0,
        h2_font_size=14.0,
        h2_leading=18.0,
        margin_lr=42.0,
        margin_tb=45.0,
        cover_style="modern",
        table_style="modern",
        accent_bar=True,
        footer_label="Enterprise Proposal Document",
        preview_colors=["#18181B", "#6366F1", "#8B5CF6"]
    ),
    "minimalist": ProposalFormatConfig(
        id="minimalist",
        name="Minimalist",
        badge="Monochrome & Sharp",
        icon="⚪",
        description="Uncluttered Nordic layout, subtle hairline dividers, monochromatic balance, and refined typography.",
        default_theme="Nordic Minimalist",
        font_body="Helvetica",
        font_heading="Helvetica-Bold",
        body_font_size=10.0,
        body_leading=15.5,
        h1_font_size=16.5,
        h1_leading=20.5,
        h2_font_size=12.5,
        h2_leading=16.5,
        margin_lr=56.0,
        margin_tb=56.0,
        cover_style="minimalist",
        table_style="minimalist",
        accent_bar=False,
        footer_label="Confidential",
        preview_colors=["#27272A", "#71717A", "#D97706"]
    ),
    "formal_report": ProposalFormatConfig(
        id="formal_report",
        name="Formal Report",
        badge="Authoritative Voltra",
        icon="📜",
        description="Traditional executive dossier, deep teal and navy tones, comprehensive metadata table, and structured sections.",
        default_theme="Voltra Classic",
        font_body="Helvetica",
        font_heading="Helvetica-Bold",
        body_font_size=11.0,
        body_leading=16.0,
        h1_font_size=17.5,
        h1_leading=22.0,
        h2_font_size=13.5,
        h2_leading=17.5,
        margin_lr=72.0,
        margin_tb=72.0,
        cover_style="formal",
        table_style="formal",
        accent_bar=True,
        footer_label="Commercial in confidence",
        preview_colors=["#0F4761", "#156082", "#FFD000"]
    ),
    "detailed_technical": ProposalFormatConfig(
        id="detailed_technical",
        name="Detailed Technical Proposal",
        badge="Engineering Focus",
        icon="⚙️",
        description="Technical emerald and graphite palette, compact high-density specs, structured data badges, and rigorous tables.",
        default_theme="Tech Emerald",
        font_body="Helvetica",
        font_heading="Helvetica-Bold",
        body_font_size=9.5,
        body_leading=14.0,
        h1_font_size=16.5,
        h1_leading=20.5,
        h2_font_size=12.5,
        h2_leading=16.5,
        margin_lr=40.0,
        margin_tb=42.0,
        cover_style="technical",
        table_style="technical",
        accent_bar=True,
        footer_label="TECHNICAL SPECIFICATION & COMMERCIAL PROPOSAL",
        preview_colors=["#064E3B", "#059669", "#10B981"]
    ),
}


def normalize_proposal_format(style_input: Any) -> str:
    """
    Normalizes any style input string or legacy key to a canonical format id.
    Guarantees backward compatibility with legacy 'voltra' and 'classic' strings.
    """
    if not style_input:
        return "professional_corporate"
    s = str(style_input).lower().strip().replace(" ", "_").replace("-", "_")
    if s in PROPOSAL_FORMATS:
        return s
    if "corporate" in s or "professional" in s:
        return "professional_corporate"
    if "clean" in s or "simple" in s:
        return "simple_clean"
    if "modern" in s or "business" in s:
        return "modern_business"
    if "minimal" in s:
        return "minimalist"
    if "technical" in s or "detail" in s:
        return "detailed_technical"
    if "formal" in s or "voltra" in s:
        return "formal_report"
    if "classic" in s:
        return "simple_clean"
    return "professional_corporate"


def get_format_config(style_input: Any) -> ProposalFormatConfig:
    """Returns the ProposalFormatConfig for the given style input with safe fallback."""
    norm_id = normalize_proposal_format(style_input)
    return PROPOSAL_FORMATS.get(norm_id, PROPOSAL_FORMATS["professional_corporate"])


def list_proposal_formats() -> List[Dict[str, Any]]:
    """Returns a list of format dictionaries ready for serialization into templates and JSON APIs."""
    result = []
    for f in PROPOSAL_FORMATS.values():
        result.append({
            "id": f.id,
            "name": f.name,
            "badge": f.badge,
            "icon": f.icon,
            "description": f.description,
            "default_theme": f.default_theme,
            "preview_colors": f.preview_colors,
            "heading_font": f.font_heading,
            "body_size": f.body_font_size,
            "margin_pt": f.margin_lr,
            "cover_style": f.cover_style,
        })
    return result
