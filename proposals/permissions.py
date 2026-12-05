from functools import wraps
from django.shortcuts import redirect
from django.contrib import messages
from django.core.exceptions import PermissionDenied


def is_super_admin(user):
    """Check if the user has SaaS Super Admin platform privileges."""
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    profile = getattr(user, "profile", None)
    return bool(profile and profile.is_super_admin)


def is_company_admin(user):
    """Check if the user is an Organization Admin or Super Admin."""
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    profile = getattr(user, "profile", None)
    return bool(profile and profile.is_company_admin)


def can_create_proposal(user):
    """Check if user role permits creating and generating new proposals."""
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    profile = getattr(user, "profile", None)
    return bool(profile and profile.can_create_proposal)


def can_edit_proposal(user, proposal=None):
    """Check if user can modify an existing proposal."""
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    profile = getattr(user, "profile", None)
    if not profile or not profile.can_edit_proposal:
        return False
    # If a proposal instance is provided, verify tenant scoping
    if proposal and proposal.company and profile.company:
        if proposal.company != profile.company and not profile.is_super_admin:
            return False
    return True


def super_admin_required(view_func):
    """Decorator ensuring only SaaS Super Admins can access platform oversight views."""
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect("login")
        if not is_super_admin(request.user):
            messages.error(request, "Access restricted: SaaS Super Admin credentials required.")
            return redirect("dashboard")
        return view_func(request, *args, **kwargs)
    return _wrapped_view


def company_admin_required(view_func):
    """Decorator ensuring only Company Admins or Super Admins can access organizational management."""
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect("login")
        if not is_company_admin(request.user):
            messages.error(request, "Access restricted: Company Administrator role required.")
            return redirect("dashboard")
        return view_func(request, *args, **kwargs)
    return _wrapped_view


def estimator_required(view_func):
    """Decorator ensuring Viewers cannot trigger proposal generation or mutating operations."""
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect("login")
        if not can_create_proposal(request.user):
            messages.warning(request, "Your account is assigned the 'Viewer' role (read-only). Proposal authoring and generation are disabled.")
            return redirect("proposal_history")
        return view_func(request, *args, **kwargs)
    return _wrapped_view

