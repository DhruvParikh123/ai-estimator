import unittest
# pyrefly: ignore[missing-import]
import pymupdf
from qa_checker import (
    _check_toc_page_targets,
    _check_table_header_colors,
    _check_min_font_size,
    _check_page_fill_ratio,
    _check_headline_figures_consistency,
    _check_heading_uniqueness,
    _check_leftover_markdown,
    inspect_pdf_pages
)


class TocPageTargetTests(unittest.TestCase):
    def _pdf(self, toc_page: int) -> pymupdf.Document:
        doc = pymupdf.open()
        p1 = doc.new_page()
        p1.insert_text((72, 72), "Proposal Cover")
        p2 = doc.new_page()
        p2.insert_text((72, 72), "Table of Contents")
        p2.insert_text((72, 100), "01")
        p2.insert_text((72, 120), "Executive Summary")
        p2.insert_text((72, 140), str(toc_page))
        p3 = doc.new_page()
        p3.insert_text((72, 72), "01. Executive Summary")
        p3.insert_text((72, 100), "Summary of the project")
        return doc

    def test_reports_stale_toc_target(self):
        doc = self._pdf(8)
        self.assertTrue(any("points to page 8" in d and "page 3" in d for d in _check_toc_page_targets(doc)))
        doc.close()

    def test_accepts_correct_toc_target(self):
        doc = self._pdf(3)
        self.assertEqual([], _check_toc_page_targets(doc))
        doc.close()

    def test_ignores_unprefixed_traceability_mentions(self):
        doc = self._pdf(3)
        page4 = doc.new_page()
        page4.insert_text((72, 72), "Requirement matrix references Conclusion & Acceptance")
        self.assertEqual([], _check_toc_page_targets(doc))
        doc.close()


class VisualQACheckerTests(unittest.TestCase):
    """Unit tests for the extended visual QA verification engine."""

    def test_dark_table_header_flagged(self):
        doc = pymupdf.open()
        p1 = doc.new_page()
        # Draw a dark table header rectangle
        p1.draw_rect(pymupdf.Rect(40, 100, 550, 130), color=(0.1, 0.1, 0.1), fill=(0.1, 0.1, 0.1))
        p1.insert_text((50, 120), "Workstream & Task Name", fontsize=9, color=(1, 1, 1))
        defects = _check_table_header_colors(doc)
        self.assertTrue(any("uses dark fill" in d for d in defects))
        doc.close()

    def test_light_table_header_accepted(self):
        doc = pymupdf.open()
        p1 = doc.new_page()
        # Draw a light table header rectangle (#F4F5F7)
        p1.draw_rect(pymupdf.Rect(40, 100, 550, 130), color=(0.8, 0.8, 0.8), fill=(0.96, 0.96, 0.97))
        p1.insert_text((50, 120), "Workstream & Task Name", fontsize=9, color=(0.1, 0.1, 0.1))
        defects = _check_table_header_colors(doc)
        self.assertEqual([], defects)
        doc.close()

    def test_min_font_size_below_8pt_flagged(self):
        doc = pymupdf.open()
        p1 = doc.new_page()
        p1.insert_text((72, 72), "Very tiny legal text disclaimer", fontsize=6.5)
        defects = _check_min_font_size(doc)
        self.assertTrue(any("< 8pt" in d for d in defects))
        doc.close()

    def test_font_size_8pt_and_above_accepted(self):
        doc = pymupdf.open()
        p1 = doc.new_page()
        p1.insert_text((72, 72), "Standard 8pt footnote text", fontsize=8.0)
        p1.insert_text((72, 100), "Standard 10.5pt body text", fontsize=10.5)
        defects = _check_min_font_size(doc)
        self.assertEqual([], defects)
        doc.close()

    def test_underfilled_intermediate_page_flagged(self):
        doc = pymupdf.open()
        doc.new_page()  # Page 1 (Cover)
        p2 = doc.new_page()  # Page 2 (Intermediate)
        p2.insert_text((72, 100), "Only one single line on this intermediate page.", fontsize=10)
        doc.new_page()  # Page 3 (Last page)
        defects = _check_page_fill_ratio(doc)
        self.assertTrue(any("less than 30% filled" in d for d in defects))
        doc.close()

    def test_headline_figures_conflict_flagged(self):
        doc = pymupdf.open()
        p1 = doc.new_page()
        p1.insert_text((72, 100), "Total Fixed Build Investment: $196,840.00 (Expected Scenario)")
        p1.insert_text((72, 150), "Total Build Cost: $150,000.00 indicative budget")
        defects = _check_headline_figures_consistency(doc, {})
        self.assertTrue(any("Headline figure conflict" in d for d in defects))
        doc.close()

    def test_duplicate_heading_numbers_flagged(self):
        metadata = {
            "sections": [
                {
                    "title": "5. Solution Scope",
                    "blocks": [
                        {"type": "subheading", "text": "5.6 Technical Feasibility"},
                        {"type": "subheading", "text": "5.6 Other Constraints"}
                    ]
                }
            ]
        }
        defects = _check_heading_uniqueness(None, metadata)
        self.assertTrue(any("5.6" in d for d in defects))

    def test_duplicate_heading_text_flagged(self):
        metadata = {
            "sections": [
                {
                    "title": "10. Core Team",
                    "blocks": [
                        {"type": "subheading", "text": "10.1 Estimated Involvement"}
                    ]
                },
                {
                    "title": "11. Project Plan",
                    "blocks": [
                        {"type": "subheading", "text": "11.1 Estimated Involvement"}
                    ]
                }
            ]
        }
        defects = _check_heading_uniqueness(None, metadata)
        self.assertTrue(any("Duplicate heading text detected" in d for d in defects))

    def test_leftover_markdown_double_asterisks_flagged(self):
        doc = pymupdf.open()
        p1 = doc.new_page()
        p1.insert_text((72, 100), "Here is some **bold text** that was not stripped.")
        defects = _check_leftover_markdown(doc, {})
        self.assertTrue(any("leftover markdown bold markers" in d for d in defects))
        doc.close()



class GeneratedPdfRegressionTests(unittest.TestCase):
    def test_generator_writes_actual_section_pages_to_toc(self):
        from pdf_cover import generate_pdf_cover

        metadata = {
            "proposal_title": "TOC regression test",
            "sections": [
                {"title": "Executive Summary", "blocks": [{"type": "paragraph", "text": "Short summary."}]},
                {"title": "Implementation Plan", "blocks": [
                    {"type": "paragraph", "text": "Plan details."},
                    {"type": "bullet_list", "items": [f"Task {i}" for i in range(60)]},
                ]},
            ],
        }
        pdf_bytes = generate_pdf_cover(metadata)
        doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
        try:
            self.assertEqual([], _check_toc_page_targets(doc))
        finally:
            doc.close()

    def test_financial_and_schedule_mismatches_are_flagged(self):
        from pdf_cover import generate_pdf_cover
        from qa_checker import inspect_pdf_pages

        metadata = {
            "proposal_title": "Commercial QA test",
            "estimate": {
                "currency_symbol": "$",
                "active_totals": {
                    "labor_cost": 80.0,
                    "contingency_amount": 20.0,
                    "total_project_cost": 100.0,
                    "monthly_operating_cost": 5.0,
                    "first_year_tco": 150.0,
                    "elapsed_calendar_weeks": 9.0,
                },
            },
            "sections": [{
                "title": "Commercial Estimate",
                "blocks": [{"type": "paragraph", "text": "Total investment $100.00. Roadmap delivery is Weeks 1 - 16."}],
            }],
        }
        pdf_bytes = generate_pdf_cover(metadata)
        defects = inspect_pdf_pages(pdf_bytes, metadata)
        self.assertTrue(any("first-year TCO" in defect for defect in defects))
        self.assertTrue(any("roadmap ends at week 16" in defect for defect in defects))

    def test_logo_rendered_on_cover_page(self):
        """Verify user/company logo appears on page 0 of the generated PDF."""
        import os
        import pymupdf
        from pdf_cover import generate_pdf_cover
        from qa_checker import run_visual_qa_loop

        sample_logo = os.path.join(os.path.dirname(__file__), "sample_proposals", "preview_01_cover.png")
        if os.path.exists(sample_logo):
            meta = {
                "proposal_title": "Proposal with Logo",
                "client_name": "Acme Corp",
                "vendor_name": "Voltra",
                "logo_path": sample_logo,
                "sections": []
            }
            # Test via generate_pdf_cover with metadata
            pdf_bytes = generate_pdf_cover(meta)
            doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
            self.assertGreaterEqual(len(doc[0].get_images()), 1, "Logo must be rendered on page 0")

            # Test via run_visual_qa_loop
            qa_res = run_visual_qa_loop(meta, logo_path=sample_logo)
            doc_qa = pymupdf.open(stream=qa_res.final_pdf_bytes, filetype="pdf")
            self.assertGreaterEqual(len(doc_qa[0].get_images()), 1, "Logo must be rendered through visual QA loop")


if __name__ == "__main__":
    unittest.main()

