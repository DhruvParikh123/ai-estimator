"""
Requirements Modeling and Platform Decision Architecture.
Implements Phase 2 of the Proposal Generation Engine:
- Distinguishes explicit client requirements, proposed decisions, optional recommendations,
  excluded features, unresolved decisions, and approved scope deviations.
- Represents platform scope independently: Pet Owner iOS, Pet Owner Android,
  Dog Walker iOS, Dog Walker Android, Web Admin Portal, and GPS Tracking behavior.
- Preserves requirement-to-source traceability.
"""
from dataclasses import dataclass, field
from enum import Enum
from typing import List, Dict, Any, Optional, Set, Tuple
import re


class RequirementType(str, Enum):
    EXPLICIT_REQUIREMENT = "explicit_requirement"
    PROPOSED_DECISION = "proposed_decision"
    OPTIONAL_RECOMMENDATION = "optional_recommendation"
    EXCLUDED_FEATURE = "excluded_feature"
    UNRESOLVED_DECISION = "unresolved_decision"
    APPROVED_ALTERNATIVE = "approved_alternative"


class PlatformTarget(str, Enum):
    MOBILE_IOS = "mobile_ios"
    MOBILE_ANDROID = "mobile_android"
    ADMIN_WEB_PORTAL = "admin_web_portal"
    PUBLIC_WEB = "public_web"
    DESKTOP = "desktop"
    BACKEND_API = "backend_api"
    # Backward compatibility aliases
    PET_OWNER_IOS = "mobile_ios"
    PET_OWNER_ANDROID = "mobile_android"
    WALKER_IOS = "mobile_ios"
    WALKER_ANDROID = "mobile_android"


class DeliveryApproach(str, Enum):
    NATIVE_MOBILE = "native_mobile"          # Native iOS (Swift) & Android (Kotlin)
    CROSS_PLATFORM = "cross_platform"        # React Native / Flutter with native device bridges
    PWA = "pwa"                              # Progressive Web App in mobile browser
    RESPONSIVE_WEB = "responsive_web"        # Web Portal (desktop & tablet)
    HYBRID = "hybrid"                        # Native mobile + Web admin portal


class GPSTrackingMode(str, Enum):
    CONTINUOUS_BACKGROUND = "continuous_background"    # Continuous background location tracking
    FOREGROUND_ONLY = "foreground_only"                # Checkpoints while app is open
    DISCRETE_CHECKPOINTS = "discrete_checkpoints"      # Point-in-time check-ins
    NONE = "none"


@dataclass
class StructuredRequirement:
    id: str
    text: str
    req_type: RequirementType
    source_quote_short: str = ""
    target_platforms: List[PlatformTarget] = field(default_factory=list)
    gps_tracking_mode: GPSTrackingMode = GPSTrackingMode.NONE
    is_mandatory: bool = True
    approval_reference: Optional[str] = None
    notes: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "text": self.text,
            "req_type": self.req_type.value,
            "source_quote_short": self.source_quote_short,
            "target_platforms": [p.value for p in self.target_platforms],
            "gps_tracking_mode": self.gps_tracking_mode.value,
            "is_mandatory": self.is_mandatory,
            "approval_reference": self.approval_reference,
            "notes": self.notes
        }


@dataclass
class PlatformArchitectureScope:
    """
    Authoritative platform delivery decisions approved for the proposal.
    """
    selected_approach: DeliveryApproach
    mobile_platforms: List[str] = field(default_factory=list)
    web_platforms: List[str] = field(default_factory=list)
    pet_owner_platforms: List[str] = field(default_factory=list)  # backward compat
    walker_platforms: List[str] = field(default_factory=list)     # backward compat
    admin_portal_included: bool = True
    gps_mode: GPSTrackingMode = GPSTrackingMode.NONE
    native_binaries_in_scope: bool = False
    app_store_distribution: bool = False
    approved_deviations: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "selected_approach": self.selected_approach.value,
            "mobile_platforms": self.mobile_platforms,
            "web_platforms": self.web_platforms,
            "pet_owner_platforms": self.pet_owner_platforms,
            "walker_platforms": self.walker_platforms,
            "admin_portal_included": self.admin_portal_included,
            "gps_mode": self.gps_mode.value,
            "native_binaries_in_scope": self.native_binaries_in_scope,
            "app_store_distribution": self.app_store_distribution,
            "approved_deviations": self.approved_deviations
        }


def analyze_document_platform_requirements(
    document_text: str,
    raw_requirements: Optional[List[Any]] = None
) -> Tuple[List[StructuredRequirement], PlatformArchitectureScope]:
    """
    Deterministically analyzes raw document text and extracted requirement items
    to classify client requirements, target platforms, and GPS tracking demands.
    """
    doc_lower = document_text.lower()
    structured: List[StructuredRequirement] = []

    # Detect explicit platform demands
    has_ios = any(k in doc_lower for k in ["ios", "apple app store", "iphone", "ipad", "swift"])
    has_android = any(k in doc_lower for k in ["android", "google play", "play store", "kotlin"])
    has_generic_mobile = any(k in doc_lower for k in ["mobile app", "native app", "mobile application", "mobile client", "cross-platform", "react native", "flutter"])
    has_admin_portal = any(k in doc_lower for k in ["admin portal", "web-based administration", "administration portal", "admin dashboard", "operations portal", "management console"])
    has_continuous_gps = any(k in doc_lower for k in ["real-time gps", "real time gps", "live gps", "background gps", "continuous gps", "background tracking", "live telemetry"])
    has_explicit_pwa_demand = any(k in doc_lower for k in ["progressive web application", "pwa preferred", "deliver as a pwa", "pwa only", "mobile web app"])
    has_approved_pwa_waiver = any(k in doc_lower for k in ["approved pwa alternative", "scope change cr-", "pwa approved by client", "waiver of native app", "approved deviation: pwa"])

    mobile_targets: List[str] = []
    if has_ios or has_generic_mobile:
        mobile_targets.append("iOS")
    if has_android or has_generic_mobile:
        mobile_targets.append("Android")

    # 1. Map extracted requirements
    req_counter = 1
    if raw_requirements:
        for r in raw_requirements:
            rid = getattr(r, "id", None) or (r.get("id") if isinstance(r, dict) else f"REQ-{req_counter:02d}")
            rtext = getattr(r, "text", None) or (r.get("text") if isinstance(r, dict) else str(r))
            quote = getattr(r, "source_quote_short", None) or (r.get("source_quote_short") if isinstance(r, dict) else "")
            
            rt_lower = rtext.lower()
            platforms: List[PlatformTarget] = []
            gps_mode = GPSTrackingMode.NONE

            if ("ios" in rt_lower or "mobile" in rt_lower or has_generic_mobile) and ("admin" not in rt_lower):
                platforms.append(PlatformTarget.MOBILE_IOS)
            if ("android" in rt_lower or "mobile" in rt_lower or has_generic_mobile) and ("admin" not in rt_lower):
                platforms.append(PlatformTarget.MOBILE_ANDROID)
            if any(k in rt_lower for k in ["admin", "portal", "dashboard", "console"]):
                platforms.append(PlatformTarget.ADMIN_WEB_PORTAL)
            if any(k in rt_lower for k in ["public", "web app", "website", "customer portal"]):
                platforms.append(PlatformTarget.PUBLIC_WEB)

            if any(k in rt_lower for k in ["gps", "tracking", "telemetry", "route"]):
                gps_mode = GPSTrackingMode.CONTINUOUS_BACKGROUND if has_continuous_gps else GPSTrackingMode.FOREGROUND_ONLY

            # Detect requirement type
            req_type = RequirementType.EXPLICIT_REQUIREMENT
            if any(k in rt_lower for k in ["optional", "nice to have", "phase 2 recommendation", "future"]):
                req_type = RequirementType.OPTIONAL_RECOMMENDATION
            elif any(k in rt_lower for k in ["excluded", "out of scope", "not in scope"]):
                req_type = RequirementType.EXCLUDED_FEATURE
            elif any(k in rt_lower for k in ["tbd", "unresolved", "pending client", "open question"]):
                req_type = RequirementType.UNRESOLVED_DECISION

            structured.append(StructuredRequirement(
                id=str(rid),
                text=str(rtext),
                req_type=req_type,
                source_quote_short=str(quote),
                target_platforms=platforms,
                gps_tracking_mode=gps_mode,
                is_mandatory=(req_type == RequirementType.EXPLICIT_REQUIREMENT)
            ))
            req_counter += 1

    # 2. Determine authoritative platform architecture scope
    is_native_requested = (len(mobile_targets) > 0 and not has_explicit_pwa_demand)

    if is_native_requested and not has_approved_pwa_waiver:
        selected_approach = DeliveryApproach.CROSS_PLATFORM
        native_binaries = True
        app_store = True
        deviations = []
    elif has_explicit_pwa_demand or has_approved_pwa_waiver:
        selected_approach = DeliveryApproach.PWA
        native_binaries = False
        app_store = False
        deviations = ["Client approved PWA delivery model"] if has_approved_pwa_waiver else []
    else:
        selected_approach = DeliveryApproach.RESPONSIVE_WEB
        native_binaries = False
        app_store = False
        deviations = []

    arch_scope = PlatformArchitectureScope(
        selected_approach=selected_approach,
        mobile_platforms=mobile_targets,
        web_platforms=["Web Portal"] if (has_admin_portal or "web" in doc_lower) else [],
        pet_owner_platforms=mobile_targets,
        walker_platforms=mobile_targets,
        admin_portal_included=has_admin_portal or ("portal" in doc_lower or "admin" in doc_lower),
        gps_mode=GPSTrackingMode.CONTINUOUS_BACKGROUND if has_continuous_gps else (GPSTrackingMode.FOREGROUND_ONLY if "gps" in doc_lower else GPSTrackingMode.NONE),
        native_binaries_in_scope=native_binaries,
        app_store_distribution=app_store,
        approved_deviations=deviations
    )

    return structured, arch_scope
