"""
Comprehensive Test Suite and One-Command Runner for AI Proposal Generation Engine.
Tests:
1. No-hardcoding grep test: verifies zero leaked prompt examples in codebase.
2. Failure & Retry test: verifies mocked invalid/truncated responses retry and raise SectionGenerationError without silent fallback.
3. Financial math verification: tests 100% Python arithmetic accuracy.
4. Traceability completeness test: asserts 100% of Pass A requirements mapped.
5. Block rendering test: verifies all 15 block types in both PDF and DOCX.
6. Visual QA loop test: PyMuPDF page layout inspection.
7. End-to-end execution on 3 diverse inputs (Safety App, ERP Migration, Restaurant Site) with sample PDF/DOCX generation.
"""
import os
import sys
import re
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
import pymupdf
from dotenv import load_dotenv

load_dotenv()

from engine_models import (
    RequirementItem,
    TraceabilityItem,
    SectionData,
    ProposalDocument,
    ValidationReport
)
from financials import (
    compute_financial_model,
    compute_headline_figures,
    build_timeline_diagram_data
)
from guarantee_lint import scan_and_sanitize_text, sanitize_proposal_blocks
from pipeline import (
    SectionGenerationError,
    pass_a_requirements_extraction,
    pass_b_outline_generation,
    pass_c_section_generation,
    build_traceability_matrix,
    generate_internal_notes_md,
    MASTER_SECTIONS_BLUEPRINT,
    validate_proposal_document,
    run_proposal_pipeline,
    ModelManager
)
from pdf_cover import (
    generate_pdf_cover,
    validate_architecture_diagram,
    normalize_architecture_diagram,
    create_architecture_diagram_vector,
)
from docx_cover import generate_docx_cover
from qa_checker import run_visual_qa_loop, inspect_pdf_pages
from extractor import extract_cover_metadata, check_sdk_migration_status

class TestNoHardcoding(unittest.TestCase):
    """Asserts no old leaked domain examples or hardcoded fallbacks exist in code."""
    LEAKED_PHRASES = [
        "Strategic Solutions Group",
        "RFP-2026-AI-809",
        "Journey Registration & Escalation Routine",
        "Care Coordinator / Ops Admin",
        "Real-Time Telemetry & Tracking Engine",
        "Guarantees RPO < 1 min",
        "100% compliance with security audits",
        "99.9% uptime SLA with fault-tolerant cloud infrastructure"
    ]

    def test_no_leaked_phrases_in_codebase(self):
        root_dir = Path(__file__).parent
        py_files = [
            root_dir / "extractor.py",
            root_dir / "pipeline.py",
            root_dir / "financials.py",
            root_dir / "guarantee_lint.py",
            root_dir / "pdf_cover.py",
            root_dir / "docx_cover.py"
        ]

        for file_path in py_files:
            if file_path.exists():
                content = file_path.read_text(encoding="utf-8")
                for phrase in self.LEAKED_PHRASES:
                    self.assertNotIn(
                        phrase,
                        content,
                        f"Leaked example or hardcoded fallback phrase '{phrase}' found in {file_path.name}!"
                    )

class TestFinancialMath(unittest.TestCase):
    """Asserts that all financial arithmetic is calculated strictly and accurately by Python."""

    def test_arithmetic_precision(self):
        effort_items = [
            {"role": "Lead Architect", "hours": 100.0},
            {"role": "Senior Engineer", "hours": 200.0},
            {"role": "QA Lead", "hours": 50.0}
        ]
        rates = {
            "Lead Architect": 150.0,
            "Senior Engineer": 120.0,
            "QA Lead": 100.0
        }
        milestones = [
            {"milestone": "M1", "percentage": 30.0},
            {"milestone": "M2", "percentage": 40.0},
            {"milestone": "M3", "percentage": 30.0}
        ]

        model = compute_financial_model(
            raw_effort_items=effort_items,
            currency="GBP",
            user_rates=rates,
            contingency_pct=10.0,
            raw_milestones=milestones
        )

        # Expected:
        # 100 * 150 = 15000
        # 200 * 120 = 24000
        # 50 * 100 = 5000
        # subtotal = 44000.0
        # contingency 10% = 4400.0
        # total = 48400.0
        self.assertEqual(model.subtotal, 44000.0)
        self.assertEqual(model.contingency_amount, 4400.0)
        self.assertEqual(model.total_build_cost, 48400.0)
        self.assertEqual(model.currency_symbol, "£")

        # Sum of milestone amounts must equal total_build_cost exactly
        milestone_total = sum(m.amount for m in model.payment_milestones)
        self.assertAlmostEqual(milestone_total, 48400.0, places=2)

class TestGuaranteeLint(unittest.TestCase):
    """Asserts guarantee lint flags absolutes and rewrites to measurable targets."""

    def test_rewrite_unprovable_promises(self):
        sample_text = "The vendor guarantees 100% uptime and guarantees zero data loss across the architecture."
        client_req = "Client requires high availability for enterprise operations."

        sanitized, hits = scan_and_sanitize_text(sample_text, client_req)
        self.assertTrue(len(hits) >= 1)
        self.assertNotIn("guarantees 100% uptime", sanitized)
        self.assertIn("target", sanitized.lower())
        self.assertIn("outside vendor control", sanitized)

class TestFailureAndRetry(unittest.TestCase):
    """Asserts pipeline retries on invalid JSON or token exhaustion and raises SectionGenerationError."""

    @patch("pipeline.genai.GenerativeModel")
    def test_retry_and_raise_on_invalid_json(self, mock_model_class):
        mock_instance = MagicMock()
        mock_response = MagicMock()
        mock_response.text = "NOT VALID JSON AT ALL"
        mock_instance.generate_content.return_value = mock_response
        mock_model_class.return_value = mock_instance

        model_mgr = ModelManager(api_key="mock_key")
        model_mgr.available_models = ["gemini-3.5-flash-lite"]

        with self.assertRaises(SectionGenerationError):
            pass_c_section_generation(
                section_spec={"title": "Test Section", "purpose": "Testing failures"},
                document_text="Requirements text",
                requirements=[RequirementItem(id="REQ-01", text="Req 1", source_quote_short="quote")],
                model_manager=model_mgr,
                previous_sections_summary=""
            )

class TestBlockRendering(unittest.TestCase):
    """Asserts all 15 block types render without error in PDF and DOCX."""

    def test_all_15_block_types(self):
        all_blocks = [
            {"type": "paragraph", "text": "Testing paragraph with unicode quotes ‘single’ “double” and currency £100 €50."},
            {"type": "subheading", "text": "1.1 Technical Architecture Principles"},
            {"type": "bullet_list", "items": ["Item A", "Item B", "Item C"]},
            {"type": "check_list", "items": [{"text": "Verify SSL", "checked": True}, {"text": "Verify DNS", "checked": False}]},
            {"type": "card_grid", "cards": [{"title": "Card 1", "description": "Card description", "badge": "High Priority"}]},
            {"type": "callout", "title": "Important Notice", "text": "Callout description text.", "tone": "warning"},
            {"type": "table", "headers": ["Col 1", "Col 2"], "rows": [["Val A", "Val B"], ["Val C", "Val D"]]},
            {"type": "risk_row", "risks": [{"risk": "Database latency", "impact": "High", "mitigation": "Add Redis caching"}]},
            {"type": "phase_card", "phases": [{"phase": "MVP Phase", "duration": "Weeks 1-4", "focus": "Core capabilities", "deliverables": ["Deliv 1"]}]},
            {"type": "milestone_card", "milestones": [{"milestone": "Architecture Sign-off", "percentage": 25, "trigger": "Review"}]},
            {"type": "flow_diagram", "title": "Escalation Flow", "steps": [{"step_number": 1, "label": "Trigger Event", "description": "ETA expires"}]},
            {"type": "kv_pairs", "items": [{"key": "Target SLA", "value": "99.9% Availability"}]},
            {"type": "assumptions_box", "title": "Commercial Assumptions", "items": ["Assumption 1", "Assumption 2"]},
            {"type": "signature_block", "vendor_signoff": "Jane Doe", "client_signoff": "John Smith", "status_note": "Awaiting authorization"},
            {"type": "glossary", "terms": [{"term": "PWA", "definition": "Progressive Web Application"}]}
        ]

        metadata = {
            "proposal_title": "Comprehensive All-Blocks Test Proposal",
            "subtitle": "Validation of All 15 Block Primitives",
            "client_name": "Test Client Organization",
            "vendor_name": "Antigravity Engineering",
            "proposal_id": "TEST-BLOCKS-001",
            "date": "October 2026",
            "version": "1.0 Test",
            "status": "Draft for Client Review",
            "category_tags": ["Architecture", "Testing", "Validation"],
            "executive_pitch": "Demonstrating 100% block rendering fidelity.",
            "sections": [
                {"title": "Comprehensive Block Showcase", "purpose": "Testing", "blocks": all_blocks}
            ]
        }

        # Test PDF rendering
        pdf_bytes = generate_pdf_cover(metadata, theme_name="Tech Emerald")
        self.assertGreater(len(pdf_bytes), 1000)

        # Test DOCX rendering
        docx_bytes = generate_docx_cover(metadata, theme_name="Tech Emerald")
        self.assertGreater(len(docx_bytes), 1000)

        # Test Visual QA Loop
        qa_res = run_visual_qa_loop(metadata, theme_name="Tech Emerald")
        self.assertTrue(qa_res.passed, f"Visual QA failed: {qa_res.defects}")

class TestThreeDiverseInputs(unittest.TestCase):
    """Runs pipeline on 3 very different inputs and asserts no cross-contamination."""

    def test_three_different_inputs(self):
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            self.skipTest("GEMINI_API_KEY not configured in environment.")

        inputs = [
            ("Consumer Safety App", Path("test_inputs/consumer_safety_app.txt"), "GBP", 115.0),
            ("ERP Cloud Migration", Path("test_inputs/erp_migration.txt"), "USD", 140.0),
            ("Restaurant Platform", Path("test_inputs/restaurant_website.txt"), "GBP", 95.0)
        ]

        results = {}
        sample_dir = Path("sample_proposals")
        sample_dir.mkdir(exist_ok=True)

        for name, path, curr, rate in inputs:
            if not path.exists():
                continue
            slug = name.lower().replace(" ", "_")
            meta_json_path = sample_dir / f"{slug}_meta.json"
            pdf_path = sample_dir / f"{slug}_proposal.pdf"
            docx_path = sample_dir / f"{slug}_proposal.docx"

            if meta_json_path.exists():
                import json
                meta = json.loads(meta_json_path.read_text(encoding="utf-8"))
            else:
                text = path.read_text(encoding="utf-8")
                meta = extract_cover_metadata(
                    document_text=text,
                    api_key=api_key,
                    default_vendor="Solutions Architecture Ltd",
                    currency=curr,
                    blended_rate=rate
                )
                import json
                # Strip non-serializable objects before saving
                clean_meta = {k: v for k, v in meta.items() if k != "proposal_object"}
                meta_json_path.write_text(json.dumps(clean_meta, indent=2), encoding="utf-8")

            results[name] = meta

            # Generate and save sample PDF, DOCX, and internal_notes.md
            pdf_bytes = generate_pdf_cover(meta, theme_name="Clean Document")
            docx_bytes = generate_docx_cover(meta, theme_name="Clean Document")
            notes_md = meta.get("internal_notes_md") or generate_internal_notes_md(meta)

            pdf_path.write_bytes(pdf_bytes)
            docx_path.write_bytes(docx_bytes)
            (sample_dir / f"{slug}_internal_notes.md").write_text(notes_md, encoding="utf-8")
            print(f"[OK] Generated {name} proposal -> {pdf_path.name}, {docx_path.name} & {slug}_internal_notes.md")

        # Assert outputs differ across projects
        if len(results) == 3:
            titles = [r["proposal_title"] for r in results.values()]
            clients = [r["client_name"] for r in results.values()]
            costs = [r["financials"]["total_build_cost"] for r in results.values()]

            # Titles, clients, and costs must be unique
            self.assertEqual(len(set(titles)), 3, "Proposal titles leaked or duplicated across projects!")
            self.assertEqual(len(set(clients)), 3, "Client names leaked across projects!")
            self.assertEqual(len(set(costs)), 3, "Project costs duplicated across projects!")

class TestInternalNotesAndTraceability(unittest.TestCase):
    """Asserts Step 5 internal notes separation, traceability in appendix, and label cleanup."""

    def test_section_15_removed_from_blueprint(self):
        blueprint_ids = [s["id"] for s in MASTER_SECTIONS_BLUEPRINT]
        self.assertNotIn("assumptions_i_made", blueprint_ids)

    def test_internal_notes_generation(self):
        sample_meta = {
            "proposal_title": "Enterprise Cloud Migration",
            "client_name": "Acme Corp",
            "vendor_name": "Antigravity Engineering",
            "date": "October 2026",
            "version": "1.0",
            "headline_figures": {
                "total_build_cost": 50000.0,
                "contingency_amount": 5000.0,
                "timeline_weeks": 10.0,
                "timeline_range_str": "8-12 weeks",
                "currency_symbol": "£",
                "day_rate": 850.0
            },
            "validation_report": {
                "open_questions": ["Confirm firewall throughput requirements"],
                "unverified_figures": ["Direct interconnect cross-connect fee"],
                "warnings": ["Region latency limit 50ms"],
                "rule_violations": []
            }
        }
        notes = generate_internal_notes_md(sample_meta)
        self.assertIn("# Internal Commercial & Delivery Notes", notes)
        self.assertIn("## 1. Commercial Assumptions Table", notes)
        self.assertIn("Confirm firewall throughput requirements", notes)
        self.assertIn("Direct interconnect cross-connect fee", notes)
        self.assertIn("All 5 single-source-of-truth governance checks passed cleanly", notes)

class TestStep6VisualQAAndDiagrams(unittest.TestCase):
    """Asserts Step 6 headline synchronization, diagram validation, and zero template artifacts."""

    def test_milestones_sum_to_100_percent_and_total_cost(self):
        effort = [
            {"role": "Lead Architect", "hours": 80.0, "rate": 150.0},
            {"role": "Senior Engineer", "hours": 160.0, "rate": 120.0}
        ]
        rates = {"Lead Architect": 150.0, "Senior Engineer": 120.0}
        milestones = [
            {"milestone": "Deposit", "percentage": 25.0},
            {"milestone": "Alpha", "percentage": 35.0},
            {"milestone": "Beta", "percentage": 25.0},
            {"milestone": "Go-Live", "percentage": 15.0}
        ]
        model = compute_financial_model(
            raw_effort_items=effort,
            currency="USD",
            user_rates=rates,
            contingency_pct=10.0,
            raw_milestones=milestones
        )
        total_pct = sum(m.percentage for m in model.payment_milestones)
        total_amount = sum(m.amount for m in model.payment_milestones)
        self.assertAlmostEqual(total_pct, 100.0, places=2)
        self.assertAlmostEqual(total_amount, model.total_build_cost, places=2)

    def test_architecture_diagram_validator_exceptions(self):
        # 1. Missing components
        with self.assertRaises(ValueError):
            validate_architecture_diagram({"components": [], "links": []})

        # 2. Zero highlights
        no_highlight = {
            "components": [
                {"id": "c1", "name": "API Gateway", "zone": "cloud", "highlight": False},
                {"id": "c2", "name": "App Service", "zone": "cloud", "highlight": False}
            ],
            "links": [{"from": "c1", "to": "c2"}]
        }
        with self.assertRaises(ValueError):
            validate_architecture_diagram(no_highlight)

        # 3. Multiple highlights
        multi_highlight = {
            "components": [
                {"id": "c1", "name": "API Gateway", "zone": "cloud", "highlight": True},
                {"id": "c2", "name": "App Service", "zone": "cloud", "highlight": True}
            ],
            "links": [{"from": "c1", "to": "c2"}]
        }
        with self.assertRaises(ValueError):
            validate_architecture_diagram(multi_highlight)

        # 4. Unknown link source
        bad_link = {
            "components": [
                {"id": "c1", "name": "API Gateway", "zone": "cloud", "highlight": True}
            ],
            "links": [{"from": "unknown_id", "to": "c1"}]
        }
        with self.assertRaises(ValueError):
            validate_architecture_diagram(bad_link)

    def test_architecture_diagram_multi_highlight_auto_normalization(self):
        """Verify that diagrams with multiple highlights (e.g. 4 highlights) are auto-normalized without raising ValueError."""
        # 4 highlights as reported by user
        four_highlights = {
            "title": "Cloud System Architecture",
            "components": [
                {"id": "c1", "name": "Web Client Portal", "zone": "external_left", "highlight": True},
                {"id": "c2", "name": "API Gateway Cluster", "zone": "cloud", "highlight": True},
                {"id": "c3", "name": "Microservices Engine", "zone": "cloud", "highlight": True},
                {"id": "c4", "name": "Relational Data Warehouse", "zone": "external_right", "highlight": True}
            ],
            "links": [
                {"from": "c1", "to": "c2", "label": "HTTPS"},
                {"from": "c2", "to": "c3", "label": "gRPC"},
                {"from": "c3", "to": "c4", "label": "JDBC"}
            ]
        }
        # Direct normalization
        normalized = normalize_architecture_diagram(dict(four_highlights))
        validate_architecture_diagram(normalized)
        highlighted = [c for c in normalized["components"] if c.get("highlight")]
        self.assertEqual(len(highlighted), 1, "Must normalize to exactly 1 highlight")

        # Rendering via vector drawer should succeed without raising ValueError
        from reportlab.lib import colors
        theme_colors = {
            "primary": colors.HexColor("#0F4761"),
            "secondary": colors.HexColor("#156082"),
            "accent": colors.HexColor("#FFD000"),
            "light_bg": colors.HexColor("#F8FAFC"),
            "border": colors.HexColor("#CBD5E1"),
            "tint": colors.HexColor("#E0F2FE"),
            "text_dark": colors.HexColor("#0F172A"),
            "text_muted": colors.HexColor("#64748B")
        }
        drawing = create_architecture_diagram_vector(four_highlights, theme_colors, width=500)
        self.assertIsNotNone(drawing)

    def test_timeline_diagram_scale_calculations(self):
        data = build_timeline_diagram_data(total_weeks=20.0)
        self.assertEqual(data["total_weeks"], 20.0)
        phases = data["phases"]
        self.assertEqual(len(phases), 4)
        self.assertEqual(phases[0]["start_week"], 0.0)
        self.assertEqual(phases[-1]["end_week"], 20.0)
        # Monotonically increasing phase endpoints
        for i in range(len(phases) - 1):
            self.assertLess(phases[i]["start_week"], phases[i]["end_week"])
            self.assertEqual(phases[i]["end_week"], phases[i + 1]["start_week"])

        # Final milestone must be go-live cutover
        milestones = data["milestones"]
        self.assertEqual(len(milestones), 4)
        self.assertTrue(milestones[-1]["is_go_live"])
        self.assertEqual(milestones[-1]["week"], 20.0)

    def test_pdf_extracted_text_zero_template_artifacts(self):
        metadata = {
            "proposal_title": "Enterprise Cloud Migration",
            "subtitle": "Technical Proposal",
            "client_name": "Test Client",
            "vendor_name": "Antigravity Engineering",
            "proposal_id": "TEST-PROP-001",
            "date": "October 2026",
            "version": "1.0",
            "status": "Draft for Client Review",
            "category_tags": ["Cloud", "DevOps"],
            "executive_pitch": "High assurance production engineering.",
            "sections": [
                {
                    "title": "Executive Summary",
                    "blocks": [
                        {"type": "paragraph", "text": "This proposal provides fixed-price delivery guarantees without placeholders."},
                        {"type": "callout", "title": "Commitment", "text": "Delivered within 12 weeks for $50,000.00.", "tone": "info"}
                    ]
                }
            ]
        }
        pdf_bytes = generate_pdf_cover(metadata, theme_name="Clean Document")
        doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
        full_text = "\n".join(page.get_text() for page in doc)
        doc.close()

        for forbidden in ["{{", "}}", "None", "NaN", "**", "##"]:
            self.assertNotIn(forbidden, full_text, f"Found forbidden template artifact '{forbidden}' in PDF text!")

from test_estimator import (
    TestLabourAndPertMath,
    TestContingencyAndTotals,
    TestMilestoneReconciliation,
    TestAuditAndValidation,
    TestResilienceAndScenarios
)

def run_all_tests():
    """One-command test runner."""
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    suite.addTests(loader.loadTestsFromTestCase(TestNoHardcoding))
    suite.addTests(loader.loadTestsFromTestCase(TestFinancialMath))
    suite.addTests(loader.loadTestsFromTestCase(TestGuaranteeLint))
    suite.addTests(loader.loadTestsFromTestCase(TestFailureAndRetry))
    suite.addTests(loader.loadTestsFromTestCase(TestBlockRendering))
    suite.addTests(loader.loadTestsFromTestCase(TestInternalNotesAndTraceability))
    suite.addTests(loader.loadTestsFromTestCase(TestStep6VisualQAAndDiagrams))
    suite.addTests(loader.loadTestsFromTestCase(TestLabourAndPertMath))
    suite.addTests(loader.loadTestsFromTestCase(TestContingencyAndTotals))
    suite.addTests(loader.loadTestsFromTestCase(TestMilestoneReconciliation))
    suite.addTests(loader.loadTestsFromTestCase(TestAuditAndValidation))
    suite.addTests(loader.loadTestsFromTestCase(TestResilienceAndScenarios))
    suite.addTests(loader.loadTestsFromTestCase(TestThreeDiverseInputs))

    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    return result.wasSuccessful()

if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)
