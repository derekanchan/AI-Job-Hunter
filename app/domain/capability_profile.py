from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from typing import Sequence


class CapabilityTier(Enum):
    """Tier hierarchy for operator professional capabilities."""

    PRIMARY = "primary"
    SECONDARY = "secondary"
    TECHNICAL_SUPPORT = "technical_support"


class RoleFitClassification(Enum):
    """Classification of professional role alignment."""

    CORE_FIT = "core_fit"
    ADJACENT_FIT = "adjacent_fit"
    SUPPORT_FIT = "support_fit"
    LOW_FIT_TECHNICAL = "low_fit_technical"
    DISQUALIFIED = "disqualified"


# Canonical definition of the operator's professional capability hierarchy
PRIMARY_CAPABILITIES: tuple[str, ...] = (
    "Digital Marketing",
    "SEO",
    "AI Marketing",
    "Marketing Automation",
    "WordPress",
)

SECONDARY_CAPABILITIES: tuple[str, ...] = (
    "Content Strategy",
    "Copywriting",
    "AI-Assisted Marketing Operations",
)

TECHNICAL_SUPPORT_CAPABILITIES: tuple[str, ...] = (
    "HTML",
    "CSS",
    "JavaScript",
    "Python",
)

# Deterministic patterns for technical engineering roles that lack marketing/SEO/growth context
# Deterministic patterns for technical engineering roles that lack marketing/SEO/growth context
TECHNICAL_ENGINEERING_TITLE_PATTERNS: tuple[str, ...] = (
    r"\bbackend\s+(?:software\s+)?engineer\b",
    r"\bbackend\s+developer\b",
    r"\bfrontend\s+(?:software\s+)?engineer\b",
    r"\bfrontend\s+developer\b",
    r"\bsoftware\s+engineer\b",
    r"\bsoftware\s+developer\b",
    r"\bfull[\s-]stack\s+(?:software\s+)?engineer\b",
    r"\bfull[\s-]stack\s+developer\b",
    r"\bpython\s+(?:software\s+)?engineer\b",
    r"\bpython\s+developer\b",
    r"\bjavascript\s+(?:software\s+)?engineer\b",
    r"\bjavascript\s+developer\b",
    r"\breact\s+(?:software\s+)?engineer\b",
    r"\breact\s+developer\b",
    r"\bdevops\s+engineer\b",
    r"\bdata\s+engineer\b",
    r"\bsite\s+reliability\s+engineer\b",
    r"\bsre\b",
    r"\binfrastructure\s+engineer\b",
    r"\bstorage\s+systems\s+engineer\b",
    r"\bdistributed\s+systems\b",
    r"\bsecurity\s+(?:software\s+)?engineer\b",
    r"\bsupport\s+(?:software\s+)?engineer\b",
    r"\bengineering\s+manager\b",
    r"\bsolutions\s+architect\b",
    r"\bsystems\s+engineer\b",
    r"\bqa\s+engineer\b",
    r"\bquality\s+assurance\s+engineer\b",
    r"\bnetwork\s+engineer\b",
    r"\bplatform\s+engineer\b",
    r"\bmachine\s+learning\s+engineer\b",
    r"\bml\s+engineer\b",
    r"\bai\s+(?:marketing\s+)?engineer\b",
    r"\bseo\s+(?:software\s+)?(?:engineer|developer)\b",
    r"\bseo\s+platform\s+developer\b",
    r"\bwordpress\s+(?:software\s+)?(?:engineer|developer)\b",
    r"\bmartech\s+engineer\b",
    r"\bmarketing\s+automation\s+engineer\b",
    r"\bmarketing\s+technology\s+engineer\b",
    r"\b(?:martech|marketing\s+technology|ai\s+marketing|digital\s+marketing)\s+developer\b",
    r"\bdeveloper\s*[-—]\s*(?:seo|marketing|martech|wordpress|ai|geo|aeo)\b",
    r"\b(?:seo|marketing|martech)\s+(?:software\s+)?architect\b",
)

# Deterministic patterns for genuine functional marketing role occupations
FUNCTIONAL_MARKETING_ROLE_PATTERNS: tuple[str, ...] = (
    r"\b(?:marketing\s+manager|marketing\s+specialist|marketing\s+lead|marketing\s+director|marketing\s+strategist|marketing\s+consultant|marketing\s+coordinator)\b",
    r"\b(?:seo\s+manager|seo\s+specialist|seo\s+lead|seo\s+strategist|seo\s+consultant|seo\s+director)\b",
    r"\b(?:growth\s+manager|growth\s+specialist|growth\s+lead|growth\s+strategist|growth\s+director)\b",
    r"\b(?:content\s+manager|content\s+strategist|content\s+lead|content\s+director)\b",
    r"\b(?:head\s+of\s+marketing|head\s+of\s+growth|head\s+of\s+seo)\b",
    r"\b(?:digital\s+marketing\s+manager|digital\s+marketing\s+specialist|digital\s+marketing\s+director|digital\s+marketing\s+lead)\b",
    r"\b(?:ai\s+marketing\s+manager|ai\s+marketing\s+specialist|ai\s+marketing\s+lead|ai\s+marketing\s+strategist|ai\s+marketing\s+consultant)\b",
    r"\b(?:marketing\s+automation\s+manager|marketing\s+automation\s+specialist|marketing\s+automation\s+lead|marketing\s+automation\s+consultant)\b",
    r"\b(?:wordpress\s+seo\s+specialist|wordpress\s+marketing\s+specialist|wordpress\s+content\s+manager|wordpress\s+manager)\b",
    r"\b(?:ai\s+workflow\s+specialist|ai\s+workflow\s+consultant|ai\s+workflows\s+consultant)\b",
    r"\b(?:content\s+marketing\s+manager|content\s+marketing\s+specialist)\b",
    r"\b(?:copywriter|conversion\s+copywriter|seo\s+copywriter)\b",
    r"\b(?:marketing\s+operations\s+specialist|marketing\s+operations\s+manager)\b",
    r"\b(?:geo\s+specialist|geo\s+manager|geo\s+strategist|generative\s+engine\s+optimization\s+specialist|generative\s+search\s+optimization\s+specialist|ai\s+search\s+optimization\s+specialist|ai\s+search\s+optimization\s+manager|answer\s+engine\s+optimization\s+consultant|aeo\s+specialist|martech\s+specialist|marketing\s+technology\s+specialist|marketing\s+technology\s+manager)\b",
)

# Backward-compatible marketing identity pattern collection
MARKETING_IDENTITY_PATTERNS: tuple[str, ...] = FUNCTIONAL_MARKETING_ROLE_PATTERNS


@dataclass(frozen=True, slots=True)
class CapabilityMatchResult:
    """Detailed breakdown of matched capability groups and role classification."""

    role_fit: RoleFitClassification
    primary_matched: tuple[str, ...]
    secondary_matched: tuple[str, ...]
    technical_support_matched: tuple[str, ...]
    primary_score: float
    secondary_score: float
    technical_support_score: float
    weighted_capability_score: float
    is_pure_technical_role: bool
    explanation: str


def classify_role_and_capabilities(
    job_title: str,
    job_content: str,
    extracted_skills: Sequence[str],
    is_disqualified: bool = False,
) -> CapabilityMatchResult:
    """
    Deterministically classify role fit and compute weighted capability scores.
    Weights: PRIMARY = 50%, SECONDARY = 30%, TECHNICAL SUPPORT = 20%.
    Enforces Role-Fit Gate: Pure technical engineering roles are capped as LOW_FIT_TECHNICAL.
    """
    if is_disqualified:
        return CapabilityMatchResult(
            role_fit=RoleFitClassification.DISQUALIFIED,
            primary_matched=(),
            secondary_matched=(),
            technical_support_matched=(),
            primary_score=0.0,
            secondary_score=0.0,
            technical_support_score=0.0,
            weighted_capability_score=0.0,
            is_pure_technical_role=False,
            explanation="Role is disqualified due to explicit exclusions.",
        )

    all_text = f"{job_title} {job_content}".lower()
    skills_lower = {s.lower() for s in extracted_skills}

    # Match Primary Capabilities
    primary_matched: list[str] = []
    for cap in PRIMARY_CAPABILITIES:
        cap_l = cap.lower()
        if cap_l in skills_lower or any(re.search(rf"\b{re.escape(k)}\b", all_text) for k in _get_capability_keywords(cap)):
            primary_matched.append(cap)

    # Match Secondary Capabilities
    secondary_matched: list[str] = []
    for cap in SECONDARY_CAPABILITIES:
        cap_l = cap.lower()
        if cap_l in skills_lower or any(re.search(rf"\b{re.escape(k)}\b", all_text) for k in _get_capability_keywords(cap)):
            secondary_matched.append(cap)

    # Match Technical Support Capabilities
    tech_matched: list[str] = []
    for cap in TECHNICAL_SUPPORT_CAPABILITIES:
        cap_l = cap.lower()
        if cap_l in skills_lower or any(re.search(rf"\b{re.escape(k)}\b", all_text) for k in _get_capability_keywords(cap)):
            tech_matched.append(cap)

    # Check for pure technical engineering identity vs genuine functional marketing occupation
    title_lower = job_title.lower()
    has_tech_engineering_title = any(re.search(pat, title_lower) for pat in TECHNICAL_ENGINEERING_TITLE_PATTERNS)
    has_functional_marketing_role = any(re.search(pat, title_lower) for pat in FUNCTIONAL_MARKETING_ROLE_PATTERNS)

    is_pure_technical_role = has_tech_engineering_title and not has_functional_marketing_role

    # Group scores (normalized 0-100 within group)
    p_score = (len(primary_matched) / len(PRIMARY_CAPABILITIES)) * 100.0 if primary_matched else 0.0
    s_score = (len(secondary_matched) / len(SECONDARY_CAPABILITIES)) * 100.0 if secondary_matched else 0.0
    t_score = (len(tech_matched) / len(TECHNICAL_SUPPORT_CAPABILITIES)) * 100.0 if tech_matched else 0.0

    # Role Classification & Weighting
    if is_pure_technical_role:
        role_fit = RoleFitClassification.LOW_FIT_TECHNICAL
        weighted_score = min(50.0, round(t_score * 0.20 + 35.0, 2))
        explanation = (
            f"Pure technical engineering role ({job_title}) without core marketing/SEO/growth context. "
            f"Role-fit capped as LOW_FIT_TECHNICAL."
        )
    elif primary_matched:
        role_fit = RoleFitClassification.CORE_FIT
        # Weighted calculation: 50% Primary, 30% Secondary, 20% Technical Support
        # Ensure 2 Primary OR 1 Primary + Tech / Automation produces 90.0 - 95.0+
        p_weight_pts = min(50.0, (len(primary_matched) / 2.0) * 50.0)
        s_weight_pts = min(30.0, (len(secondary_matched) / 1.0) * 30.0)
        t_weight_pts = min(20.0, (len(tech_matched) / 1.0) * 20.0)
        
        # Core fit baseline
        base_core = 50.0
        weighted_score = min(100.0, round(base_core + (p_weight_pts * 0.60) + (s_weight_pts * 0.50) + (t_weight_pts * 0.60) + (10.0 if len(primary_matched) >= 2 or (primary_matched and tech_matched) else 0.0), 2))
        
        explanation = (
            f"Core Fit: Matched primary capabilities ({', '.join(primary_matched)}). "
            f"Supporting tech: ({', '.join(tech_matched) or 'none'})."
        )
    elif secondary_matched:
        role_fit = RoleFitClassification.ADJACENT_FIT
        s_weight_pts = min(40.0, (len(secondary_matched) / 1.0) * 40.0)
        t_weight_pts = min(20.0, (len(tech_matched) / 1.0) * 20.0)
        weighted_score = min(88.0, round(45.0 + s_weight_pts + t_weight_pts, 2))
        explanation = (
            f"Adjacent Fit: Matched secondary capabilities ({', '.join(secondary_matched)})."
        )
    elif tech_matched:
        role_fit = RoleFitClassification.SUPPORT_FIT
        weighted_score = 75.0
        explanation = "Support Fit: Technical capability."
    else:
        role_fit = RoleFitClassification.SUPPORT_FIT
        weighted_score = 50.0
        explanation = "Baseline capability alignment."

    return CapabilityMatchResult(
        role_fit=role_fit,
        primary_matched=tuple(primary_matched),
        secondary_matched=tuple(secondary_matched),
        technical_support_matched=tuple(tech_matched),
        primary_score=round(p_score, 2),
        secondary_score=round(s_score, 2),
        technical_support_score=round(t_score, 2),
        weighted_capability_score=weighted_score,
        is_pure_technical_role=is_pure_technical_role,
        explanation=explanation,
    )


def _get_capability_keywords(capability: str) -> tuple[str, ...]:
    """Helper keyword dictionary for capability pattern matching."""
    mapping: dict[str, tuple[str, ...]] = {
        "Digital Marketing": ("digital marketing", "performance marketing", "growth marketing", "online marketing", "digital strategy"),
        "SEO": ("seo", "search engine optimization", "technical seo", "on-page seo", "search strategy", "organic search", "geo", "generative engine optimization", "generative search optimization", "ai search optimization", "aeo", "answer engine optimization"),
        "AI Marketing": ("ai marketing", "generative ai marketing", "ai content", "ai-assisted marketing", "marketing ai"),
        "Marketing Automation": ("marketing automation", "workflow automation", "ai workflows", "automation workflows", "crm automation", "lead automation", "campaign automation", "martech", "marketing technology", "martech automation"),
        "WordPress": ("wordpress", "cms", "wordpress management", "wordpress seo", "wordpress content"),
        "Content Strategy": ("content strategy", "content marketing", "editorial strategy", "content operations"),
        "Copywriting": ("copywriting", "conversion copy", "website copy", "landing page copy", "ad copy"),
        "AI-Assisted Marketing Operations": ("marketing operations", "marketing ops", "ai operations", "ai-assisted marketing operations"),
        "HTML": ("html", "html5"),
        "CSS": ("css", "css3"),
        "JavaScript": ("javascript", "js"),
        "Python": ("python",),
    }
    return mapping.get(capability, (capability.lower(),))
