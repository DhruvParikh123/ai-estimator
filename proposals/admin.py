from django.contrib import admin
from .models import Proposal, UserProfile, Project, DocumentVersion, Company, AIPerformanceLog


@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ("name", "plan", "status", "monthly_ai_quota", "used_quota", "created_at")
    list_filter = ("plan", "status")
    search_fields = ("name", "slug", "contact_email")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "company", "role", "title", "updated_at")
    list_filter = ("role", "company")
    search_fields = ("user__username", "user__email", "title", "company__name")


@admin.register(Proposal)
class ProposalAdmin(admin.ModelAdmin):
    list_display = ("title", "client_name", "company", "active_scenario", "total_cost", "qa_passed", "created_at")
    list_filter = ("active_scenario", "qa_passed", "theme_name", "company")
    search_fields = ("title", "client_name", "vendor_name", "proposal_id", "company__name")
    readonly_fields = ("created_at", "updated_at")


@admin.register(AIPerformanceLog)
class AIPerformanceLogAdmin(admin.ModelAdmin):
    list_display = ("model_name", "operation", "status", "latency_seconds", "total_tokens", "company", "created_at")
    list_filter = ("status", "model_name", "operation", "company")
    search_fields = ("model_name", "operation", "error_message", "company__name")
    readonly_fields = ("created_at",)
