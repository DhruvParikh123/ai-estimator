"""
Unit tests for the Proposal Formatting Selection Feature.
Validates all 6 executive proposal templates:
- Professional Corporate
- Simple and Clean
- Modern Business
- Minimalist
- Formal Report
- Detailed Technical Proposal

Ensures consistent formatting, table layout preservation, dynamic switching,
and full backward compatibility with legacy formats.
"""
import os
import sys
import unittest
from pathlib import Path

# Add engine directory to path
ENGINE_DIR = Path(__file__).resolve().parent
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

try:
    import pymupdf
except ImportError:
    import fitz as pymupdf

from proposal_formats import (
    PROPOSAL_FORMATS,
    get_format_config,
    list_proposal_formats,
    normalize_proposal_format,
)
from pdf_cover import generate_pdf_cover


class ProposalFormatsTestCase(unittest.TestCase):
    def setUp(self):
        self.sample_metadata = {
            "proposal_title": "Enterprise Cloud Migration & Data Warehouse",
            "proposal_id": "PROP-2026-ECM",
            "client_name": "Apex Global Financial Corp",
            "vendor_name": "Antigravity Solutions Inc.",
            "version": "1.0",
            "valid_for": "45 Days",
            "classification": "CONFIDENTIAL",
            "requirements": [
                {"id": "REQ-01", "description": "High-throughput Real-Time Kafka Data Pipeline", "status": "Proposed"},
                {"id": "REQ-02", "description": "Multi-region Snowflake Warehouse Architecture", "status": "Proposed"},
                {"id": "REQ-03", "description": "SOC-2 Type II Compliance & IAM Governance", "status": "Proposed"},
            ],
            "sections": [
                {
                    "title": "1. Executive Summary & Strategic Architecture",
                    "purpose": "Define strategic alignment and high-level delivery scope",
                    "blocks": [
                        {
                            "type": "paragraph",
                            "content": "This proposal provides an enterprise-grade cloud migration plan tailored to Apex Global Financial Corp. The architecture emphasizes high reliability, zero-downtime cutover, and automated compliance verification across multi-region VPC topologies."
                        },
                        {
                            "type": "paragraph",
                            "text": "Core Requirement REQ-01: High-throughput Real-Time Kafka Data Pipeline across multi-cloud brokers."
                        },
                        {
                            "type": "callout",
                            "title": "Architectural Guarantee",
                            "content": "Deterministic 99.999% SLA across financial reporting pipelines with continuous replication."
                        }
                    ]
                },
                {
                    "title": "2. Risk Mitigation & Technical Feasibility",
                    "purpose": "Analyze implementation risks and engineering mitigation controls",
                    "blocks": [
                        {
                            "type": "table",
                            "headers": ["Risk ID", "Risk Description", "Severity", "Engineering Mitigation Details", "Status"],
                            "rows": [
                                ["RSK-01", "Legacy Oracle Database Schema Drift during CDC replication", "High", "Deploy schema registry validation with automated canary dry-runs and rollback triggers", "Mitigated"],
                                ["RSK-02", "High-frequency transaction spikes exceeding 100k TPS", "Medium", "Provision auto-scaling Apache Kafka topic clusters with multi-AZ broker rebalancing", "Mitigated"],
                                ["RSK-03", "Regulatory data sovereignty constraints across EU/US jurisdictions", "Critical", "Configure dedicated geographic partitioning and automated KMS encryption envelopment", "Enforced"]
                            ]
                        }
                    ]
                },
                {
                    "title": "3. Commercial Estimates & Financial Overview",
                    "purpose": "Detailed labor and operational financial summary",
                    "blocks": [
                        {
                            "type": "table",
                            "headers": ["Deliverable Phase", "Labor Hours", "Hourly Rate", "Phase Total", "Timeline"],
                            "rows": [
                                ["Phase 1: Architecture & Prototyping", "320 hrs", "$125.00/hr", "$40,000.00", "4 Weeks"],
                                ["Phase 2: Core Platform & Pipeline", "680 hrs", "$125.00/hr", "$85,000.00", "8 Weeks"],
                                ["Phase 3: Production Cutover & QA", "280 hrs", "$125.00/hr", "$35,000.00", "3 Weeks"]
                            ]
                        }
                    ]
                }
            ],
            "estimate": {
                "active_scenario": "Expected",
                "currency": "USD",
                "currency_symbol": "$",
                "active_totals": {
                    "total_project_cost": 160000.00,
                    "labor_hours": 1280.0,
                    "labor_cost": 160000.00,
                    "contingency_percentage": 15.0,
                    "contingency_amount": 24000.00,
                    "monthly_operating_cost": 420.00,
                    "first_year_tco": 189040.00,
                    "elapsed_calendar_weeks": 15.0,
                }
            }
        }

    def test_format_registry_and_configs(self):
        """Verify all 6 formatting templates are defined with all required metadata."""
        expected_formats = [
            "professional_corporate",
            "simple_clean",
            "modern_business",
            "minimalist",
            "formal_report",
            "detailed_technical",
        ]
        self.assertEqual(len(PROPOSAL_FORMATS), 6)
        for fmt_id in expected_formats:
            self.assertIn(fmt_id, PROPOSAL_FORMATS)
            cfg = get_format_config(fmt_id)
            self.assertEqual(cfg.id, fmt_id)
            self.assertTrue(len(cfg.name) > 0)
            self.assertTrue(len(cfg.description) > 0)
            self.assertTrue(len(cfg.badge) > 0)
            self.assertTrue(cfg.margin_lr > 0)
            self.assertTrue(cfg.body_font_size > 0)

    def test_normalization_and_backward_compatibility(self):
        """Test normalization for legacy voltra/classic and user friendly strings."""
        self.assertEqual(normalize_proposal_format("voltra"), "formal_report")
        self.assertEqual(normalize_proposal_format("Voltra Executive"), "formal_report")
        self.assertEqual(normalize_proposal_format("classic"), "simple_clean")
        self.assertEqual(normalize_proposal_format("simple"), "simple_clean")
        self.assertEqual(normalize_proposal_format("corporate"), "professional_corporate")
        self.assertEqual(normalize_proposal_format("modern"), "modern_business")
        self.assertEqual(normalize_proposal_format("minimal"), "minimalist")
        self.assertEqual(normalize_proposal_format("technical"), "detailed_technical")
        self.assertEqual(normalize_proposal_format("formal"), "formal_report")
        # Fallback
        self.assertEqual(normalize_proposal_format("unknown_format"), "professional_corporate")

    def test_all_6_pdf_templates_generate_valid_pdf(self):
        """Generate PDF for every template and verify PyMuPDF opens, has text, and preserved content."""
        all_formats = list_proposal_formats()
        self.assertEqual(len(all_formats), 6)

        for fmt in all_formats:
            fmt_id = fmt["id"]
            with self.subTest(format_id=fmt_id):
                pdf_bytes = generate_pdf_cover(
                    self.sample_metadata,
                    theme_name="Voltra Classic",
                    proposal_style=fmt_id,
                )
                self.assertIsInstance(pdf_bytes, bytes)
                self.assertTrue(pdf_bytes.startswith(b"%PDF"))
                self.assertGreater(len(pdf_bytes), 2000)

                # Open with PyMuPDF to inspect pages and text
                doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
                self.assertGreaterEqual(len(doc), 2, f"Template {fmt_id} should have at least 2 pages")

                # Extract text across all pages
                all_text = ""
                for page in doc:
                    all_text += page.get_text() + "\n"

                doc.close()

                # Content Preservation Assertions
                self.assertIn("Enterprise Cloud Migration", all_text, f"Missing title in {fmt_id}")
                self.assertIn("Apex Global Financial Corp", all_text, f"Missing client in {fmt_id}")
                self.assertIn("Antigravity Solutions Inc.", all_text, f"Missing vendor in {fmt_id}")
                self.assertIn("High-throughput Real-Time Kafka Data Pipeline", all_text, f"Missing REQ-01 in {fmt_id}")
                self.assertIn("Legacy Oracle Database Schema Drift", all_text, f"Missing table risk in {fmt_id}")
                self.assertIn("Phase 1: Architecture & Prototyping", all_text, f"Missing commercial phase in {fmt_id}")
                self.assertIn("$40,000.00", all_text, f"Missing cost figure in {fmt_id}")


if __name__ == "__main__":
    unittest.main()
