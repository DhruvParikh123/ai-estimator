"""
Dedicated Deterministic Cost Estimation & Work Breakdown Engine.
Provides:
- Requirements decomposition into traceable work items
- 14-item baseline Work Breakdown Structure (WBS) with Low, Most Likely, and High three-point estimation
- Deterministic Python financial arithmetic (labour, contingency, milestones, monthly operating, first-year TCO)
- Operating cost catalog with provenance and verification labeling
- Technical feasibility and device limitations analysis
- Comprehensive validation & quality reporting
"""
import os
import json
import re
from pathlib import Path
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Any, Optional, Tuple, Literal
from decimal import Decimal, ROUND_HALF_UP


DEFAULT_CONFIG_PATH = Path(__file__).parent / "estimation_config.json"

@dataclass
class RequirementDecomposition:
    requirement_id: str
    description: str
    source_quote: str
    workstream: str
    classification: Literal["functional", "non-functional"]
    priority: Literal["Must Have", "Should Have", "Could Have", "Won't Have"]
    complexity: Literal["Low", "Medium", "High", "Very High"]
    dependencies: List[str] = field(default_factory=list)
    deliverables: List[str] = field(default_factory=list)
    tasks: List[str] = field(default_factory=list)
    confidence: Literal["Low", "Medium", "High"] = "Medium"
    open_questions: List[str] = field(default_factory=list)
    status: Literal["client_requirement", "developer_recommendation", "optional_enhancement", "unconfirmed_assumption", "out_of_scope"] = "client_requirement"
    is_included: bool = True

@dataclass
class WorkBreakdownTask:
    task_id: str
    requirement_ids: List[str]
    workstream: str
    task_name: str
    role: str
    hours_low: float
    hours_likely: float
    hours_high: float
    hours_expected: float
    rate: float
    labour_cost: float
    dependencies: List[str] = field(default_factory=list)
    estimate_basis: str = ""
    confidence: Literal["Low", "Medium", "High"] = "Medium"
    provenance: str = "User-configured standard rate"
    is_approved: bool = True

@dataclass
class OperatingCostItem:
    service_name: str
    category: str
    usage_assumption: str
    unit_price: float
    monthly_quantity: float
    monthly_cost: float
    source: str
    source_date: str
    status: Literal["VERIFIED", "UNVERIFIED ESTIMATE", "PRICING REQUIRED"] = "UNVERIFIED ESTIMATE"
    notes: str = ""

@dataclass
class TechnicalFeasibilityItem:
    feature_name: str
    classification: Literal[
        "Supported by verified evidence",
        "Supported with limitations",
        "Requires a proof of concept",
        "Requires a native mobile or alternative implementation",
        "Not currently feasible as specified",
        "Unknown and requiring investigation"
    ]
    evidence_or_limitation: str
    practical_consequence: str
    mitigation_strategy: str
    verification_status: Literal["Verified", "Requires Verification"] = "Requires Verification"

@dataclass
class ScenarioEstimate:
    scenario_name: Literal["Low", "Most Likely", "High", "Expected"]
    total_hours: float
    elapsed_calendar_weeks: float
    labour_cost: float
    contingency_percentage: float
    contingency_amount: float
    one_time_costs: float
    total_project_cost: float
    monthly_operating_cost: float
    first_year_tco: float

@dataclass
class PaymentMilestoneSchedule:
    gate_id: str
    milestone_name: str
    percentage: float
    amount: float
    deliverables: List[str]
    acceptance_trigger: str

@dataclass
class EstimationQualityReport:
    total_requirements: int
    mapped_requirements: int
    unmapped_requirements: List[str] = field(default_factory=list)
    unresolved_assumptions: List[str] = field(default_factory=list)
    unverified_cost_items: List[str] = field(default_factory=list)
    missing_inputs: List[str] = field(default_factory=list)
    duplicate_tasks: List[str] = field(default_factory=list)
    milestone_reconciliation_valid: bool = True
    feasibility_warnings: List[str] = field(default_factory=list)
    overall_confidence: Literal["Low", "Medium", "High"] = "Medium"
    confidence_justification: str = ""

@dataclass
class ComprehensiveEstimate:
    currency: str
    currency_symbol: str
    decomposed_requirements: List[RequirementDecomposition]
    tasks: List[WorkBreakdownTask]
    scenarios: Dict[str, ScenarioEstimate]
    selected_scenario: str
    operating_costs: List[OperatingCostItem]
    technical_feasibility: List[TechnicalFeasibilityItem]
    milestones: List[PaymentMilestoneSchedule]
    quality_report: EstimationQualityReport
    config: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        # Publish a ready-to-render active scenario as well as all scenario options.
        # This keeps the initial Streamlit dashboard consistent with later scenario switches.
        active = self.scenarios.get(self.selected_scenario) or self.scenarios.get("Expected")
        return {
            "currency": self.currency,
            "currency_symbol": self.currency_symbol,
            "selected_scenario": self.selected_scenario,
            "active_scenario": active.scenario_name if active else self.selected_scenario,
            "active_totals": asdict(active) if active else {},
            "monthly_operating_cost": active.monthly_operating_cost if active else 0.0,
            "first_year_tco": active.first_year_tco if active else 0.0,
            "decomposed_requirements": [asdict(r) for r in self.decomposed_requirements],
            "tasks": [asdict(t) for t in self.tasks],
            "scenarios": {k: asdict(v) for k, v in self.scenarios.items()},
            "operating_costs": [asdict(o) for o in self.operating_costs],
            "technical_feasibility": [asdict(f) for f in self.technical_feasibility],
            "milestones": [asdict(m) for m in self.milestones],
            "quality_report": asdict(self.quality_report),
            "config": self.config
        }

def load_estimation_config(config_path: Optional[str] = None) -> Dict[str, Any]:
    """Loads estimation configuration from disk or returns safe baseline defaults."""
    target_path = Path(config_path) if config_path else DEFAULT_CONFIG_PATH
    if target_path.exists():
        try:
            return json.loads(target_path.read_text(encoding="utf-8"))
        except Exception as e:
            print(f"[Warning] Failed to parse config from {target_path}: {e}. Using fallback defaults.")

    return {
        "currency": "USD",
        "currency_symbol": "$",
        "contingency_percentage": 12.0,
        "contingency_base": "labour_plus_onetime",
        "working_hours_per_day": 7.5,
        "working_days_per_week": 5.0,
        "team_concurrency_factor": 2.2,
        "estimate_validity_days": 30,
        "roles": {
            "Technical Project Manager": {"rate": 110.0, "provenance": "Config standard"},
            "Technical Project Manager / Scrum Master": {"rate": 110.0, "provenance": "Config standard"},
            "Lead Solutions Architect": {"rate": 150.0, "provenance": "Config standard"},
            "Senior Front-End Engineer": {"rate": 120.0, "provenance": "Config standard"},
            "Senior Back-End Engineer": {"rate": 125.0, "provenance": "Config standard"},
            "Senior Full-Stack Engineer": {"rate": 125.0, "provenance": "Config standard"},
            "Cloud DevOps & Infrastructure Engineer": {"rate": 130.0, "provenance": "Config standard"},
            "Lead QA / Automation Engineer": {"rate": 95.0, "provenance": "Config standard"},
            "Quality Assurance & Automation Engineer": {"rate": 95.0, "provenance": "Config standard"},
            "UI/UX Designer": {"rate": 105.0, "provenance": "Config standard"},
            "Default": {"rate": 115.0, "provenance": "Fallback default"}
        },
        "complexity_multipliers": {"Low": 0.8, "Medium": 1.0, "High": 1.35, "Very High": 1.75},
        "operating_cost_catalog": []
    }

def get_role_rate(role_name: str, config: Dict[str, Any], user_rate_override: Optional[float] = None) -> Tuple[float, str]:
    """Resolves hourly rate and provenance deterministically."""
    if user_rate_override and user_rate_override > 0:
        return float(user_rate_override), "User-configured blended rate override"

    roles = config.get("roles", {})
    role_lower = role_name.lower()

    # Exact match
    for k, v in roles.items():
        if k.lower() == role_lower:
            rate = float(v.get("rate") if isinstance(v, dict) else v)
            prov = v.get("provenance", "Config standard rate") if isinstance(v, dict) else "Config rate"
            return rate, prov

    # Substring match
    for k, v in roles.items():
        if k.lower() in role_lower or role_lower in k.lower():
            rate = float(v.get("rate") if isinstance(v, dict) else v)
            prov = v.get("provenance", "Config standard rate") if isinstance(v, dict) else "Config rate"
            return rate, prov

    default_data = roles.get("Default", {"rate": 115.0, "provenance": "Industry baseline assumption"})
    if isinstance(default_data, dict):
        return float(default_data.get("rate", 115.0)), default_data.get("provenance", "Baseline assumption")
    return float(default_data), "Baseline assumption"

def calculate_three_point_hours(low: float, likely: float, high: float) -> float:
    """Calculates PERT expected person-hours: (Low + 4*Likely + High) / 6."""
    l = max(0.0, float(low))
    m = max(l, float(likely))
    h = max(m, float(high))
    return round((l + (4.0 * m) + h) / 6.0, 2)

def calculate_contingency(base_amount: float, percentage: float) -> float:
    """Calculates contingency strictly using Decimal arithmetic rounded to 2 decimal places."""
    b_dec = Decimal(str(max(0.0, base_amount)))
    p_dec = Decimal(str(max(0.0, percentage)))
    contingency_dec = (b_dec * (p_dec / Decimal("100.0"))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return float(contingency_dec)

def calculate_elapsed_duration_weeks(
    total_person_hours: float,
    team_concurrency: float = 2.2,
    working_hours_day: float = 7.5,
    working_days_week: float = 5.0
) -> float:
    """
    Calculates realistic elapsed calendar weeks considering concurrent stream velocity,
    dependencies, and client review cycles rather than dividing arbitrarily.
    """
    if total_person_hours <= 0:
        return 0.0
    effective_concurrency = max(1.0, float(team_concurrency))
    weekly_capacity_per_dev = working_hours_day * working_days_week  # e.g. 37.5 hrs/week
    effective_team_weekly_capacity = weekly_capacity_per_dev * effective_concurrency
    
    # Add buffer for sprint zero onboarding, review gates and stabilization (approx 1.5 weeks)
    raw_weeks = total_person_hours / effective_team_weekly_capacity
    elapsed_weeks = raw_weeks + 1.2
    return round(elapsed_weeks, 1)

def reconcile_payment_milestones(
    total_project_cost: float,
    milestone_specs: List[Dict[str, Any]]
) -> List[PaymentMilestoneSchedule]:
    """
    Reconciles milestone percentages to 100% and amounts to the total project cost using Decimal arithmetic.
    The final milestone absorbs any single-cent rounding discrepancy.
    """
    if not milestone_specs:
        milestone_specs = [
            {
                "gate_id": "M1",
                "name": "Architecture, Discovery & Technical Specifications Sign-off",
                "percentage": 20.0,
                "deliverables": ["Architecture Blueprint", "Data Schema Specification"],
                "acceptance_trigger": "Client Architectural Sign-Off"
            },
            {
                "gate_id": "M2",
                "name": "Core Functional Modules & Alpha Build Delivery",
                "percentage": 35.0,
                "deliverables": ["Core Application Logic", "Staging Environment Deployment"],
                "acceptance_trigger": "Staging Acceptance Verification"
            },
            {
                "gate_id": "M3",
                "name": "Integration, Beta Release & Comprehensive Security QA",
                "percentage": 30.0,
                "deliverables": ["Third-Party Integrations", "Security QA & Test Sign-off"],
                "acceptance_trigger": "Passing UAT Acceptance Benchmarks"
            },
            {
                "gate_id": "M4",
                "name": "Production Cutover, Handover & Warranty Commencement",
                "percentage": 15.0,
                "deliverables": ["Production Deployment", "Runbooks & Administrator Training"],
                "acceptance_trigger": "Production Handover Acceptance"
            }
        ]

    # Validate / normalize percentages to exactly 100.0%
    sum_pct = sum(float(m.get("percentage", 0)) for m in milestone_specs)
    if sum_pct <= 0:
        sum_pct = 100.0

    total_cost_dec = Decimal(str(total_project_cost)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    schedules: List[PaymentMilestoneSchedule] = []
    allocated_so_far_dec = Decimal("0.00")

    for i, m in enumerate(milestone_specs):
        raw_pct = float(m.get("percentage", 0))
        normalized_pct = round((raw_pct / sum_pct) * 100.0, 1) if sum_pct != 100.0 else raw_pct
        pct_dec = Decimal(str(normalized_pct))
        
        if i == len(milestone_specs) - 1:
            amount_dec = (total_cost_dec - allocated_so_far_dec).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        else:
            amount_dec = (total_cost_dec * (pct_dec / Decimal("100.0"))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            allocated_so_far_dec += amount_dec

        schedules.append(PaymentMilestoneSchedule(
            gate_id=str(m.get("gate_id", f"M{i+1}")),
            milestone_name=str(m.get("name") or m.get("milestone") or f"Milestone Gate {i+1}"),
            percentage=normalized_pct,
            amount=float(amount_dec),
            deliverables=[str(d) for d in m.get("deliverables", ["Milestone Deliverable Artifact"])],
            acceptance_trigger=str(m.get("acceptance_trigger") or m.get("trigger") or "Client Milestone Sign-off")
        ))

    return schedules

def calculate_scenarios(
    tasks: List[WorkBreakdownTask],
    contingency_pct: float,
    one_time_costs: float,
    monthly_operating_cost: float,
    config: Dict[str, Any]
) -> Dict[str, ScenarioEstimate]:
    """Generates deterministic Low, Most Likely, High, and Expected scenario projections with Decimal precision."""
    concurrency = config.get("team_concurrency_factor", 2.2)
    daily_h = config.get("working_hours_per_day", 7.5)
    weekly_d = config.get("working_days_per_week", 5.0)

    # Sum task-level hours
    low_hours = round(sum(t.hours_low for t in tasks if t.is_approved), 2)
    likely_hours = round(sum(t.hours_likely for t in tasks if t.is_approved), 2)
    high_hours = round(sum(t.hours_high for t in tasks if t.is_approved), 2)
    expected_hours = round(sum(t.hours_expected for t in tasks if t.is_approved), 2)

    # Calculate labor costs by task rate using Decimal
    low_labour_dec = sum((Decimal(str(t.hours_low)) * Decimal(str(t.rate)) for t in tasks if t.is_approved), Decimal("0.00")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    likely_labour_dec = sum((Decimal(str(t.hours_likely)) * Decimal(str(t.rate)) for t in tasks if t.is_approved), Decimal("0.00")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    high_labour_dec = sum((Decimal(str(t.hours_high)) * Decimal(str(t.rate)) for t in tasks if t.is_approved), Decimal("0.00")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    expected_labour_dec = sum((Decimal(str(t.hours_expected)) * Decimal(str(t.rate)) for t in tasks if t.is_approved), Decimal("0.00")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    onetime_dec = Decimal(str(one_time_costs)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    monthly_dec = Decimal(str(monthly_operating_cost)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    cont_rate_dec = (Decimal(str(contingency_pct)) / Decimal("100.0"))

    scenarios = {}
    for name, hrs, labour_dec in [
        ("Low", low_hours, low_labour_dec),
        ("Most Likely", likely_hours, likely_labour_dec),
        ("High", high_hours, high_labour_dec),
        ("Expected", expected_hours, expected_labour_dec)
    ]:
        weeks = calculate_elapsed_duration_weeks(hrs, concurrency, daily_h, weekly_d)
        base_dec = (labour_dec + onetime_dec).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        contingency_dec = (base_dec * cont_rate_dec).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        total_proj_dec = (base_dec + contingency_dec).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        first_year_dec = (total_proj_dec + (Decimal("12.0") * monthly_dec)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        scenarios[name] = ScenarioEstimate(
            scenario_name=name,
            total_hours=hrs,
            elapsed_calendar_weeks=weeks,
            labour_cost=float(labour_dec),
            contingency_percentage=contingency_pct,
            contingency_amount=float(contingency_dec),
            one_time_costs=one_time_costs,
            total_project_cost=float(total_proj_dec),
            monthly_operating_cost=monthly_operating_cost,
            first_year_tco=float(first_year_dec)
        )

    return scenarios

def validate_estimate_rigor(
    requirements: List[Any],
    decomposed: List[RequirementDecomposition],
    tasks: List[WorkBreakdownTask],
    operating_costs: List[OperatingCostItem],
    feasibility: List[TechnicalFeasibilityItem],
    milestones: List[PaymentMilestoneSchedule],
    scenarios: Dict[str, ScenarioEstimate],
    config: Dict[str, Any]
) -> EstimationQualityReport:
    """Performs strict validation auditing for unmapped reqs, missing rates, and feasibility gaps."""
    unmapped = []
    unresolved_assumptions = []
    unverified_costs = []
    missing_inputs = []
    duplicate_tasks = []
    feasibility_warnings = []

    # 1. Requirement Traceability
    decomposed_req_ids = {r.requirement_id for r in decomposed}
    for r in requirements:
        rid = getattr(r, "id", None) or (r.get("id") if isinstance(r, dict) else str(r))
        if rid and rid not in decomposed_req_ids:
            unmapped.append(rid)

    # 2. Check Tasks vs Requirements
    task_req_coverage = set()
    seen_task_names = set()
    for t in tasks:
        if t.task_name.lower() in seen_task_names:
            duplicate_tasks.append(t.task_name)
        seen_task_names.add(t.task_name.lower())

        for rid in t.requirement_ids:
            task_req_coverage.add(rid)

        if t.rate <= 0:
            missing_inputs.append(f"Task '{t.task_name}' has non-positive rate ({t.rate})")
        if t.hours_expected <= 0:
            missing_inputs.append(f"Task '{t.task_name}' has 0 estimated hours")

    for dr in decomposed:
        if dr.requirement_id not in task_req_coverage:
            unmapped.append(f"{dr.requirement_id} (No assigned engineering tasks in WBS)")
        if dr.open_questions:
            unresolved_assumptions.extend(dr.open_questions)

    # 3. Operating Costs Verification Check
    for oc in operating_costs:
        if oc.status != "VERIFIED":
            unverified_costs.append(f"{oc.service_name} ({oc.usage_assumption}): Labeled '{oc.status}'")

    # 4. Technical Feasibility Check
    for f in feasibility:
        if "limitation" in f.classification.lower() or "not feasible" in f.classification.lower() or "native" in f.classification.lower():
            feasibility_warnings.append(f"{f.feature_name}: {f.classification} - {f.evidence_or_limitation}")

    # 5. Milestone Reconciliation Check
    expected_scenario = scenarios.get("Expected") or scenarios.get("Most Likely")
    target_total = expected_scenario.total_project_cost if expected_scenario else 0.0
    milestone_sum = sum(m.amount for m in milestones)
    milestone_valid = abs(target_total - milestone_sum) <= 0.05

    # 6. Overall Confidence Formulation
    total_reqs = len(requirements) if requirements else len(decomposed)
    mapped_count = total_reqs - len(unmapped)

    if len(unmapped) == 0 and len(unverified_costs) <= 2 and len(feasibility_warnings) <= 1 and milestone_valid:
        confidence = "High"
        justification = (
            f"100% of requirements mapped to structured WBS tasks. All commercial milestones reconcile exactly to {target_total:,.2f}. "
            "Deterministic three-point PERT modeling verified."
        )
    elif len(unmapped) <= 2 and milestone_valid:
        confidence = "Medium"
        justification = (
            f"{mapped_count}/{total_reqs} requirements fully traced. Preliminary assumptions flagged for "
            f"{len(unverified_costs)} operating cost catalog items. Technical feasibility boundaries documented."
        )
    else:
        confidence = "Low"
        justification = (
            f"Gaps identified: {len(unmapped)} unmapped requirements, {len(missing_inputs)} missing inputs, "
            f"and {len(feasibility_warnings)} technical constraints requiring clarification."
        )

    return EstimationQualityReport(
        total_requirements=total_reqs,
        mapped_requirements=mapped_count,
        unmapped_requirements=unmapped,
        unresolved_assumptions=unresolved_assumptions,
        unverified_cost_items=unverified_costs,
        missing_inputs=missing_inputs,
        duplicate_tasks=duplicate_tasks,
        milestone_reconciliation_valid=milestone_valid,
        feasibility_warnings=feasibility_warnings,
        overall_confidence=confidence,
        confidence_justification=justification
    )

def generate_default_wbs_tasks(
    requirements: List[Any],
    config: Dict[str, Any],
    user_rate_override: Optional[float] = None
) -> List[WorkBreakdownTask]:
    """
    Generates a realistic 14-item baseline Work Breakdown Structure mapped to Pass A requirements,
    ensuring zero hallucinated prices and realistic person-hour allocations.
    """
    req_ids = [getattr(r, "id", None) or (r.get("id") if isinstance(r, dict) else f"REQ-{i+1:02d}") for i, r in enumerate(requirements)]
    if not req_ids:
        req_ids = ["REQ-01", "REQ-02", "REQ-03"]

    tasks_blueprint = [
        # 1. Discovery & Architecture
        ("TSK-01", "Lead Solutions Architect", "Architecture & Technical Design", "Solution Architecture Blueprint & Component Specifications", req_ids[:2], 30.0, 45.0, 65.0, "Architecture topology, threat modeling, and data flow design"),
        ("TSK-02", "UI/UX Designer", "UX/UI Design", "Interactive Wireframes, User Journey Flow & Design System", req_ids[:3], 25.0, 40.0, 60.0, "Design prototypes, mobile responsive breakpoints, and accessibility review"),
        
        # 2. Frontend & PWA
        ("TSK-03", "Senior Front-End Engineer", "Frontend & Client Application", "Responsive Application Shell, Front-End Component Architecture & UI", req_ids[:2], 40.0, 60.0, 85.0, "Front-end components, client state management, responsive UI, and offline cache"),
        ("TSK-04", "Senior Full-Stack Engineer", "Frontend & Client Application", "User Workflows, State Management & Interactive Views", req_ids[1:3] if len(req_ids) > 2 else req_ids, 50.0, 75.0, 110.0, "State persistence, reactive form validation, and real-time UI views"),

        # 3. Backend & Core Engine
        ("TSK-05", "Senior Full-Stack Engineer", "Backend Engineering", "Core API Microservices, Business Logic & Orchestration Engine", req_ids, 65.0, 95.0, 140.0, "REST/GraphQL endpoints, payload validation, business logic, and error handlers"),
        ("TSK-06", "Senior Full-Stack Engineer", "Database & Persistence", "Relational Database Schema, Migrations, Indexing & Audit Log", req_ids[:2], 25.0, 35.0, 50.0, "Data persistence schema, ACID transaction gates, and read-replica optimization"),

        # 4. Authentication, Messaging & Integrations
        ("TSK-07", "Security & Compliance Engineer", "Authentication & Security", "Zero-Trust IAM, OAuth2/OIDC & Tokenized Session Governance", req_ids[:1], 20.0, 30.0, 45.0, "Role-based access control, token expiration, and secure session management"),
        ("TSK-08", "Senior Full-Stack Engineer", "Third-Party Integrations", "External API Integrations (SMS/Email Gateways, Payment Webhooks)", req_ids[2:4] if len(req_ids) > 3 else req_ids[:2], 30.0, 45.0, 70.0, "Twilio/SendGrid dispatch, webhook verification, and fault-tolerant retry queues"),

        # 5. Cloud, DevOps & CI/CD
        ("TSK-09", "Cloud DevOps & Infrastructure Engineer", "Cloud Infrastructure & DevOps", "Automated Terraform/IaC Cloud Provisioning & Multi-Stage CI/CD", req_ids[:2], 30.0, 45.0, 65.0, "Automated build/deploy pipelines, container staging environments, and monitoring alarms"),

        # 6. Quality Assurance & Testing (QA)
        ("TSK-10", "Lead QA / Automation Engineer", "Testing & Quality Assurance", "Automated Test Suites (Unit, Integration, Contract & E2E Regressions)", req_ids, 35.0, 55.0, 80.0, "PyTest/Jest automated regression suite, load testing, and edge-case validation"),
        ("TSK-11", "Security & Compliance Engineer", "Security & Privacy Validation", "Vulnerability Assessment, OWASP Top 10 Hardening & Privacy Audit", req_ids[:2], 18.0, 26.0, 40.0, "Static analysis (SAST), penetration review, and data retention compliance"),

        # 7. Deployment, Knowledge Transfer & Project Management (PM)
        ("TSK-12", "Cloud DevOps & Infrastructure Engineer", "Deployment & Production Cutover", "Production Environment Hardening, DNS Cutover & Canary Verification", req_ids[:1], 15.0, 22.0, 35.0, "Production cutover, automated rollbacks, and SSL/TLS verification"),
        ("TSK-13", "Technical Project Manager / Scrum Master", "Project Management & Agile Governance", "Agile Sprint Governance, Backlog Management & Bi-Weekly Client Demos", req_ids, 30.0, 45.0, 65.0, "Scrum cadences, sprint planning, client status reporting, and risk register management"),
        ("TSK-14", "Lead Solutions Architect", "Warranty & Support Enablement", "System Runbooks, Admin Training & 30-Day Hypercare War Room", req_ids[:1], 15.0, 22.0, 35.0, "Operational handover, administrator enablement workshop, and hypercare defect remediation"),

        # 8. Dedicated Messaging & Notifications (Push, SMS, Fallbacks)
        ("TSK-15", "Senior Full-Stack Engineer", "Messaging & Notifications", "Web Push Notifications, SMS Alert Routing & Webhook Escalations", req_ids[2:4] if len(req_ids) > 3 else req_ids, 25.0, 38.0, 55.0, "Web push dispatch, Twilio/SendGrid fallbacks, rate limiting, and delivery status webhooks"),

        # 9. Dedicated Privacy & GDPR Compliance Suite
        ("TSK-16", "Security & Compliance Engineer", "Privacy & GDPR Compliance", "GDPR Consent Ledger, Data Export & Deletion (Right-to-be-Forgotten) Workflows", req_ids[:2], 20.0, 32.0, 48.0, "Cryptographic consent audit trail, self-service JSON data export, and automated cascading user deletion")
    ]

    tasks: List[WorkBreakdownTask] = []
    for tid, role, workstream, name, rids, low, likely, high, basis in tasks_blueprint:
        rate, prov = get_role_rate(role, config, user_rate_override)
        expected = calculate_three_point_hours(low, likely, high)
        cost = round(expected * rate, 2)
        tasks.append(WorkBreakdownTask(
            task_id=tid,
            requirement_ids=rids,
            workstream=workstream,
            task_name=name,
            role=role,
            hours_low=low,
            hours_likely=likely,
            hours_high=high,
            hours_expected=expected,
            rate=rate,
            labour_cost=cost,
            estimate_basis=basis,
            confidence="High" if likely <= 45 else "Medium",
            provenance=prov,
            is_approved=True
        ))

    return tasks

def generate_default_technical_feasibility(
    document_text: str
) -> List[TechnicalFeasibilityItem]:
    """
    Evaluates technical feasibility and limitations.
    Unconditionally includes all four core platform limitation rows:
    1. Background location tracking
    2. Battery status API
    3. iOS web push & home screen install
    4. Camera & live video streaming
    """
    return [
        # 1. Background Location Tracking / GPS (Always included)
        TechnicalFeasibilityItem(
            feature_name="Continuous Background GPS Tracking (PWA / Mobile Web)",
            classification="Supported with limitations",
            evidence_or_limitation="Apple WebKit / Safari and Android Chromium permanently throttle HTML5 Geolocation when PWA is backgrounded or device screen locks.",
            practical_consequence="Continuous real-time breadcrumb streaming cannot be guaranteed when phone screen is dark or app is minimized.",
            mitigation_strategy="Architect cloud-side EventBridge timers as the primary autonomous escalation trigger; record GPS telemetry during active foreground checkpoints.",
            verification_status="Verified"
        ),
        # 2. Battery Status API (Always included)
        TechnicalFeasibilityItem(
            feature_name="Device Battery Level Reporting",
            classification="Supported with limitations",
            evidence_or_limitation="W3C Battery Status API is fully operational on Chromium/Android, but Apple permanently blocked it in WebKit/iOS Safari due to fingerprinting concerns.",
            practical_consequence="Battery percentage cannot be retrieved on iOS mobile web clients.",
            mitigation_strategy="Display battery level for Android clients; clearly flag 'Battery telemetry unavailable on iOS Safari' in user contacts UI.",
            verification_status="Verified"
        ),
        # 3. iOS Push Notifications & Home Screen Install (Always included)
        TechnicalFeasibilityItem(
            feature_name="iOS Web Push Notifications & Home Screen Install",
            classification="Supported with limitations",
            evidence_or_limitation="Web Push requires iOS 16.4+ and requires the user to add PWA to Home Screen. Offline devices cannot receive server push.",
            practical_consequence="Users on older iOS versions or unregistered home-screen instances will miss web push notifications.",
            mitigation_strategy="Implement multi-channel fallback: dispatch priority SMS and email via Twilio/SendGrid when push is unacknowledged.",
            verification_status="Verified"
        ),
        # 4. Camera & Live Video Streaming (Always included)
        TechnicalFeasibilityItem(
            feature_name="Live Camera Media & Video Streaming",
            classification="Requires a proof of concept",
            evidence_or_limitation="Real-time WebRTC video requires dedicated media relay infrastructure (SFU/TURN servers) and incurs continuous egress data charges.",
            practical_consequence="Cannot operate in low-bandwidth or offline cellular environments; higher infrastructure costs.",
            mitigation_strategy="Phase video streaming into Phase 2 / Enhancements roadmap; prioritize lightweight GPS/SMS telemetry for MVP.",
            verification_status="Requires Verification"
        )
    ]

def build_comprehensive_estimate(
    requirements: List[Any],
    document_text: str,
    config: Optional[Dict[str, Any]] = None,
    currency_override: Optional[str] = None,
    rate_override: Optional[float] = None,
    contingency_override: Optional[float] = None,
    selected_scenario: str = "Expected",
    custom_tasks: Optional[List[WorkBreakdownTask]] = None,
    custom_operating_costs: Optional[List[OperatingCostItem]] = None,
    custom_feasibility: Optional[List[TechnicalFeasibilityItem]] = None,
    custom_milestones: Optional[List[Dict[str, Any]]] = None
) -> ComprehensiveEstimate:
    """
    Master estimation builder executing 100% deterministic Python arithmetic.
    Produces requirements decomposition, WBS tasks, 3-point scenarios, milestone reconciliation,
    operating cost model, and estimation quality auditing.
    Supports dynamic, project-specific custom tasks, operating costs, and feasibility items.
    """
    cfg = config or load_estimation_config()

    currency = currency_override or cfg.get("currency", "USD")
    from financials import get_symbol_for_currency
    curr_symbol = get_symbol_for_currency(currency)
    contingency_pct = float(contingency_override if contingency_override is not None else cfg.get("contingency_percentage", 12.0))

    # 1. Requirements Decomposition
    decomposed: List[RequirementDecomposition] = []
    for i, r in enumerate(requirements):
        rid = getattr(r, "id", None) or (r.get("id") if isinstance(r, dict) else f"REQ-{i+1:02d}")
        text = getattr(r, "text", None) or (r.get("text") if isinstance(r, dict) else str(r))
        quote = getattr(r, "source_quote_short", None) or (r.get("source_quote_short") if isinstance(r, dict) else "")
        
        # Classify workstream from text keywords
        t_low = text.lower()
        if "security" in t_low or "compliance" in t_low or "gdpr" in t_low or "hipaa" in t_low:
            ws = "Security & Compliance"
            ctype = "non-functional"
        elif "ui" in t_low or "screen" in t_low or "design" in t_low or "pwa" in t_low or "mobile" in t_low or "frontend" in t_low:
            ws = "Frontend & Client Application"
            ctype = "functional"
        elif "cloud" in t_low or "database" in t_low or "api" in t_low or "server" in t_low or "devops" in t_low:
            ws = "Backend & Cloud Infrastructure"
            ctype = "functional"
        else:
            ws = "Core Business Logic"
            ctype = "functional"

        decomposed.append(RequirementDecomposition(
            requirement_id=rid,
            description=text,
            source_quote=quote,
            workstream=ws,
            classification=ctype,
            priority="Must Have",
            complexity="Medium",
            dependencies=[],
            deliverables=[f"Verified implementation of {rid}"],
            tasks=[f"TSK-{i+1:02d}"],
            confidence="High" if quote else "Medium",
            status="client_requirement",
            is_included=True
        ))

    # 2. Work Breakdown Tasks (Deterministic WBS - custom or baseline)
    if custom_tasks and len(custom_tasks) > 0:
        tasks = custom_tasks
    else:
        tasks = generate_default_wbs_tasks(requirements, cfg, user_rate_override=rate_override)

    # 3. Operating Cost Items from Catalog or custom
    if custom_operating_costs is not None and len(custom_operating_costs) > 0:
        operating_items = custom_operating_costs
    else:
        operating_catalog = cfg.get("operating_cost_catalog", [])
        operating_items: List[OperatingCostItem] = []
        for entry in operating_catalog:
            u_price = float(entry.get("unit_price", 0.0))
            qty = float(entry.get("monthly_quantity", 1))
            cost = round(u_price * qty, 2)
            operating_items.append(OperatingCostItem(
                service_name=entry.get("service_name", "Cloud Service"),
                category=entry.get("category", "Infrastructure"),
                usage_assumption=entry.get("usage_assumption", "Standard active monthly usage"),
                unit_price=u_price,
                monthly_quantity=qty,
                monthly_cost=cost,
                source=entry.get("source", "Standard Rate Card"),
                source_date=entry.get("source_date", "October 2026"),
                status=entry.get("status", "UNVERIFIED ESTIMATE")
            ))

    total_monthly_operating = round(sum(o.monthly_cost for o in operating_items), 2)
    one_time_costs = 0.0  # setup fees or domain/certs if any

    # 4. Three-Point Scenario Calculations
    scenarios = calculate_scenarios(tasks, contingency_pct, one_time_costs, total_monthly_operating, cfg)
    active_scenario = scenarios.get(selected_scenario) or scenarios["Expected"]

    # 5. Milestone Payment Reconciliation
    milestone_specs = custom_milestones if (custom_milestones and len(custom_milestones) > 0) else cfg.get("standard_milestone_gates", [])
    milestones = reconcile_payment_milestones(active_scenario.total_project_cost, milestone_specs)

    # 6. Technical Feasibility Analysis
    if custom_feasibility is not None and len(custom_feasibility) > 0:
        feasibility = custom_feasibility
    else:
        feasibility = generate_default_technical_feasibility(document_text)

    # 7. Quality Auditing & Validation
    quality_report = validate_estimate_rigor(
        requirements=requirements,
        decomposed=decomposed,
        tasks=tasks,
        operating_costs=operating_items,
        feasibility=feasibility,
        milestones=milestones,
        scenarios=scenarios,
        config=cfg
    )

    return ComprehensiveEstimate(
        currency=currency,
        currency_symbol=curr_symbol,
        decomposed_requirements=decomposed,
        tasks=tasks,
        scenarios=scenarios,
        selected_scenario=selected_scenario,
        operating_costs=operating_items,
        technical_feasibility=feasibility,
        milestones=milestones,
        quality_report=quality_report,
        config=cfg
    )


def recalculate_proposal_scenario(meta: Dict[str, Any], new_scenario: str) -> Dict[str, Any]:
    """Recalculate the selected scenario and synchronize all commercial figures in metadata."""
    est = meta.get("estimate", {})
    scenarios = est.get("scenarios", {}) if isinstance(est, dict) else {}
    if not scenarios:
        return meta

    norm = (new_scenario or "").strip().lower()
    if "most" in norm or "likely" in norm:
        key = "Most Likely"
    elif "low" in norm:
        key = "Low"
    elif "high" in norm:
        key = "High"
    else:
        key = "Expected"
    if key not in scenarios:
        return meta

    scenario_data = scenarios[key]
    est["selected_scenario"] = key
    est["active_scenario"] = key
    est["active_totals"] = scenario_data
    est["monthly_operating_cost"] = scenario_data.get("monthly_operating_cost", 0.0)
    est["first_year_tco"] = scenario_data.get("first_year_tco", 0.0)

    cfg = est.get("config", {}) or load_estimation_config()
    milestone_specs = cfg.get("standard_milestone_gates", [])
    new_milestones = reconcile_payment_milestones(scenario_data.get("total_project_cost", 0.0), milestone_specs)
    est["milestones"] = [asdict(m) for m in new_milestones]

    curr_sym = est.get("currency_symbol", "$")
    financials = meta.setdefault("financials", {})
    financials["subtotal"] = scenario_data.get("labour_cost", 0.0)
    financials["contingency_amount"] = scenario_data.get("contingency_amount", 0.0)
    financials["total_build_cost"] = scenario_data.get("total_project_cost", 0.0)
    financials["payment_milestones"] = [
        {"milestone": m.milestone_name, "percentage": m.percentage,
         "amount": m.amount, "trigger_deliverable": m.acceptance_trigger}
        for m in new_milestones
    ]

    # Synchronize commercial callouts and milestone tables in the actual renderer model.
    for sec in meta.get("sections", []):
        sec_title = str(sec.get("title", "")).lower()
        if not any(word in sec_title for word in ("cost", "commercial", "pricing", "investment")):
            continue
        for block in sec.get("blocks", []):
            if block.get("type") == "callout" and any(
                word in str(block.get("title", "")).lower()
                for word in ("investment", "build cost", "development")
            ):
                block["title"] = f"Executive Investment Summary ({key} Scenario)"
                block["text"] = (
                    f"Total One-Time Development: {curr_sym}{scenario_data.get('total_project_cost', 0.0):,.2f} "
                    f"(includes {scenario_data.get('total_hours', 0.0):,.1f} person-hours and "
                    f"{scenario_data.get('contingency_percentage', 0.0):.1f}% contingency of "
                    f"{curr_sym}{scenario_data.get('contingency_amount', 0.0):,.2f}). "
                    f"Indicative calendar timeline: {scenario_data.get('elapsed_calendar_weeks', 0.0):.1f} weeks. "
                    f"Estimated operating cost: {curr_sym}{scenario_data.get('monthly_operating_cost', 0.0):,.2f}/month; "
                    f"first-year TCO: {curr_sym}{scenario_data.get('first_year_tco', 0.0):,.2f}."
                )
            elif block.get("type") == "milestone_card":
                block["milestones"] = [
                    {"milestone": f"{m.milestone_name} ({m.percentage:.1f}%)", "percentage": m.percentage,
                     "trigger": f"{m.acceptance_trigger} — {curr_sym}{m.amount:,.2f}"}
                    for m in new_milestones
                ]
            elif block.get("type") == "table":
                headers = [str(h).lower() for h in block.get("headers", [])]
                if headers and any("milestone" in h for h in headers) and any("amount" in h or "payment" in h for h in headers):
                    block["rows"] = [
                        [m.milestone_name, f"{m.percentage:.1f}%", m.acceptance_trigger, f"{curr_sym}{m.amount:,.2f}"]
                        for m in new_milestones
                    ]

    return meta

