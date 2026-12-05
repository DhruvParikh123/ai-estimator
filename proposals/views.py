import os
import io
import re
import json
import copy
import logging
from decimal import Decimal
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple

from django.shortcuts import render, get_object_or_404, redirect
from django.http import JsonResponse, HttpResponse, Http404
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST, require_GET
from django.conf import settings
from django.core.files.base import ContentFile
from django.db import models
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from datetime import datetime, timedelta
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required
from django.contrib import messages

try:
    import pymupdf
except ImportError:
    try:
        import fitz as pymupdf
    except ImportError:
        pymupdf = None

# Import Engine components
import engine
from engine.file_reader import extract_text_from_file
from engine.extractor import extract_cover_metadata, check_sdk_migration_status
from engine.pdf_cover import generate_pdf_cover
from engine.docx_cover import generate_docx_cover
from engine.qa_checker import run_visual_qa_loop
from engine.themes import THEMES
from engine.estimator import load_estimation_config, recalculate_proposal_scenario
from engine.pipeline import generate_internal_notes_md
from engine.proposal_formats import (
    PROPOSAL_FORMATS,
    list_proposal_formats,
    get_format_config,
    normalize_proposal_format,
)
from engine.pdf_extractor import extract_pdf_to_proposal_data

import time
from .models import Proposal, Project, DocumentVersion, RequirementComparison, UserProfile, Company, AIPerformanceLog
from .permissions import is_super_admin, is_company_admin, can_create_proposal, can_edit_proposal, estimator_required, super_admin_required, company_admin_required
from .comparator import compare_requirement_versions, generate_ai_impact_analysis, normalize_req
from .comparison_report import build_comparison_pdf_bytes

logger = logging.getLogger(__name__)

AVAILABLE_MODELS = [
    "gemini-2.0-flash (Recommended & Fast)",
    "gemini-1.5-flash (High Rate Limit)",
    "gemini-1.5-pro (High Reasoning)",
    "Auto-detect from API Key",
    "gemini-3.5-flash-lite",
    "gemini-2.5-flash",
]

AVAILABLE_CURRENCIES = [
    ("Auto-infer", "Auto-infer from requirements (Default)"),
    ("USD", "USD ($)"),
    ("GBP", "GBP (£)"),
    ("EUR", "EUR (€)"),
    ("CAD", "CAD ($)"),
    ("AUD", "AUD ($)"),
    ("INR", "INR (₹)"),
]

SCENARIO_CHOICES = ["Expected", "Most Likely", "Low", "High"]


def make_json_serializable(obj):
    """
    Recursively converts arbitrary Python objects, dataclasses, and custom engine models
    into JSON-serializable primitives for safe storage in Django JSONFields.
    """
    if isinstance(obj, dict):
        return {str(k): make_json_serializable(v) for k, v in obj.items() if k != "proposal_object"}
    elif isinstance(obj, (list, tuple, set)):
        return [make_json_serializable(v) for v in obj]
    elif isinstance(obj, (int, float, str, bool)) or obj is None:
        return obj
    elif isinstance(obj, Decimal):
        return float(obj)
    elif hasattr(obj, "to_dict") and callable(obj.to_dict):
        return make_json_serializable(obj.to_dict())
    elif hasattr(obj, "__dict__"):
        return make_json_serializable(vars(obj))
    else:
        return str(obj)


def _save_env_vars(updates: Dict[str, str]):
    """Saves or updates environment variables in the project .env file."""
    env_path = settings.BASE_DIR / ".env"
    lines = []
    existing_keys = set()
    if env_path.exists():
        try:
            with open(env_path, "r", encoding="utf-8") as f:
                for line in f:
                    stripped = line.strip()
                    if stripped and not stripped.startswith("#") and "=" in stripped:
                        key = stripped.split("=", 1)[0].strip()
                        if key in updates:
                            lines.append(f"{key}={updates[key]}\n")
                            existing_keys.add(key)
                            continue
                    lines.append(line)
        except Exception as e:
            logger.warning(f"Could not read .env: {e}")

    for k, v in updates.items():
        if k not in existing_keys:
            lines.append(f"{k}={v}\n")

    try:
        with open(env_path, "w", encoding="utf-8") as f:
            f.writelines(lines)
    except Exception as e:
        logger.warning(f"Could not write .env: {e}")


def get_active_gemini_key(request=None) -> str:
    """
    Retrieves the active Gemini API key from session, request parameters, .env, or Django settings.
    """
    if request:
        post_key = request.POST.get("api_key", "").strip() if request.method == "POST" else ""
        get_key = request.GET.get("api_key", "").strip() if request.method == "GET" else ""
        session_key = request.session.get("gemini_api_key", "").strip() if hasattr(request, "session") else ""
        if post_key:
            return post_key
        if get_key:
            return get_key
        if session_key:
            return session_key
    return os.getenv("GEMINI_API_KEY", "").strip() or getattr(settings, "DEFAULT_GEMINI_API_KEY", "").strip()


def get_active_gemini_model(request=None) -> str:
    """
    Retrieves the active Gemini model choice from session, request parameters, .env, or Django settings.
    """
    if request:
        post_model = request.POST.get("model_choice", "").strip() if request.method == "POST" else ""
        session_model = request.session.get("gemini_default_model", "").strip() if hasattr(request, "session") else ""
        if post_model:
            return post_model
        if session_model:
            return session_model
    return os.getenv("DEFAULT_GEMINI_MODEL", "").strip() or getattr(settings, "DEFAULT_GEMINI_MODEL", AVAILABLE_MODELS[0])



def login_view(request):
    """
    Renders corporate login page and authenticates users via username or email.
    Creates a valid Django session and redirects to Dashboard with welcome message.
    """
    if request.user.is_authenticated:
        profile = getattr(request.user, "profile", None)
        if profile and profile.is_super_admin:
            return redirect("super_admin_dashboard")
        return redirect("dashboard")

    next_url = request.GET.get("next") or request.POST.get("next") or "dashboard"

    if request.method == "POST":
        identifier = request.POST.get("username", "").strip()
        password = request.POST.get("password", "").strip()

        if not identifier or not password:
            messages.error(request, "Please enter both username/email and password.")
            return render(request, "auth/login.html", {
                "next": next_url,
                "entered_username": identifier
            })

        # Allow user to log in with either registered username or email
        username_to_auth = identifier
        if "@" in identifier:
            user_by_email = User.objects.filter(email__iexact=identifier).first()
            if user_by_email:
                username_to_auth = user_by_email.username

        user = authenticate(request, username=username_to_auth, password=password)

        if user is not None:
            if not user.is_active:
                messages.error(request, "This account is inactive. Please contact your system administrator.")
                return render(request, "auth/login.html", {
                    "next": next_url,
                    "entered_username": identifier
                })

            login(request, user)
            messages.success(request, f"Welcome back, {user.username}! You have successfully signed in.")
            profile = getattr(user, "profile", None)

            # Validate redirect destination
            if next_url and next_url not in ["login", "register", "logout", "dashboard"] and not next_url.startswith("//"):
                if next_url.startswith("/"):
                    return redirect(next_url)
                try:
                    return redirect(next_url)
                except Exception:
                    pass

            if profile and profile.is_super_admin:
                return redirect("super_admin_dashboard")
            return redirect("dashboard")
        else:
            messages.error(request, "Invalid email/username or password. Please try again.")
            return render(request, "auth/login.html", {
                "next": next_url,
                "entered_username": identifier
            })

    return render(request, "auth/login.html", {"next": next_url})


def register_view(request):
    """
    Renders user registration page and provisions new accounts.
    Enforces validation, does NOT auto-login, redirects to login on success.
    """
    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        email = request.POST.get("email", "").strip().lower()
        password = request.POST.get("password", "").strip()
        password_confirm = request.POST.get("password_confirm", "").strip()

        errors = []
        if not username:
            errors.append("Username is required.")
        elif len(username) < 3:
            errors.append("Username must be at least 3 characters long.")
        elif not re.match(r'^[\w.@+-]+$', username):
            errors.append("Username may only contain letters, digits, and @/./+/-/_ characters.")
        elif User.objects.filter(username__iexact=username).exists():
            errors.append("Username already exists. Please choose a different handle.")

        if not email:
            errors.append("Email address is required.")
        elif "@" not in email or "." not in email:
            errors.append("Please enter a valid email address.")
        elif User.objects.filter(email__iexact=email).exists():
            errors.append("An account with this email address is already registered.")

        if not password:
            errors.append("Password is required.")
        elif len(password) < 6:
            errors.append("Password must be at least 6 characters long.")
        elif password != password_confirm:
            errors.append("Passwords do not match. Please verify your password confirmation.")

        if errors:
            for err in errors:
                messages.error(request, err)
            return render(request, "auth/register.html", {
                "entered_username": username,
                "entered_email": email
            })

        # Save new user account in database with hashed password
        user = User.objects.create_user(username=username, email=email, password=password)
        user.save()

        # Display required success message
        messages.success(request, "Your account has been created successfully. Please sign in to continue.")
        # DO NOT automatically log in the user
        # Redirect user to Sign In page
        return redirect("login")

    return render(request, "auth/register.html")


def logout_view(request):
    """
    Terminates user session and redirects to login with confirmation message.
    """
    logout(request)
    messages.info(request, "You have been signed out successfully.")
    response = redirect("login")
    response["Cache-Control"] = "no-cache, no-store, must-revalidate, max-age=0"
    response["Pragma"] = "no-cache"
    response["Expires"] = "0"
    return response


@login_required
def dashboard_view(request):
    """
    Renders the modern SaaS Executive Dashboard.
    Provides key proposal metrics, status breakdowns, monthly generation chart, and quick actions.
    """
    profile = getattr(request.user, "profile", None) if request.user.is_authenticated else None
    if profile and profile.is_super_admin:
        return redirect("super_admin_dashboard")

    if request.user.is_staff or (profile and profile.is_super_admin):
        user_proposals = Proposal.objects.all().order_by("-created_at")
    elif profile and profile.company:
        user_proposals = Proposal.objects.filter(models.Q(company=profile.company) | models.Q(user=request.user)).order_by("-created_at")
    else:
        user_proposals = Proposal.objects.filter(models.Q(user=request.user) | models.Q(user__isnull=True)).order_by("-created_at")

    total_proposals = user_proposals.count()
    draft_proposals = user_proposals.filter(status="Draft").count()
    completed_proposals = user_proposals.filter(models.Q(status="Completed") | models.Q(qa_passed=True)).exclude(status="Draft").count()
    approved_proposals = user_proposals.filter(qa_passed=True).count()
    
    # Calculate total pipeline amount
    total_pipeline = sum(p.total_cost for p in user_proposals)
    
    # Recent activity
    recent_proposals = user_proposals[:6]
    
    # Status distribution percentages
    if total_proposals > 0:
        completed_pct = round((completed_proposals / total_proposals) * 100)
        draft_pct = round((draft_proposals / total_proposals) * 100)
        review_pct = max(0, 100 - completed_pct - draft_pct)
    else:
        completed_pct = 0
        draft_pct = 0
        review_pct = 0

    # Monthly breakdown for chart (last 6 months)
    now = datetime.now()
    monthly_data = []
    month_names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    for i in range(5, -1, -1):
        m_idx = (now.month - 1 - i) % 12
        year = now.year if (now.month - 1 - i) >= 0 else now.year - 1
        m_name = month_names[m_idx]
        count = user_proposals.filter(created_at__year=year, created_at__month=m_idx + 1).count()
        # For display realism: if count is 0 and it's current month, reflect active count
        if i == 0 and count == 0 and total_proposals > 0:
            count = total_proposals
        monthly_data.append({"month": m_name, "count": count, "year": year})

    context = {
        "total_proposals": total_proposals,
        "draft_proposals": draft_proposals,
        "completed_proposals": completed_proposals,
        "approved_proposals": approved_proposals,
        "total_pipeline": total_pipeline,
        "recent_proposals": recent_proposals,
        "completed_pct": completed_pct,
        "draft_pct": draft_pct,
        "review_pct": review_pct,
        "monthly_data": monthly_data,
        "proposal_formats": list_proposal_formats(),
    }
    return render(request, "proposals/dashboard.html", context)


@login_required
def generator_view(request):
    """
    Renders the modern Step-by-Step Proposal Studio Generator UI.
    """
    profile = getattr(request.user, "profile", None) if request.user.is_authenticated else None
    if profile and profile.is_super_admin:
        messages.info(request, "The Super Admin portal is dedicated to company oversight and AI performance telemetry. Proposal workflow is managed by company accounts.")
        return redirect("super_admin_dashboard")
    if profile and not profile.can_create_proposal:
        messages.warning(request, "Your account is assigned the 'Viewer' role (read-only). You do not have permission to author or generate proposals.")
        return redirect("proposal_history")
    if request.user.is_staff or (profile and profile.is_super_admin):
        user_proposals = Proposal.objects.all().order_by("-created_at")
    elif profile and profile.company:
        user_proposals = Proposal.objects.filter(models.Q(company=profile.company) | models.Q(user=request.user)).order_by("-created_at")
    else:
        user_proposals = Proposal.objects.filter(models.Q(user=request.user) | models.Q(user__isnull=True)).order_by("-created_at")

    recent_proposals = user_proposals[:6]
    total_proposals = user_proposals.count()
    completed_proposals = user_proposals.filter(qa_passed=True).count()
    pending_proposals = user_proposals.filter(qa_passed=False).count()

    active_key = get_active_gemini_key(request)
    active_model = get_active_gemini_model(request)
    
    context = {
        "themes": list(THEMES.keys()),
        "proposal_formats": list_proposal_formats(),
        "default_proposal_format": "professional_corporate",
        "currencies": AVAILABLE_CURRENCIES,
        "scenarios": SCENARIO_CHOICES,
        "has_api_key": bool(active_key),
        "active_model": active_model,
        "recent_proposals": recent_proposals,
        "total_proposals": total_proposals,
        "completed_proposals": completed_proposals,
        "pending_proposals": pending_proposals,
        "projects": Project.objects.all().order_by("-updated_at"),
    }
    return render(request, "proposals/generator.html", context)


@require_POST
def api_generate_proposal(request):
    """
    AJAX / POST endpoint that triggers full AI proposal generation pipeline.
    """
    if not request.user.is_authenticated:
        return JsonResponse({"success": False, "error": "Authentication required. Please sign in."}, status=401)

    start_time = time.time()
    user_profile = getattr(request.user, "profile", None)
    user_company = user_profile.company if user_profile else None

    # SaaS Role & Permission check
    if user_profile and not user_profile.can_create_proposal:
        return JsonResponse({
            "success": False,
            "error": "Your account is assigned the 'Viewer' role (read-only). You do not have permission to trigger AI proposal generation."
        }, status=403)

    # SaaS Tenant Status & Quota check
    if user_company and user_company.status == Company.STATUS_SUSPENDED:
        return JsonResponse({
            "success": False,
            "error": f"Organization '{user_company.name}' is currently suspended. Please contact platform administrators."
        }, status=403)

    if user_company and user_company.is_quota_exceeded:
        return JsonResponse({
            "success": False,
            "error": f"Monthly AI generation quota reached ({user_company.used_quota}/{user_company.monthly_ai_quota}). Please upgrade your enterprise tier."
        }, status=403)
    try:
        api_key = get_active_gemini_key(request)
        if not api_key:
            return JsonResponse({
                "success": False,
                "error": "API Key is not configured. Please configure your API key in Settings before generating proposals."
            }, status=400)

        # Requirements input extraction
        doc_text = ""
        req_file = request.FILES.get("requirements_file")
        if req_file:
            file_bytes = req_file.read()
            doc_text = extract_text_from_file(file_bytes, req_file.name)
        else:
            doc_text = request.POST.get("requirements_text", "").strip()

        if not doc_text:
            return JsonResponse({"success": False, "error": "Please upload a requirements document or enter requirements text."}, status=400)

        # Configuration options
        model_choice = get_active_gemini_model(request)
        theme_choice = request.POST.get("theme_choice", "Voltra Classic")
        if theme_choice not in THEMES:
            theme_choice = "Voltra Classic"

        proposal_style_input = request.POST.get("proposal_style", "professional_corporate").strip()
        selected_style = normalize_proposal_format(proposal_style_input)

        page_size_input = request.POST.get("page_size", "Letter")
        selected_page_size = "Letter" if "letter" in page_size_input.lower() else "A4"

        vendor_input = request.POST.get("vendor_name", "").strip() or None
        currency_input = request.POST.get("currency", "Auto-infer")
        currency_code = None if "Auto-infer" in currency_input else currency_input

        # Rate override
        auto_rate = request.POST.get("auto_rate", "true") == "true"
        rate_input = None
        if not auto_rate:
            try:
                rate_input = float(request.POST.get("hourly_rate", 115.0))
            except (ValueError, TypeError):
                rate_input = 115.0

        target_markets_raw = request.POST.get("target_markets", "").strip()
        markets = [m.strip() for m in target_markets_raw.split(",") if m.strip()] if target_markets_raw else None

        tax_input = request.POST.get("tax_treatment", "").strip() or None
        jurisdiction_input = request.POST.get("governing_jurisdiction", "").strip() or None

        # Scenario & Contingency
        scenario_val = request.POST.get("scenario", "Expected")
        if scenario_val not in SCENARIO_CHOICES:
            scenario_val = "Expected"

        try:
            contingency_input = float(request.POST.get("contingency", 15.0))
        except (ValueError, TypeError):
            contingency_input = 15.0

        # Custom estimation configuration
        custom_cfg_file = request.FILES.get("custom_config")
        if custom_cfg_file:
            try:
                est_cfg = json.loads(custom_cfg_file.read().decode("utf-8"))
            except Exception as ex:
                logger.warning("Could not parse custom estimation config: %s", ex)
                est_cfg = load_estimation_config()
        else:
            est_cfg = load_estimation_config()
        est_cfg["contingency_percentage"] = contingency_input

        # Revision Mode
        is_revision = request.POST.get("is_revision", "false") == "true"
        prev_text = None
        prev_file = request.FILES.get("previous_proposal")
        if is_revision and prev_file:
            prev_bytes = prev_file.read()
            prev_text = extract_text_from_file(prev_bytes, prev_file.name)

        # Company Logo Handling
        logo_path = None
        logo_file = request.FILES.get("logo_file")
        if logo_file:
            media_logo_dir = Path(settings.MEDIA_ROOT) / "logos"
            media_logo_dir.mkdir(parents=True, exist_ok=True)
            logo_ext = Path(logo_file.name).suffix or ".png"
            saved_logo_path = media_logo_dir / f"logo_{os.urandom(6).hex()}{logo_ext}"
            with open(saved_logo_path, "wb") as lf:
                for chunk in logo_file.chunks():
                    lf.write(chunk)
            logo_path = str(saved_logo_path)

        # Run extraction & Master Proposal pipeline
        metadata = extract_cover_metadata(
            document_text=doc_text,
            api_key=api_key,
            default_vendor=vendor_input,
            preferred_model=model_choice,
            currency=currency_code or "USD",
            blended_rate=rate_input,
            target_markets=markets,
            previous_proposal_text=prev_text,
            estimation_config=est_cfg,
            selected_scenario=scenario_val,
            proposal_style=selected_style,
            user_tax=tax_input,
            user_jurisdiction=jurisdiction_input,
            logo_path=logo_path,
        )

        if logo_path:
            metadata["logo_path"] = logo_path

        # Render PDF via visual QA loop
        qa_res = run_visual_qa_loop(metadata, theme_name=theme_choice, logo_path=logo_path)
        pdf_bytes = qa_res.final_pdf_bytes

        # Render DOCX cover and document
        docx_bytes = generate_docx_cover(
            metadata,
            theme_name=theme_choice,
            proposal_style=selected_style,
            page_size=selected_page_size,
            logo_path=logo_path,
        )

        # Render Internal Notes Markdown
        notes_md = metadata.get("internal_notes_md") or generate_internal_notes_md(metadata)

        # Persist to Django Proposal Model
        estimate = metadata.get("estimate", {})
        active_totals = estimate.get("active_totals", {})

        slug_title = metadata.get("proposal_id", "PROPOSAL").replace(" ", "_")
        safe_id = "".join(c for c in slug_title if c.isalnum() or c in ("-", "_")) or "PROPOSAL"

        # Save files to media directory
        pdf_filename = f"{safe_id}_{os.urandom(4).hex()}.pdf"
        docx_filename = f"{safe_id}_{os.urandom(4).hex()}.docx"
        notes_filename = f"{safe_id}_{os.urandom(4).hex()}_internal_notes.md"

        # Step 1 Identity parameters
        project_name = request.POST.get("project_name", "").strip()
        client_name_input = request.POST.get("client_name", "").strip()

        proposal = Proposal(
            user=request.user if request.user.is_authenticated else None,
            company=user_company,
            title=project_name or metadata.get("proposal_title", "Technical & Commercial Proposal"),
            proposal_id=metadata.get("proposal_id", safe_id),
            client_name=client_name_input or metadata.get("client_name", "[Client]"),
            vendor_name=vendor_input or metadata.get("vendor_name", "[Our Company]"),
            version=metadata.get("version", "1.0"),
            valid_for=metadata.get("valid_for", "30 Days"),
            status=metadata.get("status", "Draft"),
            active_scenario=scenario_val,
            currency=estimate.get("currency", currency_code or "USD"),
            currency_symbol=estimate.get("currency_symbol", "$"),
            theme_name=theme_choice,
            proposal_style=selected_style,
            page_size=selected_page_size,
            logo_path=logo_path,
            total_cost=Decimal(str(round(active_totals.get("total_project_cost", 0.0), 2))),
            labor_hours=Decimal(str(round(active_totals.get("labor_hours") or active_totals.get("total_hours", 0.0), 1))),
            labor_cost=Decimal(str(round(active_totals.get("labor_cost") or active_totals.get("labour_cost", 0.0), 2))),
            contingency_percentage=Decimal(str(round(active_totals.get("contingency_percentage", contingency_input), 2))),
            contingency_amount=Decimal(str(round(active_totals.get("contingency_amount", 0.0), 2))),
            monthly_operating_cost=Decimal(str(round(active_totals.get("monthly_operating_cost", 0.0), 2))),
            first_year_tco=Decimal(str(round(active_totals.get("first_year_tco", 0.0), 2))),
            elapsed_calendar_weeks=Decimal(str(round(active_totals.get("elapsed_calendar_weeks", 0.0), 1))),
            qa_passed=bool(qa_res.passed),
            qa_defects=qa_res.defects if hasattr(qa_res, "defects") else [],
            requirements_count=len(metadata.get("requirements", [])),
            sections_count=len(metadata.get("sections", [])),
            metadata_json=make_json_serializable(metadata),
        )

        proposal.pdf_file.save(pdf_filename, ContentFile(pdf_bytes), save=False)
        proposal.docx_file.save(docx_filename, ContentFile(docx_bytes), save=False)
        proposal.notes_file.save(notes_filename, ContentFile(notes_md.encode("utf-8")), save=False)
        proposal.save()

        # Project & Document Version Management
        existing_proj_id = request.POST.get("existing_project_id", "").strip()
        proj = None
        if existing_proj_id:
            proj = Project.objects.filter(id=existing_proj_id).first()

        p_name = project_name or metadata.get("proposal_title", "Technical & Commercial Proposal")
        c_name = client_name_input or metadata.get("client_name", "[Client]")

        if not proj:
            proj = Project.objects.filter(name__iexact=p_name).first()
            if not proj:
                proj = Project.objects.create(
                    name=p_name,
                    company=user_company,
                    client_name=c_name,
                    vendor_name=vendor_input or metadata.get("vendor_name", "[Our Company]"),
                    user=request.user if request.user.is_authenticated else None,
                    description=metadata.get("subtitle") or "Client Requirement Document Project",
                )

        existing_versions = proj.versions.order_by("-version_number")
        prev_version = existing_versions.first()
        version_num = (prev_version.version_number + 1) if prev_version else 1

        proj.versions.filter(is_current=True).update(is_current=False)

        orig_fname = req_file.name if req_file else f"{safe_id}_requirements_v{version_num}.txt"
        doc_ver = DocumentVersion.objects.create(
            project=proj,
            version_number=version_num,
            version_label=f"V{version_num}",
            original_filename=orig_fname,
            document_text=doc_text,
            extracted_requirements=metadata.get("requirements", []),
            change_summary=f"Version {version_num} requirement documentation processed.",
            is_current=True,
            proposal=proposal,
            created_by=request.user if request.user.is_authenticated else None,
        )
        if req_file:
            try:
                req_file.seek(0)
                doc_ver.original_file.save(req_file.name, req_file, save=True)
            except Exception:
                pass

        proposal.project = proj
        proposal.document_version = doc_ver
        proposal.version = f"{version_num}.0"
        proposal.save(update_fields=["project", "document_version", "version"])

        # Auto-compare against previous version if V2+
        if prev_version and prev_version.extracted_requirements:
            try:
                comp_data = compare_requirement_versions(
                    prev_version.extracted_requirements,
                    doc_ver.extracted_requirements,
                )
                ai_impact = generate_ai_impact_analysis(
                    comp_data,
                    project_name=proj.name,
                    source_label=prev_version.version_label,
                    target_label=doc_ver.version_label,
                    api_key=api_key,
                )
                comp_rec, _ = RequirementComparison.objects.get_or_create(
                    project=proj,
                    source_version=prev_version,
                    target_version=doc_ver,
                    defaults={
                        "comparison_data": comp_data,
                        "ai_impact_analysis": ai_impact,
                    }
                )
                comp_pdf_bytes = build_comparison_pdf_bytes(
                    project_name=proj.name,
                    client_name=proj.client_name,
                    vendor_name=proj.vendor_name,
                    source_label=prev_version.version_label,
                    target_label=doc_ver.version_label,
                    source_filename=prev_version.original_filename,
                    target_filename=doc_ver.original_filename,
                    comparison_data=comp_data,
                    ai_impact=ai_impact,
                )
                comp_rec.pdf_report.save(
                    f"comparison_{proj.id}_{prev_version.version_label}_vs_{doc_ver.version_label}.pdf",
                    ContentFile(comp_pdf_bytes),
                    save=True
                )
            except Exception as auto_comp_err:
                logger.warning("Error running auto-comparison: %s", auto_comp_err)

        # SaaS AI Serving Performance Telemetry Logging
        try:
            duration = time.time() - start_time
            prompt_toks = len(doc_text.split()) * 2
            completion_toks = len(notes_md.split()) * 2
            tot_toks = prompt_toks + completion_toks
            cost = Decimal(str(round(tot_toks * 0.0000015, 5)))

            AIPerformanceLog.objects.create(
                company=user_company,
                user=request.user if request.user.is_authenticated else None,
                proposal=proposal,
                model_name=model_choice or "gemini-2.0-flash",
                operation="PROPOSAL_ESTIMATION",
                latency_seconds=round(duration, 2),
                prompt_tokens=prompt_toks,
                completion_tokens=completion_toks,
                total_tokens=tot_toks,
                estimated_cost_usd=cost,
                status=AIPerformanceLog.STATUS_SUCCESS,
            )
            if user_company:
                user_company.used_quota += 1
                user_company.save(update_fields=["used_quota"])
        except Exception as log_err:
            logger.warning("Failed to record AI performance telemetry: %s", log_err)

        redirect_url = f"/proposals/{proposal.id}/"
        if request.headers.get("x-requested-with") == "XMLHttpRequest" or "application/json" in request.headers.get("accept", ""):
            return JsonResponse({
                "success": True,
                "proposal_id": proposal.id,
                "redirect_url": redirect_url,
                "title": proposal.title,
                "client": proposal.client_name,
            })
        else:
            return redirect("proposal_detail", pk=proposal.id)

    except Exception as e:
        logger.exception("Proposal generation failure: %s", e)
        try:
            duration = time.time() - start_time if "start_time" in locals() else 0.0
            AIPerformanceLog.objects.create(
                company=user_company if "user_company" in locals() else None,
                user=request.user if request.user.is_authenticated else None,
                model_name=model_choice if "model_choice" in locals() else "gemini-2.0-flash",
                operation="PROPOSAL_ESTIMATION",
                latency_seconds=round(duration, 2),
                status=AIPerformanceLog.STATUS_ERROR,
                error_message=str(e),
            )
        except Exception:
            pass
        return JsonResponse({"success": False, "error": f"Generation Error: {str(e)}"}, status=500)


@login_required
def proposal_detail(request, pk):
    """
    Proposal Presentation, Governance, Financial KPIs, and Page Review Hub.
    """
    proposal = get_object_or_404(Proposal, pk=pk)
    meta = proposal.metadata_json or {}
    val_rep = meta.get("validation_report", {})
    sections = meta.get("sections", [])
    estimate = meta.get("estimate", {})
    # Normalize task keys so both hours_low/low_hours and rate/hourly_rate are present
    for t in estimate.get("tasks", []):
        low = t.get("hours_low", t.get("low_hours", 0.0))
        t["hours_low"] = low
        t["low_hours"] = low
        ml = t.get("hours_likely", t.get("most_likely_hours", 0.0))
        t["hours_likely"] = ml
        t["most_likely_hours"] = ml
        hi = t.get("hours_high", t.get("high_hours", 0.0))
        t["hours_high"] = hi
        t["high_hours"] = hi
        exp = t.get("hours_expected", t.get("expected_hours", 0.0))
        t["hours_expected"] = exp
        t["expected_hours"] = exp
        r = t.get("rate", t.get("hourly_rate", 0.0))
        t["rate"] = r
        t["hourly_rate"] = r
        cost = t.get("labour_cost", t.get("labor_cost", 0.0))
        t["labour_cost"] = cost
        t["labor_cost"] = cost

    act_totals = estimate.get("active_totals", {})
    quality_report = estimate.get("quality_report", {})
    
    # Calculate page count from PDF
    total_pages = 0
    if proposal.pdf_file and os.path.exists(proposal.pdf_file.path):
        try:
            pdf_doc = pymupdf.open(proposal.pdf_file.path)
            total_pages = len(pdf_doc)
            pdf_doc.close()
        except Exception as e:
            logger.warning("Could not read PDF pages: %s", e)

    page_numbers = list(range(1, total_pages + 1)) if total_pages > 0 else []

    context = {
        "proposal": proposal,
        "meta": meta,
        "val_rep": val_rep,
        "sections": sections,
        "estimate": estimate,
        "act_totals": act_totals,
        "quality_report": quality_report,
        "total_pages": total_pages,
        "page_numbers": page_numbers,
        "scenarios": SCENARIO_CHOICES,
        "themes": list(THEMES.keys()),
        "proposal_formats": list_proposal_formats(),
        "current_format": normalize_proposal_format(proposal.proposal_style),
        "current_format_config": get_format_config(proposal.proposal_style),
    }
    return render(request, "proposals/detail.html", context)


@require_POST
def api_switch_scenario(request, pk):
    """
    Recalculates proposal PERT scenario on-the-fly and regenerates PDF/DOCX.
    """
    if not request.user.is_authenticated:
        return JsonResponse({"success": False, "error": "Authentication required. Please sign in."}, status=401)
    proposal = get_object_or_404(Proposal, pk=pk)
    target_scenario = request.POST.get("scenario", "Expected")
    if target_scenario not in SCENARIO_CHOICES:
        return JsonResponse({"success": False, "error": f"Invalid scenario '{target_scenario}'"}, status=400)

    try:
        updated_meta = recalculate_proposal_scenario(proposal.metadata_json, target_scenario)
        effective_logo = proposal.logo_path or updated_meta.get("logo_path")
        if effective_logo:
            updated_meta["logo_path"] = effective_logo

        # Re-render documents
        qa_res = run_visual_qa_loop(updated_meta, theme_name=proposal.theme_name, logo_path=effective_logo)
        new_pdf_bytes = qa_res.final_pdf_bytes

        new_docx_bytes = generate_docx_cover(
            updated_meta,
            theme_name=proposal.theme_name,
            proposal_style=proposal.proposal_style,
            page_size=proposal.page_size,
            logo_path=effective_logo,
        )

        estimate = updated_meta.get("estimate", {})
        active_totals = estimate.get("active_totals", {})

        # Update proposal instance
        proposal.active_scenario = target_scenario
        proposal.total_cost = Decimal(str(round(active_totals.get("total_project_cost", 0.0), 2)))
        proposal.labor_hours = Decimal(str(round(active_totals.get("labor_hours") or active_totals.get("total_hours", 0.0), 1)))
        proposal.labor_cost = Decimal(str(round(active_totals.get("labor_cost") or active_totals.get("labour_cost", 0.0), 2)))
        proposal.contingency_percentage = Decimal(str(round(active_totals.get("contingency_percentage", 15.0), 2)))
        proposal.contingency_amount = Decimal(str(round(active_totals.get("contingency_amount", 0.0), 2)))
        proposal.monthly_operating_cost = Decimal(str(round(active_totals.get("monthly_operating_cost", 0.0), 2)))
        proposal.first_year_tco = Decimal(str(round(active_totals.get("first_year_tco", 0.0), 2)))
        proposal.elapsed_calendar_weeks = Decimal(str(round(active_totals.get("elapsed_calendar_weeks", 0.0), 1)))
        proposal.qa_passed = bool(qa_res.passed)
        proposal.qa_defects = qa_res.defects if hasattr(qa_res, "defects") else []
        proposal.metadata_json = make_json_serializable(updated_meta)

        # Overwrite file contents
        safe_id = "".join(c for c in proposal.proposal_id if c.isalnum() or c in ("-", "_")) or "PROPOSAL"
        proposal.pdf_file.save(f"{safe_id}_{target_scenario}.pdf", ContentFile(new_pdf_bytes), save=False)
        proposal.docx_file.save(f"{safe_id}_{target_scenario}.docx", ContentFile(new_docx_bytes), save=False)
        proposal.save()

        return JsonResponse({
            "success": True,
            "scenario": target_scenario,
            "total_cost": float(proposal.total_cost),
            "labor_hours": float(proposal.labor_hours),
            "labor_cost": float(proposal.labor_cost),
            "contingency_amount": float(proposal.contingency_amount),
            "contingency_percentage": float(proposal.contingency_percentage),
            "monthly_operating_cost": float(proposal.monthly_operating_cost),
            "first_year_tco": float(proposal.first_year_tco),
            "elapsed_calendar_weeks": float(proposal.elapsed_calendar_weeks),
            "qa_passed": proposal.qa_passed,
        })
    except Exception as e:
        logger.exception("Scenario switch error: %s", e)
        return JsonResponse({"success": False, "error": str(e)}, status=500)


@require_GET
@login_required
def preview_pdf_page(request, pk, page_num):
    """
    Renders on-the-fly rasterized PNG image of a specific proposal PDF page.
    """
    proposal = get_object_or_404(Proposal, pk=pk)
    if not proposal.pdf_file or not os.path.exists(proposal.pdf_file.path):
        raise Http404("PDF document not found.")

    try:
        dpi = int(request.GET.get("dpi", 150))
        dpi = max(72, min(dpi, 300))
        pdf_doc = pymupdf.open(proposal.pdf_file.path)
        
        idx = page_num - 1
        if idx < 0 or idx >= len(pdf_doc):
            pdf_doc.close()
            raise Http404(f"Page {page_num} out of range (1 - {len(pdf_doc)}).")

        page = pdf_doc[idx]
        pix = page.get_pixmap(dpi=dpi)
        img_bytes = pix.tobytes("png")
        pdf_doc.close()

        return HttpResponse(img_bytes, content_type="image/png")
    except Exception as e:
        logger.exception("Error rendering PDF page preview: %s", e)
        return HttpResponse(f"Error rendering page: {e}", status=500)


@require_POST
def api_switch_format(request, pk):
    """
    Dynamically switches proposal formatting template and regenerates PDF.
    Enables live template switching and instant preview refresh.
    """
    if not request.user.is_authenticated:
        return JsonResponse({"success": False, "error": "Authentication required. Please sign in."}, status=401)
    proposal = get_object_or_404(Proposal, pk=pk)
    target_format = request.POST.get("proposal_style") or request.POST.get("format") or "professional_corporate"
    target_format = normalize_proposal_format(target_format)

    try:
        meta = dict(proposal.metadata_json or {})
        meta["proposal_style"] = target_format
        effective_logo = proposal.logo_path or meta.get("logo_path")
        if effective_logo:
            meta["logo_path"] = effective_logo

        # Generate newly formatted PDF via visual QA loop
        qa_res = run_visual_qa_loop(meta, theme_name=proposal.theme_name, logo_path=effective_logo)
        new_pdf_bytes = qa_res.final_pdf_bytes

        # Re-render DOCX with matching style
        new_docx_bytes = generate_docx_cover(
            meta,
            theme_name=proposal.theme_name,
            proposal_style=target_format,
            page_size=proposal.page_size,
            logo_path=effective_logo,
        )

        proposal.proposal_style = target_format
        proposal.metadata_json = make_json_serializable(meta)
        proposal.qa_passed = bool(qa_res.passed)
        proposal.qa_defects = qa_res.defects if hasattr(qa_res, "defects") else []

        safe_id = "".join(c for c in proposal.proposal_id if c.isalnum() or c in ("-", "_")) or "PROPOSAL"
        proposal.pdf_file.save(f"{safe_id}_{target_format}.pdf", ContentFile(new_pdf_bytes), save=False)
        proposal.docx_file.save(f"{safe_id}_{target_format}.docx", ContentFile(new_docx_bytes), save=False)
        proposal.save()

        # Recalculate total page count
        total_pages = 1
        try:
            pdf_doc = pymupdf.open(stream=new_pdf_bytes, filetype="pdf")
            total_pages = len(pdf_doc)
            pdf_doc.close()
        except Exception:
            pass

        cfg = get_format_config(target_format)
        return JsonResponse({
            "success": True,
            "format": target_format,
            "format_name": cfg.name,
            "format_badge": cfg.badge,
            "total_pages": total_pages,
            "qa_passed": proposal.qa_passed,
            "message": f"Proposal successfully reformatted with '{cfg.name}' template."
        })
    except Exception as e:
        logger.exception("Format switch error: %s", e)
        return JsonResponse({"success": False, "error": str(e)}, status=500)


@login_required
def download_proposal_file(request, pk, file_type):
    """
    Serves generated PDF, DOCX, or Notes file as download attachment.
    Supports on-the-fly style/format override via ?format= or ?style=.
    """
    proposal = get_object_or_404(Proposal, pk=pk)
    file_map = {
        "pdf": (proposal.pdf_file, "application/pdf", ".pdf"),
        "docx": (proposal.docx_file, "application/vnd.openxmlformats-officedocument.wordprocessingml.document", ".docx"),
        "notes": (proposal.notes_file, "text/markdown", "_internal_notes.md"),
    }

    if file_type not in file_map:
        raise Http404("Invalid file type requested.")

    requested_format = request.GET.get("format") or request.GET.get("style")
    if file_type == "pdf" and requested_format:
        target_format = normalize_proposal_format(requested_format)
        # If current proposal already has this format, serve proposal.pdf_file
        if normalize_proposal_format(proposal.proposal_style) == target_format and proposal.pdf_file and os.path.exists(proposal.pdf_file.path):
            with open(proposal.pdf_file.path, "rb") as fh:
                pdf_bytes = fh.read()
        else:
            meta = dict(proposal.metadata_json or {})
            meta["proposal_style"] = target_format
            effective_logo = proposal.logo_path or meta.get("logo_path")
            pdf_bytes = generate_pdf_cover(meta, theme_name=proposal.theme_name, proposal_style=target_format, logo_path=effective_logo)

        safe_name = proposal.proposal_id or "Proposal"
        filename = f"{safe_name}_{target_format}.pdf"
        response = HttpResponse(pdf_bytes, content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response

    file_field, content_type, ext = file_map[file_type]
    if not file_field or not os.path.exists(file_field.path):
        raise Http404("Requested file does not exist on server.")

    with open(file_field.path, "rb") as fh:
        response = HttpResponse(fh.read(), content_type=content_type)
        safe_name = proposal.proposal_id or "Proposal"
        filename = f"{safe_name}{ext}"
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response


@login_required
def proposal_history(request):
    """
    Displays list of all previously generated proposals with search, status filters, sorting & pagination.
    """
    profile = getattr(request.user, "profile", None) if request.user.is_authenticated else None
    if profile and profile.is_super_admin:
        messages.info(request, "The Super Admin portal is dedicated to company oversight and AI performance telemetry. Proposal workflow is managed by company accounts.")
        return redirect("super_admin_dashboard")

    query = request.GET.get("q", "").strip()
    status_filter = request.GET.get("status", "").strip()
    scenario_filter = request.GET.get("scenario", "").strip()
    sort_by = request.GET.get("sort", "date_desc")

    profile = getattr(request.user, "profile", None) if request.user.is_authenticated else None
    if request.user.is_authenticated:
        if request.user.is_staff or (profile and profile.is_super_admin):
            proposals = Proposal.objects.all()
        elif profile and profile.company:
            proposals = Proposal.objects.filter(models.Q(company=profile.company) | models.Q(user=request.user))
        else:
            proposals = Proposal.objects.filter(models.Q(user=request.user) | models.Q(user__isnull=True))
    else:
        proposals = Proposal.objects.all()

    # Search filter
    if query:
        proposals = proposals.filter(
            models.Q(title__icontains=query) |
            models.Q(client_name__icontains=query) |
            models.Q(vendor_name__icontains=query) |
            models.Q(proposal_id__icontains=query)
        )

    # Status tab filter
    if status_filter:
        if status_filter.lower() == "draft":
            proposals = proposals.filter(status="Draft")
        elif status_filter.lower() == "completed":
            proposals = proposals.filter(models.Q(status="Completed") | models.Q(qa_passed=True)).exclude(status="Draft")
        elif status_filter.lower() == "approved":
            proposals = proposals.filter(qa_passed=True)

    # Scenario filter
    if scenario_filter and scenario_filter in SCENARIO_CHOICES:
        proposals = proposals.filter(active_scenario=scenario_filter)

    # Sorting
    sort_mapping = {
        "date_desc": "-created_at",
        "date_asc": "created_at",
        "amount_desc": "-total_cost",
        "amount_asc": "total_cost",
        "title_asc": "title",
    }
    order_field = sort_mapping.get(sort_by, "-created_at")
    proposals = proposals.order_by(order_field)

    total_proposals = proposals.count()
    completed_proposals = proposals.filter(qa_passed=True).count()
    pending_proposals = proposals.filter(qa_passed=False).count()
    draft_proposals = proposals.filter(status="Draft").count()

    # Pagination: 10 items per page
    paginator = Paginator(proposals, 10)
    page_number = request.GET.get("page")
    try:
        page_obj = paginator.get_page(page_number)
    except Exception:
        page_obj = paginator.get_page(1)

    context = {
        "proposals": page_obj,
        "page_obj": page_obj,
        "query": query,
        "status_filter": status_filter,
        "scenario_filter": scenario_filter,
        "sort_by": sort_by,
        "scenarios": SCENARIO_CHOICES,
        "total_proposals": total_proposals,
        "completed_proposals": completed_proposals,
        "pending_proposals": pending_proposals,
        "draft_proposals": draft_proposals,
    }
    return render(request, "proposals/history.html", context)


@login_required
def proposal_edit(request, pk):
    """
    Dedicated proposal editing view.
    Allows editing client details, project scope, financials, and formatting template.
    Updates the existing proposal record in place without creating duplicates.
    """
    proposal = get_object_or_404(Proposal, pk=pk)

    if request.method == "POST":
        title = request.POST.get("title", "").strip() or proposal.title
        client_name = request.POST.get("client_name", "").strip() or proposal.client_name
        vendor_name = request.POST.get("vendor_name", "").strip() or proposal.vendor_name
        version = request.POST.get("version", "").strip() or proposal.version
        valid_for = request.POST.get("valid_for", "").strip() or proposal.valid_for
        status_val = request.POST.get("status", "").strip() or proposal.status
        currency = request.POST.get("currency", proposal.currency)
        theme_name = request.POST.get("theme_name", proposal.theme_name)
        proposal_style = normalize_proposal_format(request.POST.get("proposal_style", proposal.proposal_style))
        active_scenario = request.POST.get("active_scenario", proposal.active_scenario)

        try:
            contingency = Decimal(str(request.POST.get("contingency_percentage", proposal.contingency_percentage)))
        except Exception:
            contingency = proposal.contingency_percentage

        # Update proposal model fields
        proposal.title = title
        proposal.client_name = client_name
        proposal.vendor_name = vendor_name
        proposal.version = version
        proposal.valid_for = valid_for
        proposal.status = status_val
        proposal.currency = currency
        proposal.theme_name = theme_name
        proposal.proposal_style = proposal_style
        proposal.active_scenario = active_scenario
        proposal.contingency_percentage = contingency

        # Update metadata_json
        meta = dict(proposal.metadata_json or {})
        meta["proposal_title"] = title
        meta["client_name"] = client_name
        meta["vendor_name"] = vendor_name
        meta["version"] = version
        meta["valid_for"] = valid_for
        meta["proposal_style"] = proposal_style
        meta["theme_name"] = theme_name
        meta["active_scenario"] = active_scenario
        meta["contingency_percentage"] = float(contingency)

        target_markets = request.POST.get("target_markets")
        if target_markets is not None:
            meta["target_markets"] = target_markets
        tax_treatment = request.POST.get("tax_treatment")
        if tax_treatment is not None:
            meta["tax_treatment"] = tax_treatment
        jurisdiction = request.POST.get("governing_jurisdiction")
        if jurisdiction is not None:
            meta["governing_jurisdiction"] = jurisdiction

        proposal.metadata_json = make_json_serializable(meta)
        proposal.save()

        # Re-render PDF if available
        try:
            if proposal.pdf_file and os.path.exists(proposal.pdf_file.path):
                effective_logo = proposal.logo_path or meta.get("logo_path")
                new_pdf = generate_pdf_cover(meta, theme_name=proposal.theme_name, proposal_style=proposal.proposal_style, logo_path=effective_logo)
                safe_name = "".join(c for c in proposal.proposal_id if c.isalnum() or c in ("-", "_")) or "PROPOSAL"
                proposal.pdf_file.save(f"{safe_name}.pdf", ContentFile(new_pdf), save=True)
        except Exception as e:
            logger.warning("Could not refresh PDF on edit: %s", e)

        messages.success(request, f"Proposal '{proposal.title}' updated successfully.")
        return redirect("proposal_detail", pk=proposal.id)

    context = {
        "proposal": proposal,
        "themes": list(THEMES.keys()),
        "proposal_formats": list_proposal_formats(),
        "currencies": AVAILABLE_CURRENCIES,
        "scenarios": SCENARIO_CHOICES,
    }
    return render(request, "proposals/edit.html", context)


@require_POST
@login_required
def proposal_duplicate(request, pk):
    """
    Duplicates an existing proposal record and redirects to the cloned proposal.
    """
    original = get_object_or_404(Proposal, pk=pk)

    import random
    suffix = random.randint(100, 999)
    new_pid = f"{original.proposal_id or 'PROP'}-COPY-{suffix}"
    new_title = f"{original.title} (Copy)"

    new_meta = dict(original.metadata_json or {})
    new_meta["proposal_title"] = new_title
    new_meta["proposal_id"] = new_pid

    clone = Proposal.objects.create(
        user=request.user if request.user.is_authenticated else None,
        title=new_title,
        proposal_id=new_pid,
        client_name=original.client_name,
        vendor_name=original.vendor_name,
        version="1.0-copy",
        valid_for=original.valid_for,
        status="Draft",
        active_scenario=original.active_scenario,
        currency=original.currency,
        currency_symbol=original.currency_symbol,
        theme_name=original.theme_name,
        proposal_style=original.proposal_style,
        page_size=original.page_size,
        logo_path=original.logo_path,
        total_cost=original.total_cost,
        labor_hours=original.labor_hours,
        labor_cost=original.labor_cost,
        contingency_percentage=original.contingency_percentage,
        contingency_amount=original.contingency_amount,
        monthly_operating_cost=original.monthly_operating_cost,
        first_year_tco=original.first_year_tco,
        elapsed_calendar_weeks=original.elapsed_calendar_weeks,
        qa_passed=original.qa_passed,
        qa_defects=original.qa_defects,
        requirements_count=original.requirements_count,
        sections_count=original.sections_count,
        metadata_json=make_json_serializable(new_meta),
    )

    # Copy files if they exist
    if original.pdf_file and os.path.exists(original.pdf_file.path):
        with open(original.pdf_file.path, "rb") as f:
            clone.pdf_file.save(f"{new_pid}.pdf", ContentFile(f.read()), save=False)
    if original.docx_file and os.path.exists(original.docx_file.path):
        with open(original.docx_file.path, "rb") as f:
            clone.docx_file.save(f"{new_pid}.docx", ContentFile(f.read()), save=False)
    if original.notes_file and os.path.exists(original.notes_file.path):
        with open(original.notes_file.path, "rb") as f:
            clone.notes_file.save(f"{new_pid}_notes.md", ContentFile(f.read()), save=False)
    clone.save()

    messages.success(request, f"Proposal duplicated successfully as '{clone.title}'.")
    return redirect("proposal_detail", pk=clone.id)


@require_POST
def api_save_draft(request):
    """
    Saves or creates a proposal in Draft status without requiring AI generation.
    Enables users to preserve partially entered proposals safely.
    """
    if not request.user.is_authenticated:
        return JsonResponse({"success": False, "error": "Authentication required. Please sign in."}, status=401)
    try:
        title = request.POST.get("project_name", "").strip() or "Untitled Draft Proposal"
        client_name = request.POST.get("client_name", "").strip() or "[Client]"
        vendor_name = request.POST.get("vendor_name", "").strip() or "[Our Company]"
        currency = request.POST.get("currency", "USD")
        if "Auto-infer" in currency:
            currency = "USD"

        currency_symbol = "$"
        for code, label in AVAILABLE_CURRENCIES:
            if code == currency and "(" in label:
                currency_symbol = label.split("(")[-1].replace(")", "").strip()

        proposal_style = normalize_proposal_format(request.POST.get("proposal_style", "professional_corporate"))
        theme_name = request.POST.get("theme_choice", "Voltra Classic")
        active_scenario = request.POST.get("scenario", "Expected")
        page_size = request.POST.get("page_size", "Letter")

        try:
            hourly_rate = float(request.POST.get("hourly_rate", 115.0))
        except (ValueError, TypeError):
            hourly_rate = 115.0

        try:
            contingency = float(request.POST.get("contingency", 15.0))
        except (ValueError, TypeError):
            contingency = 15.0

        import random
        safe_prefix = "".join(c for c in client_name[:4] if c.isalnum()).upper() or "PROP"
        random_suffix = random.randint(100, 999)
        now_dt = datetime.now()
        proposal_id = f"PROP-{safe_prefix}-{now_dt.year}-{random_suffix}"

        requirements_text = request.POST.get("requirements_text", "").strip()

        meta = {
            "proposal_title": title,
            "proposal_id": proposal_id,
            "client_name": client_name,
            "vendor_name": vendor_name,
            "version": "1.0-draft",
            "valid_for": "30 Days",
            "currency": currency,
            "currency_symbol": currency_symbol,
            "proposal_style": proposal_style,
            "theme_name": theme_name,
            "active_scenario": active_scenario,
            "hourly_rate": hourly_rate,
            "contingency_percentage": contingency,
            "requirements_text": requirements_text,
            "target_markets": request.POST.get("target_markets", ""),
            "tax_treatment": request.POST.get("tax_treatment", ""),
            "governing_jurisdiction": request.POST.get("governing_jurisdiction", ""),
            "created_at": now_dt.isoformat(),
        }

        existing_pk = request.POST.get("proposal_pk")
        if existing_pk:
            proposal = get_object_or_404(Proposal, pk=existing_pk)
            proposal.title = title
            proposal.client_name = client_name
            proposal.vendor_name = vendor_name
            proposal.currency = currency
            proposal.currency_symbol = currency_symbol
            proposal.proposal_style = proposal_style
            proposal.theme_name = theme_name
            proposal.active_scenario = active_scenario
            proposal.contingency_percentage = Decimal(str(contingency))
            proposal.metadata_json = make_json_serializable(meta)
            proposal.save()
        else:
            proposal = Proposal.objects.create(
                user=request.user if request.user.is_authenticated else None,
                title=title,
                proposal_id=proposal_id,
                client_name=client_name,
                vendor_name=vendor_name,
                version="1.0-draft",
                status="Draft",
                active_scenario=active_scenario,
                currency=currency,
                currency_symbol=currency_symbol,
                theme_name=theme_name,
                proposal_style=proposal_style,
                page_size=page_size,
                contingency_percentage=Decimal(str(contingency)),
                qa_passed=False,
                metadata_json=make_json_serializable(meta)
            )

        return JsonResponse({
            "success": True,
            "message": "Draft saved successfully.",
            "proposal_id": proposal.id,
            "redirect_url": f"/proposals/{proposal.id}/",
        })
    except Exception as e:
        logger.exception("Save draft error: %s", e)
        return JsonResponse({"success": False, "error": str(e)}, status=500)


@login_required
def templates_gallery_view(request):
    """
    Renders the interactive gallery of all 6 publication-ready proposal formatting templates.
    """
    profile = getattr(request.user, "profile", None) if request.user.is_authenticated else None
    if profile and profile.is_super_admin:
        messages.info(request, "The Super Admin portal is dedicated to company oversight and AI performance telemetry. Proposal workflow is managed by company accounts.")
        return redirect("super_admin_dashboard")

    formats = list_proposal_formats()
    context = {
        "formats": formats,
        "themes": list(THEMES.keys()),
    }
    return render(request, "proposals/templates_gallery.html", context)


@login_required
def reports_analytics_view(request):
    """
    Renders the Reports & Analytics view with pipeline analytics, win rates, and template adoption.
    """
    profile = getattr(request.user, "profile", None) if request.user.is_authenticated else None
    if profile and profile.is_super_admin:
        messages.info(request, "The Super Admin portal is dedicated to company oversight and AI performance telemetry. Proposal workflow is managed by company accounts.")
        return redirect("super_admin_dashboard")
    if request.user.is_staff:
        proposals = Proposal.objects.all()
    else:
        proposals = Proposal.objects.filter(models.Q(user=request.user) | models.Q(user__isnull=True))

    total_count = proposals.count()
    total_val = sum(p.total_cost for p in proposals)
    avg_deal = round(float(total_val) / total_count, 2) if total_count > 0 else 0.0
    passed_qa = proposals.filter(qa_passed=True).count()
    qa_rate = round((passed_qa / total_count) * 100, 1) if total_count > 0 else 100.0

    format_counts = {}
    for p in proposals:
        fmt = p.proposal_style or "professional_corporate"
        format_counts[fmt] = format_counts.get(fmt, 0) + 1

    template_stats = []
    for fmt in list_proposal_formats():
        c = format_counts.get(fmt["id"], 0)
        pct = round((c / total_count) * 100) if total_count > 0 else 0
        template_stats.append({
            "name": fmt["name"],
            "icon": fmt["icon"],
            "count": c,
            "pct": pct,
        })

    scenario_counts = {}
    for p in proposals:
        sc = p.active_scenario or "Expected"
        scenario_counts[sc] = scenario_counts.get(sc, 0) + 1

    context = {
        "total_proposals": total_count,
        "total_pipeline": total_val,
        "avg_deal_size": avg_deal,
        "qa_approval_rate": qa_rate,
        "template_stats": template_stats,
        "scenario_counts": scenario_counts,
        "proposal_formats": list_proposal_formats(),
    }
    return render(request, "proposals/reports.html", context)


@login_required
def app_settings_view(request):
    """
    Renders and updates the Application Settings & User Preferences.
    Handles Gemini API credentials, default model, currency, rates, and template styling.
    """
    if request.method == "POST":
        api_key = request.POST.get("api_key", "").strip()
        default_model = request.POST.get("default_model", "").strip()
        default_currency = request.POST.get("default_currency", "").strip()
        default_rate = request.POST.get("default_rate", "").strip()
        default_template = request.POST.get("default_template", "").strip()
        default_theme = request.POST.get("default_theme", "").strip()

        # Update in user session
        request.session["gemini_api_key"] = api_key
        if default_model:
            request.session["gemini_default_model"] = default_model
        if default_currency:
            request.session["default_currency"] = default_currency
        if default_rate:
            request.session["default_rate"] = default_rate
        if default_template:
            request.session["default_template"] = default_template
        if default_theme:
            request.session["default_theme"] = default_theme
        request.session.modified = True

        # Update in-memory settings & environment variables
        if api_key:
            setattr(settings, "DEFAULT_GEMINI_API_KEY", api_key)
            os.environ["GEMINI_API_KEY"] = api_key
        if default_model:
            setattr(settings, "DEFAULT_GEMINI_MODEL", default_model)
            os.environ["DEFAULT_GEMINI_MODEL"] = default_model

        # Persist to .env file
        env_updates = {
            "GEMINI_API_KEY": api_key,
            "DEFAULT_GEMINI_MODEL": default_model,
        }
        _save_env_vars(env_updates)

        messages.success(request, "Settings and Gemini AI configuration saved successfully.")
        return redirect("app_settings")

    current_key = get_active_gemini_key(request)
    selected_model = get_active_gemini_model(request)
    selected_currency = request.session.get("default_currency", "USD")
    selected_rate = request.session.get("default_rate", "115.0")
    selected_template = request.session.get("default_template", "professional_corporate")
    selected_theme = request.session.get("default_theme", "Voltra Classic")

    context = {
        "default_api_key": current_key,
        "selected_model": selected_model,
        "selected_currency": selected_currency,
        "selected_rate": selected_rate,
        "selected_template": selected_template,
        "selected_theme": selected_theme,
        "themes": list(THEMES.keys()),
        "proposal_formats": list_proposal_formats(),
        "currencies": AVAILABLE_CURRENCIES,
        "models": AVAILABLE_MODELS,
    }
    return render(request, "proposals/settings.html", context)


@login_required
def user_profile_view(request):
    """
    Renders and updates the User Profile configuration page.
    Allows configuring user details, avatar image, enterprise role classification, and password updates.
    """
    user = request.user
    profile, _ = UserProfile.objects.get_or_create(user=user)

    if request.method == "POST":
        action = request.POST.get("action", "update_profile")

        if action == "update_profile":
            first_name = request.POST.get("first_name", "").strip()
            last_name = request.POST.get("last_name", "").strip()
            username = request.POST.get("username", "").strip()
            email = request.POST.get("email", "").strip()
            user_title = request.POST.get("user_title", "").strip()

            if not username:
                messages.error(request, "Username cannot be empty.")
                return redirect("user_profile")

            # Check if username is already taken by another user
            if User.objects.filter(username=username).exclude(pk=user.pk).exists():
                messages.error(request, f"Username '{username}' is already taken.")
                return redirect("user_profile")

            user.first_name = first_name
            user.last_name = last_name
            user.username = username
            user.email = email
            user.save()

            # Handle avatar upload or removal
            remove_avatar = request.POST.get("remove_avatar") == "true"
            if remove_avatar:
                if profile.avatar:
                    try:
                        profile.avatar.delete(save=False)
                    except Exception:
                        pass
                    profile.avatar = None
            elif "avatar" in request.FILES:
                new_avatar = request.FILES["avatar"]
                try:
                    from PIL import Image
                    img = Image.open(new_avatar)
                    img.verify()
                    new_avatar.seek(0)
                    if profile.avatar:
                        try:
                            profile.avatar.delete(save=False)
                        except Exception:
                            pass
                    profile.avatar = new_avatar
                except Exception:
                    messages.error(request, "Uploaded file is not a valid image format (PNG, JPG, WebP supported).")
                    return redirect("user_profile")

            if user_title:
                profile.title = user_title
                request.session["user_role"] = user_title
                request.session.modified = True

            profile.save()

            messages.success(request, "Account profile and avatar updated successfully.")
            return redirect("user_profile")

        elif action == "change_password":
            current_pw = request.POST.get("current_password", "").strip()
            new_pw = request.POST.get("new_password", "").strip()
            confirm_pw = request.POST.get("confirm_password", "").strip()

            if not current_pw or not new_pw:
                messages.error(request, "Please enter your current and new password.")
                return redirect("user_profile")

            if not user.check_password(current_pw):
                messages.error(request, "Current password does not match.")
                return redirect("user_profile")

            if new_pw != confirm_pw:
                messages.error(request, "New passwords do not match.")
                return redirect("user_profile")

            if len(new_pw) < 6:
                messages.error(request, "New password must be at least 6 characters.")
                return redirect("user_profile")

            user.set_password(new_pw)
            user.save()
            from django.contrib.auth import update_session_auth_hash
            update_session_auth_hash(request, user)
            messages.success(request, "Password changed successfully.")
            return redirect("user_profile")

    proposals_count = user.proposals.count() if hasattr(user, "proposals") else 0
    projects_count = user.projects.count() if hasattr(user, "projects") else 0
    user_role = profile.title or request.session.get("user_role") or ("Administrator & Senior Architect" if user.is_staff else "Enterprise Solutions Architect")

    context = {
        "profile": profile,
        "user_role": user_role,
        "proposals_count": proposals_count,
        "projects_count": projects_count,
    }
    return render(request, "proposals/profile.html", context)



@require_POST
@login_required
def delete_proposal(request, pk):
    """
    Deletes a proposal and cleans up files.
    """
    proposal = get_object_or_404(Proposal, pk=pk)
    # Remove files
    for f in [proposal.pdf_file, proposal.docx_file, proposal.notes_file]:
        if f and os.path.exists(f.path):
            try:
                os.remove(f.path)
            except Exception:
                pass
    proposal.delete()
    messages.success(request, "Proposal deleted successfully.")
    return redirect("proposal_history")


@require_GET
def api_validate_key(request):
    """
    Tests the Gemini API Key and checks model discovery status.
    """
    if not request.user.is_authenticated:
        return JsonResponse({"valid": False, "error": "Authentication required."}, status=401)

    api_key = get_active_gemini_key(request)
    if not api_key:
        return JsonResponse({"valid": False, "message": "No API key provided."})

    try:
        import google.generativeai as genai
        genai.configure(api_key=api_key)
        # Try listing models
        available = []
        for m in genai.list_models():
            if "generateContent" in m.supported_generation_methods:
                available.append(m.name)
        return JsonResponse({
            "valid": True,
            "message": f"API Key validated successfully. Found {len(available)} content models.",
            "models": available[:10]
        })
    except Exception as e:
        return JsonResponse({"valid": False, "message": f"Key validation error: {str(e)}"})


# ==============================================================================
# Interactive PDF Document & Table Editor Views
# ==============================================================================

def build_proposal_page_mapping(proposal, sections, total_pages):
    """
    Computes accurate 1-to-1 page-to-content mapping between PDF pages
    and the editor's sections, blocks, metadata, and TOC.
    """
    page_texts = []
    if proposal.pdf_file and os.path.exists(proposal.pdf_file.path):
        try:
            doc = pymupdf.open(proposal.pdf_file.path)
            total_pages = max(total_pages, len(doc))
            page_texts = [doc[i].get_text() for i in range(len(doc))]
            doc.close()
        except Exception:
            page_texts = []

    # Check for Table of Contents on page 2
    has_toc = False
    toc_pages = {}
    if len(page_texts) > 1 and "table of contents" in page_texts[1].lower():
        has_toc = True
        toc_text = page_texts[1]
        matches = re.findall(r'(?:^|\n)\s*(\d{1,2})\s*\n\s*([^\n]+?)\s*\n\s*(\d{1,2})', toc_text)
        for m in matches:
            try:
                sec_num = int(m[0])
                p_num = int(m[2])
                toc_pages[sec_num - 1] = p_num
            except Exception:
                pass

    start_content_page = 3 if has_toc else (2 if total_pages > 1 else 1)

    page_map = {}
    for p in range(1, total_pages + 1):
        page_map[str(p)] = {
            "show_metadata": (p == 1),
            "show_toc": (has_toc and p == 2),
            "sections": []
        }

    sec_start_pages = {}
    for s_idx, sec in enumerate(sections):
        if s_idx in toc_pages:
            sec_start_pages[s_idx] = toc_pages[s_idx]
        else:
            clean_title = re.sub(r'^\s*\d+[\s\.\:\-\)]+\s*', '', sec.get('title', '')).strip().lower()
            found_p = None
            for p in range(start_content_page, total_pages + 1):
                if p <= len(page_texts) and clean_title and clean_title in page_texts[p - 1].lower():
                    found_p = p
                    break
            sec_start_pages[s_idx] = found_p or start_content_page

    for s_idx, sec in enumerate(sections):
        blocks = sec.get('blocks', [])
        s_start = sec_start_pages.get(s_idx, start_content_page)
        next_sec_page = total_pages
        for next_s in range(s_idx + 1, len(sections)):
            if next_s in sec_start_pages and sec_start_pages[next_s] > s_start:
                next_sec_page = sec_start_pages[next_s]
                break

        current_block_page = s_start

        for b_idx, blk in enumerate(blocks):
            b_type = blk.get('type')
            search_terms = []
            if b_type in ('paragraph', 'subheading'):
                txt = (blk.get('text') or '').strip()
                if len(txt) > 20:
                    search_terms.append(txt[:35].lower())
                elif txt:
                    search_terms.append(txt.lower())
            elif b_type == 'callout':
                t = (blk.get('title') or '').strip()
                tx = (blk.get('text') or '').strip()
                if t: search_terms.append(t[:30].lower())
                elif tx: search_terms.append(tx[:30].lower())
            elif b_type == 'table':
                rows = blk.get('rows', [])
                for r in rows[:3]:
                    for c in r:
                        c_str = str(c).strip().lower()
                        if len(c_str) >= 6 and not c_str.isdigit():
                            search_terms.append(c_str[:30])
                            break

            for p in range(current_block_page, next_sec_page + 1):
                if p <= len(page_texts):
                    p_txt = page_texts[p - 1].lower()
                    if any(term in p_txt for term in search_terms):
                        current_block_page = p
                        break

            target_p = str(current_block_page)
            if target_p not in page_map:
                page_map[target_p] = {"show_metadata": False, "show_toc": False, "sections": []}

            sec_entry = next((s for s in page_map[target_p]["sections"] if s["sec_idx"] == s_idx), None)
            if not sec_entry:
                sec_entry = {"sec_idx": s_idx, "block_indices": []}
                page_map[target_p]["sections"].append(sec_entry)
            sec_entry["block_indices"].append(b_idx)

    for p in range(start_content_page, total_pages + 1):
        p_str = str(p)
        if not page_map[p_str]["sections"]:
            active_s = None
            for s_idx in range(len(sections)):
                sp = sec_start_pages.get(s_idx, start_content_page)
                if sp <= p:
                    active_s = s_idx
            if active_s is not None:
                sec_blocks = sections[active_s].get('blocks', [])
                page_map[p_str]["sections"] = [{
                    "sec_idx": active_s,
                    "block_indices": list(range(len(sec_blocks)))
                }]

    return page_map


@login_required
def pdf_editor_view(request, pk=None):
    """
    Interactive PDF Document & Table Editor.
    Provides split-screen studio for editing existing text, headings, descriptions,
    adding/removing table columns & rows, editing cell values, and live PDF preview.
    """
    profile = getattr(request.user, "profile", None) if request.user.is_authenticated else None
    if profile and profile.is_super_admin:
        messages.info(request, "The Super Admin portal is dedicated to company oversight and AI performance telemetry. Proposal workflow is managed by company accounts.")
        return redirect("super_admin_dashboard")

    if pk:
        proposal = get_object_or_404(Proposal, pk=pk)
    else:
        proposal = Proposal.objects.first()
        if not proposal:
            return redirect("proposal_history")
        return redirect("pdf_editor", pk=proposal.pk)

    meta = proposal.metadata_json or {}
    sections = meta.get("sections", [])
    
    # If sections are missing or empty, attempt extraction from the existing PDF
    if not sections and proposal.pdf_file and os.path.exists(proposal.pdf_file.path):
        try:
            with open(proposal.pdf_file.path, "rb") as f:
                extracted = extract_pdf_to_proposal_data(f.read(), os.path.basename(proposal.pdf_file.name))
                if extracted.get("sections"):
                    sections = extracted["sections"]
                    meta["sections"] = sections
                    proposal.metadata_json = make_json_serializable(meta)
                    proposal.save(update_fields=["metadata_json"])
        except Exception as e:
            logger.warning("Could not auto-extract sections for PDF editor: %s", e)

    # Compute statistics
    total_tables = 0
    total_blocks = 0
    for s in sections:
        for b in s.get("blocks", []):
            total_blocks += 1
            if b.get("type") == "table":
                total_tables += 1

    # Total page count for PDF preview carousel
    total_pages = 1
    if proposal.pdf_file and os.path.exists(proposal.pdf_file.path):
        try:
            doc = pymupdf.open(proposal.pdf_file.path)
            total_pages = max(1, len(doc))
            doc.close()
        except Exception:
            total_pages = 1

    has_original = bool(meta.get("original_pdf_saved") or meta.get("original_pdf_path"))
    page_mapping = build_proposal_page_mapping(proposal, sections, total_pages)

    context = {
        "proposal": proposal,
        "sections": sections,
        "sections_json": json.dumps(sections),
        "page_mapping": page_mapping,
        "page_mapping_json": json.dumps(page_mapping),
        "total_tables": total_tables,
        "total_blocks": total_blocks,
        "total_pages": total_pages,
        "page_numbers": list(range(1, total_pages + 1)),
        "themes": list(THEMES.keys()),
        "proposal_formats": list_proposal_formats(),
        "has_original": has_original,
    }
    return render(request, "proposals/pdf_editor.html", context)


@require_POST
def api_pdf_editor_save(request, pk):
    """
    Saves edited PDF content (text, headings, table columns, rows, cell values)
    and recompiles the updated PDF without destroying the original.
    """
    if not request.user.is_authenticated:
        return JsonResponse({"success": False, "error": "Authentication required. Please sign in."}, status=401)
    proposal = get_object_or_404(Proposal, pk=pk)

    try:
        data = json.loads(request.body.decode("utf-8"))
    except Exception as e:
        return JsonResponse({"success": False, "error": f"Invalid JSON payload: {e}"}, status=400)

    meta = dict(proposal.metadata_json or {})

    # 1. Preserve original PDF if not yet backed up
    if not meta.get("original_pdf_saved") and proposal.pdf_file and os.path.exists(proposal.pdf_file.path):
        try:
            orig_dir = os.path.join(settings.MEDIA_ROOT, "proposals", "original_pdf")
            os.makedirs(orig_dir, exist_ok=True)
            safe_name = "".join(c for c in (proposal.proposal_id or "PROP") if c.isalnum() or c in ("-", "_"))
            orig_path = os.path.join(orig_dir, f"{safe_name}_original.pdf")
            with open(proposal.pdf_file.path, "rb") as src, open(orig_path, "wb") as dst:
                dst.write(src.read())
            meta["original_pdf_saved"] = True
            meta["original_pdf_path"] = orig_path
        except Exception as e:
            logger.warning("Could not backup original PDF: %s", e)

    # 2. Update editable fields
    if "title" in data and str(data["title"]).strip():
        proposal.title = str(data["title"]).strip()
        meta["proposal_title"] = proposal.title
    if "client_name" in data and str(data["client_name"]).strip():
        proposal.client_name = str(data["client_name"]).strip()
        meta["client_name"] = proposal.client_name
    if "vendor_name" in data and str(data["vendor_name"]).strip():
        proposal.vendor_name = str(data["vendor_name"]).strip()
        meta["vendor_name"] = proposal.vendor_name
    if "proposal_style" in data:
        proposal.proposal_style = normalize_proposal_format(data["proposal_style"])
        meta["proposal_style"] = proposal.proposal_style
    if "theme_name" in data and str(data["theme_name"]).strip():
        proposal.theme_name = str(data["theme_name"]).strip()
        meta["theme_name"] = proposal.theme_name

    # 3. Update sections (including added table columns, rows, modified cells, text)
    if "sections" in data and isinstance(data["sections"], list):
        meta["sections"] = data["sections"]

    proposal.metadata_json = make_json_serializable(meta)

    # 4. Recompile updated PDF with ReportLab dynamic column widths and styling
    try:
        effective_logo = proposal.logo_path or meta.get("logo_path")
        new_pdf_bytes = generate_pdf_cover(
            meta,
            theme_name=proposal.theme_name,
            proposal_style=proposal.proposal_style,
            logo_path=effective_logo,
        )
        safe_id = "".join(c for c in (proposal.proposal_id or "PROP") if c.isalnum() or c in ("-", "_"))
        filename = f"{safe_id}_updated.pdf"
        proposal.pdf_file.save(filename, ContentFile(new_pdf_bytes), save=False)
        proposal.save()

        # Recalculate total page count
        total_pages = 1
        try:
            doc = pymupdf.open(stream=new_pdf_bytes, filetype="pdf")
            total_pages = max(1, len(doc))
            doc.close()
        except Exception:
            total_pages = 1

        updated_page_mapping = build_proposal_page_mapping(proposal, meta.get("sections", []), total_pages)

        return JsonResponse({
            "success": True,
            "message": "All modifications, added table columns, and cell values saved successfully!",
            "total_pages": total_pages,
            "page_mapping": updated_page_mapping,
            "pdf_url": proposal.pdf_file.url,
            "updated_at": proposal.updated_at.strftime("%H:%M:%S"),
        })
    except Exception as e:
        logger.exception("Error recompiling updated PDF: %s", e)
        return JsonResponse({"success": False, "error": f"Failed to recompile PDF: {str(e)}"}, status=500)


@require_POST
def api_pdf_editor_upload(request):
    """
    Uploads an existing PDF file, archives the original securely, extracts its
    content & tables, and creates an updated proposal workspace for interactive editing.
    """
    if not request.user.is_authenticated:
        return JsonResponse({"success": False, "error": "Authentication required. Please sign in."}, status=401)
    if "pdf_file" not in request.FILES:
        return JsonResponse({"success": False, "error": "No PDF file uploaded."}, status=400)

    uploaded_file = request.FILES["pdf_file"]
    if not uploaded_file.name.lower().endswith(".pdf"):
        return JsonResponse({"success": False, "error": "Only valid PDF files are supported."}, status=400)

    try:
        file_bytes = uploaded_file.read()

        # Archive original PDF securely
        orig_dir = os.path.join(settings.MEDIA_ROOT, "proposals", "original_pdf")
        os.makedirs(orig_dir, exist_ok=True)
        orig_filename = f"orig_{int(datetime.now().timestamp())}_{uploaded_file.name}"
        orig_path = os.path.join(orig_dir, orig_filename)
        with open(orig_path, "wb") as f:
            f.write(file_bytes)

        # Check if the uploaded PDF matches an existing proposal by proposal_id in text
        matched_proposal = None
        try:
            doc = pymupdf.open(stream=file_bytes, filetype="pdf")
            if len(doc) > 0:
                first_text = doc[0].get_text()
                match = re.search(r'PROP-[\w\-]+', first_text)
                if match:
                    matched_id = match.group(0)
                    matched_proposal = Proposal.objects.filter(proposal_id=matched_id).first()
            doc.close()
        except Exception:
            pass

        if matched_proposal:
            # Clone existing proposal into an updated editable version
            new_meta = copy.deepcopy(matched_proposal.metadata_json or {})
            new_meta["original_pdf_saved"] = True
            new_meta["original_pdf_path"] = orig_path
            new_meta["is_edited_copy"] = True
            
            new_proposal = Proposal.objects.create(
                user=request.user if request.user.is_authenticated else None,
                title=f"{matched_proposal.title} (Updated)",
                proposal_id=f"{matched_proposal.proposal_id}-EDITED",
                client_name=matched_proposal.client_name,
                vendor_name=matched_proposal.vendor_name,
                version=f"{matched_proposal.version}.1",
                valid_for=matched_proposal.valid_for,
                status="Draft (Edited)",
                active_scenario=matched_proposal.active_scenario,
                currency=matched_proposal.currency,
                currency_symbol=matched_proposal.currency_symbol,
                theme_name=matched_proposal.theme_name,
                proposal_style=matched_proposal.proposal_style,
                page_size=matched_proposal.page_size,
                metadata_json=make_json_serializable(new_meta),
            )
            # Recompile initial PDF
            new_pdf = generate_pdf_cover(new_meta, theme_name=new_proposal.theme_name, proposal_style=new_proposal.proposal_style)
            new_proposal.pdf_file.save(f"PROP_{new_proposal.id}_updated.pdf", ContentFile(new_pdf), save=True)
        else:
            # Extract content & tables using our pdf_extractor
            extracted = extract_pdf_to_proposal_data(file_bytes, uploaded_file.name)
            extracted["original_pdf_saved"] = True
            extracted["original_pdf_path"] = orig_path

            new_proposal = Proposal.objects.create(
                user=request.user if request.user.is_authenticated else None,
                title=extracted.get("proposal_title") or f"Uploaded Document ({uploaded_file.name})",
                proposal_id=f"PROP-UP-{int(datetime.now().timestamp()) % 100000}",
                client_name=extracted.get("client_name") or "Extracted Client",
                vendor_name=extracted.get("vendor_name") or "Proposing Vendor",
                version="1.0 - Edited",
                valid_for="30 Days",
                status="Draft (Edited)",
                theme_name=extracted.get("theme_name", "Voltra Classic"),
                proposal_style=extracted.get("proposal_style", "simple_clean"),
                metadata_json=make_json_serializable(extracted),
            )
            new_pdf = generate_pdf_cover(extracted, theme_name=new_proposal.theme_name, proposal_style=new_proposal.proposal_style)
            new_proposal.pdf_file.save(f"PROP_{new_proposal.id}_updated.pdf", ContentFile(new_pdf), save=True)

        return JsonResponse({
            "success": True,
            "message": "PDF uploaded and parsed successfully!",
            "proposal_id": new_proposal.id,
            "redirect_url": f"/proposals/{new_proposal.id}/editor/",
        })
    except Exception as e:
        logger.exception("Error uploading and parsing PDF: %s", e)
        return JsonResponse({"success": False, "error": f"Failed to parse uploaded PDF: {str(e)}"}, status=500)


# ==============================================================================
# Document Version Management & Requirement Comparison System Views
# ==============================================================================

def parse_raw_text_into_requirements(raw_text: str, default_prefix: str = "REQ") -> List[Dict[str, Any]]:
    """
    Intelligently parses unstructured requirement text or document lines
    into normalized requirement dictionaries with IDs, titles, categories, and complexities.
    """
    reqs = []
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]

    req_pattern = re.compile(r"^(?:\[?(?:REQ|BRD|FR)-?(\d+)\]?[:\.\-\s]+)(.*)", re.IGNORECASE)
    bullet_pattern = re.compile(r"^(?:[\*\-\•\+]|\d+[\.\)])\s*(.*)")

    current_id = None
    current_title = ""
    current_text = []

    for line in lines:
        m_req = req_pattern.match(line)
        if m_req:
            if current_text:
                num = len(reqs) + 1
                req_id = current_id or f"{default_prefix}-{num:02d}"
                full_desc = " ".join(current_text)
                reqs.append({
                    "id": req_id,
                    "title": current_title or full_desc[:70],
                    "text": full_desc,
                    "category": "Core Functional Scope",
                    "priority": "High" if any(w in full_desc.lower() for w in ["urgent", "must", "critical"]) else "Medium",
                    "complexity": "High" if any(w in full_desc.lower() for w in ["ai", "iot", "biometric", "real-time", "gateway", "security", "continuous"]) else "Medium",
                })
                current_text = []

            current_id = f"{default_prefix}-{int(m_req.group(1)):02d}"
            content = m_req.group(2).strip()
            current_title = content[:70]
            current_text = [content] if content else []
            continue

        m_bullet = bullet_pattern.match(line)
        if m_bullet:
            content = m_bullet.group(1).strip()
            if len(content) > 15:
                if current_text and not current_id:
                    num = len(reqs) + 1
                    full_desc = " ".join(current_text)
                    reqs.append({
                        "id": f"{default_prefix}-{num:02d}",
                        "title": current_title or full_desc[:70],
                        "text": full_desc,
                        "category": "Core Functional Scope",
                        "priority": "Medium",
                        "complexity": "Medium",
                    })
                    current_text = []
                num = len(reqs) + 1
                current_id = f"{default_prefix}-{num:02d}"
                current_title = content[:70]
                current_text = [content]
                continue

        if current_text:
            current_text.append(line)
        elif len(line) > 20:
            num = len(reqs) + 1
            current_id = f"{default_prefix}-{num:02d}"
            current_title = line[:70]
            current_text = [line]

    if current_text:
        num = len(reqs) + 1
        req_id = current_id or f"{default_prefix}-{num:02d}"
        full_desc = " ".join(current_text)
        reqs.append({
            "id": req_id,
            "title": current_title or full_desc[:70],
            "text": full_desc,
            "category": "Core Functional Scope",
            "priority": "High" if any(w in full_desc.lower() for w in ["urgent", "must", "critical"]) else "Medium",
            "complexity": "High" if any(w in full_desc.lower() for w in ["ai", "iot", "biometric", "real-time", "gateway", "security", "continuous"]) else "Medium",
        })

    return reqs


@login_required
def projects_list_view(request):
    """
    Renders project directory showing version count, active version badge,
    latest requirements count, version pipeline breadcrumbs, and quick version comparison links.
    """
    profile = getattr(request.user, "profile", None) if request.user.is_authenticated else None
    if profile and profile.is_super_admin:
        messages.info(request, "The Super Admin portal is dedicated to company oversight and AI performance telemetry. Proposal workflow is managed by company accounts.")
        return redirect("super_admin_dashboard")

    search_query = request.GET.get("q", "").strip()
    client_filter = request.GET.get("client", "").strip()
    profile = getattr(request.user, "profile", None) if request.user.is_authenticated else None
    if request.user.is_staff or (profile and profile.is_super_admin):
        projects_qs = Project.objects.all()
    elif profile and profile.company:
        projects_qs = Project.objects.filter(models.Q(company=profile.company) | models.Q(user=request.user))
    else:
        projects_qs = Project.objects.filter(models.Q(user=request.user) | models.Q(user__isnull=True))
    projects_qs = projects_qs.prefetch_related("versions", "proposals", "comparisons").order_by("-updated_at")

    if search_query:
        projects_qs = projects_qs.filter(
            models.Q(name__icontains=search_query) |
            models.Q(client_name__icontains=search_query) |
            models.Q(description__icontains=search_query)
        )
    if client_filter:
        projects_qs = projects_qs.filter(client_name__icontains=client_filter)

    # Compute stats for each project
    project_items = []
    total_active_reqs = 0
    all_clients = set()

    for p in projects_qs:
        versions_desc = list(p.versions.order_by("-version_number"))
        versions_asc = list(reversed(versions_desc))
        latest_v = versions_desc[0] if versions_desc else None
        active_v = next((v for v in versions_desc if v.is_current), latest_v)
        req_count = len(active_v.extracted_requirements) if active_v and active_v.extracted_requirements else 0
        total_active_reqs += req_count
        if p.client_name:
            all_clients.add(p.client_name)

        latest_comp = p.comparisons.order_by("-created_at").first()

        project_items.append({
            "project": p,
            "latest_version": latest_v,
            "active_version": active_v,
            "versions_count": len(versions_desc),
            "versions_asc": versions_asc,
            "requirements_count": req_count,
            "has_multiple_versions": len(versions_desc) >= 2,
            "latest_comparison": latest_comp,
        })

    context = {
        "projects": project_items,
        "raw_projects": Project.objects.all().order_by("-updated_at"),
        "search_query": search_query,
        "client_filter": client_filter,
        "all_clients": sorted(list(all_clients)),
        "total_projects": len(project_items),
        "total_versions": DocumentVersion.objects.count(),
        "total_comparisons": RequirementComparison.objects.count(),
        "total_active_reqs": total_active_reqs,
    }
    return render(request, "proposals/projects_list.html", context)


@login_required
def project_detail_view(request, pk):
    """
    Chronological project version history timeline.
    Shows version cards, uploaded document details, upload timestamp,
    change summaries, delta metrics, and download/compare actions.
    """
    project = get_object_or_404(Project, pk=pk)
    versions_qs = project.versions.order_by("-version_number")
    versions_list = list(versions_qs)

    # Calculate delta metrics compared to previous version
    version_cards = []
    for i, v in enumerate(versions_list):
        prev_v = versions_list[i + 1] if i + 1 < len(versions_list) else None
        delta_info = None

        if prev_v and v.extracted_requirements and prev_v.extracted_requirements:
            comp = RequirementComparison.objects.filter(
                project=project,
                source_version=prev_v,
                target_version=v
            ).first()
            if comp and comp.comparison_data:
                delta_info = comp.comparison_data.get("counts", {})
            else:
                comp_data = compare_requirement_versions(prev_v.extracted_requirements, v.extracted_requirements)
                delta_info = comp_data.get("counts", {})

        req_list = [normalize_req(r, idx + 1) for idx, r in enumerate(v.extracted_requirements)] if v.extracted_requirements else []

        version_cards.append({
            "version": v,
            "previous_version": prev_v,
            "delta_info": delta_info,
            "requirements_count": len(req_list),
            "requirements": req_list[:12],  # Sample preview
            "has_more_reqs": len(req_list) > 12,
        })

    comparisons = project.comparisons.order_by("-created_at")

    context = {
        "project": project,
        "version_cards": version_cards,
        "comparisons": comparisons,
        "has_multiple_versions": len(versions_list) >= 2,
        "latest_version": versions_list[0] if versions_list else None,
    }
    return render(request, "proposals/project_versions.html", context)


@login_required
@require_POST
@login_required
def upload_project_version_view(request, pk):
    """
    Upload an updated requirement document for an existing project.
    Automatically assigns Version N+1, preserves historical documents,
    extracts requirements, triggers auto-comparison against the previous version,
    and analyzes technical & cost impact.
    """
    project = get_object_or_404(Project, pk=pk)
    api_key = get_active_gemini_key(request)

    # 1. Document Extraction
    doc_text = ""
    req_file = request.FILES.get("requirements_file")
    original_filename = ""
    
    if req_file:
        original_filename = req_file.name
        file_bytes = req_file.read()
        doc_text = extract_text_from_file(file_bytes, req_file.name)
    else:
        doc_text = request.POST.get("requirements_text", "").strip()
        original_filename = f"Requirements_Update_{datetime.now().strftime('%Y%m%d_%H%M')}.txt"

    if not doc_text:
        return JsonResponse({"success": False, "error": "Please upload a requirement document or enter text."}, status=400)

    change_notes = request.POST.get("change_summary", "").strip() or "Updated requirement document submitted by client."

    # 2. Increment Version Number (V1 -> V2 -> V3...)
    existing_versions = project.versions.order_by("-version_number")
    prev_version = existing_versions.first()
    new_version_num = (prev_version.version_number + 1) if prev_version else 1
    new_version_label = f"V{new_version_num}"

    # 3. Extract & Decompose Requirements
    extracted_reqs = parse_raw_text_into_requirements(doc_text)

    # 4. De-activate prior current versions and create new DocumentVersion
    project.versions.filter(is_current=True).update(is_current=False)

    doc_version = DocumentVersion.objects.create(
        project=project,
        version_number=new_version_num,
        version_label=new_version_label,
        original_filename=original_filename,
        document_text=doc_text,
        extracted_requirements=extracted_reqs,
        change_summary=change_notes,
        is_current=True,
        created_by=request.user if request.user.is_authenticated else None,
    )

    if req_file:
        try:
            req_file.seek(0)
            doc_version.original_file.save(original_filename, req_file, save=True)
        except Exception as e:
            logger.warning("Could not persist file to storage: %s", e)

    # 5. Automatically compare with immediate previous version
    if prev_version and prev_version.extracted_requirements:
        try:
            comp_data = compare_requirement_versions(
                prev_version.extracted_requirements,
                doc_version.extracted_requirements,
            )
            ai_impact = generate_ai_impact_analysis(
                comp_data,
                project_name=project.name,
                source_label=prev_version.version_label,
                target_label=doc_version.version_label,
                api_key=api_key,
            )
            comp_record, _ = RequirementComparison.objects.get_or_create(
                project=project,
                source_version=prev_version,
                target_version=doc_version,
                defaults={
                    "comparison_data": comp_data,
                    "ai_impact_analysis": ai_impact,
                }
            )
            pdf_bytes = build_comparison_pdf_bytes(
                project_name=project.name,
                client_name=project.client_name,
                vendor_name=project.vendor_name,
                source_label=prev_version.version_label,
                target_label=doc_version.version_label,
                source_filename=prev_version.original_filename,
                target_filename=doc_version.original_filename,
                comparison_data=comp_data,
                ai_impact=ai_impact,
            )
            comp_record.pdf_report.save(
                f"comparison_{project.id}_{prev_version.version_label}_vs_{doc_version.version_label}.pdf",
                ContentFile(pdf_bytes),
                save=True
            )
        except Exception as comp_err:
            logger.exception("Error running auto-comparison on upload: %s", comp_err)

    project.save(update_fields=["updated_at"])

    # Redirect to comparison dashboard between previous and new version
    target_redirect = f"/projects/{project.id}/compare/?source={prev_version.version_number if prev_version else 1}&target={new_version_num}"
    
    if request.headers.get("x-requested-with") == "XMLHttpRequest" or "application/json" in request.headers.get("accept", ""):
        return JsonResponse({
            "success": True,
            "message": f"Successfully created Version {new_version_label} for {project.name}!",
            "version_number": new_version_num,
            "version_label": new_version_label,
            "redirect_url": target_redirect,
        })
    else:
        messages.success(request, f"Successfully uploaded and analyzed {new_version_label} for {project.name}.")
        return redirect(target_redirect)


@login_required
def version_comparison_view(request, pk):
    """
    Interactive Version Comparison Dashboard.
    - Version selection dropdowns (e.g. V1 vs V2, V2 vs V3).
    - Summary KPI cards: Total compared, Added, Modified, Removed, Unchanged, Scope Change %.
    - Visual indicators: Green (Added), Blue (Modified), Red (Removed), Grey (Unchanged).
    - Detailed requirement comparison table.
    - AI-Powered Change Impact Analysis panel.
    - Download Comparison Report button.
    """
    project = get_object_or_404(Project, pk=pk)
    versions_list = list(project.versions.order_by("version_number"))

    if not versions_list:
        messages.warning(request, "This project has no requirement versions.")
        return redirect("project_detail", pk=project.id)

    # Determine source and target versions from GET parameters
    source_v_num = request.GET.get("source")
    target_v_num = request.GET.get("target")

    source_version = None
    target_version = None

    if source_v_num and target_v_num:
        source_version = next((v for v in versions_list if str(v.version_number) == str(source_v_num)), None)
        target_version = next((v for v in versions_list if str(v.version_number) == str(target_v_num)), None)

    # Default to comparing the latest two versions if available
    if not source_version or not target_version:
        if len(versions_list) >= 2:
            source_version = versions_list[-2]
            target_version = versions_list[-1]
        else:
            source_version = versions_list[0]
            target_version = versions_list[0]

    # If comparing identical version or single version project
    is_same_version = (source_version.id == target_version.id)

    # Fetch existing comparison record or compute on the fly
    comp_record = RequirementComparison.objects.filter(
        project=project,
        source_version=source_version,
        target_version=target_version
    ).first()

    if comp_record and comp_record.comparison_data and comp_record.ai_impact_analysis:
        comparison_data = comp_record.comparison_data
        ai_impact = comp_record.ai_impact_analysis
    else:
        comparison_data = compare_requirement_versions(
            source_version.extracted_requirements,
            target_version.extracted_requirements,
        )
        ai_impact = generate_ai_impact_analysis(
            comparison_data,
            project_name=project.name,
            source_label=source_version.version_label,
            target_label=target_version.version_label,
        )
        if not is_same_version:
            comp_record, _ = RequirementComparison.objects.get_or_create(
                project=project,
                source_version=source_version,
                target_version=target_version,
                defaults={
                    "comparison_data": comparison_data,
                    "ai_impact_analysis": ai_impact,
                }
            )

    target_reqs_normalized = [normalize_req(r, i + 1) for i, r in enumerate(target_version.extracted_requirements)] if target_version.extracted_requirements else []

    context = {
        "project": project,
        "versions": versions_list,
        "source_version": source_version,
        "target_version": target_version,
        "target_reqs": target_reqs_normalized,
        "is_same_version": is_same_version,
        "comparison_data": comparison_data,
        "counts": comparison_data.get("counts", {}),
        "added": comparison_data.get("added", []),
        "modified": comparison_data.get("modified", []),
        "removed": comparison_data.get("removed", []),
        "unchanged": comparison_data.get("unchanged", []),
        "all_items": comparison_data.get("all_items", []),
        "scope_changes": comparison_data.get("scope_changes", []),
        "technical_changes": comparison_data.get("technical_changes", []),
        "timeline_changes": comparison_data.get("timeline_changes", {}),
        "cost_impact": comparison_data.get("cost_impact", {}),
        "ai_impact": ai_impact,
        "comp_record": comp_record,
    }
    return render(request, "proposals/version_comparison.html", context)


@login_required
def download_comparison_pdf_view(request, pk):
    """
    Generates and downloads the professional PDF Comparison Report.
    """
    project = get_object_or_404(Project, pk=pk)
    source_v_num = request.GET.get("source")
    target_v_num = request.GET.get("target")

    versions_list = list(project.versions.order_by("version_number"))
    if not versions_list:
        raise Http404("No versions found for this project.")

    source_version = next((v for v in versions_list if str(v.version_number) == str(source_v_num)), None)
    target_version = next((v for v in versions_list if str(v.version_number) == str(target_v_num)), None)

    if not source_version or not target_version:
        if len(versions_list) >= 2:
            source_version = versions_list[-2]
            target_version = versions_list[-1]
        else:
            source_version = versions_list[0]
            target_version = versions_list[0]

    comp_record = RequirementComparison.objects.filter(
        project=project,
        source_version=source_version,
        target_version=target_version
    ).first()

    if comp_record and comp_record.pdf_report and comp_record.pdf_report.storage.exists(comp_record.pdf_report.name):
        try:
            pdf_bytes = comp_record.pdf_report.read()
        except Exception:
            pdf_bytes = None
    else:
        pdf_bytes = None

    if not pdf_bytes:
        comp_data = compare_requirement_versions(
            source_version.extracted_requirements,
            target_version.extracted_requirements
        )
        ai_impact = generate_ai_impact_analysis(
            comp_data,
            project_name=project.name,
            source_label=source_version.version_label,
            target_label=target_version.version_label
        )
        pdf_bytes = build_comparison_pdf_bytes(
            project_name=project.name,
            client_name=project.client_name,
            vendor_name=project.vendor_name,
            source_label=source_version.version_label,
            target_label=target_version.version_label,
            source_filename=source_version.original_filename,
            target_filename=target_version.original_filename,
            comparison_data=comp_data,
            ai_impact=ai_impact,
        )
        if comp_record:
            comp_record.pdf_report.save(
                f"comparison_{project.id}_{source_version.version_label}_vs_{target_version.version_label}.pdf",
                ContentFile(pdf_bytes),
                save=True
            )

    filename = f"{project.name.replace(' ', '_')}_Comparison_{source_version.version_label}_vs_{target_version.version_label}.pdf"
    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


@login_required
@require_POST
def api_update_mapping_view(request, pk):
    """
    AJAX endpoint allowing manual correction of AI requirement mappings.
    Recalculates comparison metrics, AI impact analysis, and refreshes the report.
    """
    if not request.user.is_authenticated:
        return JsonResponse({"success": False, "error": "Authentication required. Please sign in."}, status=401)
    project = get_object_or_404(Project, pk=pk)
    try:
        data = json.loads(request.body.decode("utf-8")) if request.body else request.POST
        source_v_id = data.get("source_version_id")
        target_v_id = data.get("target_version_id")
        source_req_id = data.get("source_req_id")
        target_req_id = data.get("target_req_id")

        source_v = get_object_or_404(DocumentVersion, pk=source_v_id, project=project)
        target_v = get_object_or_404(DocumentVersion, pk=target_v_id, project=project)

        comp = RequirementComparison.objects.filter(
            project=project,
            source_version=source_v,
            target_version=target_v
        ).first()

        existing_mappings = {}
        if comp and comp.comparison_data:
            existing_mappings = comp.comparison_data.get("manual_mappings", {})

        if source_req_id and target_req_id:
            existing_mappings[source_req_id] = target_req_id

        # Recalculate comparison
        new_comp_data = compare_requirement_versions(
            source_v.extracted_requirements,
            target_v.extracted_requirements,
            manual_mappings=existing_mappings,
        )
        new_comp_data["manual_mappings"] = existing_mappings

        new_ai_impact = generate_ai_impact_analysis(
            new_comp_data,
            project_name=project.name,
            source_label=source_v.version_label,
            target_label=target_v.version_label,
        )

        if not comp:
            comp = RequirementComparison(
                project=project,
                source_version=source_v,
                target_version=target_v
            )

        comp.comparison_data = new_comp_data
        comp.ai_impact_analysis = new_ai_impact
        comp.save()

        # Regenerate PDF report
        new_pdf = build_comparison_pdf_bytes(
            project_name=project.name,
            client_name=project.client_name,
            vendor_name=project.vendor_name,
            source_label=source_v.version_label,
            target_label=target_v.version_label,
            source_filename=source_v.original_filename,
            target_filename=target_v.original_filename,
            comparison_data=new_comp_data,
            ai_impact=new_ai_impact,
        )
        comp.pdf_report.save(
            f"comparison_{project.id}_{source_v.version_label}_vs_{target_v.version_label}.pdf",
            ContentFile(new_pdf),
            save=True
        )

        return JsonResponse({
            "success": True,
            "message": "Requirement mapping updated and comparison recalculated successfully!",
            "counts": new_comp_data.get("counts", {}),
            "cost_impact": new_comp_data.get("cost_impact", {}),
        })

    except Exception as e:
        logger.exception("Error updating requirement mapping: %s", e)
        return JsonResponse({"success": False, "error": str(e)}, status=500)


@login_required
def download_version_file_view(request, version_id):
    """
    Downloads original uploaded requirement document for a given version.
    """
    ver = get_object_or_404(DocumentVersion, pk=version_id)
    if ver.original_file and ver.original_file.storage.exists(ver.original_file.name):
        return HttpResponse(ver.original_file.read(), content_type="application/octet-stream")
    elif ver.document_text:
        resp = HttpResponse(ver.document_text, content_type="text/plain; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="{ver.original_filename or f"requirements_{ver.version_label}.txt"}"'
        return resp
    else:
        raise Http404("Document file not available.")


@login_required
@require_POST
@login_required
def set_active_version_view(request, version_id):
    """
    Sets a specific requirement version as the active version for the project.
    """
    ver = get_object_or_404(DocumentVersion, pk=version_id)
    proj = ver.project
    proj.versions.filter(is_current=True).update(is_current=False)
    ver.is_current = True
    ver.save(update_fields=["is_current"])
    messages.success(request, f"Version {ver.version_label} is now the active requirement version for {proj.name}.")
    return redirect("project_detail", pk=proj.id)


