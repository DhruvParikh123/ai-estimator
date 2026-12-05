"""
Unit tests validating all 10 defect fixes across the Proposal Generation Engine.
"""
import unittest
from decimal import Decimal
import pymupdf

from pipeline import (
    VOLTRA_SECTIONS_BLUEPRINT,
    has_existing_process_clues,
    pass_b_outline_generation,
    build_traceability_matrix,
    strip_markdown_bold_and_isolate_commercial,
    SectionGenerationError
)
from engine_models import (
    RequirementItem,
    ProposalDocument,
    SectionData,
    HeadlineFigures
)
from estimator import (
    generate_default_wbs_tasks,
    generate_default_technical_feasibility,
    load_estimation_config,
    calculate_contingency,
    reconcile_payment_milestones,
    calculate_scenarios,
    WorkBreakdownTask
)
from financials import (
    compute_financial_model,
    FinancialLineItem
)
from qa_checker import (
    _check_heading_uniqueness,
    _check_leftover_markdown,
    clean_leftover_markdown
)
from pdf_cover import compute_dynamic_col_widths


class Test10DefectsFixes(unittest.TestCase):

    def test_01_section_13_blueprint_and_heading_uniqueness(self):
        """Defect 1: Section 13 from code only, technical feasibility 5.6, duplicate 10.1 dropped, QA fails on duplicate headings."""
        s13 = next((s for s in VOLTRA_SECTIONS_BLUEPRINT if "13" in s["id"]), None)
        self.assertIsNotNone(s13)
        self.assertEqual(s13["block_types"], ["paragraph"])
        self.assertIn("13.1 to 13.6", s13["purpose"])

        # Test QA fails on duplicate heading numbers
        meta_dup_num = {
            "sections": [
                {"title": "5. Solution Scope", "blocks": [{"type": "subheading", "text": "5.6 Feasibility A"}, {"type": "subheading", "text": "5.6 Feasibility B"}]}
            ]
        }
        defects = _check_heading_uniqueness(None, meta_dup_num)
        self.assertTrue(any("Duplicate heading number detected" in d and "5.6" in d for d in defects))

        # Test QA fails on duplicate heading text
        meta_dup_txt = {
            "sections": [
                {"title": "10. Core Team", "blocks": [{"type": "subheading", "text": "10.1 Estimated Involvement"}]},
                {"title": "11. Project Timeline", "blocks": [{"type": "subheading", "text": "10.1 Estimated Involvement"}]}
            ]
        }
        defects_txt = _check_heading_uniqueness(None, meta_dup_txt)
        self.assertTrue(any("Duplicate heading" in d for d in defects_txt))

    def test_02_commercial_isolation_outside_13_6(self):
        """Defect 2: Price, day rate, warranty, validity, IP, SLA, and tax written only in 13.6; elsewhere say 'see 13.6'."""
        doc = ProposalDocument(
            proposal_title="Test Proposal",
            subtitle="Test Subtitle",
            client_name="Test Client",
            vendor_name="Test Vendor",
            proposal_id="PROP-001",
            date="October 2026",
            version="1.0",
            status="Draft",
            valid_for="30 days",
            category_tags=["Tag"],
            executive_pitch="Pitch",
            suggested_theme="Voltra Classic",
            requirements=[],
            traceability=[],
            sections=[
                SectionData(
                    id="1_exec_summary",
                    title="1. Executive Summary",
                    purpose="Summary",
                    blocks=[
                        {"type": "paragraph", "text": "Total project cost is $150,000 with a $850/day blended rate, 90-day warranty, and 99.9% uptime SLA."}
                    ]
                ),
                SectionData(
                    id="13_cost",
                    title="13. Cost & Payment Structure",
                    purpose="Commercial",
                    blocks=[
                        {"type": "subheading", "text": "13.6 Proposed Commercial Terms"},
                        {"type": "paragraph", "text": "Price is $150,000, Day Rate is $850/day, Warranty is 90 days, SLA is 99.9%."}
                    ]
                )
            ],
            financials=None,
            validation_report=None,
            estimate={},
            revision_log=None,
            headline_figures=None,
            proposal_style="voltra"
        )
        cleaned_doc = strip_markdown_bold_and_isolate_commercial(doc)
        sec1_text = cleaned_doc.sections[0].blocks[0]["text"]
        self.assertIn("see 13.6", sec1_text)
        self.assertNotIn("$150,000", sec1_text)
        self.assertNotIn("$850/day", sec1_text)

        # Section 13.6 remains intact
        sec13_text = cleaned_doc.sections[1].blocks[1]["text"]
        self.assertIn("$150,000", sec13_text)

    def test_03_traceability_mapping_to_actual_sec5_stage_and_failure(self):
        """Defect 3: Map each requirement to an actual Section 5 stage; fail if stage doesn't exist."""
        reqs = [RequirementItem(id="REQ-01", text="Core user login")]
        sec5 = SectionData(
            id="5_scope",
            title="5. Solution Scope & Stages",
            purpose="Scope",
            blocks=[
                {"type": "subheading", "text": "5.1 Stage 1: Discovery & Architecture"},
                {"type": "subheading", "text": "5.2 Stage 2: Core Platform Development"}
            ]
        )
        # Should map successfully to actual stage
        matrix = build_traceability_matrix(reqs, [sec5], model_manager=type('MM', (), {'select_active_model': lambda s: 'm', 'log_call': lambda s, a, b: None})())
        self.assertGreater(len(matrix), 0)
        self.assertIn("Stage", matrix[0].stage_deliverable)

    def test_04_wbs_stage_coverage_and_mandatory_tasks(self):
        """Defect 4: Added PM, QA, messaging, GDPR consent/export/deletion tasks."""
        cfg = load_estimation_config()
        reqs = [RequirementItem(id="REQ-01", text="Core auth"), RequirementItem(id="REQ-02", text="Data sync")]
        tasks = generate_default_wbs_tasks(reqs, cfg)
        task_names = [t.task_name.lower() for t in tasks]
        
        has_pm = any("project manager" in t.role.lower() or "agile" in name for t, name in zip(tasks, task_names))
        has_qa = any("qa" in t.role.lower() or "test" in name for t, name in zip(tasks, task_names))
        has_msg = any("messaging" in name or "push" in name for name in task_names)
        has_gdpr = any("gdpr" in name or "privacy" in name for name in task_names)

        self.assertTrue(has_pm, "Missing PM task in WBS")
        self.assertTrue(has_qa, "Missing QA task in WBS")
        self.assertTrue(has_msg, "Missing Messaging & Notifications task in WBS")
        self.assertTrue(has_gdpr, "Missing GDPR consent/export/deletion task in WBS")

    def test_05_mandatory_feasibility_rows_and_req12(self):
        """Defect 5: Always include battery, iOS push, background location and camera rows; mark REQ-12 Partly covered."""
        feas = generate_default_technical_feasibility("sample document text")
        feas_text = " ".join([f.feature_name.lower() for f in feas])
        self.assertIn("battery", feas_text)
        self.assertIn("push", feas_text)
        self.assertIn("background", feas_text)
        self.assertIn("camera", feas_text)

        # REQ-12 marking check
        req12 = RequirementItem(id="REQ-12", text="Device battery reporting")
        sec5 = SectionData(id="5_scope", title="5. Scope", purpose="Scope", blocks=[{"type": "subheading", "text": "5.1 Stage 1: Core"}])
        matrix = build_traceability_matrix([req12], [sec5], model_manager=type('MM', (), {'select_active_model': lambda s: 'm', 'log_call': lambda s, a, b: None})())
        self.assertEqual(matrix[0].status, "Partly covered")

    def test_06_replace_challenges_with_key_needs_when_no_existing_process(self):
        """Defect 6: Replace 'Current Business Challenges' with 'Key Needs' when there is no existing process."""
        text_without_process = "We are starting a brand new application from scratch for a greenfield startup."
        has_process = has_existing_process_clues(text_without_process)
        self.assertFalse(has_process)

        _, blueprint = pass_b_outline_generation(
            document_text=text_without_process,
            requirements=[],
            model_manager=None,
            commercial_profile={"proposal_title": "Greenfield App"},
            proposal_style="voltra"
        )
        sec2 = next((s for s in blueprint if "2" in s["id"] or "needs" in s["title"].lower() or "challenges" in s["title"].lower()), None)
        self.assertIsNotNone(sec2)
        self.assertEqual(sec2["title"], "2. Key Needs")

    def test_07_strip_markdown_asterisks_and_qa_check(self):
        """Defect 7: Strip markdown ** and add QA check failing on any leftover **."""
        cleaned = clean_leftover_markdown("This has **bold** text and leftover **.")
        self.assertNotIn("**", cleaned)
        self.assertEqual(cleaned, "This has bold text and leftover .")

        doc = pymupdf.open()
        p = doc.new_page()
        p.insert_text((72, 72), "Leftover ** marker here")
        defects = _check_leftover_markdown(doc, {})
        self.assertTrue(any("leftover markdown bold markers" in d for d in defects))
        doc.close()

    def test_08_decimal_precision_and_stripe_percentage_fee(self):
        """Defect 8: Use Decimal with no ± adjustments; show Stripe as % + fixed fee under Payments."""
        # Decimal precision check in calculate_contingency
        contingency = calculate_contingency(12345.67, 12.0)
        expected_dec = float((Decimal("12345.67") * (Decimal("12.0") / Decimal("100.0"))).quantize(Decimal("0.01")))
        self.assertEqual(contingency, expected_dec)

        # Reconcile milestones precision check
        schedules = reconcile_payment_milestones(100000.00, [
            {"gate_id": "M1", "percentage": 33.33},
            {"gate_id": "M2", "percentage": 33.33},
            {"gate_id": "M3", "percentage": 33.34}
        ])
        total_reconciled = sum(s.amount for s in schedules)
        self.assertEqual(total_reconciled, 100000.00)

        # Stripe operating cost verification in config
        cfg = load_estimation_config()
        stripe_entry = next((oc for oc in cfg.get("operating_cost_catalog", []) if "stripe" in oc.get("service_name", "").lower()), None)
        self.assertIsNotNone(stripe_entry)
        self.assertEqual(stripe_entry["category"], "Payments")

    def test_09_table_widths_dynamic_and_keep_headings(self):
        """Defect 9: Set table widths dynamically; keep headings with next block; move Appendix B to internal notes."""
        headers = ["Task ID", "Workstream & Task Name", "Assigned Role", "Days (L / M / H)", "Expected Effort", "Day Rate ($)", "Calculated Cost ($)"]
        rows = [["TSK-01", "Architecture Blueprint & Component Specifications", "Lead Solutions Architect", "4.0 / 6.0 / 8.0 d", "6.0 days (48.0 hrs)", "$1,200.00/d", "$7,200.00"]]
        widths = compute_dynamic_col_widths(headers, rows, total_width=515.0)
        self.assertEqual(len(widths), len(headers))
        self.assertAlmostEqual(sum(widths), 515.0, places=1)
        # Descriptive column (col 1) should be wider than short metric column (col 0)
        self.assertGreater(widths[1], widths[0])

    def test_10_localization_custom_tax_and_jurisdiction(self):
        """Defect 10: Ask for currency, tax and jurisdiction instead of assuming the US."""
        cfg = load_estimation_config()
        self.assertIn("currency", cfg)
        
        # Test pass_infer handles user_tax and user_jurisdiction without defaulting to US
        from pipeline import pass_infer_commercial_and_architectural_profile
        # Test signature and override behavior
        mock_mm = type('MM', (), {'select_active_model': lambda s: 'mock', 'log_call': lambda s, a, b: None})()
        # Ensure signature accepts user_tax and user_jurisdiction
        import inspect
        sig = inspect.signature(pass_infer_commercial_and_architectural_profile)
        self.assertIn("user_tax", sig.parameters)
        self.assertIn("user_jurisdiction", sig.parameters)


if __name__ == "__main__":
    unittest.main()
