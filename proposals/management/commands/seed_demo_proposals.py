import os
import json
from decimal import Decimal
from pathlib import Path
from django.core.management.base import BaseCommand
from django.core.files.base import ContentFile
from django.conf import settings
from proposals.models import Proposal


class Command(BaseCommand):
    help = "Seeds initial high-fidelity proposal packages from sample proposals"

    def handle(self, *args, **options):
        workspace_dir = Path(settings.BASE_DIR).parent
        sample_dir = workspace_dir / "Testing AI" / "sample_proposals"
        
        if not sample_dir.exists():
            self.stdout.write(self.style.WARNING(f"Sample directory not found: {sample_dir}"))
            return

        demo_sets = [
            {
                "meta_file": "consumer_safety_app_meta.json",
                "pdf_file": "consumer_safety_app_proposal.pdf",
                "docx_file": "consumer_safety_app_proposal.docx",
                "theme": "Executive Navy",
            },
            {
                "meta_file": "erp_cloud_migration_meta.json",
                "pdf_file": "erp_cloud_migration_proposal.pdf",
                "docx_file": "erp_cloud_migration_proposal.docx",
                "theme": "Clean Document",
            },
            {
                "meta_file": "restaurant_platform_meta.json",
                "pdf_file": "restaurant_platform_proposal.pdf",
                "docx_file": "restaurant_platform_proposal.docx",
                "theme": "Voltra Classic",
            }
        ]

        count = 0
        for item in demo_sets:
            meta_path = sample_dir / item["meta_file"]
            pdf_path = sample_dir / item["pdf_file"]
            docx_path = sample_dir / item["docx_file"]

            if not meta_path.exists():
                continue

            with open(meta_path, "r", encoding="utf-8") as f:
                metadata = json.load(f)

            client_name = metadata.get("client_name", "[Client]")
            title = metadata.get("proposal_title", "Technical & Commercial Proposal")
            proposal_id = metadata.get("proposal_id", "PROP-DEMO")

            if Proposal.objects.filter(proposal_id=proposal_id).exists():
                self.stdout.write(f"Proposal '{title}' already exists, skipping.")
                continue

            if "estimate" not in metadata or not metadata["estimate"]:
                from engine.estimator import build_comprehensive_estimate
                reqs = metadata.get("requirements", [])
                doc_text = " ".join([r.get("text", "") for r in reqs if isinstance(r, dict)]) or title
                est_obj = build_comprehensive_estimate(
                    requirements=reqs,
                    document_text=doc_text,
                    selected_scenario="Expected"
                )
                metadata["estimate"] = est_obj.to_dict()

            estimate = metadata.get("estimate", {})
            act_totals = estimate.get("active_totals", {})

            proposal = Proposal(
                title=title,
                proposal_id=proposal_id,
                client_name=client_name,
                vendor_name=metadata.get("vendor_name", "[Our Company]"),
                version=metadata.get("version", "1.0"),
                valid_for=metadata.get("valid_for", "30 Days"),
                status="Active Proposal",
                active_scenario=estimate.get("active_scenario", "Expected"),
                currency=estimate.get("currency", "USD"),
                currency_symbol=estimate.get("currency_symbol", "$"),
                theme_name=item["theme"],
                proposal_style="voltra",
                page_size="Letter",
                total_cost=Decimal(str(round(act_totals.get("total_project_cost", 0.0), 2))),
                labor_hours=Decimal(str(round(act_totals.get("labor_hours", 0.0), 1))),
                labor_cost=Decimal(str(round(act_totals.get("labor_cost", 0.0), 2))),
                contingency_percentage=Decimal(str(round(act_totals.get("contingency_percentage", 15.0), 2))),
                contingency_amount=Decimal(str(round(act_totals.get("contingency_amount", 0.0), 2))),
                monthly_operating_cost=Decimal(str(round(act_totals.get("monthly_operating_cost", 0.0), 2))),
                first_year_tco=Decimal(str(round(act_totals.get("first_year_tco", 0.0), 2))),
                elapsed_calendar_weeks=Decimal(str(round(act_totals.get("elapsed_calendar_weeks", 0.0), 1))),
                qa_passed=True,
                requirements_count=len(metadata.get("requirements", [])),
                sections_count=len(metadata.get("sections", [])),
                metadata_json=metadata,
            )

            if pdf_path.exists():
                with open(pdf_path, "rb") as pf:
                    proposal.pdf_file.save(f"{proposal_id}.pdf", ContentFile(pf.read()), save=False)

            if docx_path.exists():
                with open(docx_path, "rb") as df:
                    proposal.docx_file.save(f"{proposal_id}.docx", ContentFile(df.read()), save=False)

            notes_path = sample_dir / "internal_notes.md"
            if notes_path.exists():
                with open(notes_path, "rb") as nf:
                    proposal.notes_file.save(f"{proposal_id}_internal_notes.md", ContentFile(nf.read()), save=False)

            proposal.save()
            count += 1
            self.stdout.write(self.style.SUCCESS(f"Successfully seeded: {title} ({client_name})"))

        self.stdout.write(self.style.SUCCESS(f"Finished! Seeded {count} demo proposals."))
