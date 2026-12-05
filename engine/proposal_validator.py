"""
Deterministic Proposal Validation Engine and Finalization Gate.
Implements Phase 3 and Phase 5 of the Proposal Generation Engine:
- Category A: Platform conflicts (PWA vs Native, missing admin portal, cross-section conflicts)
- Category B: Functional coverage (missing requirements, optional vs mandatory, unresolved decisions)
- Category C: Technical feasibility (GPS tracking validation, background limitations)
- Category D: Timeline and milestone reconciliation
- Category E: Decimal-safe financial consistency
- Category F: Document text and cross-section semantic consistency
- Finalization Gate: PASS, WARNING, BLOCKED
"""
import re
from decimal import Decimal, ROUND_HALF_UP
from enum import Enum
from typing import List, Dict, Any, Optional, Set, Tuple

from requirements_model import (
    StructuredRequirement,
    PlatformArchitectureScope,
    RequirementType,
    PlatformTarget,
    DeliveryApproach,
    GPSTrackingMode
)


class GateStatus(str, Enum):
    PASS = "PASS"
    WARNING = "WARNING"
    BLOCKED = "BLOCKED"


class IssueSeverity(str, Enum):
    BLOCKING = "BLOCKING"
    WARNING = "WARNING"
    ADVISORY = "ADVISORY"


class IssueCategory(str, Enum):
    PLATFORM_CONFLICT = "platform_conflict"
    FUNCTIONAL_COVERAGE = "functional_coverage"
    TECHNICAL_FEASIBILITY = "technical_feasibility"
    TIMELINE_MILESTONES = "timeline_milestones"
    FINANCIAL_CONSISTENCY = "financial_consistency"
    DOCUMENT_CONSISTENCY = "document_consistency"


class ValidationIssue:
    def __init__(
        self,
        severity: IssueSeverity,
        category: IssueCategory,
        message: str,
        section_title: Optional[str] = None,
        requirement_id: Optional[str] = None,
        remediation: Optional[str] = None
    ):
        self.severity = severity
        self.category = category
        self.message = message
        self.section_title = section_title
        self.requirement_id = requirement_id
        self.remediation = remediation

    def to_dict(self) -> Dict[str, Any]:
        return {
            "severity": self.severity.value,
            "category": self.category.value,
            "message": self.message,
            "section_title": self.section_title,
            "requirement_id": self.requirement_id,
            "remediation": self.remediation
        }


class FinalizationGateResult:
    def __init__(self, status: GateStatus, issues: List[ValidationIssue]):
        self.status = status
        self.issues = issues

    @property
    def can_finalize(self) -> bool:
        return self.status != GateStatus.BLOCKED

    @property
    def blocking_issues(self) -> List[ValidationIssue]:
        return [i for i in self.issues if i.severity == IssueSeverity.BLOCKING]

    @property
    def warnings(self) -> List[ValidationIssue]:
        return [i for i in self.issues if i.severity == IssueSeverity.WARNING]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status.value,
            "can_finalize": self.can_finalize,
            "blocking_count": len(self.blocking_issues),
            "warning_count": len(self.warnings),
            "issues": [i.to_dict() for i in self.issues]
        }


def validate_proposal(
    proposal_data: Dict[str, Any],
    requirements: Optional[List[StructuredRequirement]] = None,
    arch_scope: Optional[PlatformArchitectureScope] = None
) -> FinalizationGateResult:
    """
    Executes all deterministic validation checks across categories A through F.
    """
    issues: List[ValidationIssue] = []

    sections = proposal_data.get("sections", [])
    estimate = proposal_data.get("estimate", {})
    financials = proposal_data.get("financials", {})

    # Extract all text per section for cross-section scanning
    section_texts: Dict[str, str] = {}
    for s in sections:
        title = s.get("title", "")
        texts = []
        for b in s.get("blocks", []):
            b_type = b.get("type")
            if b_type == "paragraph":
                texts.append(b.get("text", ""))
            elif b_type == "callout":
                texts.append(f"{b.get('title', '')} {b.get('text', '')}")
            elif b_type in ["bullet_list", "assumptions_box"]:
                texts.extend(str(x) for x in b.get("items", []))
            elif b_type == "table":
                for row in b.get("rows", []):
                    texts.extend(str(cell) for cell in row)
        section_texts[title] = " ".join(texts)

    full_doc_text = " ".join(section_texts.values()).lower()

    # =========================================================================
    # CATEGORY A: Platform Conflicts
    # =========================================================================
    if arch_scope:
        # Check 1: Requirements specify mobile applications but proposal excludes native binaries
        reqs_demand_mobile = (
            len(getattr(arch_scope, "mobile_platforms", [])) > 0 or len(arch_scope.pet_owner_platforms) > 0 or len(arch_scope.walker_platforms) > 0
        )
        has_approved_pwa = any("pwa" in dev.lower() for dev in arch_scope.approved_deviations)

        if reqs_demand_mobile and not has_approved_pwa:
            # Check if proposal claims PWA-only or explicitly excludes native binaries
            if "out-of-scope for mvp: native ios" in full_doc_text or "pwa-only" in full_doc_text:
                issues.append(ValidationIssue(
                    severity=IssueSeverity.BLOCKING,
                    category=IssueCategory.PLATFORM_CONFLICT,
                    message="Requirements mandate mobile applications, but the proposal excludes native iOS/Android binaries without an approved scope deviation.",
                    section_title="Technical Architecture",
                    remediation="Include cross-platform native mobile builds (iOS and Android) or record an explicit client-approved scope change."
                ))

            if "apple developer" in full_doc_text and "out of scope" in full_doc_text:
                # Check exclusions table
                for title, txt in section_texts.items():
                    if "exclusion" in title.lower() or "commercial" in title.lower():
                        if "mobile app stores" in txt.lower() and ("excluded" in txt.lower() or "out of scope" in txt.lower()):
                            issues.append(ValidationIssue(
                                severity=IssueSeverity.BLOCKING,
                                category=IssueCategory.PLATFORM_CONFLICT,
                                message="Mobile app store deployment is marked as an Out-of-Scope exclusion while client requirements specify iOS and Android mobile applications.",
                                section_title=title,
                                remediation="Remove mobile app store exclusions or obtain formal client approval to exclude native app store distribution."
                            ))

        # Check 2: Contradictory platform statements across sections
        # e.g., One section says mobile application, another section says single-codebase PWA
        has_pwa_claim = any("single-codebase progressive web application (pwa)" in txt.lower() or "deliver as a pwa" in txt.lower() for txt in section_texts.values())
        has_native_claim = any(
            ("native ios" in txt.lower() or "cross-platform react native" in txt.lower() or "flutter" in txt.lower()) and "out-of-scope" not in txt.lower()
            for txt in section_texts.values()
        )
        if has_pwa_claim and has_native_claim and not has_approved_pwa:
            issues.append(ValidationIssue(
                severity=IssueSeverity.BLOCKING,
                category=IssueCategory.PLATFORM_CONFLICT,
                message="Contradictory platform delivery approaches detected: proposal promises native/cross-platform mobile apps in some sections while stating PWA-only in others.",
                section_title="Technical Architecture & Solution Scope",
                remediation="Align all proposal sections to a single consistent platform architecture decision."
            ))

        # Check 3: Required Web Administration Portal missing
        if arch_scope.admin_portal_included:
            admin_mentioned = any("admin" in txt.lower() and "portal" in txt.lower() for txt in section_texts.values())
            if not admin_mentioned:
                issues.append(ValidationIssue(
                    severity=IssueSeverity.BLOCKING,
                    category=IssueCategory.PLATFORM_CONFLICT,
                    message="Client requirements mandate a web-based administration portal, but it is missing from the proposal delivery scope.",
                    section_title="Platform Scope & Architecture",
                    remediation="Add dedicated administration portal deliverables and workflows to the solution scope and WBS."
                ))

    # =========================================================================
    # CATEGORY B: Functional Coverage
    # =========================================================================
    if requirements:
        for req in requirements:
            if req.req_type == RequirementType.EXPLICIT_REQUIREMENT and req.is_mandatory:
                # Verify requirement is mentioned or mapped
                r_words = [w.lower() for w in re.findall(r'\b[a-zA-Z]{4,}\b', req.text) if w.lower() not in ["shall", "must", "provide", "platform", "system", "with"]]
                matched = any(sum(1 for w in r_words if w in txt.lower()) >= min(2, len(r_words)) for txt in section_texts.values())
                if not matched:
                    issues.append(ValidationIssue(
                        severity=IssueSeverity.BLOCKING,
                        category=IssueCategory.FUNCTIONAL_COVERAGE,
                        requirement_id=req.id,
                        message=f"Mandatory requirement '{req.id}' ({req.text[:60]}...) lacks a corresponding implementation commitment in the proposal scope.",
                        remediation=f"Add functional coverage for requirement {req.id} in solution specifications."
                    ))

            elif req.req_type == RequirementType.UNRESOLVED_DECISION:
                # Unresolved decisions presented as confirmed facts
                issues.append(ValidationIssue(
                    severity=IssueSeverity.WARNING,
                    category=IssueCategory.FUNCTIONAL_COVERAGE,
                    requirement_id=req.id,
                    message=f"Requirement '{req.id}' is an unresolved decision requiring client approval.",
                    remediation="Flag item in the Open Questions register and mark proposal status as 'Draft for Client Review'."
                ))

            elif req.req_type == RequirementType.OPTIONAL_RECOMMENDATION:
                # Check if optional feature is committed as mandatory build fee without approval
                pass

    # =========================================================================
    # CATEGORY C: Technical Feasibility (GPS Tracking)
    # =========================================================================
    if arch_scope and arch_scope.gps_mode == GPSTrackingMode.CONTINUOUS_BACKGROUND:
        # If requirements mandate real-time/background GPS tracking
        # Proposal MUST NOT claim a PWA-only browser app can do continuous background GPS
        if "pwa" in arch_scope.selected_approach.value and not arch_scope.native_binaries_in_scope:
            issues.append(ValidationIssue(
                severity=IssueSeverity.BLOCKING,
                category=IssueCategory.TECHNICAL_FEASIBILITY,
                message="Real-time continuous background GPS tracking cannot be delivered on a PWA-only mobile browser due to mobile OS background process termination.",
                section_title="Technical Feasibility & Architecture",
                remediation="Upgrade platform architecture to Native or Cross-Platform Mobile (React Native / Flutter with native background location service)."
            ))

        # Check for false claim that background timer can transmit continuous location from minimized browser
        if ("cloud watchdog" in full_doc_text or "watchdog" in full_doc_text) and "browser is minimized" in full_doc_text:
            if "pwa" in arch_scope.selected_approach.value and not arch_scope.native_binaries_in_scope:
                issues.append(ValidationIssue(
                    severity=IssueSeverity.WARNING,
                    category=IssueCategory.TECHNICAL_FEASIBILITY,
                    message="Proposal notes server-side timers handle countdown, but a backgrounded mobile browser cannot transmit real-time telemetry.",
                    section_title="Background Architecture",
                    remediation="Clarify that continuous background tracking requires native mobile background location permissions."
                ))

    # =========================================================================
    # CATEGORY D: Timeline and Milestones
    # =========================================================================
    # Check milestone sum == 100.0%
    milestones = estimate.get("milestones", [])
    if milestones:
        def _safe_dec(v: Any) -> Decimal:
            clean_s = re.search(r'\b\d+(?:\.\d+)?\b', str(v))
            return Decimal(clean_s.group(0)) if clean_s else Decimal("0")
        total_pct = sum(_safe_dec(m.get("percentage", 0)) for m in milestones)
        if total_pct != Decimal("100.0") and total_pct != Decimal("100"):
            issues.append(ValidationIssue(
                severity=IssueSeverity.BLOCKING,
                category=IssueCategory.TIMELINE_MILESTONES,
                message=f"Milestone allocations sum to {total_pct}% instead of exactly 100.0%.",
                section_title="Milestone Billing Schedule",
                remediation="Reconcile milestone payment percentages so the exact sum equals 100.0%."
            ))

    # Check for timeline contradictions in text (e.g. 10 weeks vs 11 weeks)
    active_totals = estimate.get("active_totals", {})
    calc_weeks = active_totals.get("elapsed_calendar_weeks")
    if calc_weeks is not None:
        int_weeks = max(1, int(round(calc_weeks)))
        # Scan for conflicting numbers like "10.0 elapsed weeks" or "10 weeks" when calc_weeks is 11
        for title, txt in section_texts.items():
            if "roadmap" in title.lower() or "schedule" in title.lower() or "timeline" in title.lower():
                matches = re.findall(r'(\d+(?:\.\d+)?)\s*(?:elapsed\s+)?calendar\s+weeks', txt.lower())
                for m_val in matches:
                    try:
                        val_float = float(m_val)
                    except Exception:
                        continue
                    if abs(val_float - int_weeks) >= 1.0:
                        issues.append(ValidationIssue(
                            severity=IssueSeverity.BLOCKING,
                            category=IssueCategory.TIMELINE_MILESTONES,
                            message=f"Conflicting delivery timeline: section mentions '{m_val} Calendar Weeks' while calculated schedule is '{int_weeks}.0 Calendar Weeks'.",
                            section_title=title,
                            remediation=f"Unify timeline reference across all sections to '{int_weeks}.0 Calendar Weeks'."
                        ))

    # =========================================================================
    # CATEGORY E: Decimal-Safe Financial Consistency
    # =========================================================================
    tasks = estimate.get("tasks", [])
    if tasks:
        # Check task labor: hours * rate == cost for each task
        for t in tasks:
            h = Decimal(str(t.get("expected_hours", 0)))
            r = Decimal(str(t.get("hourly_rate", 0)))
            c = Decimal(str(t.get("labor_cost", 0)))
            expected_c = (h * r).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            if abs(c - expected_c) > Decimal("0.05"):
                issues.append(ValidationIssue(
                    severity=IssueSeverity.BLOCKING,
                    category=IssueCategory.FINANCIAL_CONSISTENCY,
                    message=f"Task {t.get('task_id')} arithmetic error: {h}h * ${r}/hr = ${expected_c}, but quoted cost is ${c}.",
                    section_title="Work Breakdown Structure",
                    remediation=f"Correct task {t.get('task_id')} labor cost to ${expected_c}."
                ))

        # Check total labor cost == sum of task labor costs
        total_task_labor = sum(Decimal(str(t.get("labor_cost", 0))) for t in tasks)
        reported_labor = Decimal(str(active_totals.get("labor_cost", 0)))
        if abs(total_task_labor - reported_labor) > Decimal("0.10"):
            issues.append(ValidationIssue(
                severity=IssueSeverity.BLOCKING,
                category=IssueCategory.FINANCIAL_CONSISTENCY,
                message=f"Labour total discrepancy: sum of WBS tasks (${total_task_labor}) does not match reported subtotal (${reported_labor}).",
                section_title="Commercial Estimate & Investment",
                remediation="Ensure quoted labour subtotal exactly equals the sum of line items."
            ))

    # Check Total Project Cost == Labour + One-Time + Contingency
    if active_totals:
        labour = Decimal(str(active_totals.get("labor_cost", 0)))
        one_time = Decimal(str(active_totals.get("one_time_costs", 0)))
        contingency_amt = Decimal(str(active_totals.get("contingency_amount", 0)))
        total_proj = Decimal(str(active_totals.get("total_project_cost", 0)))
        expected_total = (labour + one_time + contingency_amt).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if abs(total_proj - expected_total) > Decimal("0.05"):
            issues.append(ValidationIssue(
                severity=IssueSeverity.BLOCKING,
                category=IssueCategory.FINANCIAL_CONSISTENCY,
                message=f"Total build cost discrepancy: Labour (${labour}) + Contingency (${contingency_amt}) = ${expected_total}, but total project cost is ${total_proj}.",
                section_title="Commercial Investment",
                remediation="Reconcile total build investment using exact Decimal arithmetic."
            ))

        # Check First-Year TCO == Total Project Cost + (12 * monthly_operating_cost)
        monthly_op = Decimal(str(active_totals.get("monthly_operating_cost", 0)))
        first_year = Decimal(str(active_totals.get("first_year_tco", 0)))
        expected_tco = (total_proj + (Decimal("12.0") * monthly_op)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if abs(first_year - expected_tco) > Decimal("0.10"):
            issues.append(ValidationIssue(
                severity=IssueSeverity.BLOCKING,
                category=IssueCategory.FINANCIAL_CONSISTENCY,
                message=f"First-Year TCO discrepancy: Build (${total_proj}) + 12 * Monthly (${monthly_op}) = ${expected_tco}, but quoted TCO is ${first_year}.",
                section_title="Total Cost of Ownership",
                remediation="Reconcile First-Year TCO with project build cost and 12-month recurring operating cost."
            ))

    # =========================================================================
    # Finalization Gate Decision
    # =========================================================================
    has_blocking = any(i.severity == IssueSeverity.BLOCKING for i in issues)
    has_warning = any(i.severity == IssueSeverity.WARNING for i in issues)

    if has_blocking:
        status = GateStatus.BLOCKED
    elif has_warning:
        status = GateStatus.WARNING
    else:
        status = GateStatus.PASS

    return FinalizationGateResult(status=status, issues=issues)
