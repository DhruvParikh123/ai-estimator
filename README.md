# 📑 AI Proposal Generation Engine (Django Enterprise Edition)

A high-performance, enterprise-grade Django web application that converts client technical requirements into boardroom-ready commercial proposals. Features multi-pass Gemini distillation, deterministic three-point PERT arithmetic, Voltra-format Word and PDF documents, live page previews, and comprehensive governance audits.

---

## 🌟 Key Highlights & Architecture

- **Clean Django Architecture**: Built with modular components (`proposals` web application, `engine` domain logic package, SQLite persistence, and media document storage).
- **Executive Visual Design**: Tailored slate/indigo glassmorphism design system using Google's **Plus Jakarta Sans**, **Inter**, and **JetBrains Mono** fonts, responsive flex and grid layouts, and animated step-by-step progress feedback.
- **Dynamic Live PDF Previews**: Embedded high-resolution page rendering powered by **PyMuPDF**, with next/previous controls, page thumbnail strips, and direct downloads.
- **Instant Interactive Scenario Switcher**: Switch between **Expected (PERT)**, **Most Likely**, **Low**, and **High** scenarios with one click to recalculate cashflows, milestones, and regenerate Voltra documents.
- **Comprehensive Commercial & Governance Hub**:
  - 6 Financial KPI metric cards (Total one-time cost, Labor effort, Contingency, Operating TCO, Calendar schedule).
  - 14 Baseline Work Breakdown Structure (WBS) items with role-based rates.
  - Operating & Cloud Cost catalog strictly segregated from build fees.
  - Cent-balanced milestone payment schedule.
  - Technical Feasibility & Device Limitation matrix.
  - Requirements Traceability & Guarantee-Lint rewrite audit.
  - Dynamic Structured Section Blocks inspector.
- **Multi-Format Downloads**: One-click download of Formatted PDF (`.pdf`), Editable Word (`.docx`), and Internal Technical Notes (`.md`).

---

## 📁 Directory Structure

```text
django_proposal_engine/
├── manage.py                          # Django management script
├── requirements.txt                   # Production dependencies
├── .env                               # Environment variables (GEMINI_API_KEY)
├── db.sqlite3                         # Local database with proposal history
│
├── django_proposal_engine/            # Django project core
│   ├── settings.py                    # Configured with static, media, & engine
│   ├── urls.py                        # Root URL routing & media serving
│   ├── wsgi.py
│   └── asgi.py
│
├── proposals/                         # Web Application App
│   ├── models.py                      # Proposal database model with financial metrics
│   ├── views.py                       # Generator studio, detail hub, scenario switcher, downloads
│   ├── urls.py                        # Proposals URL configuration
│   ├── admin.py                       # Admin panel registration
│   ├── tests.py                       # Automated test suite
│   ├── static/                        # Design System Assets
│   │   ├── css/style.css              # Modern glassmorphism & responsive CSS
│   │   └── js/main.js                 # Drag-and-drop, AJAX generation, PDF viewer carousel
│   └── management/commands/
│       └── seed_demo_proposals.py     # Command to load production-grade proposals
│
├── templates/                         # HTML5 Templates
│   ├── base.html                      # Responsive layout with brand navbar & status badge
│   └── proposals/
│       ├── generator.html             # Proposal Generator Studio & Parameter Form
│       ├── detail.html                # Commercial Presentation & Live Preview Hub
│       └── history.html               # Searchable Proposal Library
│
├── engine/                            # Core Proposal Engine Logic
│   ├── extractor.py                   # Master prompt & multi-pass coordinator
│   ├── pipeline.py                    # Passes A, B, C, D prompt execution
│   ├── estimator.py                   # Deterministic PERT cost & milestone calculations
│   ├── pdf_cover.py                   # High-res ReportLab PDF generator
│   ├── docx_cover.py                  # Voltra-styled python-docx generator
│   ├── qa_checker.py                  # Visual QA loop & defect detection
│   ├── themes.py                      # 7 curated brand color palettes
│   └── templates/                     # voltra_reference.docx base template
│
└── media/                             # Storage for uploads & generated files
    ├── logos/                         # Uploaded company logos
    └── proposals/                     # Generated PDF, DOCX, and Notes files
        ├── pdf/
        ├── docx/
        └── notes/
```

---

## 🚀 Quick Start Guide

### 1. Prerequisites & Environment Setup
Verify that python and dependencies are installed in your virtual environment:

```bash
cd "django_proposal_engine"
pip install -r requirements.txt
```

### 2. Configure Environment Variables
Verify your `GEMINI_API_KEY` in `.env`:

```env
GEMINI_API_KEY=your_gemini_api_key_here
```

### 3. Run Database Migrations
```bash
python manage.py migrate
```

### 4. (Optional) Seed Demo Proposals
Populate high-fidelity demonstration proposals into your library:

```bash
python manage.py seed_demo_proposals
```

### 5. Launch the Development Server
```bash
python manage.py runserver
```

Open your browser and navigate to:
- **Generator Studio**: [http://127.0.0.1:8000/](http://127.0.0.1:8000/)
- **Proposal Library**: [http://127.0.0.1:8000/history/](http://127.0.0.1:8000/history/)
- **Django Admin**: [http://127.0.0.1:8000/admin/](http://127.0.0.1:8000/admin/)

---

## 🧪 Automated Testing

Run the automated test suite to verify views, calculations, downloads, and rendering:

```bash
python manage.py test proposals.tests
```
