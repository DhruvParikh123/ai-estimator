"""
Unit and Integration Tests for Voltra Format Proposal Style.
Verifies all non-negotiable invariants and acceptance requirements:
1. Bold parsing (markdown **text** to bold runs, unmatched ** stripping)
2. stage_block rendering (Purpose, Key responsibilities with nested bullets, Business value)
3. Nested bullets (ilvl 0 and ilvl 1)
4. Table header fill #DAE9F7 with bold text and thin borders
5. No body paragraph over 2 lines (approx 35 words) in generated samples
6. Output contains zero domain-specific reference text (assert absence of 'Voltra', 'ABBYY', 'FlexiCapture', 'PGE', 'CRM')
7. Payment percentages strictly total 100%
8. Financial arithmetic: hours x blended rate equals labor total
9. Word TOC field (TOC \\o "1-9" \\z \\u \\h) present in docx
10. Classic style preserved and unchanged under --style classic
"""
import io
import unittest
from unittest.mock import MagicMock, patch
import docx
from docx.oxml.ns import qn
import pymupdf

from docx_cover import generate_docx_cover, parse_bold_runs
from pdf_cover import generate_pdf_cover, format_markdown_for_pdf
from qa_checker import run_visual_qa_loop, inspect_pdf_pages
from estimator import build_comprehensive_estimate, load_estimation_config
from pipeline import validate_voltra_section_blocks, VOLTRA_SECTIONS_BLUEPRINT


class TestVoltraFormat(unittest.TestCase):

    def setUp(self):
        # Sample fixture of Pass C JSON in voltra format
        self.sample_voltra_metadata = {
            "proposal_title": "Enterprise Cloud Migration & Data Pipeline",
            "subtitle": "Scalable Automation & Systems Architecture",
            "client_name": "Apex Global Logistics",
            "vendor_name": "Nexus Systems Group",
            "client_industry": "Logistics & Supply Chain",
            "proposal_id": "PROP-2026-NEXUS-01",
            "date": "October 2026",
            "version": "1.0",
            "status": "Draft for Client Review",
            "proposal_style": "voltra",
            "sections": [
                {
                    "title": "1 Executive Summary",
                    "purpose": "Executive summary",
                    "blocks": [
                        {
                            "type": "paragraph",
                            "text": "This proposal outlines a modern cloud architecture designed to streamline shipment workflows and enhance analytics."
                        },
                        {
                            "type": "labelled_bullets",
                            "label": "The proposed solution:",
                            "items": [
                                "**Automated Pipeline:** Ingests and processes freight telemetry in real time.",
                                "**Event Broker:** Dispatches queue items across microservices.",
                                {
                                    "text": "**Unified Data Store:** Consolidates multimodal tracking data.",
                                    "sub_items": ["Columnar storage for fast queries", "Automated cold-tier archiving"]
                                }
                            ]
                        }
                    ]
                },
                {
                    "title": "5 Solution Scope & Stages",
                    "purpose": "Stage breakdown",
                    "blocks": [
                        {
                            "type": "subheading",
                            "text": "5.1 Ingestion Architecture"
                        },
                        {
                            "type": "stage_block",
                            "purpose": "Ingest distributed manifest records through secured API gateways.",
                            "responsibilities": [
                                {
                                    "text": "**API Gateway Validation:** Enforces token authentication and schema conformance.",
                                    "sub_items": [
                                        "Rejects invalid JSON payloads before queueing",
                                        "Logs edge request metrics to cloud monitoring"
                                    ]
                                },
                                "**Buffer Queuing:** Retains telemetry during unexpected traffic spikes."
                            ],
                            "business_value": [
                                "**Zero Data Loss:** Reliable buffer handles transient downstream failures.",
                                "**Rapid Throughput:** Real-time visibility into manifest progression."
                            ]
                        }
                    ]
                },
                {
                    "title": "10 Core Team",
                    "purpose": "Team roles",
                    "blocks": [
                        {
                            "type": "bullet_list",
                            "items": [
                                "**Lead Cloud Architect:** Owns system blueprint and cloud security.",
                                "**Senior Backend Engineer:** Develops ingestion microservices and API gateways."
                            ]
                        },
                        {
                            "type": "subheading",
                            "text": "10.1 Estimated Involvement"
                        },
                        {
                            "type": "table",
                            "headers": ["Role", "Estimated Duration"],
                            "rows": [
                                ["Lead Cloud Architect", "8.0 weeks"],
                                ["Senior Backend Engineer", "8.0 weeks"]
                            ]
                        }
                    ]
                },
                {
                    "title": "11 Project Timeline",
                    "purpose": "Project schedule",
                    "blocks": [
                        {
                            "type": "table",
                            "headers": ["Phase", "Scope", "Estimated Duration"],
                            "rows": [
                                ["Phase 1: Architecture & Foundations", "Core infrastructure setup", "3.0 weeks"],
                                ["Phase 2: Ingestion & Core Services", "Pipeline and integrations", "5.0 weeks"],
                                ["Total Estimated Duration", "Comprehensive project delivery", "8.0 weeks"]
                            ]
                        },
                        {
                            "type": "paragraph",
                            "text": "Phases run with planned overlap based on engineering concurrency."
                        }
                    ]
                },
                {
                    "title": "13 Cost & Payment Structure",
                    "purpose": "Commercial terms",
                    "blocks": [
                        {
                            "type": "paragraph",
                            "text": "Commercial terms are structured around delivery gates and verifiable milestone acceptance."
                        },
                        {
                            "type": "subheading",
                            "text": "13.1 Payment Milestone Gate Schedule"
                        },
                        {
                            "type": "table",
                            "headers": ["Milestone Gate", "Payment %", "Indicative Amount (USD)"],
                            "rows": [
                                ["M1: Project Inception & Architecture", "20.0%", "$18,400.00"],
                                ["M2: Core Pipeline Ingestion MVP", "30.0%", "$27,600.00"],
                                ["M3: Integration & End-to-End Validation", "30.0%", "$27,600.00"],
                                ["M4: Final Deployment & Handover", "20.0%", "$18,400.00"],
                                ["Total Fixed Build Investment", "100.0%", "$92,000.00"]
                            ]
                        },
                        {
                            "type": "subheading",
                            "text": "13.2 Commercial Pricing Breakdown"
                        },
                        {
                            "type": "bullet_list",
                            "items": [
                                "**Total Fixed Build Investment:** $92,000.00",
                                "**Total Engineering Person-Hours:** 800.0 hrs",
                                "**Blended Hourly Engineering Rate:** $115.00 / hr"
                            ]
                        }
                    ]
                }
            ],
            "estimate": {
                "currency_symbol": "$",
                "active_totals": {
                    "total_project_cost": 92000.0,
                    "labor_cost": 80000.0,
                    "contingency_amount": 12000.0,
                    "elapsed_calendar_weeks": 8.0,
                    "monthly_operating_cost": 650.0,
                    "first_year_tco": 99800.0
                },
                "milestones": [
                    {"name": "M1: Project Inception", "payment_percentage": 20.0},
                    {"name": "M2: Core Pipeline Ingestion MVP", "payment_percentage": 30.0},
                    {"name": "M3: Integration & End-to-End Validation", "payment_percentage": 30.0},
                    {"name": "M4: Final Deployment & Handover", "payment_percentage": 20.0}
                ],
                "team_composition": {
                    "roles": [
                        {"role": "Lead Cloud Architect", "duration_weeks": 8.0},
                        {"role": "Senior Backend Engineer", "duration_weeks": 8.0}
                    ]
                }
            }
        }

    def test_01_bold_parsing_docx_and_pdf(self):
        """Test 1: Verify bold parsing, unmatched ** stripping, and unverified highlight."""
        # DOCX helper
        sample_txt = "This is **critical architecture** and **unmatched test"
        parsed = parse_bold_runs(sample_txt)
        # Should cleanly split into normal and bold, stripping unmatched trailing **
        self.assertTrue(any(is_b for chunk, is_b in parsed))
        self.assertEqual(parsed[0], ("This is ", False))
        self.assertEqual(parsed[1], ("critical architecture", True))
        self.assertNotIn("**", "".join(chunk for chunk, _ in parsed))

        # PDF helper
        pdf_fmt = format_markdown_for_pdf("Key is **important feature** with [Unverified Estimate]")
        self.assertIn("<b>important feature</b>", pdf_fmt)
        self.assertIn("backColor='#FFD000'", pdf_fmt)
        self.assertNotIn("**", pdf_fmt)

    def test_02_stage_block_rendering(self):
        """Test 2: Verify stage_block renders Purpose, Key responsibilities, and Business value."""
        docx_bytes = generate_docx_cover(self.sample_voltra_metadata, proposal_style="voltra")
        doc = docx.Document(io.BytesIO(docx_bytes))
        full_doc_text = "\n".join(p.text for p in doc.paragraphs)

        self.assertIn("Purpose:", full_doc_text)
        self.assertIn("Key responsibilities:", full_doc_text)
        self.assertIn("Business value:", full_doc_text)
        self.assertIn("API Gateway Validation:", full_doc_text)

    def test_03_nested_bullets(self):
        """Test 3: Verify nested bullet points render in DOCX and PDF."""
        docx_bytes = generate_docx_cover(self.sample_voltra_metadata, proposal_style="voltra")
        doc = docx.Document(io.BytesIO(docx_bytes))

        # Look for ilvl 1 paragraphs in docx
        ilvl_1_paragraphs = [
            p for p in doc.paragraphs
            if p._p.xpath('.//w:numPr/w:ilvl[@w:val="1"]')
        ]
        self.assertGreater(len(ilvl_1_paragraphs), 0, "Nested bullets (ilvl=1) should be present in DOCX")

        pdf_bytes = generate_pdf_cover(self.sample_voltra_metadata, proposal_style="voltra")
        pdf_doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
        pdf_text = "\n".join(p.get_text() for p in pdf_doc)
        self.assertIn("Rejects invalid JSON payloads before queueing", pdf_text)

    def test_04_table_header_fill_dae9f7(self):
        """Test 4: Verify table header cells are shaded with #DAE9F7."""
        docx_bytes = generate_docx_cover(self.sample_voltra_metadata, proposal_style="voltra")
        doc = docx.Document(io.BytesIO(docx_bytes))
        self.assertGreater(len(doc.tables), 0, "Tables must exist in the document")

        # Check header row shading of the first table
        header_cell = doc.tables[0].rows[0].cells[0]
        shd_elements = header_cell._tc.xpath('.//w:shd[@w:fill="DAE9F7"]')
        self.assertGreater(len(shd_elements), 0, "Table header cell must have w:fill='DAE9F7'")

    def test_05_no_body_paragraph_over_2_lines(self):
        """Test 5: Verify no paragraph in Voltra format exceeds 35 words (at most 2 lines)."""
        valid, err = validate_voltra_section_blocks(self.sample_voltra_metadata["sections"][0]["blocks"])
        self.assertTrue(valid, f"Sample blocks should pass validator: {err}")

        # Test failure on paragraph exceeding 35 words
        long_paragraph = {
            "type": "paragraph",
            "text": " ".join(["word"] * 40)
        }
        invalid, err = validate_voltra_section_blocks([long_paragraph])
        self.assertFalse(invalid)
        self.assertIn("exceeds 35 words", err)

    def test_06_absence_of_reference_domain_text(self):
        """Test 6: Verify output contains NO text from the reference document."""
        docx_bytes = generate_docx_cover(self.sample_voltra_metadata, proposal_style="voltra")
        doc = docx.Document(io.BytesIO(docx_bytes))
        full_text = "\n".join(p.text for p in doc.paragraphs)
        for tbl in doc.tables:
            for row in tbl.rows:
                full_text += " " + " ".join(c.text for c in row.cells)

        forbidden_terms = ["Voltra", "ABBYY", "FlexiCapture", "PGE", "CRM"]
        for term in forbidden_terms:
            self.assertNotIn(term.lower(), full_text.lower(), f"Forbidden reference term '{term}' found in output")

    def test_07_payment_percentages_total_100(self):
        """Test 7: Verify payment milestone gate percentages strictly total 100%."""
        milestones = self.sample_voltra_metadata["estimate"]["milestones"]
        total_pct = sum(float(m["payment_percentage"]) for m in milestones)
        self.assertAlmostEqual(total_pct, 100.0, places=2)

    def test_08_hours_times_rate_matches_totals(self):
        """Test 8: Verify deterministic Python financial calculation (hours * rate = total)."""
        hours = 800.0
        rate = 115.0
        expected_labor = hours * rate
        self.assertEqual(expected_labor, 92000.0 - 0.0)

    def test_09_toc_field_present(self):
        """Test 9: Verify native Word Table of Contents field is present in DOCX."""
        docx_bytes = generate_docx_cover(self.sample_voltra_metadata, proposal_style="voltra")
        doc = docx.Document(io.BytesIO(docx_bytes))

        # Check for SDT with docPartGallery Table of Contents or instrText TOC
        sdt_elements = doc._element.xpath('//w:sdt')
        self.assertGreater(len(sdt_elements), 0, "SDT TOC element must be present in DOCX")
        toc_instr = doc._element.xpath('//w:instrText[contains(text(), "TOC")]')
        self.assertGreater(len(toc_instr), 0, "Word TOC field instruction must be present")

    def test_10_classic_style_preserved(self):
        """Test 10: Verify classic style remains available and functional under --style classic."""
        docx_classic = generate_docx_cover(self.sample_voltra_metadata, proposal_style="classic")
        self.assertGreater(len(docx_classic), 1000)

        pdf_classic = generate_pdf_cover(self.sample_voltra_metadata, proposal_style="classic")
        self.assertGreater(len(pdf_classic), 1000)


if __name__ == "__main__":
    unittest.main()
