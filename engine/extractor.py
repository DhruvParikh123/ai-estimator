"""
Proposal Metadata and Structured Content Extractor.
Integrates the multi-pass pipeline (Pass A, B, C, D) with strict schema validation,
zero hardcoded fallback boilerplate, pure Python financial arithmetic,
guarantee-lint rewriting, and dynamic model discovery.
"""
import os
from datetime import datetime
from typing import Dict, Any, Optional, List
try:
    import google.generativeai as genai
except ImportError:
    genai = None

from pipeline import run_proposal_pipeline, SectionGenerationError, ModelManager
from engine_models import ProposalDocument

def check_sdk_migration_status() -> Dict[str, Any]:
    """
    Checks whether google-genai is available and provides migration recommendation.
    """
    try:
        import google.genai
        has_new_sdk = True
    except ImportError:
        has_new_sdk = False

    return {
        "google_genai_installed": has_new_sdk,
        "active_sdk": "google.generativeai" if not has_new_sdk else "google.genai",
        "recommendation": (
            "google-genai is not yet installed in the active environment. "
            "Currently utilizing verified google.generativeai (v1beta) with response_mime_type='application/json'. "
            "Migration to google-genai can be scheduled once the package is added to requirements.txt."
        )
    }

def extract_cover_metadata(
    document_text: str,
    api_key: Optional[str] = None,
    default_vendor: Optional[str] = None,
    preferred_model: Optional[str] = None,
    currency: str = "USD",
    blended_rate: Optional[float] = None,
    user_rates: Optional[Dict[str, float]] = None,
    contingency_pct: float = 12.0,
    target_markets: Optional[List[str]] = None,
    scale_tiers: Optional[List[Dict[str, Any]]] = None,
    previous_proposal_text: Optional[str] = None,
    estimation_config: Optional[Dict[str, Any]] = None,
    selected_scenario: str = "Expected",
    proposal_style: str = "voltra",
    user_tax: Optional[str] = None,
    user_jurisdiction: Optional[str] = None,
    logo_path: Optional[str] = None
) -> Dict[str, Any]:
    """
    Primary interface for extracting proposal metadata and full structured content.
    Executes the multi-pass pipeline with zero domain-specific fallbacks.
    """
    key = api_key or os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise ValueError(
            "Gemini API key is required. Please provide it in the sidebar or set the GEMINI_API_KEY environment variable."
        )

    # Execute complete multi-pass generation pipeline
    proposal_doc: ProposalDocument = run_proposal_pipeline(
        document_text=document_text,
        api_key=key,
        vendor_name=default_vendor,
        preferred_model=preferred_model,
        currency=currency,
        blended_rate=blended_rate,
        user_rates=user_rates,
        contingency_pct=contingency_pct,
        target_markets=target_markets,
        scale_tiers=scale_tiers,
        previous_proposal_text=previous_proposal_text,
        estimation_config=estimation_config,
        selected_scenario=selected_scenario,
        proposal_style=proposal_style,
        user_tax=user_tax,
        user_jurisdiction=user_jurisdiction
    )


    data = proposal_doc.to_dict()

    # Populate top-level fields for backwards-compatibility with legacy inspectors
    # Allowed defaults only: today's date from system clock, and empty lists.
    # NO DOMAIN-SPECIFIC FALLBACK STRINGS!
    data["today_date"] = datetime.now().strftime("%B %d, %Y")
    if logo_path:
        data["logo_path"] = logo_path

    return data
