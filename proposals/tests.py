import os
from decimal import Decimal
from django.test import TestCase, Client
from django.urls import reverse
from django.core.files.base import ContentFile
from django.contrib.auth.models import User
from proposals.models import Proposal


class ProposalEngineViewsTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(username="testarchitect", email="architect@example.com", password="password123")
        self.client.login(username="testarchitect", password="password123")
        # Create a sample proposal for detail and preview testing
        self.proposal = Proposal.objects.create(
            title="TransContinental Global Smart Supply Chain",
            proposal_id="PROP-TCF-2026",
            client_name="TransContinental Freight & Logistics Corp",
            vendor_name="[Our Company]",
            version="1.0",
            valid_for="30 Days",
            status="Draft",
            active_scenario="Expected",
            currency="USD",
            currency_symbol="$",
            theme_name="Voltra Classic",
            proposal_style="voltra",
            page_size="Letter",
            total_cost=Decimal("185000.00"),
            labor_hours=Decimal("1240.0"),
            labor_cost=Decimal("152000.00"),
            contingency_percentage=Decimal("15.00"),
            contingency_amount=Decimal("22800.00"),
            monthly_operating_cost=Decimal("450.00"),
            first_year_tco=Decimal("190400.00"),
            elapsed_calendar_weeks=Decimal("14.0"),
            qa_passed=True,
            requirements_count=5,
            sections_count=10,
            metadata_json={
                "proposal_title": "TransContinental Global Smart Supply Chain",
                "proposal_id": "PROP-TCF-2026",
                "client_name": "TransContinental Freight & Logistics Corp",
                "vendor_name": "[Our Company]",
                "version": "1.0",
                "valid_for": "30 Days",
                "requirements": [
                    {"id": "REQ-01", "description": "Predictive ETA & Dynamic Routing"}
                ],
                "sections": [
                    {
                        "title": "Executive Summary & Architecture",
                        "purpose": "Define strategic alignment",
                        "blocks": [{"type": "paragraph", "content": "Sample architectural narrative"}]
                    }
                ],
                "estimate": {
                    "active_scenario": "Expected",
                    "currency_symbol": "$",
                    "active_totals": {
                        "labor_hours": 1240.0,
                        "labor_cost": 152000.00,
                        "contingency_percentage": 15.0,
                        "contingency_amount": 22800.00,
                        "total_project_cost": 185000.00,
                        "monthly_operating_cost": 450.00,
                        "first_year_tco": 190400.00,
                        "elapsed_calendar_weeks": 14.0
                    },
                    "decomposed_requirements": [
                        {
                            "requirement_id": "REQ-01",
                            "workstream": "Machine Learning",
                            "classification": "Architectural Core",
                            "priority": "High",
                            "complexity": "High",
                            "confidence": "High",
                            "status": "Decomposed"
                        }
                    ],
                    "tasks": [
                        {
                            "task_id": "WBS-01",
                            "task_name": "Predictive Route Training Pipeline",
                            "role": "ML Engineer",
                            "low_hours": 80.0,
                            "most_likely_hours": 120.0,
                            "high_hours": 180.0,
                            "expected_hours": 123.3,
                            "hourly_rate": 130.0,
                            "labor_cost": 16029.0,
                            "confidence": "High"
                        }
                    ],
                    "operating_costs": [
                        {
                            "service_name": "Google Cloud BigQuery",
                            "category": "Data Warehouse",
                            "usage_assumption": "5 TB queries/mo",
                            "monthly_quantity": 5,
                            "unit_price": 6.25,
                            "monthly_cost": 31.25,
                            "status": "Active"
                        }
                    ],
                    "milestones": [
                        {
                            "milestone_name": "Deposit & Discovery",
                            "percentage": 25.0,
                            "trigger_deliverable": "Architecture Blueprint Approval",
                            "amount": 46250.00
                        },
                        {
                            "milestone_name": "Final Handover",
                            "percentage": 75.0,
                            "trigger_deliverable": "Acceptance Signoff",
                            "amount": 138750.00
                        }
                    ],
                    "technical_feasibility": [
                        {
                            "feature_name": "Sub-minute vessel telemetry",
                            "classification": "Feasible",
                            "evidence_or_limitation": "Satellite AIS gateway latency is 15-45s",
                            "mitigation_strategy": "Kafka buffer with local dead-reckoning"
                        }
                    ]
                },
                "validation_report": {
                    "unmapped_requirements": [],
                    "serving_models": {"Pass A": "gemini-2.0-flash"},
                    "guarantee_lint_hits": [],
                    "unverified_figures": [],
                    "rule_violations": []
                }
            }
        )
        self.proposal.notes_file.save("notes.md", ContentFile(b"# Internal Notes\nSample notes content"))

    def test_generator_view(self):
        response = self.client.get(reverse("generator"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "AI Proposal Studio")
        self.assertContains(response, "Project Identity")
        self.assertContains(response, "Voltra Classic")

    def test_auth_views(self):
        # Test logout
        logout_resp = self.client.get(reverse("logout"))
        self.assertEqual(logout_resp.status_code, 302)

        # Accessing generator without auth redirects to login
        gen_unauth = self.client.get(reverse("generator"))
        self.assertEqual(gen_unauth.status_code, 302)
        self.assertIn("/login/", gen_unauth.url)

        # Login page renders
        login_page = self.client.get(reverse("login"))
        self.assertEqual(login_page.status_code, 200)
        self.assertContains(login_page, "Enterprise Sign In")

        # Test login POST
        login_post = self.client.post(reverse("login"), {"username": "testarchitect", "password": "password123"})
        self.assertEqual(login_post.status_code, 302)

        # Register page renders
        self.client.logout()
        reg_page = self.client.get(reverse("register"))
        self.assertEqual(reg_page.status_code, 200)
        self.assertContains(reg_page, "Create Enterprise Account")

        # Test register new user
        reg_post = self.client.post(reverse("register"), {
            "username": "newlead",
            "email": "newlead@enterprise.com",
            "password": "strongpassword123",
            "password_confirm": "strongpassword123"
        })
        self.assertEqual(reg_post.status_code, 302)
        self.assertTrue(User.objects.filter(username="newlead").exists())

    def test_proposal_history_view(self):
        response = self.client.get(reverse("proposal_history"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "TransContinental")
        self.assertContains(response, "$185,000.00")

    def test_proposal_detail_view(self):
        response = self.client.get(reverse("proposal_detail", kwargs={"pk": self.proposal.id}))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "TransContinental")
        self.assertContains(response, "14 Baseline Work Items")
        self.assertContains(response, "Predictive Route Training Pipeline")

    def test_download_notes_file(self):
        response = self.client.get(reverse("download_proposal_file", kwargs={"pk": self.proposal.id, "file_type": "notes"}))
        self.assertEqual(response.status_code, 200)
        self.assertIn("Internal Notes", response.content.decode("utf-8"))

    def test_delete_proposal(self):
        response = self.client.post(reverse("delete_proposal", kwargs={"pk": self.proposal.id}))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Proposal.objects.filter(pk=self.proposal.id).exists())

    def test_generator_view_contains_formatting_options(self):
        """Test generator view provides 6 formatting templates."""
        response = self.client.get(reverse("generator"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("proposal_formats", response.context)
        formats = response.context["proposal_formats"]
        self.assertEqual(len(formats), 6)
        format_ids = [f["id"] for f in formats]
        self.assertIn("professional_corporate", format_ids)
        self.assertIn("simple_clean", format_ids)
        self.assertIn("modern_business", format_ids)
        self.assertIn("minimalist", format_ids)
        self.assertIn("formal_report", format_ids)
        self.assertIn("detailed_technical", format_ids)
        self.assertContains(response, "Proposal Formatting Template")
        self.assertContains(response, "Professional Corporate")
        self.assertContains(response, "Simple and Clean")

    def test_proposal_detail_contains_formatting_switcher(self):
        """Test proposal detail view renders format switcher with current format."""
        response = self.client.get(reverse("proposal_detail", kwargs={"pk": self.proposal.id}))
        self.assertEqual(response.status_code, 200)
        self.assertIn("proposal_formats", response.context)
        self.assertContains(response, "Proposal Formatting Style")
        self.assertContains(response, "Apply & Preview Template")

    def test_api_switch_format(self):
        """Test dynamically switching proposal format via AJAX endpoint."""
        url = reverse("api_switch_format", kwargs={"pk": self.proposal.id})
        response = self.client.post(url, {"proposal_style": "modern_business"})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["success"])
        self.assertEqual(data["format"], "modern_business")
        self.assertEqual(data["format_name"], "Modern Business")
        self.assertGreaterEqual(data["total_pages"], 1)

        # Refresh from database
        self.proposal.refresh_from_db()
        self.assertEqual(self.proposal.proposal_style, "modern_business")
        self.assertTrue(os.path.exists(self.proposal.pdf_file.path))

    def test_download_proposal_with_format_override(self):
        """Test downloading PDF with ?format= parameter renders requested format."""
        url = reverse("download_proposal_file", kwargs={"pk": self.proposal.id, "file_type": "pdf"})
        response = self.client.get(f"{url}?format=detailed_technical")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF"))
        self.assertIn("detailed_technical.pdf", response["Content-Disposition"])

    def test_generator_view_does_not_expose_gemini_credentials(self):
        """Test generator view does not render Gemini API key, model selector, or any Gemini references."""
        response = self.client.get(reverse("generator"))
        self.assertEqual(response.status_code, 200)
        content = response.content.decode("utf-8")
        self.assertNotIn('name="api_key"', content)
        self.assertNotIn('id="geminiApiKey"', content)
        self.assertNotIn('name="model_choice"', content)
        self.assertNotIn('id="testApiKeyBtn"', content)
        self.assertNotIn('gemini', content.lower())
        self.assertContains(response, "Document Layout & Brand Assets")
        self.assertContains(response, "Publication Standards & Dimensions")

    def test_settings_view_manages_gemini_credentials(self):
        """Test settings view exposes API key and model selection and allows updates."""
        response = self.client.get(reverse("app_settings"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Google Gemini API Key")
        self.assertContains(response, "Default Serving Model")
        self.assertContains(response, 'id="geminiApiKey"')
        self.assertContains(response, 'id="testApiKeyBtn"')

        # POST update settings
        post_response = self.client.post(reverse("app_settings"), {
            "api_key": "AIzaSyTestMockKey12345",
            "default_model": "gemini-1.5-pro (High Reasoning)",
            "default_currency": "EUR",
            "default_rate": "140.0",
            "default_template": "modern_business",
            "default_theme": "Nordic Minimalist",
        })
        self.assertEqual(post_response.status_code, 302)
        self.assertEqual(self.client.session.get("gemini_api_key"), "AIzaSyTestMockKey12345")
        self.assertEqual(self.client.session.get("gemini_default_model"), "gemini-1.5-pro (High Reasoning)")

        # Verify Enterprise Account Profile was removed from settings
        settings_page = self.client.get(reverse("app_settings"))
        self.assertNotIn("Enterprise Account Profile", settings_page.content.decode("utf-8"))

    def test_user_profile_view(self):
        """Test user profile view renders user credentials and allows profile & password updates."""
        # GET profile view
        response = self.client.get(reverse("user_profile"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Enterprise User Profile")
        self.assertContains(response, "testarchitect")
        self.assertContains(response, "architect@example.com")

        # POST update profile
        update_resp = self.client.post(reverse("user_profile"), {
            "action": "update_profile",
            "first_name": "Maulik",
            "last_name": "Vaghela",
            "username": "maulikv",
            "email": "maulikvaghela1.a@gmail.com",
            "user_title": "Enterprise Solutions Architect",
        })
        self.assertEqual(update_resp.status_code, 302)
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, "maulikv")
        self.assertEqual(self.user.email, "maulikvaghela1.a@gmail.com")
        self.assertEqual(self.user.first_name, "Maulik")
        self.assertEqual(self.user.last_name, "Vaghela")
        self.assertEqual(self.client.session.get("user_role"), "Enterprise Solutions Architect")

        # POST change password
        pw_resp = self.client.post(reverse("user_profile"), {
            "action": "change_password",
            "current_password": "password123",
            "new_password": "newsecurepassword123",
            "confirm_password": "newsecurepassword123",
        })
        self.assertEqual(pw_resp.status_code, 302)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("newsecurepassword123"))

    def test_user_profile_avatar_upload_and_removal(self):
        """Test uploading a user profile avatar image, rendering it across navigation, and removing it."""
        import io
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile

        # Create a small valid test PNG image in-memory
        image_io = io.BytesIO()
        test_img = Image.new("RGBA", (100, 100), color=(58, 15, 52, 255))
        test_img.save(image_io, format="PNG")
        image_io.seek(0)
        uploaded_file = SimpleUploadedFile("my_avatar.png", image_io.getvalue(), content_type="image/png")

        # Upload avatar
        upload_resp = self.client.post(reverse("user_profile"), {
            "action": "update_profile",
            "username": "testarchitect",
            "email": "architect@example.com",
            "avatar": uploaded_file,
        })
        self.assertEqual(upload_resp.status_code, 302)

        self.user.profile.refresh_from_db()
        self.assertTrue(bool(self.user.profile.avatar))
        self.assertIn("my_avatar", self.user.profile.avatar.name)

        # GET profile page - verify avatar is referenced
        profile_page = self.client.get(reverse("user_profile"))
        self.assertEqual(profile_page.status_code, 200)
        self.assertContains(profile_page, self.user.profile.avatar.url)

        # Remove avatar
        remove_resp = self.client.post(reverse("user_profile"), {
            "action": "update_profile",
            "username": "testarchitect",
            "email": "architect@example.com",
            "remove_avatar": "true",
        })
        self.assertEqual(remove_resp.status_code, 302)

        self.user.profile.refresh_from_db()
        self.assertFalse(bool(self.user.profile.avatar))

    def test_super_admin_portal_access_and_rejection(self):
        """Test that only Super Admins can access the Super Admin Portal and regular users are rejected."""
        from proposals.models import Company, UserProfile, AIPerformanceLog

        company = Company.objects.create(name="Test Org Alpha", plan="Growth")
        self.user.profile.company = company
        self.user.profile.role = UserProfile.ROLE_ESTIMATOR
        self.user.profile.save()

        # Non-super admin tries to access Super Admin Portal
        resp = self.client.get(reverse("super_admin_dashboard"))
        self.assertEqual(resp.status_code, 302)
        self.assertRedirects(resp, reverse("dashboard"))

        # Elevate user to Super Admin
        self.user.profile.role = UserProfile.ROLE_SUPER_ADMIN
        self.user.profile.save()

        # Super admin accesses Super Admin Command Center
        super_resp = self.client.get(reverse("super_admin_dashboard"))
        self.assertEqual(super_resp.status_code, 200)
        self.assertContains(super_resp, "Super Admin Command Center")
        self.assertContains(super_resp, "Test Org Alpha")

    def test_super_admin_company_management_and_toggle(self):
        """Test Super Admin creating a new company and toggling its active status."""
        from proposals.models import Company, UserProfile

        self.user.profile.role = UserProfile.ROLE_SUPER_ADMIN
        self.user.profile.save()

        # Create new company
        create_resp = self.client.post(reverse("super_admin_company_create"), {
            "name": "CloudNova Logistics Inc",
            "contact_email": "ops@cloudnova.io",
            "plan": "Enterprise",
            "monthly_ai_quota": 800,
            "max_seats": 30,
            "status": "Active",
        })
        self.assertEqual(create_resp.status_code, 302)

        new_comp = Company.objects.filter(name="CloudNova Logistics Inc").first()
        self.assertIsNotNone(new_comp)
        self.assertEqual(new_comp.plan, "Enterprise")
        self.assertEqual(new_comp.monthly_ai_quota, 800)

        # Toggle status to Suspended
        toggle_resp = self.client.post(reverse("super_admin_company_toggle_status", kwargs={"pk": new_comp.pk}))
        self.assertEqual(toggle_resp.status_code, 302)
        new_comp.refresh_from_db()
        self.assertEqual(new_comp.status, Company.STATUS_SUSPENDED)

    def test_super_admin_ai_performance_telemetry_view(self):
        """Test AI Performance telemetry logging and aggregation in the Super Admin Portal."""
        from proposals.models import Company, UserProfile, AIPerformanceLog

        self.user.profile.role = UserProfile.ROLE_SUPER_ADMIN
        self.user.profile.save()

        # Create sample telemetry records
        AIPerformanceLog.objects.create(
            user=self.user,
            model_name="gemini-2.0-flash",
            operation="PROPOSAL_ESTIMATION",
            latency_seconds=1.45,
            prompt_tokens=1200,
            completion_tokens=650,
            total_tokens=1850,
            status=AIPerformanceLog.STATUS_SUCCESS,
        )

        resp = self.client.get(reverse("super_admin_ai_performance"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "AI Model Performance")
        self.assertContains(resp, "gemini-2.0-flash")
        self.assertContains(resp, "1.45s")

    def test_company_team_management_and_viewer_restriction(self):
        """Test Company Admin team management and that Viewers are restricted from creating proposals."""
        from proposals.models import Company, UserProfile

        company = Company.objects.create(name="Team Management Org", plan="Growth")
        self.user.profile.company = company
        self.user.profile.role = UserProfile.ROLE_COMPANY_ADMIN
        self.user.profile.save()

        # Create another user to add as member
        colleague = User.objects.create_user(username="vieweruser", email="viewer@example.com", password="password123")

        # Company Admin accesses team page
        team_resp = self.client.get(reverse("company_team"))
        self.assertEqual(team_resp.status_code, 200)
        self.assertContains(team_resp, "Team Management Org")
        self.assertContains(team_resp, "Organization Team Roster")
        self.assertContains(team_resp, "Role Privileges")

        # Add colleague as Viewer
        add_resp = self.client.post(reverse("company_team"), {
            "action": "add_member",
            "identifier": "vieweruser",
            "role": UserProfile.ROLE_VIEWER,
            "title": "Junior Auditor",
        })
        self.assertEqual(add_resp.status_code, 302)

        colleague.profile.refresh_from_db()
        self.assertEqual(colleague.profile.company, company)
        self.assertEqual(colleague.profile.role, UserProfile.ROLE_VIEWER)

        # Login as the Viewer and verify restriction from proposal generator
        self.client.login(username="vieweruser", password="password123")
        gen_resp = self.client.get(reverse("generator"))
        self.assertEqual(gen_resp.status_code, 302)
        self.assertRedirects(gen_resp, reverse("proposal_history"))

    def test_super_admin_portal_isolated_from_proposal_workflow(self):
        """Test Super Admin is restricted to company management and AI telemetry, isolated from proposal workflows."""
        from proposals.models import UserProfile

        self.user.profile.role = UserProfile.ROLE_SUPER_ADMIN
        self.user.profile.save()
        self.client.login(username="testarchitect", password="password123")

        # 1. Proposal workflow routes redirect Super Admin to Super Admin Dashboard
        dash_resp = self.client.get(reverse("dashboard"))
        self.assertEqual(dash_resp.status_code, 302)
        self.assertRedirects(dash_resp, reverse("super_admin_dashboard"))

        gen_resp = self.client.get(reverse("generator"))
        self.assertEqual(gen_resp.status_code, 302)
        self.assertRedirects(gen_resp, reverse("super_admin_dashboard"))

        hist_resp = self.client.get(reverse("proposal_history"))
        self.assertEqual(hist_resp.status_code, 302)
        self.assertRedirects(hist_resp, reverse("super_admin_dashboard"))

        # 2. Super Admin Dashboard loads cleanly and contains only platform & telemetry navigation
        sa_resp = self.client.get(reverse("super_admin_dashboard"))
        self.assertEqual(sa_resp.status_code, 200)
        self.assertContains(sa_resp, "SAAS ADMINISTRATION")
        self.assertContains(sa_resp, "Companies Oversight")
        self.assertContains(sa_resp, "AI Telemetry")
        self.assertContains(sa_resp, "Monthly AI Quota Allocated")
        self.assertNotContains(sa_resp, "Create New Proposal")
        self.assertNotContains(sa_resp, "Proposal Templates")
        self.assertNotContains(sa_resp, "Create Proposal</span>")




