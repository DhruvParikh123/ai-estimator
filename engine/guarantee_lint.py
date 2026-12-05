"""
Guarantee Lint Engine.
Detects unprovable absolutes and false guarantees ('guarantee', '100%', 'zero-fail',
'zero downtime', 'never fail') unless explicitly requested in the client's requirements.
Rewrites flagged sentences with measurable engineering targets and clear boundary statements.
"""
import re
from typing import List, Tuple, Dict, Any, Optional
from engine_models import GuaranteeLintHit, SectionData

FORBIDDEN_PATTERNS = [
    (r'\bguarantees?\b', "guarantee"),
    (r'\bguaranteed\b', "guaranteed"),
    (r'\b100%\b', "100%"),
    (r'\bzero[- ]fail\b', "zero-fail"),
    (r'\bzero[- ]downtime\b', "zero downtime"),
    (r'\bnever[- ]fail\b', "never fail"),
    (r'\bsub[- ]second\b', "sub-second"),
    (r'\bno\s+degradation\b', "no degradation"),
    (r'\bwithout(?:\s+any)?\s+degradation\b', "without degradation")
]

REWRITE_RULES = [
    (
        r'\bguarantees?\s+100%\s+uptime\b',
        "is engineered to target high availability (targeting 99.9% uptime SLA); external cloud disruptions and upstream carrier outages remain outside vendor control"
    ),
    (
        r'\bguarantees?\s+zero\s+data\s+loss\b',
        "employs multi-zone database replication and automated snapshots designed to minimize data loss risk (targeting RPO < 5 minutes); catastrophic provider-level outages remain outside vendor control"
    ),
    (
        r'\bguarantees?\s+delivery\b',
        "establishes milestone-based sprints designed to target on-time delivery; dependent client reviews and third-party API availability remain outside vendor control"
    ),
    (
        r'\bzero[- ]downtime\b',
        "high-availability rolling updates designed to target continuous service uptime"
    ),
    (
        r'\bzero[- ]fail\b',
        "fault-tolerant automated retry and escalation architecture"
    ),
    (
        r'\bnever[- ]fail\b',
        "resilient multi-tier fail-safe design"
    ),
    (
        r'\b100%\s+compliance\b',
        "rigorous compliance auditing and security controls designed to align fully with mandated standards"
    ),
    (
        r'\b100%\s+test\s+pass\b',
        "comprehensive automated test suites designed to satisfy strict acceptance gate criteria"
    ),
    (
        r'\bguarantees?\b',
        "is designed to target"
    ),
    (
        r'\bguaranteed\b',
        "targeted"
    )
]

def scan_and_sanitize_text(
    text: str,
    client_requirements: str,
    context: str = ""
) -> Tuple[str, List[GuaranteeLintHit]]:
    """
    Scans a string of text. If forbidden terms are found and are not in client_requirements,
    rewrites them with measurable targets and boundary statements.
    """
    if not text:
        return text, []

    hits: List[GuaranteeLintHit] = []
    req_lower = client_requirements.lower()
    
    # Split text into sentences for precision
    sentences = re.split(r'(?<=[.!?])\s+', text)
    new_sentences = []

    for sentence in sentences:
        flagged_term = None
        for pattern, term_name in FORBIDDEN_PATTERNS:
            if re.search(pattern, sentence, re.IGNORECASE):
                # Check if this exact term is part of client requirements
                if term_name.lower() not in req_lower:
                    flagged_term = term_name
                    break

        if flagged_term:
            rewritten = sentence
            for find_pat, replace_text in REWRITE_RULES:
                rewritten = re.sub(find_pat, replace_text, rewritten, flags=re.IGNORECASE)
                
            # If the rewritten sentence still doesn't mention external boundaries, append an engineering caveat
            if "outside vendor control" not in rewritten and "designed to target" in rewritten:
                rewritten = rewritten.rstrip('. ') + " (subject to client dependency fulfillment and third-party provider availability)."

            hits.append(GuaranteeLintHit(
                original_sentence=sentence.strip(),
                rewritten_sentence=rewritten.strip(),
                matched_term=flagged_term,
                context=context
            ))
            new_sentences.append(rewritten)
        else:
            new_sentences.append(sentence)

    return " ".join(new_sentences), hits

def sanitize_proposal_blocks(
    sections: List[SectionData],
    client_requirements: str
) -> Tuple[List[SectionData], List[GuaranteeLintHit]]:
    """
    Recursively scans all blocks in all sections and applies guarantee-lint rewriting.
    """
    all_hits: List[GuaranteeLintHit] = []

    def sanitize_obj(obj: Any, ctx: str) -> Any:
        nonlocal all_hits
        if isinstance(obj, str):
            sanitized, hits = scan_and_sanitize_text(obj, client_requirements, context=ctx)
            all_hits.extend(hits)
            return sanitized
        elif isinstance(obj, list):
            return [sanitize_obj(elem, ctx) for elem in obj]
        elif isinstance(obj, dict):
            return {k: sanitize_obj(v, f"{ctx} -> {k}") for k, v in obj.items()}
        return obj

    sanitized_sections: List[SectionData] = []
    for s in sections:
        clean_blocks = sanitize_obj(s.blocks, f"Section: {s.title}")
        clean_purpose = sanitize_obj(s.purpose, f"Section: {s.title} (purpose)")
        clean_title = sanitize_obj(s.title, f"Section: {s.title} (title)")
        sanitized_sections.append(SectionData(
            id=s.id,
            title=clean_title,
            purpose=clean_purpose,
            blocks=clean_blocks
        ))

    return sanitized_sections, all_hits
