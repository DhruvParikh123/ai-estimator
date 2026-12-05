import os
from django.db import models
from django.contrib.auth.models import User
from django.utils.text import slugify


class Company(models.Model):
    """
    Tenant/Organization entity for multi-tenant enterprise SaaS.
    """
    PLAN_STARTER = "Starter"
    PLAN_GROWTH = "Growth"
    PLAN_ENTERPRISE = "Enterprise"
    PLAN_CHOICES = [
        (PLAN_STARTER, "Starter (50 AI Runs/mo)"),
        (PLAN_GROWTH, "Growth (250 AI Runs/mo)"),
        (PLAN_ENTERPRISE, "Enterprise (Unlimited / 1000+ Runs/mo)"),
    ]

    STATUS_ACTIVE = "Active"
    STATUS_SUSPENDED = "Suspended"
    STATUS_TRIAL = "Trial"
    STATUS_CHOICES = [
        (STATUS_ACTIVE, "Active"),
        (STATUS_SUSPENDED, "Suspended"),
        (STATUS_TRIAL, "Trial"),
    ]

    name = models.CharField(max_length=255, unique=True)
    slug = models.SlugField(max_length=255, unique=True, blank=True)
    contact_email = models.EmailField(blank=True, default="")
    plan = models.CharField(max_length=32, choices=PLAN_CHOICES, default=PLAN_ENTERPRISE)
    monthly_ai_quota = models.IntegerField(default=500, help_text="Monthly AI generation quota limit")
    used_quota = models.IntegerField(default=0, help_text="AI runs used in current billing cycle")
    max_seats = models.IntegerField(default=25, help_text="Maximum allowed team members")
    status = models.CharField(max_length=32, choices=STATUS_CHOICES, default=STATUS_ACTIVE)
    notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Company"
        verbose_name_plural = "Companies"

    def __str__(self):
        return f"{self.name} ({self.plan})"

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    @property
    def active_members_count(self):
        return self.members.filter(user__is_active=True).count()

    @property
    def total_proposals_count(self):
        return self.proposals.count()

    @property
    def quota_usage_percent(self):
        if self.monthly_ai_quota <= 0:
            return 0
        return min(100, round((self.used_quota / self.monthly_ai_quota) * 100, 1))

    @property
    def is_quota_exceeded(self):
        return self.used_quota >= self.monthly_ai_quota and self.monthly_ai_quota > 0

    @property
    def is_active_tenant(self):
        return self.status in (self.STATUS_ACTIVE, self.STATUS_TRIAL)


class Project(models.Model):
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="projects")
    company = models.ForeignKey(Company, on_delete=models.SET_NULL, null=True, blank=True, related_name="projects")
    name = models.CharField(max_length=255)
    client_name = models.CharField(max_length=255, default="[Client]")
    vendor_name = models.CharField(max_length=255, default="[Our Company]")
    description = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self):
        return f"{self.name} ({self.client_name})"

    @property
    def latest_version(self):
        return self.versions.order_by("-version_number").first()

    @property
    def versions_count(self):
        return self.versions.count()

    @property
    def active_proposal(self):
        latest = self.latest_version
        if latest and latest.proposal:
            return latest.proposal
        return self.proposals.order_by("-created_at").first()


class DocumentVersion(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="versions")
    version_number = models.IntegerField(default=1)
    version_label = models.CharField(max_length=32, default="V1")
    original_file = models.FileField(upload_to="project_documents/", null=True, blank=True)
    original_filename = models.CharField(max_length=255, blank=True, default="")
    document_text = models.TextField(blank=True, default="")
    extracted_requirements = models.JSONField(default=list, blank=True)
    change_summary = models.TextField(blank=True, default="")
    is_current = models.BooleanField(default=True)
    proposal = models.ForeignKey('Proposal', on_delete=models.SET_NULL, null=True, blank=True, related_name="document_versions")
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-version_number"]
        unique_together = [("project", "version_number")]

    def __str__(self):
        return f"{self.project.name} - {self.version_label} ({self.original_filename or 'No file'})"

    def save(self, *args, **kwargs):
        if not self.version_label:
            self.version_label = f"V{self.version_number}"
        super().save(*args, **kwargs)


class RequirementComparison(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="comparisons")
    source_version = models.ForeignKey(DocumentVersion, on_delete=models.CASCADE, related_name="comparisons_as_source")
    target_version = models.ForeignKey(DocumentVersion, on_delete=models.CASCADE, related_name="comparisons_as_target")
    comparison_data = models.JSONField(default=dict, blank=True)
    ai_impact_analysis = models.JSONField(default=dict, blank=True)
    pdf_report = models.FileField(upload_to="comparison_reports/", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Comparison: {self.source_version.version_label} vs {self.target_version.version_label} - {self.project.name}"


class Proposal(models.Model):
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="proposals")
    company = models.ForeignKey(Company, on_delete=models.SET_NULL, null=True, blank=True, related_name="proposals")
    project = models.ForeignKey(Project, on_delete=models.SET_NULL, null=True, blank=True, related_name="proposals")
    document_version = models.ForeignKey(DocumentVersion, on_delete=models.SET_NULL, null=True, blank=True, related_name="linked_proposals")
    title = models.CharField(max_length=255, default="Client Proposal")
    proposal_id = models.CharField(max_length=128, blank=True, null=True)
    client_name = models.CharField(max_length=255, default="[Client]")
    vendor_name = models.CharField(max_length=255, default="[Our Company]")
    version = models.CharField(max_length=32, default="1.0")
    valid_for = models.CharField(max_length=64, default="30 Days")
    status = models.CharField(max_length=64, default="Draft")
    
    # Configuration
    active_scenario = models.CharField(max_length=32, default="Expected")
    currency = models.CharField(max_length=16, default="USD")
    currency_symbol = models.CharField(max_length=8, default="$")
    theme_name = models.CharField(max_length=64, default="Voltra Classic")
    proposal_style = models.CharField(max_length=32, default="voltra")
    page_size = models.CharField(max_length=16, default="Letter")
    logo_path = models.CharField(max_length=512, blank=True, null=True)
    
    # Financial metrics
    total_cost = models.DecimalField(max_digits=14, decimal_places=2, default=0.00)
    labor_hours = models.DecimalField(max_digits=10, decimal_places=1, default=0.0)
    labor_cost = models.DecimalField(max_digits=14, decimal_places=2, default=0.00)
    contingency_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=15.00)
    contingency_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0.00)
    monthly_operating_cost = models.DecimalField(max_digits=14, decimal_places=2, default=0.00)
    first_year_tco = models.DecimalField(max_digits=14, decimal_places=2, default=0.00)
    elapsed_calendar_weeks = models.DecimalField(max_digits=6, decimal_places=1, default=0.0)
    
    # QA and Content Stats
    qa_passed = models.BooleanField(default=True)
    qa_defects = models.JSONField(default=list, blank=True)
    requirements_count = models.IntegerField(default=0)
    sections_count = models.IntegerField(default=0)
    
    # Core Data Payloads
    metadata_json = models.JSONField(default=dict)
    
    # Generated Document File Paths
    pdf_file = models.FileField(upload_to="proposals/pdf/", blank=True, null=True)
    docx_file = models.FileField(upload_to="proposals/docx/", blank=True, null=True)
    notes_file = models.FileField(upload_to="proposals/notes/", blank=True, null=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Proposal"
        verbose_name_plural = "Proposals"

    def __str__(self):
        return f"{self.proposal_id or 'Proposal'} - {self.client_name} ({self.created_at.strftime('%Y-%m-%d')})"

    @property
    def total_hours(self):
        return self.labor_hours

    @property
    def total_investment(self):
        return self.total_cost

    @property
    def pdf_filename(self):
        return os.path.basename(self.pdf_file.name) if self.pdf_file else ""

    @property
    def docx_filename(self):
        return os.path.basename(self.docx_file.name) if self.docx_file else ""

    @property
    def notes_filename(self):
        return os.path.basename(self.notes_file.name) if self.notes_file else ""


class UserProfile(models.Model):
    """
    Profile entity storing avatar, enterprise title, company affiliation, and SaaS role.
    """
    ROLE_SUPER_ADMIN = "SUPER_ADMIN"
    ROLE_COMPANY_ADMIN = "COMPANY_ADMIN"
    ROLE_ESTIMATOR = "ESTIMATOR"
    ROLE_VIEWER = "VIEWER"

    ROLE_CHOICES = [
        (ROLE_SUPER_ADMIN, "Super Admin (SaaS Platform Oversight)"),
        (ROLE_COMPANY_ADMIN, "Company Admin (Team & Policy Management)"),
        (ROLE_ESTIMATOR, "Estimator (Proposal Author & AI Generation)"),
        (ROLE_VIEWER, "Viewer (Read-Only Reviewer)"),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    company = models.ForeignKey(Company, on_delete=models.SET_NULL, null=True, blank=True, related_name="members")
    role = models.CharField(max_length=32, choices=ROLE_CHOICES, default=ROLE_ESTIMATOR)
    avatar = models.ImageField(upload_to="avatars/", null=True, blank=True)
    title = models.CharField(max_length=255, blank=True, default="Enterprise Solutions Architect")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "User Profile"
        verbose_name_plural = "User Profiles"

    def __str__(self):
        company_name = self.company.name if self.company else "Independent"
        return f"{self.user.username} ({self.get_role_display()}) - {company_name}"

    @property
    def is_super_admin(self):
        return self.role == self.ROLE_SUPER_ADMIN or self.user.is_superuser

    @property
    def is_company_admin(self):
        return self.role in (self.ROLE_COMPANY_ADMIN, self.ROLE_SUPER_ADMIN) or self.user.is_superuser

    @property
    def is_estimator(self):
        return self.role in (self.ROLE_ESTIMATOR, self.ROLE_COMPANY_ADMIN, self.ROLE_SUPER_ADMIN) or self.user.is_superuser

    @property
    def is_viewer(self):
        return self.role == self.ROLE_VIEWER and not self.user.is_superuser

    @property
    def can_create_proposal(self):
        return self.is_estimator

    @property
    def can_edit_proposal(self):
        return self.is_estimator

    @property
    def can_manage_team(self):
        return self.is_company_admin


class AIPerformanceLog(models.Model):
    """
    Telemetry record tracking every AI inference run for Super Admin performance auditing.
    """
    STATUS_SUCCESS = "SUCCESS"
    STATUS_ERROR = "ERROR"
    STATUS_TIMEOUT = "TIMEOUT"
    STATUS_CHOICES = [
        (STATUS_SUCCESS, "Success"),
        (STATUS_ERROR, "Error"),
        (STATUS_TIMEOUT, "Timeout"),
    ]

    company = models.ForeignKey(Company, on_delete=models.SET_NULL, null=True, blank=True, related_name="ai_logs")
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="ai_logs")
    proposal = models.ForeignKey(Proposal, on_delete=models.SET_NULL, null=True, blank=True, related_name="ai_logs")
    
    model_name = models.CharField(max_length=128, default="gemini-2.0-flash")
    operation = models.CharField(max_length=64, default="PROPOSAL_ESTIMATION", help_text="e.g. REQUIREMENTS_EXTRACTION, PROPOSAL_ESTIMATION, QA_AUDIT, VERSION_COMPARISON")
    
    latency_seconds = models.FloatField(default=0.0, help_text="Inference execution time in seconds")
    prompt_tokens = models.IntegerField(default=0)
    completion_tokens = models.IntegerField(default=0)
    total_tokens = models.IntegerField(default=0)
    estimated_cost_usd = models.DecimalField(max_digits=8, decimal_places=5, default=0.00000)
    
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_SUCCESS)
    error_message = models.TextField(blank=True, default="")
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "AI Performance Log"
        verbose_name_plural = "AI Performance Logs"

    def __str__(self):
        return f"[{self.status}] {self.model_name} - {self.operation} ({self.latency_seconds:.2f}s)"


from django.db.models.signals import post_save
from django.dispatch import receiver


@receiver(post_save, sender=User)
def create_or_update_user_profile(sender, instance, created, **kwargs):
    if created:
        # If user is superuser, set SUPER_ADMIN role by default
        role = UserProfile.ROLE_SUPER_ADMIN if instance.is_superuser else UserProfile.ROLE_ESTIMATOR
        UserProfile.objects.create(user=instance, role=role)
    else:
        profile, _ = UserProfile.objects.get_or_create(user=instance)
        if instance.is_superuser and profile.role != UserProfile.ROLE_SUPER_ADMIN:
            profile.role = UserProfile.ROLE_SUPER_ADMIN
            profile.save(update_fields=["role"])
