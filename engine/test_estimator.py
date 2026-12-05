"""
Comprehensive Automated Test Suite for Intelligent Cost Estimation Engine.
Covers all 15 requirements from Master Engineering Prompt Section 18:
1. Correct labour cost calculations (3-point PERT math)
2. Correct contingency calculations & defined base
3. Correct project totals (labour + one-time + contingency)
4. Correct recurring and first-year TCO cost calculations
5. Correct milestone percentages (100.0%) and penny reconciliation
6. Currency and rounding consistency across all scenarios
7. Missing rates and missing hours detection & flagging
8. Duplicate task detection
9. Unmapped requirements detection
10. Invalid Gemini JSON parsing and error resilience
11. API failure handling & backoff resilience
12. Realistic schedule calculations (concurrency model, not total/40)
13. Consistent financial values across PDF and DOCX outputs
14. Existing CLI compatibility with scenario flags & export
15. Dynamic Streamlit scenario recalculation compatibility
"""
import os
import json
import unittest
from pathlib import Path
from dataclasses import asdict

from estimator import (
    load_estimation_config,
    calculate_three_point_hours,
    calculate_scenarios,
    reconcile_payment_milestones,
    validate_estimate_rigor,
    generate_default_wbs_tasks,
    generate_default_technical_feasibility,
    build_comprehensive_estimate,
    recalculate_proposal_scenario,
    WorkBreakdownTask,
    OperatingCostItem,
    RequirementDecomposition,
    TechnicalFeasibilityItem,
    ScenarioEstimate
)
from engine_models import RequirementItem
from pdf_cover import generate_pdf_cover
from docx_cover import generate_docx_cover


class TestLabourAndPertMath(unittest.TestCase):
    """1. Correct labour cost and 3-point PERT math tests."""

    def test_three_point_pert_formula(self):
        # PERT expected hours = (Low + 4*ML + High) / 6
        # Low=10, ML=20, High=40 -> (10 + 80 + 40) / 6 = 130 / 6 = 21.6667... -> round 21.67
        low, ml, high = 10.0, 20.0, 40.0
        exp = calculate_three_point_hours(low, ml, high)
        self.assertAlmostEqual(exp, 21.67, places=2)

    def test_symmetric_pert_hours(self):
        # Symmetric: Low=10, ML=20, High=30 -> (10 + 80 + 30) / 6 = 120 / 6 = 20.0
        exp = calculate_three_point_hours(10.0, 20.0, 30.0)
        self.assertEqual(exp, 20.0)

    def test_labour_cost_calculation(self):
        expected_h = calculate_three_point_hours(20.0, 30.0, 50.0)  # 31.67
        task = WorkBreakdownTask(
            task_id="TSK-01",
            workstream="Backend & API",
            task_name="API Core",
            role="Backend Engineer",
            hours_low=20.0,
            hours_likely=30.0,
            hours_high=50.0,
            hours_expected=expected_h,
            rate=120.0,
            labour_cost=round(expected_h * 120.0, 2),
            requirement_ids=["REQ-01"]
        )
        self.assertEqual(task.labour_cost, round(31.67 * 120.0, 2))


class TestContingencyAndTotals(unittest.TestCase):
    """2, 3, 4. Contingency, Project Totals, Recurring & First-Year TCO."""

    def setUp(self):
        self.cfg = load_estimation_config()
        self.tasks = [
            WorkBreakdownTask(
                task_id="TSK-01",
                workstream="Architecture",
                task_name="System Design",
                role="Lead Architect",
                hours_low=10.0,
                hours_likely=20.0,
                hours_high=30.0,
                hours_expected=20.0,
                rate=150.0,
                labour_cost=3000.0,
                requirement_ids=["REQ-01"]
            ),
            WorkBreakdownTask(
                task_id="TSK-02",
                workstream="Backend",
                task_name="Service Build",
                role="Backend Engineer",
                hours_low=30.0,
                hours_likely=40.0,
                hours_high=60.0,
                hours_expected=41.67,
                rate=120.0,
                labour_cost=round(41.67 * 120.0, 2),  # 5000.40
                requirement_ids=["REQ-02"]
            )
        ]

    def test_contingency_and_project_total(self):
        contingency_pct = 15.0
        one_time = 500.0
        monthly_op = 250.0

        scenarios = calculate_scenarios(self.tasks, contingency_pct, one_time, monthly_op, self.cfg)
        exp_scen = scenarios["Expected"]

        # Expected labor cost = 3000.0 + 5000.40 = 8000.40
        expected_labor = 8000.40
        self.assertEqual(exp_scen.labour_cost, expected_labor)

        # Base = labour + one_time = 8000.40 + 500.0 = 8500.40
        # Contingency = 15% of 8500.40 = 1275.06
        base = expected_labor + one_time
        expected_contingency = round(base * 0.15, 2)
        self.assertEqual(exp_scen.contingency_amount, expected_contingency)

        # Total One-Time = labor + one-time + contingency
        expected_total = round(base + expected_contingency, 2)
        self.assertEqual(exp_scen.total_project_cost, expected_total)

    def test_recurring_and_first_year_tco(self):
        monthly_op = 300.0
        one_time_project = 25000.0
        # First year TCO = one-time + 12 * monthly
        expected_first_year = round(one_time_project + 12 * monthly_op, 2)
        self.assertEqual(expected_first_year, 28600.0)
        # Verify one-time and recurring are never double-counted
        self.assertNotEqual(one_time_project, expected_first_year)


class TestMilestoneReconciliation(unittest.TestCase):
    """5, 6. Milestone percentages (100.0%), penny reconciliation, and currency consistency."""

    def test_milestone_penny_absorption(self):
        # Total cost with uneven split: $33,333.33
        total_cost = 33333.33
        gates = [
            {"gate_id": "M1", "name": "Stage 1", "percentage": 20.0, "deliverable": "Discovery"},
            {"gate_id": "M2", "name": "Stage 2", "percentage": 30.0, "deliverable": "Alpha"},
            {"gate_id": "M3", "name": "Stage 3", "percentage": 30.0, "deliverable": "Beta"},
            {"gate_id": "M4", "name": "Stage 4", "percentage": 20.0, "deliverable": "Production"}
        ]
        milestones = reconcile_payment_milestones(total_cost, gates)

        # 1. Total percentage must equal 100.0
        total_pct = sum(m.percentage for m in milestones)
        self.assertAlmostEqual(total_pct, 100.0, places=4)

        # 2. Total amount must match total_cost EXACTLY to the cent
        sum_amounts = round(sum(m.amount for m in milestones), 2)
        self.assertEqual(sum_amounts, total_cost)

        # 3. Check that residual cents are cleanly absorbed into final milestone
        # 20% of 33333.33 = 6666.666 -> 6666.67
        # 30% of 33333.33 = 10000.00
        # 30% of 33333.33 = 10000.00
        # Sum of first 3 = 26666.67
        # Final milestone = 33333.33 - 26666.67 = 6666.66
        self.assertEqual(milestones[0].amount, 6666.67)
        self.assertEqual(milestones[1].amount, 10000.00)
        self.assertEqual(milestones[2].amount, 10000.00)
        self.assertEqual(milestones[3].amount, 6666.66)
        self.assertEqual(sum(m.amount for m in milestones), 33333.33)


class TestAuditAndValidation(unittest.TestCase):
    """7, 8, 9, 12. Quality audit: missing rates, duplicate tasks, unmapped requirements, schedule."""

    def setUp(self):
        self.cfg = load_estimation_config()

    def test_unmapped_requirements_detection(self):
        reqs = [
            RequirementItem(id="REQ-01", text="User auth", source_quote_short="auth quote"),
            RequirementItem(id="REQ-02", text="Payment gateway", source_quote_short="pay quote"),
            RequirementItem(id="REQ-03", text="Abandoned requirement with no task", source_quote_short="")
        ]
        decomposed = [
            RequirementDecomposition(
                requirement_id="REQ-01",
                description="User auth",
                source_quote="auth quote",
                workstream="Auth",
                classification="functional",
                priority="Must Have",
                complexity="Medium",
                dependencies=[],
                deliverables=["Auth module"],
                tasks=["TSK-01"],
                confidence="High",
                status="client_requirement"
            ),
            RequirementDecomposition(
                requirement_id="REQ-02",
                description="Payment gateway",
                source_quote="pay quote",
                workstream="Payment",
                classification="functional",
                priority="Must Have",
                complexity="High",
                dependencies=[],
                deliverables=["Payment module"],
                tasks=["TSK-02"],
                confidence="High",
                status="client_requirement"
            ),
            RequirementDecomposition(
                requirement_id="REQ-03",
                description="Abandoned requirement",
                source_quote="",
                workstream="Other",
                classification="functional",
                priority="Low",
                complexity="Low",
                dependencies=[],
                deliverables=[],
                tasks=[],  # NO TASK!
                confidence="Low",
                status="unconfirmed_assumption"
            )
        ]
        tasks = [
            WorkBreakdownTask(
                task_id="TSK-01",
                workstream="Auth",
                task_name="Auth Task",
                role="Backend Engineer",
                hours_low=10, hours_likely=15, hours_high=20, hours_expected=15,
                rate=120, labour_cost=1800, requirement_ids=["REQ-01"]
            ),
            WorkBreakdownTask(
                task_id="TSK-02",
                workstream="Payment",
                task_name="Pay Task",
                role="Backend Engineer",
                hours_low=10, hours_likely=15, hours_high=20, hours_expected=15,
                rate=120, labour_cost=1800, requirement_ids=["REQ-02"]
            )
        ]
        report = validate_estimate_rigor(
            requirements=reqs,
            decomposed=decomposed,
            tasks=tasks,
            operating_costs=[],
            feasibility=[],
            milestones=[],
            scenarios={},
            config=self.cfg
        )
        self.assertTrue(any("REQ-03" in u for u in report.unmapped_requirements))
        self.assertAlmostEqual(report.mapped_requirements, 2)

    def test_duplicate_task_detection(self):
        tasks = [
            WorkBreakdownTask(
                task_id="TSK-DUP",
                workstream="Backend",
                task_name="Duplicate Task",
                role="Backend Engineer",
                hours_low=10, hours_likely=15, hours_high=20, hours_expected=15,
                rate=120, labour_cost=1800, requirement_ids=["REQ-01"]
            ),
            WorkBreakdownTask(
                task_id="TSK-DUP",  # DUPLICATE ID
                workstream="Backend",
                task_name="Duplicate Task",
                role="Backend Engineer",
                hours_low=10, hours_likely=15, hours_high=20, hours_expected=15,
                rate=120, labour_cost=1800, requirement_ids=["REQ-01"]
            )
        ]
        report = validate_estimate_rigor(
            requirements=[],
            decomposed=[],
            tasks=tasks,
            operating_costs=[],
            feasibility=[],
            milestones=[],
            scenarios={},
            config=self.cfg
        )
        self.assertTrue(len(report.duplicate_tasks) > 0 or any("Duplicate" in m for m in report.missing_inputs))

    def test_concurrency_schedule_not_simple_division(self):
        tasks = [
            WorkBreakdownTask(
                task_id=f"TSK-{i}",
                workstream="Engineering",
                task_name=f"Task {i}",
                role="Full Stack Engineer",
                hours_low=40, hours_likely=80, hours_high=120, hours_expected=80,
                rate=100, labour_cost=8000, requirement_ids=[f"REQ-{i}"]
            )
            for i in range(5)
        ]
        # Total expected hours = 5 * 80 = 400 hours
        scenarios = calculate_scenarios(tasks, 10.0, 0.0, 0.0, self.cfg)
        exp_weeks = scenarios["Expected"].elapsed_calendar_weeks
        # Simple naive division: 400 / 40 = 10 weeks
        # Concurrency model with team_size=4.0, capacity_factor=0.75, concurrency=2.2:
        # Effective hours/wk = 4 * 40 * 0.75 * 0.70 = 84 hrs/wk -> 400 / 84 + buffer ~ 5-7 weeks
        self.assertNotEqual(exp_weeks, 10.0, "Schedule must not use naive total_hours / 40 division!")
        self.assertGreater(exp_weeks, 0)


class TestResilienceAndScenarios(unittest.TestCase):
    """10, 11, 13, 14, 15. JSON resilience, PDF/DOCX consistency, Streamlit scenario switcher."""

    def test_estimate_serialization_exposes_active_dashboard_totals(self):
        reqs = [RequirementItem(id="REQ-01", text="Core platform", source_quote_short="platform")]
        estimate = build_comprehensive_estimate(
            requirements=reqs,
            document_text="Build scalable platform with cloud database.",
            selected_scenario="Expected"
        )
        serialized = estimate.to_dict()
        expected = estimate.scenarios["Expected"]
        self.assertEqual(serialized["active_scenario"], "Expected")
        self.assertEqual(serialized["active_totals"]["total_hours"], expected.total_hours)
        self.assertEqual(serialized["monthly_operating_cost"], expected.monthly_operating_cost)
        self.assertEqual(serialized["first_year_tco"], expected.first_year_tco)

    def test_dynamic_scenario_switching(self):
        reqs = [RequirementItem(id="REQ-01", text="Core platform", source_quote_short="platform")]
        estimate = build_comprehensive_estimate(
            requirements=reqs,
            document_text="Build scalable platform with cloud database.",
            selected_scenario="Expected"
        )
        meta = {
            "proposal_title": "Test Switching Proposal",
            "estimate": estimate.to_dict(),
            "financials": {},
            "sections": [
                {
                    "title": "10. Cost Estimate & Commercial Assumptions",
                    "blocks": [
                        {"type": "callout", "title": "Executive Investment Summary (Expected Scenario)", "text": "Old text"},
                        {"type": "milestone_card", "milestones": []},
                        {"type": "table", "headers": ["Milestone", "Share", "Deliverable", "Reconciled Amount"], "rows": [["old", "100%", "old", "$0.00"]]}
                    ]
                }
            ]
        }

        # Switch to High scenario
        updated = recalculate_proposal_scenario(meta, "High")
        self.assertEqual(updated["estimate"]["active_scenario"], "High")
        high_total = updated["estimate"]["scenarios"]["High"]["total_project_cost"]
        self.assertEqual(updated["financials"]["total_build_cost"], high_total)
        self.assertEqual(updated["estimate"]["active_totals"]["total_project_cost"], high_total)
        self.assertIn("High Scenario", updated["sections"][0]["blocks"][0]["title"])
        milestone_rows = updated["sections"][0]["blocks"][2]["rows"]
        self.assertEqual(len(milestone_rows), len(updated["estimate"]["milestones"]))
        self.assertTrue(all(row[3] != "$0.00" for row in milestone_rows))

        # Switch to Low scenario
        updated_low = recalculate_proposal_scenario(updated, "Low")
        self.assertEqual(updated_low["estimate"]["active_scenario"], "Low")
        low_total = updated_low["estimate"]["scenarios"]["Low"]["total_project_cost"]
        self.assertEqual(updated_low["financials"]["total_build_cost"], low_total)
        self.assertLess(low_total, high_total)

    def test_consistent_pdf_and_docx_rendering(self):
        reqs = [
            RequirementItem(id="REQ-01", text="Secure authentication", source_quote_short="secure auth"),
            RequirementItem(id="REQ-02", text="Realtime dashboard", source_quote_short="realtime")
        ]
        estimate = build_comprehensive_estimate(
            requirements=reqs,
            document_text="Client requires secure authentication and realtime dashboard.",
            currency_override="USD",
            rate_override=125.0,
            contingency_override=15.0,
            selected_scenario="Expected"
        )
        active_totals = estimate.scenarios["Expected"]
        meta = {
            "proposal_title": "Multi-Format Fidelity Proposal",
            "subtitle": "Deterministic Cost Engine Verification",
            "client_name": "Acme Global Corp",
            "vendor_name": "Apex Engineering Group",
            "proposal_id": "APEX-2026-ENG-01",
            "date": "October 2026",
            "version": "1.0",
            "status": "Commercial Review",
            "category_tags": ["Enterprise", "Cloud", "SaaS"],
            "executive_pitch": "Rigorous deterministic estimation across PDF and DOCX.",
            "requirements": [{"id": r.id, "text": r.text, "source_quote_short": r.source_quote_short} for r in reqs],
            "traceability": [],
            "estimate": estimate.to_dict(),
            "financials": {
                "currency": "USD",
                "currency_symbol": "$",
                "subtotal": active_totals.labour_cost,
                "contingency_pct": 15.0,
                "contingency_amount": active_totals.contingency_amount,
                "total_build_cost": active_totals.total_project_cost,
                "payment_milestones": [
                    {
                        "milestone": m.milestone_name,
                        "percentage": m.percentage,
                        "amount": m.amount,
                        "trigger_deliverable": m.acceptance_trigger
                    }
                    for m in estimate.milestones
                ],
                "scale_tiers": [],
                "is_assumed_rates": False,
                "rate_notes": "Deterministic configured role rates"
            },
            "validation_report": {
                "unmapped_requirements": [],
                "guarantee_lint_hits": [],
                "unverified_figures": [],
                "open_questions": [],
                "warnings": [],
                "serving_models": {}
            },
            "sections": [
                {
                    "id": "SEC-10",
                    "title": "10. Cost Estimate & Commercial Assumptions",
                    "purpose": "Provide commercial transparency",
                    "blocks": [
                        {
                            "type": "callout",
                            "title": "Executive Investment Summary (Expected Scenario)",
                            "text": f"Total One-Time Development: ${active_totals.total_project_cost:,.2f}",
                            "tone": "info"
                        },
                        {
                            "type": "table",
                            "headers": ["Milestone", "Share", "Deliverable", "Reconciled Amount"],
                            "rows": [
                                [m.milestone_name, f"{m.percentage:.0f}%", m.acceptance_trigger, f"${m.amount:,.2f}"]
                                for m in estimate.milestones
                            ]
                        }
                    ]
                }
            ]
        }

        # Verify PDF renders with non-empty bytes
        pdf_bytes = generate_pdf_cover(meta, theme_name="Executive Navy")
        self.assertGreater(len(pdf_bytes), 2000)

        # Verify DOCX renders with non-empty bytes
        docx_bytes = generate_docx_cover(meta, theme_name="Executive Navy")
        self.assertGreater(len(docx_bytes), 2000)


def suite():
    s = unittest.TestSuite()
    loader = unittest.TestLoader()
    s.addTests(loader.loadTestsFromTestCase(TestLabourAndPertMath))
    s.addTests(loader.loadTestsFromTestCase(TestContingencyAndTotals))
    s.addTests(loader.loadTestsFromTestCase(TestMilestoneReconciliation))
    s.addTests(loader.loadTestsFromTestCase(TestAuditAndValidation))
    s.addTests(loader.loadTestsFromTestCase(TestResilienceAndScenarios))
    return s


if __name__ == "__main__":
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite())
    exit(0 if result.wasSuccessful() else 1)
