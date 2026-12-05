"""
Command Line Interface (CLI) for Proposal Generation Engine.
Usage:
    python cli.py <requirements_file> [options]

Options:
    --api-key KEY            Gemini API Key (or set GEMINI_API_KEY environment variable)
    --theme THEME            Visual theme (Executive Navy, Tech Emerald, Cyber Obsidian, Crimson Velvet, Nordic Minimalist)
    --vendor VENDOR          Name of your organization (Prepared By)
    --currency CURRENCY      Commercial currency code (USD, GBP, EUR) [Default: USD]
    --rate RATE              Blended hourly rate [Default: 110.0]
    --markets MARKETS        Comma-separated target markets (e.g. 'UK, EU, US')
    --previous PREV_FILE     Path to previous proposal for revision mode change log
    --model MODEL            Gemini model name
    --output OUTPUT_NAME     Output file base name (without extension)
"""
import os
import sys
import argparse
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

from file_reader import extract_text_from_file
from extractor import extract_cover_metadata
from pdf_cover import generate_pdf_cover
from docx_cover import generate_docx_cover
from qa_checker import run_visual_qa_loop
from themes import THEMES

def main():
    parser = argparse.ArgumentParser(description="Multi-Pass AI Proposal Generation Engine")
    parser.add_argument("file", help="Path to requirements document (.pdf, .docx, .txt, .md)")
    parser.add_argument("--api-key", help="Gemini API Key (or set GEMINI_API_KEY env var)")
    parser.add_argument("--theme", default="Voltra Classic", choices=list(THEMES.keys()), help="Visual theme")
    parser.add_argument("--style", default="voltra", choices=["voltra", "classic"], help="Proposal style (voltra default | classic)")
    parser.add_argument("--page-size", default="Letter", choices=["Letter", "A4"], help="Page size (Letter default | A4)")
    parser.add_argument("--logo", default=None, help="Path to company logo image (.png, .jpg)")
    parser.add_argument("--vendor", default=None, help="Name of proposing organization (Prepared By)")
    parser.add_argument("--currency", default="USD", help="Commercial currency (USD, GBP, EUR)")
    parser.add_argument("--rate", type=float, default=None, help="Blended hourly rate override (e.g. 120.0)")
    parser.add_argument("--markets", default=None, help="Comma-separated target markets (e.g. 'UK, US')")
    parser.add_argument("--previous", default=None, help="Path to previous proposal for revision comparison")
    parser.add_argument("--model", default="gemini-3.5-flash-lite", help="Preferred Gemini model")
    parser.add_argument("--config", default=None, help="Path to estimation_config.json")
    parser.add_argument("--scenario", default="Expected", choices=["Expected", "Most Likely", "Low", "High"], help="Estimation scenario")
    parser.add_argument("--export-estimate", default=None, help="Export comprehensive estimation report to JSON file")
    parser.add_argument("--strict", action="store_true", help="Strict mode: exit with error if unmapped requirements exist")
    parser.add_argument("--output", default="Proposal_Output", help="Output file base name")

    args = parser.parse_args()

    file_path = Path(args.file)
    if not file_path.exists():
        print(f"[Error] Requirements file not found: {file_path}")
        sys.exit(1)

    print(f"[*] Reading requirements from: {file_path.name}...")
    file_bytes = file_path.read_bytes()
    doc_text = extract_text_from_file(file_bytes, file_path.name)
    print(f"[*] Extracted {len(doc_text):,} characters from input.")

    api_key = args.api_key or os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("[Error] Gemini API key is missing. Pass --api-key or set GEMINI_API_KEY in .env.")
        sys.exit(1)

    prev_text = None
    if args.previous:
        p_path = Path(args.previous)
        if p_path.exists():
            print(f"[*] Reading previous proposal for revision comparison from: {p_path.name}...")
            prev_bytes = p_path.read_bytes()
            prev_text = extract_text_from_file(prev_bytes, p_path.name)

    target_markets = [m.strip() for m in args.markets.split(",")] if args.markets else None

    est_cfg = None
    if args.config:
        from estimator import load_estimation_config
        est_cfg = load_estimation_config(args.config)

    print(f"[*] Running multi-pass proposal generation engine (Model: {args.model}, Scenario: {args.scenario}, Style: {args.style})...")
    metadata = extract_cover_metadata(
        document_text=doc_text,
        api_key=api_key,
        default_vendor=args.vendor,
        preferred_model=args.model,
        currency=args.currency,
        blended_rate=args.rate,
        target_markets=target_markets,
        previous_proposal_text=prev_text,
        estimation_config=est_cfg,
        selected_scenario=args.scenario,
        proposal_style=args.style
    )

    # Print Validation Report & Estimation Summary
    val_report = metadata.get("validation_report", {})
    estimate = metadata.get("estimate", {})
    scenarios = estimate.get("scenarios", {})
    sel_sc = scenarios.get(args.scenario) or scenarios.get("Expected", {})
    quality_rep = estimate.get("quality_report", {})

    print("\n" + "=" * 65)
    print("PROPOSAL GENERATION & ESTIMATION AUDIT REPORT")
    print("=" * 65)
    print(f"Proposal Title:     {metadata.get('proposal_title')}")
    print(f"Client Name:        {metadata.get('client_name')}")
    print(f"Prepared By:        {metadata.get('vendor_name')}")
    print(f"Document Status:    {metadata.get('status')}")
    print(f"Date & Version:     {metadata.get('date')} | v{metadata.get('version')}")
    print(f"Total Sections:     {len(metadata.get('sections', []))}")
    print(f"Requirements Count: {len(metadata.get('requirements', []))}")
    print(f"Serving Models:     {val_report.get('serving_models')}")

    if sel_sc:
        sym = estimate.get("currency_symbol", "$")
        print("\n[+] Commercial Estimation Summary (" + args.scenario + " Scenario):")
        print(f"    - Total Effort:         {sel_sc.get('total_hours', 0):,.1f} person-hours")
        print(f"    - Elapsed Schedule:     {sel_sc.get('elapsed_calendar_weeks', 0):.1f} calendar weeks")
        print(f"    - Base Labour Cost:     {sym}{sel_sc.get('labour_cost', 0):,.2f}")
        print(f"    - Risk Contingency:     {sym}{sel_sc.get('contingency_amount', 0):,.2f} ({sel_sc.get('contingency_percentage', 0):.0f}%)")
        print(f"    - Total Build Cost:     {sym}{sel_sc.get('total_project_cost', 0):,.2f}")
        print(f"    - Monthly Operating:    {sym}{sel_sc.get('monthly_operating_cost', 0):,.2f}/mo")
        print(f"    - First-Year TCO:       {sym}{sel_sc.get('first_year_tco', 0):,.2f}")
        print(f"    - Estimate Confidence:  {quality_rep.get('overall_confidence', 'Medium')}")
        print(f"    - Confidence Basis:     {quality_rep.get('confidence_justification', '')}")

    warnings = val_report.get("warnings", [])
    if warnings:
        print("\n[!] Warnings & Summarizer Triggers:")
        for w in warnings:
            print(f"    - {w}")

    lint_hits = val_report.get("guarantee_lint_hits", [])
    if lint_hits:
        print(f"\n[!] Guarantee Lint ({len(lint_hits)} hits automatically sanitized):")
        for lh in lint_hits[:3]:
            print(f"    - Original:  \"{lh.get('original_sentence')}\"")
            print(f"      Rewritten: \"{lh.get('rewritten_sentence')}\"")

    unverified = val_report.get("unverified_figures", [])
    if unverified:
        print("\n[!] Flagged Unverified Figures / Rate Assumptions:")
        for uv in unverified[:5]:
            print(f"    - {uv}")

    # Export estimate JSON if requested
    if args.export_estimate:
        import json
        out_json_path = Path(args.export_estimate)
        out_json_path.write_text(json.dumps(estimate, indent=2), encoding="utf-8")
        print(f"\n[OK] Estimation report exported to: {out_json_path.resolve()}")

    # Strict mode validation
    unmapped_reqs = val_report.get("unmapped_requirements", [])
    if args.strict and unmapped_reqs:
        print(f"\n[Strict Mode Error] Unmapped requirements detected: {unmapped_reqs}")
        sys.exit(1)

    print("=" * 65 + "\n")

    # Generate documents
    pdf_out = f"{args.output}.pdf"
    docx_out = f"{args.output}.docx"
    notes_out = Path(args.output).parent / "internal_notes.md"
    slug_notes_out = Path(f"{args.output}_internal_notes.md")

    print(f"[*] Rendering dynamic PDF with PyMuPDF Visual QA Loop (Theme: {args.theme}, Style: {args.style})...")
    if args.logo:
        metadata["logo_path"] = args.logo
    qa_result = run_visual_qa_loop(metadata, theme_name=args.theme, logo_path=args.logo)
    with open(pdf_out, "wb") as f:
        f.write(qa_result.final_pdf_bytes)

    print(f"[*] Rendering dynamic Word (.docx) proposal (Style: {args.style})...")
    docx_bytes = generate_docx_cover(
        metadata,
        theme_name=args.theme,
        proposal_style=args.style,
        page_size=args.page_size,
        logo_path=args.logo
    )
    with open(docx_out, "wb") as f:
        f.write(docx_bytes)

    # Write internal notes markdown alongside PDF & DOCX
    notes_md = metadata.get("internal_notes_md", "")
    if not notes_md:
        from pipeline import generate_internal_notes_md
        notes_md = generate_internal_notes_md(metadata, estimate=estimate)
    notes_out.write_text(notes_md, encoding="utf-8")
    slug_notes_out.write_text(notes_md, encoding="utf-8")

    print(f"\n[OK] Proposal documents generated successfully:")
    print(f"    - PDF:   {Path(pdf_out).resolve()} (QA Passed: {qa_result.passed})")
    if not qa_result.passed:
        print("\n[!] PDF QA defects found; review before sending to a client:")
        for defect in qa_result.defects[:20]:
            print(f"    - {defect}")
    print(f"    - DOCX:  {Path(docx_out).resolve()}")
    print(f"    - Notes: {notes_out.resolve()}")

if __name__ == "__main__":
    main()
