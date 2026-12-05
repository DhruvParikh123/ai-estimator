from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.models import User
from django.views.decorators.http import require_POST
from .models import Company, UserProfile, Proposal
from .permissions import company_admin_required, is_super_admin


@company_admin_required
def company_team_view(request):
    """
    Organization Admin Portal:
    Allows Company Administrators to manage organization members, assign roles, and view proposal contributions.
    """
    user_profile = getattr(request.user, "profile", None)
    company = user_profile.company if user_profile else None

    # If super admin doesn't have a company assigned or wants to switch:
    if not company and is_super_admin(request.user):
        company = Company.objects.first()

    if not company:
        messages.warning(request, "Your account is not linked to an enterprise company organization.")
        return redirect("dashboard")

    if request.method == "POST":
        action = request.POST.get("action", "")
        
        if action == "add_member":
            username_or_email = request.POST.get("identifier", "").strip()
            role = request.POST.get("role", UserProfile.ROLE_ESTIMATOR)
            user_title = request.POST.get("title", "Solutions Architect").strip()

            target_user = User.objects.filter(username__iexact=username_or_email).first() or \
                          User.objects.filter(email__iexact=username_or_email).first()

            if not target_user:
                messages.error(request, f"No user found matching '{username_or_email}'. Please ensure the user has registered first.")
                return redirect("company_team")

            if company.members.count() >= company.max_seats:
                messages.error(request, f"Cannot add member: Company has reached its maximum allocated seats ({company.max_seats}). Please upgrade your enterprise tier.")
                return redirect("company_team")

            target_profile, _ = UserProfile.objects.get_or_create(user=target_user)
            target_profile.company = company
            target_profile.role = role
            if user_title:
                target_profile.title = user_title
            target_profile.save()

            messages.success(request, f"User '{target_user.username}' successfully added to {company.name} as {target_profile.get_role_display()}.")
            return redirect("company_team")

    members = company.members.select_related("user").order_by("role", "user__username")
    
    # Calculate stats per member
    members_data = []
    for m in members:
        p_count = Proposal.objects.filter(user=m.user, company=company).count()
        members_data.append({
            "profile": m,
            "user": m.user,
            "proposals_count": p_count,
        })

    context = {
        "company": company,
        "members_data": members_data,
        "total_members": len(members_data),
        "available_seats": max(0, company.max_seats - len(members_data)),
        "roles": [
            (UserProfile.ROLE_COMPANY_ADMIN, "Company Admin"),
            (UserProfile.ROLE_ESTIMATOR, "Estimator (Proposal Author)"),
            (UserProfile.ROLE_VIEWER, "Viewer (Read-Only)"),
        ],
    }
    return render(request, "proposals/company_team.html", context)


@company_admin_required
@require_POST
def company_team_update_role_view(request, profile_id):
    """
    Update a member's role within the organization.
    """
    current_profile = getattr(request.user, "profile", None)
    target_profile = get_object_or_404(UserProfile, pk=profile_id)

    # Ensure admin can only manage members within their own company (unless Super Admin)
    if not is_super_admin(request.user) and target_profile.company != current_profile.company:
        messages.error(request, "Unauthorized operation.")
        return redirect("company_team")

    new_role = request.POST.get("role", "")
    if new_role in (UserProfile.ROLE_COMPANY_ADMIN, UserProfile.ROLE_ESTIMATOR, UserProfile.ROLE_VIEWER):
        target_profile.role = new_role
        target_profile.save(update_fields=["role"])
        messages.success(request, f"Role for '{target_profile.user.username}' updated to {target_profile.get_role_display()}.")
    else:
        messages.error(request, "Invalid role selected.")

    return redirect("company_team")


@company_admin_required
@require_POST
def company_team_remove_member_view(request, profile_id):
    """
    Disassociate a member from the company.
    """
    current_profile = getattr(request.user, "profile", None)
    target_profile = get_object_or_404(UserProfile, pk=profile_id)

    if not is_super_admin(request.user) and target_profile.company != current_profile.company:
        messages.error(request, "Unauthorized operation.")
        return redirect("company_team")

    if target_profile.user == request.user:
        messages.error(request, "You cannot remove yourself from the organization.")
        return redirect("company_team")

    username = target_profile.user.username
    target_profile.company = None
    target_profile.role = UserProfile.ROLE_ESTIMATOR
    target_profile.save()

    messages.info(request, f"Member '{username}' has been unlinked from {current_profile.company.name if current_profile and current_profile.company else 'company'}.")
    return redirect("company_team")

