from django.urls import path
from . import views
from . import views_super_admin
from . import views_company

urlpatterns = [
    path("", views.dashboard_view, name="dashboard"),
    path("generator/", views.generator_view, name="generator"),
    path("create/", views.generator_view, name="proposal_create"),
    path("login/", views.login_view, name="login"),
    path("register/", views.register_view, name="register"),
    path("logout/", views.logout_view, name="logout"),
    path("generate/", views.api_generate_proposal, name="api_generate_proposal"),
    path("api/save-draft/", views.api_save_draft, name="api_save_draft"),
    path("proposals/<int:pk>/", views.proposal_detail, name="proposal_detail"),
    path("proposals/<int:pk>/edit/", views.proposal_edit, name="proposal_edit"),
    path("proposals/<int:pk>/duplicate/", views.proposal_duplicate, name="proposal_duplicate"),
    path("proposals/<int:pk>/switch-scenario/", views.api_switch_scenario, name="api_switch_scenario"),
    path("proposals/<int:pk>/switch-format/", views.api_switch_format, name="api_switch_format"),
    path("proposals/<int:pk>/preview-page/<int:page_num>/", views.preview_pdf_page, name="preview_pdf_page"),
    path("proposals/<int:pk>/download/<str:file_type>/", views.download_proposal_file, name="download_proposal_file"),
    path("proposals/<int:pk>/delete/", views.delete_proposal, name="delete_proposal"),
    path("history/", views.proposal_history, name="proposal_history"),
    path("templates/", views.templates_gallery_view, name="proposal_templates"),
    path("reports/", views.reports_analytics_view, name="reports_analytics"),
    path("settings/", views.app_settings_view, name="app_settings"),
    path("profile/", views.user_profile_view, name="user_profile"),
    path("pdf-editor/", views.pdf_editor_view, name="pdf_editor_landing"),
    path("proposals/<int:pk>/editor/", views.pdf_editor_view, name="pdf_editor"),
    path("proposals/<int:pk>/editor/save/", views.api_pdf_editor_save, name="api_pdf_editor_save"),
    path("api/pdf-editor/upload/", views.api_pdf_editor_upload, name="api_pdf_editor_upload"),
    path("api/validate-key/", views.api_validate_key, name="api_validate_key"),

    # Document Version Management & Requirement Comparison
    path("projects/", views.projects_list_view, name="projects_list"),
    path("projects/<int:pk>/", views.project_detail_view, name="project_detail"),
    path("projects/<int:pk>/upload-version/", views.upload_project_version_view, name="upload_project_version"),
    path("projects/<int:pk>/compare/", views.version_comparison_view, name="version_comparison"),
    path("projects/<int:pk>/compare/pdf/", views.download_comparison_pdf_view, name="download_comparison_pdf"),
    path("projects/<int:pk>/compare/update-mapping/", views.api_update_mapping_view, name="api_update_mapping"),
    path("projects/versions/<int:version_id>/download/", views.download_version_file_view, name="download_version_file"),
    path("projects/versions/<int:version_id>/set-active/", views.set_active_version_view, name="set_active_version"),

    # SaaS Multi-Tenant: Super Admin Portal (Companies Oversight & AI Performance)
    path("super-admin/", views_super_admin.super_admin_dashboard_view, name="super_admin_dashboard"),
    path("super-admin/companies/", views_super_admin.super_admin_companies_view, name="super_admin_companies"),
    path("super-admin/companies/create/", views_super_admin.super_admin_company_create_view, name="super_admin_company_create"),
    path("super-admin/companies/<int:pk>/", views_super_admin.super_admin_company_detail_view, name="super_admin_company_detail"),
    path("super-admin/companies/<int:pk>/toggle/", views_super_admin.super_admin_company_toggle_status_view, name="super_admin_company_toggle_status"),
    path("super-admin/ai-performance/", views_super_admin.super_admin_ai_performance_view, name="super_admin_ai_performance"),

    # SaaS Multi-Tenant: Organization Team Management (Company Admin)
    path("company/team/", views_company.company_team_view, name="company_team"),
    path("company/team/<int:profile_id>/role/", views_company.company_team_update_role_view, name="company_team_update_role"),
    path("company/team/<int:profile_id>/remove/", views_company.company_team_remove_member_view, name="company_team_remove_member"),
]
