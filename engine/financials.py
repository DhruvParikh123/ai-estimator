"""
Pure Python Financial and Commercial Arithmetic Engine.
Ensures zero LLM calculation errors. All subtotals, contingency,
payment milestone amounts, and scale tiers are strictly calculated in Python.
"""
from typing import List, Dict, Any, Optional
from decimal import Decimal, ROUND_HALF_UP
from engine_models import (
    FinancialLineItem,
    PaymentMilestone,
    ScaleTierCost,
    FinancialModel,
    HeadlineFigures
)

def to_decimal(val: Any) -> Decimal:
    """Converts a number or numeric string to Decimal."""
    if isinstance(val, Decimal):
        return val
    return Decimal(str(val))

def quantize_currency(val: Decimal) -> float:
    """Rounds Decimal to 2 decimal places using ROUND_HALF_UP and returns float."""
    return float(val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))



CURRENCY_SYMBOLS = {
    "USD": "$",
    "GBP": "£",
    "EUR": "€",
    "CAD": "$",
    "AUD": "$",
    "INR": "₹",
    "$": "$",
    "£": "£",
    "€": "€",
}

DEFAULT_ROLE_RATES = {
    "Lead Solutions Architect": 140.0,
    "Principal Architect": 150.0,
    "Senior Full-Stack Engineer": 115.0,
    "Full-Stack Engineer": 95.0,
    "Senior Mobile / PWA Engineer": 120.0,
    "Cloud DevOps & Infrastructure Engineer": 125.0,
    "Security & Compliance Engineer": 135.0,
    "Lead QA / Automation Engineer": 90.0,
    "UI/UX Designer": 95.0,
    "Technical Project Manager / Scrum Master": 105.0,
    "Default": 110.0
}

def get_symbol_for_currency(currency_code_or_symbol: str) -> str:
    cleaned = currency_code_or_symbol.strip().upper()
    return CURRENCY_SYMBOLS.get(cleaned, currency_code_or_symbol.strip())

def match_role_rate(role_title: str, user_rates: Optional[Dict[str, float]] = None, blended_rate: Optional[float] = None) -> float:
    if blended_rate and blended_rate > 0:
        return float(blended_rate)
    
    rates = user_rates or DEFAULT_ROLE_RATES
    role_lower = role_title.lower()
    
    # Check exact match
    for k, v in rates.items():
        if k.lower() == role_lower:
            return float(v)
            
    # Check substring match
    for k, v in rates.items():
        if k.lower() in role_lower or role_lower in k.lower():
            return float(v)
            
    return float(rates.get("Default", 110.0))

def compute_financial_model(
    raw_effort_items: List[Dict[str, Any]],
    currency: str = "USD",
    blended_rate: Optional[float] = None,
    user_rates: Optional[Dict[str, float]] = None,
    contingency_pct: float = 12.0,
    raw_milestones: Optional[List[Dict[str, Any]]] = None,
    raw_scale_tiers: Optional[List[Dict[str, Any]]] = None,
    raw_third_party: Optional[List[Dict[str, Any]]] = None
) -> FinancialModel:
    """
    Computes rigorous financial model with 100% Python arithmetic.
    """
    currency_symbol = get_symbol_for_currency(currency)
    is_assumed = blended_rate is None and (user_rates is None or len(user_rates) == 0)
    
    # 1. Line Items
    line_items: List[FinancialLineItem] = []
    for item in raw_effort_items:
        role = item.get("role") or item.get("category") or "Engineering Specialist"
        try:
            hours = float(item.get("hours") or item.get("estimated_hours") or 80.0)
        except (ValueError, TypeError):
            hours = 80.0
            
        rate = match_role_rate(role, user_rates=user_rates, blended_rate=blended_rate)
        line_total_dec = (to_decimal(hours) * to_decimal(rate)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        line_total = float(line_total_dec)
        rationale = item.get("rationale") or item.get("deliverable_coverage") or "Core engineering workstream"
        
        line_items.append(FinancialLineItem(
            role=role,
            hours=hours,
            rate=rate,
            line_total=line_total,
            rationale=rationale
        ))
        
    subtotal_dec = sum((to_decimal(li.line_total) for li in line_items), Decimal("0.00")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    contingency_dec = (subtotal_dec * (to_decimal(contingency_pct) / Decimal("100.0"))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    total_build_dec = (subtotal_dec + contingency_dec).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    subtotal = float(subtotal_dec)
    contingency_amount = float(contingency_dec)
    total_build_cost = float(total_build_dec)
    
    # 2. Payment Milestones
    payment_milestones: List[PaymentMilestone] = []
    if raw_milestones and len(raw_milestones) > 0:
        # Normalize percentages
        total_pct = sum(float(m.get("percentage", 0)) for m in raw_milestones)
        if total_pct <= 0:
            total_pct = 100.0
            
        allocated_so_far_dec = Decimal("0.00")
        for i, m in enumerate(raw_milestones):
            raw_pct = float(m.get("percentage", 0))
            normalized_pct = round((raw_pct / total_pct) * 100.0, 1) if total_pct != 100.0 else raw_pct
            
            if i == len(raw_milestones) - 1:
                # Last milestone absorbs any single-cent rounding discrepancy
                amount_dec = (total_build_dec - allocated_so_far_dec).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            else:
                amount_dec = (total_build_dec * (to_decimal(normalized_pct) / Decimal("100.0"))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                allocated_so_far_dec += amount_dec
                
            payment_milestones.append(PaymentMilestone(
                milestone=m.get("milestone") or f"Milestone Gate {i+1}",
                percentage=normalized_pct,
                amount=float(amount_dec),
                trigger_deliverable=m.get("trigger_deliverable") or m.get("trigger") or "Milestone Acceptance"
            ))
    else:
        # Standard balanced 4-phase billing gate
        default_gates = [
            ("M1: Architecture, Discovery & Sprint 0 Sign-Off", 25.0, "Approved System Architecture & Technical Specifications"),
            ("M2: Core Functional Alpha Delivery", 35.0, "Core Functional Modules Deployed in Staging"),
            ("M3: End-to-End Beta Integration & Security QA", 25.0, "Passing Security Audits & Client Acceptance Testing"),
            ("M4: Final Production Cutover & Handover", 15.0, "Production Deployment, Runbooks & Warranty Commencement")
        ]
        allocated_so_far_dec = Decimal("0.00")
        for i, (name, pct, trigger) in enumerate(default_gates):
            if i == len(default_gates) - 1:
                amount_dec = (total_build_dec - allocated_so_far_dec).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            else:
                amount_dec = (total_build_dec * (to_decimal(pct) / Decimal("100.0"))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                allocated_so_far_dec += amount_dec
            payment_milestones.append(PaymentMilestone(
                milestone=name,
                percentage=pct,
                amount=float(amount_dec),
                trigger_deliverable=trigger
            ))
            
    # 3. Scale Tiers (Operational / Monthly Run Costs)
    scale_tiers: List[ScaleTierCost] = []
    if raw_scale_tiers and len(raw_scale_tiers) > 0:
        for st in raw_scale_tiers:
            name = st.get("tier_name") or st.get("tier") or "Baseline Tier"
            vol = str(st.get("user_volume") or st.get("users") or "1,000 Users")
            try:
                monthly = float(st.get("estimated_monthly_cost") or st.get("monthly_cost") or 0.0)
            except (ValueError, TypeError):
                monthly = 0.0
            scale_tiers.append(ScaleTierCost(
                tier_name=name,
                user_volume=vol,
                estimated_monthly_cost=round(monthly, 2),
                details=st.get("details") or "Cloud compute, database, messaging & storage",
                verified=bool(st.get("verified", False)),
                citation=st.get("citation")
            ))
    else:
        # Default 3-tier operational model based on user volume
        default_tiers = [
            ("Tier 1: Launch Capacity", "Up to 1,000 Active Users", 95.0, "Serverless compute, managed DB, push notifications, essential logging", False, "Baseline cloud estimate"),
            ("Tier 2: Growth Scale", "10,000 Active Users", 340.0, "Autoscaling compute, read-replicas, SMS carrier dispatch, APM telemetry", False, "Baseline cloud estimate"),
            ("Tier 3: Enterprise Scale", "100,000 Active Users", 1850.0, "Multi-AZ high availability, dedicated egress, high-throughput message streaming", False, "Baseline cloud estimate")
        ]
        for name, vol, cost, det, ver, cit in default_tiers:
            scale_tiers.append(ScaleTierCost(
                tier_name=name,
                user_volume=vol,
                estimated_monthly_cost=round(cost, 2),
                details=det,
                verified=ver,
                citation=cit
            ))
            
    rate_notes = (
        "Note: Hourly rates and financial allocations are based on industry baseline assumptions. "
        "Specific billing rates are subject to client confirmation."
        if is_assumed else
        f"Billing rates confirmed by proposing entity in {currency}."
    )
    
    return FinancialModel(
        currency=currency,
        currency_symbol=currency_symbol,
        line_items=line_items,
        subtotal=subtotal,
        contingency_pct=contingency_pct,
        contingency_amount=contingency_amount,
        total_build_cost=total_build_cost,
        payment_milestones=payment_milestones,
        scale_tiers=scale_tiers,
        is_assumed_rates=is_assumed,
        rate_notes=rate_notes
    )

def build_timeline_diagram_data(estimate: Optional[Any] = None, total_weeks: Optional[float] = None) -> Dict[str, Any]:
    """
    Builds data for timeline_diagram strictly from Python arithmetic (phases and milestones).
    """
    weeks = 12.0
    if estimate:
        if isinstance(estimate, dict):
            active_totals = estimate.get("active_totals", {})
            weeks = float(active_totals.get("elapsed_calendar_weeks") or 12.0)
        elif hasattr(estimate, "active_scenario"):
            weeks = float(estimate.active_scenario.elapsed_calendar_weeks)
        elif hasattr(estimate, "scenarios") and "Expected" in estimate.scenarios:
            weeks = float(estimate.scenarios["Expected"].elapsed_calendar_weeks)
    if total_weeks is not None:
        try:
            weeks = float(total_weeks)
        except (ValueError, TypeError):
            pass

    weeks = max(4.0, round(weeks, 1))

    # Four proportional engineering delivery phases
    w1 = max(1.0, round(weeks * 0.20, 1))
    w2 = max(w1 + 1.0, round(weeks * 0.60, 1))
    w3 = max(w2 + 1.0, round(weeks * 0.85, 1))
    w4 = weeks

    phases = [
        {"name": "Discovery & Sprint 0", "start_week": 0.0, "end_week": w1},
        {"name": "Core Functional Alpha", "start_week": w1, "end_week": w2},
        {"name": "Beta Integration & QA", "start_week": w2, "end_week": w3},
        {"name": "Production Handover", "start_week": w3, "end_week": w4},
    ]

    milestones = [
        {"name": "Architecture Sign-off", "week": w1, "is_go_live": False},
        {"name": "Alpha Staging Review", "week": w2, "is_go_live": False},
        {"name": "Beta UAT Verification", "week": w3, "is_go_live": False},
        {"name": "Production Cutover", "week": w4, "is_go_live": True},
    ]

    return {
        "type": "timeline_diagram",
        "title": f"Deterministic Delivery Roadmap ({weeks:.1f} Calendar Weeks)",
        "total_weeks": weeks,
        "phases": phases,
        "milestones": milestones
    }

def compute_headline_figures(estimate: Any, blended_day_rate: Optional[float] = None) -> HeadlineFigures:
    """
    Computes a single source of truth for headline commercial figures directly from the estimate.
    """
    active = getattr(estimate, "active_scenario", None)
    if active is None and hasattr(estimate, "scenarios") and estimate.scenarios:
        sel = getattr(estimate, "selected_scenario", "Expected")
        active = estimate.scenarios.get(sel) or estimate.scenarios.get("Expected") or next(iter(estimate.scenarios.values()))

    total_cost = round(active.total_project_cost, 2) if active else 0.0
    contingency = round(active.contingency_amount, 2) if active else 0.0
    timeline_weeks = round(active.elapsed_calendar_weeks, 1) if active else 12.0

    low_w = timeline_weeks
    high_w = timeline_weeks
    if hasattr(estimate, "scenarios") and isinstance(estimate.scenarios, dict):
        if "Low" in estimate.scenarios:
            low_w = round(estimate.scenarios["Low"].elapsed_calendar_weeks, 1)
        if "High" in estimate.scenarios:
            high_w = round(estimate.scenarios["High"].elapsed_calendar_weeks, 1)

    if abs(low_w - high_w) < 0.2:
        timeline_range_str = f"{timeline_weeks:.1f} weeks"
    else:
        if low_w.is_integer() and high_w.is_integer():
            timeline_range_str = f"{low_w:.0f}-{high_w:.0f} weeks"
        else:
            timeline_range_str = f"{low_w:.1f}-{high_w:.1f} weeks"

    sym = getattr(estimate, "currency_symbol", "$")

    # Extract day rate
    d_rate = blended_day_rate
    if d_rate is None:
        if hasattr(estimate, "tasks") and estimate.tasks:
            d_rate = round(estimate.tasks[0].rate * 8.0, 2)
        else:
            d_rate = 850.0

    # Payment milestones
    milestones: List[PaymentMilestone] = []
    if hasattr(estimate, "milestones") and estimate.milestones:
        for pm in estimate.milestones:
            milestones.append(PaymentMilestone(
                milestone=pm.milestone_name,
                percentage=pm.percentage,
                amount=pm.amount,
                trigger_deliverable=pm.acceptance_trigger
            ))

    return HeadlineFigures(
        total_build_cost=total_cost,
        contingency_amount=contingency,
        timeline_weeks=timeline_weeks,
        timeline_range_str=timeline_range_str,
        payment_schedule=milestones,
        currency_symbol=sym,
        day_rate=d_rate
    )


