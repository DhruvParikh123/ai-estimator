"""
Data models and schemas for the Proposal Generation Engine.
Supports 15 block types, Pass A requirements, Traceability Matrix,
Python-computed financials, and document validation reports.
"""
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Literal
from datetime import datetime

# 19 Block Types
BLOCK_TYPES = [
    "paragraph",
    "subheading",
    "bullet_list",
    "check_list",
    "card_grid",
    "callout",
    "table",
    "risk_row",
    "phase_card",
    "milestone_card",
    "flow_diagram",
    "architecture_diagram",
    "timeline_diagram",
    "kv_pairs",
    "assumptions_box",
    "signature_block",
    "glossary",
    "stage_block",
    "labelled_bullets"
]

@dataclass
class RequirementItem:
    id: str
    text: str
    source_quote_short: str = ""

@dataclass
class TraceabilityItem:
    req_id: str
    section_title: str
    status: Literal["Covered", "Partly covered / needs decision", "Partly covered", "Deferred", "Not feasible"]
    reason: str
    stage_deliverable: str = ""

@dataclass
class SectionData:
    id: str
    title: str
    purpose: str
    blocks: List[Dict[str, Any]]

@dataclass
class FinancialLineItem:
    role: str
    hours: float
    rate: float
    line_total: float
    rationale: str

@dataclass
class PaymentMilestone:
    milestone: str
    percentage: float
    amount: float
    trigger_deliverable: str

@dataclass
class ScaleTierCost:
    tier_name: str
    user_volume: str
    estimated_monthly_cost: float
    details: str
    verified: bool = False
    citation: Optional[str] = None

@dataclass
class FinancialModel:
    currency: str
    currency_symbol: str
    line_items: List[FinancialLineItem]
    subtotal: float
    contingency_pct: float
    contingency_amount: float
    total_build_cost: float
    payment_milestones: List[PaymentMilestone]
    scale_tiers: List[ScaleTierCost]
    is_assumed_rates: bool = False
    rate_notes: str = ""

@dataclass
class HeadlineFigures:
    total_build_cost: float
    contingency_amount: float
    timeline_weeks: float
    timeline_range_str: str   # derived from Low and High scenarios
    payment_schedule: List[PaymentMilestone]
    currency_symbol: str
    day_rate: float

@dataclass
class GuaranteeLintHit:
    original_sentence: str
    rewritten_sentence: str
    matched_term: str
    context: str

@dataclass
class ValidationReport:
    unmapped_requirements: List[str] = field(default_factory=list)
    guarantee_lint_hits: List[GuaranteeLintHit] = field(default_factory=list)
    unverified_figures: List[str] = field(default_factory=list)
    open_questions: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    serving_models: Dict[str, str] = field(default_factory=dict)
    rule_violations: List[str] = field(default_factory=list)

@dataclass
class ProposalDocument:
    # Cover Metadata
    proposal_title: str
    subtitle: str
    client_name: str
    vendor_name: str
    proposal_id: str
    date: str
    version: str
    status: str
    category_tags: List[str]
    executive_pitch: str
    suggested_theme: str

    # Ground Truth Requirements (Pass A)
    requirements: List[RequirementItem]

    # Traceability Matrix
    traceability: List[TraceabilityItem]

    # Dynamic Outline & Sections (Pass B & C)
    sections: List[SectionData]

    # Financials (Python arithmetic)
    financials: FinancialModel

    # Validation & Quality Report
    validation_report: ValidationReport

    # Governance & Commercial Validity
    valid_for: str = "30 Days"

    # Comprehensive Cost & WBS Estimate
    estimate: Optional[Dict[str, Any]] = None

    # Optional Revision Change Log
    revision_log: Optional[List[Dict[str, str]]] = None

    # Single Source of Truth Headline Figures
    headline_figures: Optional[HeadlineFigures] = None

    # Internal Notes Markdown (for internal delivery and bid review)
    internal_notes_md: Optional[str] = None

    # Proposal Style ("voltra" | "classic")
    proposal_style: str = "voltra"

    def to_dict(self) -> Dict[str, Any]:
        """Convert document to dict for serialization and legacy compatibility."""
        return {
            "proposal_style": self.proposal_style,
            "proposal_title": self.proposal_title,
            "subtitle": self.subtitle,
            "client_name": self.client_name,
            "vendor_name": self.vendor_name,
            "proposal_id": self.proposal_id,
            "date": self.date,
            "version": self.version,
            "status": self.status,
            "valid_for": self.valid_for,
            "category_tags": self.category_tags,
            "executive_pitch": self.executive_pitch,
            "suggested_theme": self.suggested_theme,
            "requirements": [{"id": r.id, "text": r.text, "source_quote_short": r.source_quote_short} for r in self.requirements],
            "traceability": [{"req_id": t.req_id, "section_title": t.section_title, "status": t.status, "reason": t.reason} for t in self.traceability],
            "sections": [
                {
                    "id": s.id,
                    "title": s.title,
                    "purpose": s.purpose,
                    "blocks": s.blocks
                }
                for s in self.sections
            ],
            "financials": {
                "currency": self.financials.currency,
                "currency_symbol": self.financials.currency_symbol,
                "line_items": [
                    {
                        "role": li.role,
                        "hours": li.hours,
                        "rate": li.rate,
                        "line_total": li.line_total,
                        "rationale": li.rationale
                    }
                    for li in self.financials.line_items
                ],
                "subtotal": self.financials.subtotal,
                "contingency_pct": self.financials.contingency_pct,
                "contingency_amount": self.financials.contingency_amount,
                "total_build_cost": self.financials.total_build_cost,
                "payment_milestones": [
                    {
                        "milestone": pm.milestone,
                        "percentage": pm.percentage,
                        "amount": pm.amount,
                        "trigger_deliverable": pm.trigger_deliverable
                    }
                    for pm in self.financials.payment_milestones
                ],
                "scale_tiers": [
                    {
                        "tier_name": st.tier_name,
                        "user_volume": st.user_volume,
                        "estimated_monthly_cost": st.estimated_monthly_cost,
                        "details": st.details,
                        "verified": st.verified,
                        "citation": st.citation
                    }
                    for st in self.financials.scale_tiers
                ],
                "is_assumed_rates": self.financials.is_assumed_rates,
                "rate_notes": self.financials.rate_notes
            },
            "validation_report": {
                "unmapped_requirements": self.validation_report.unmapped_requirements,
                "guarantee_lint_hits": [
                    {
                        "original_sentence": h.original_sentence,
                        "rewritten_sentence": h.rewritten_sentence,
                        "matched_term": h.matched_term,
                        "context": h.context
                    }
                    for h in self.validation_report.guarantee_lint_hits
                ],
                "unverified_figures": self.validation_report.unverified_figures,
                "open_questions": self.validation_report.open_questions,
                "warnings": self.validation_report.warnings,
                "serving_models": self.validation_report.serving_models,
                "rule_violations": self.validation_report.rule_violations
            },
            "estimate": self.estimate or {},
            "revision_log": self.revision_log or [],
            "headline_figures": {
                "total_build_cost": self.headline_figures.total_build_cost,
                "contingency_amount": self.headline_figures.contingency_amount,
                "timeline_weeks": self.headline_figures.timeline_weeks,
                "timeline_range_str": self.headline_figures.timeline_range_str,
                "currency_symbol": self.headline_figures.currency_symbol,
                "day_rate": self.headline_figures.day_rate
            } if self.headline_figures else None,
            "internal_notes_md": self.internal_notes_md
        }

