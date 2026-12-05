from decimal import Decimal
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.db.models import Count, Avg, Sum, Q
from django.views.decorators.http import require_POST
from django.contrib.auth.models import User
from .models import Company, AIPerformanceLog, Proposal, Project, UserProfile
from .permissions import super_admin_required


@super_admin_required
def super_admin_dashboard_view(request):
    """
    SaaS Super Admin Central Portal:
    Provides holistic oversight of all enterprise companies/tenants and real-time AI serving performance.
    """
    companies = Company.objects.annotate(
        members_count=Count("members", distinct=True),
        proposals_count=Count("proposals", distinct=True)
    ).order_by("-created_at")

    total_companies = companies.count()
    active_companies = companies.filter(status=Company.STATUS_ACTIVE).count()
    trial_companies = companies.filter(status=Company.STATUS_TRIAL).count()
    suspended_companies = companies.filter(status=Company.STATUS_SUSPENDED).count()
    
    total_seats = UserProfile.objects.filter(company__isnull=False).count()
    total_proposals = Proposal.objects.count()
    total_quota_allocated = companies.aggregate(tot=Sum("monthly_ai_quota"))["tot"] or 0
    total_quota_used = companies.aggregate(tot=Sum("used_quota"))["tot"] or 0

    # AI Telemetry Aggregations
    ai_logs = AIPerformanceLog.objects.all()
    total_inferences = ai_logs.count()
    successful_inferences = ai_logs.filter(status=AIPerformanceLog.STATUS_SUCCESS).count()
    failed_inferences = ai_logs.filter(status=AIPerformanceLog.STATUS_ERROR).count()
    success_rate = round((successful_inferences / total_inferences * 100), 1) if total_inferences > 0 else 100.0

    avg_latency = ai_logs.filter(status=AIPerformanceLog.STATUS_SUCCESS).aggregate(avg=Avg("latency_seconds"))["avg"] or 0.0
    total_tokens = ai_logs.aggregate(tot=Sum("total_tokens"))["tot"] or 0
    total_cost = ai_logs.aggregate(tot=Sum("estimated_cost_usd"))["tot"] or Decimal("0.00")

    # Model Breakdown
    models_breakdown = []
    distinct_models = ai_logs.values_list("model_name", flat=True).distinct()
    for m in distinct_models:
        m_logs = ai_logs.filter(model_name=m)
        m_total = m_logs.count()
        m_succ = m_logs.filter(status=AIPerformanceLog.STATUS_SUCCESS).count()
        m_avg_lat = m_logs.filter(status=AIPerformanceLog.STATUS_SUCCESS).aggregate(avg=Avg("latency_seconds"))["avg"] or 0.0
        m_tokens = m_logs.aggregate(tot=Sum("total_tokens"))["tot"] or 0
        models_breakdown.append({
            "model_name": m,
            "total_calls": m_total,
            "success_rate": round((m_succ / m_total * 100), 1) if m_total > 0 else 100.0,
            "avg_latency": round(m_avg_lat, 2),
            "tokens": m_tokens,
        })

    # Recent Inferences Log (10 latest)
    recent_logs = ai_logs.select_related("company", "user", "proposal").order_by("-created_at")[:10]

    context = {
        "companies": companies[:6],
        "total_companies": total_companies,
        "active_companies": active_companies,
        "trial_companies": trial_companies,
        "suspended_companies": suspended_companies,
        "total_seats": total_seats,
        "total_proposals": total_proposals,
        "total_quota_allocated": total_quota_allocated,
        "total_quota_used": total_quota_used,
        "total_inferences": total_inferences,
        "success_rate": success_rate,
        "avg_latency": round(avg_latency, 2),
        "total_tokens": total_tokens,
        "total_cost": total_cost,
        "models_breakdown": models_breakdown,
        "recent_logs": recent_logs,
    }
    return render(request, "super_admin/dashboard.html", context)


@super_admin_required
def super_admin_companies_view(request):
    """
    SaaS Super Admin: List, search, filter, and oversee all registered companies.
    """
    query = request.GET.get("q", "").strip()
    status_filter = request.GET.get("status", "").strip()
    plan_filter = request.GET.get("plan", "").strip()

    companies = Company.objects.annotate(
        members_count=Count("members", distinct=True),
        proposals_count=Count("proposals", distinct=True)
    )

    if query:
        companies = companies.filter(
            Q(name__icontains=query) |
            Q(contact_email__icontains=query) |
            Q(slug__icontains=query)
        )
    if status_filter:
        companies = companies.filter(status=status_filter)
    if plan_filter:
        companies = companies.filter(plan=plan_filter)

    companies = companies.order_by("-created_at")

    context = {
        "companies": companies,
        "query": query,
        "status_filter": status_filter,
        "plan_filter": plan_filter,
        "total_count": companies.count(),
        "plans": [Company.PLAN_STARTER, Company.PLAN_GROWTH, Company.PLAN_ENTERPRISE],
        "statuses": [Company.STATUS_ACTIVE, Company.STATUS_TRIAL, Company.STATUS_SUSPENDED],
    }
    return render(request, "super_admin/companies.html", context)


@super_admin_required
def super_admin_company_detail_view(request, pk):
    """
    SaaS Super Admin: Drill down into a specific company, its members, quota, and AI usage.
    """
    company = get_object_or_404(Company, pk=pk)

    if request.method == "POST":
        action = request.POST.get("action", "")
        if action == "update_company":
            company.name = request.POST.get("name", company.name).strip()
            company.plan = request.POST.get("plan", company.plan)
            company.status = request.POST.get("status", company.status)
            company.contact_email = request.POST.get("contact_email", company.contact_email).strip()
            
            try:
                company.monthly_ai_quota = int(request.POST.get("monthly_ai_quota", company.monthly_ai_quota))
                company.max_seats = int(request.POST.get("max_seats", company.max_seats))
            except ValueError:
                pass
            
            company.notes = request.POST.get("notes", company.notes).strip()
            company.save()
            messages.success(request, f"Company '{company.name}' settings updated successfully.")
            return redirect("super_admin_company_detail", pk=company.pk)

    members = company.members.select_related("user").order_by("role", "user__username")
    proposals = company.proposals.select_related("user").order_by("-created_at")[:15]
    ai_logs = company.ai_logs.select_related("user").order_by("-created_at")[:20]

    # Company specific telemetry
    total_company_inferences = company.ai_logs.count()
    successful_inferences = company.ai_logs.filter(status=AIPerformanceLog.STATUS_SUCCESS).count()
    company_success_rate = round((successful_inferences / total_company_inferences * 100), 1) if total_company_inferences > 0 else 100.0
    company_avg_latency = company.ai_logs.filter(status=AIPerformanceLog.STATUS_SUCCESS).aggregate(avg=Avg("latency_seconds"))["avg"] or 0.0

    context = {
        "company": company,
        "members": members,
        "proposals": proposals,
        "ai_logs": ai_logs,
        "total_inferences": total_company_inferences,
        "success_rate": company_success_rate,
        "avg_latency": round(company_avg_latency, 2),
        "plans": [Company.PLAN_STARTER, Company.PLAN_GROWTH, Company.PLAN_ENTERPRISE],
        "statuses": [Company.STATUS_ACTIVE, Company.STATUS_TRIAL, Company.STATUS_SUSPENDED],
    }
    return render(request, "super_admin/company_detail.html", context)


@super_admin_required
def super_admin_company_create_view(request):
    """
    SaaS Super Admin: Register a new enterprise company / tenant.
    """
    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        contact_email = request.POST.get("contact_email", "").strip()
        plan = request.POST.get("plan", Company.PLAN_ENTERPRISE)
        monthly_quota = request.POST.get("monthly_ai_quota", "500")
        max_seats = request.POST.get("max_seats", "25")
        status = request.POST.get("status", Company.STATUS_ACTIVE)
        notes = request.POST.get("notes", "").strip()

        if not name:
            messages.error(request, "Company name cannot be blank.")
            return redirect("super_admin_companies")

        if Company.objects.filter(name__iexact=name).exists():
            messages.error(request, f"A company with the name '{name}' already exists.")
            return redirect("super_admin_companies")

        try:
            monthly_quota = int(monthly_quota)
            max_seats = int(max_seats)
        except ValueError:
            monthly_quota = 500
            max_seats = 25

        company = Company.objects.create(
            name=name,
            contact_email=contact_email,
            plan=plan,
            monthly_ai_quota=monthly_quota,
            max_seats=max_seats,
            status=status,
            notes=notes,
        )
        messages.success(request, f"New enterprise company '{company.name}' successfully onboarded.")
        return redirect("super_admin_company_detail", pk=company.pk)

    return redirect("super_admin_companies")


@super_admin_required
@require_POST
def super_admin_company_toggle_status_view(request, pk):
    """
    SaaS Super Admin: Instantly toggle company status between Active and Suspended.
    """
    company = get_object_or_404(Company, pk=pk)
    if company.status == Company.STATUS_ACTIVE:
        company.status = Company.STATUS_SUSPENDED
        messages.warning(request, f"Company '{company.name}' has been SUSPENDED. Members cannot run AI generations.")
    else:
        company.status = Company.STATUS_ACTIVE
        messages.success(request, f"Company '{company.name}' has been ACTIVATED.")
    company.save()
    return redirect(request.META.get("HTTP_REFERER", "super_admin_companies"))


@super_admin_required
def super_admin_ai_performance_view(request):
    """
    SaaS Super Admin AI Performance & Telemetry Control Center:
    Dedicated real-time performance analytics for AI inference speed, success rates, model comparison, and token expenditure.
    """
    model_filter = request.GET.get("model", "").strip()
    status_filter = request.GET.get("status", "").strip()
    operation_filter = request.GET.get("operation", "").strip()
    company_filter = request.GET.get("company", "").strip()

    logs = AIPerformanceLog.objects.select_related("company", "user", "proposal")

    if model_filter:
        logs = logs.filter(model_name=model_filter)
    if status_filter:
        logs = logs.filter(status=status_filter)
    if operation_filter:
        logs = logs.filter(operation=operation_filter)
    if company_filter:
        logs = logs.filter(company_id=company_filter)

    total_logs = logs.count()
    successful = logs.filter(status=AIPerformanceLog.STATUS_SUCCESS).count()
    errors = logs.filter(status=AIPerformanceLog.STATUS_ERROR).count()
    success_rate = round((successful / total_logs * 100), 1) if total_logs > 0 else 100.0
    error_rate = round((errors / total_logs * 100), 1) if total_logs > 0 else 0.0

    avg_latency = logs.filter(status=AIPerformanceLog.STATUS_SUCCESS).aggregate(avg=Avg("latency_seconds"))["avg"] or 0.0
    total_tokens = logs.aggregate(tot=Sum("total_tokens"))["tot"] or 0
    total_cost = logs.aggregate(tot=Sum("estimated_cost_usd"))["tot"] or Decimal("0.00")

    # Latency Bands
    fast_count = logs.filter(status=AIPerformanceLog.STATUS_SUCCESS, latency_seconds__lt=2.0).count()
    moderate_count = logs.filter(status=AIPerformanceLog.STATUS_SUCCESS, latency_seconds__gte=2.0, latency_seconds__lte=5.0).count()
    slow_count = logs.filter(status=AIPerformanceLog.STATUS_SUCCESS, latency_seconds__gt=5.0).count()

    # Model Breakdown
    models_breakdown = []
    all_models = AIPerformanceLog.objects.values_list("model_name", flat=True).distinct()
    for m in all_models:
        m_set = AIPerformanceLog.objects.filter(model_name=m)
        m_tot = m_set.count()
        m_succ = m_set.filter(status=AIPerformanceLog.STATUS_SUCCESS).count()
        m_avg = m_set.filter(status=AIPerformanceLog.STATUS_SUCCESS).aggregate(avg=Avg("latency_seconds"))["avg"] or 0.0
        m_tok = m_set.aggregate(tot=Sum("total_tokens"))["tot"] or 0
        m_cst = m_set.aggregate(tot=Sum("estimated_cost_usd"))["tot"] or Decimal("0.00")
        models_breakdown.append({
            "model_name": m,
            "total_calls": m_tot,
            "success_rate": round((m_succ / m_tot * 100), 1) if m_tot > 0 else 100.0,
            "avg_latency": round(m_avg, 2),
            "tokens": m_tok,
            "cost": m_cst,
        })

    # Operations Breakdown
    operations_breakdown = []
    all_ops = AIPerformanceLog.objects.values_list("operation", flat=True).distinct()
    for op in all_ops:
        op_set = AIPerformanceLog.objects.filter(operation=op)
        op_tot = op_set.count()
        op_avg = op_set.filter(status=AIPerformanceLog.STATUS_SUCCESS).aggregate(avg=Avg("latency_seconds"))["avg"] or 0.0
        operations_breakdown.append({
            "operation": op,
            "total_calls": op_tot,
            "avg_latency": round(op_avg, 2),
        })

    recent_inferences = logs.order_by("-created_at")[:60]
    companies_list = Company.objects.all().order_by("name")

    context = {
        "recent_inferences": recent_inferences,
        "total_logs": total_logs,
        "success_rate": success_rate,
        "error_rate": error_rate,
        "avg_latency": round(avg_latency, 2),
        "total_tokens": total_tokens,
        "total_cost": total_cost,
        "fast_count": fast_count,
        "moderate_count": moderate_count,
        "slow_count": slow_count,
        "models_breakdown": models_breakdown,
        "operations_breakdown": operations_breakdown,
        "companies_list": companies_list,
        "model_filter": model_filter,
        "status_filter": status_filter,
        "operation_filter": operation_filter,
        "company_filter": company_filter,
        "available_models": list(all_models),
        "available_operations": list(all_ops),
    }
    return render(request, "super_admin/ai_performance.html", context)

