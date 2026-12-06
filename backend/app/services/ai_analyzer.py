import json
import os
import re
from typing import Optional

import httpx

from app.models.schemas import (
    AIAnalysisReport,
    DomainReport,
    LinkedInReport,
    MLScamPrediction,
    OfficeReport,
    RegistryReport,
    ReviewSentimentReport,
    WebsiteReport,
)


def _extract_json_block(text: str) -> Optional[dict]:
    """Parse JSON from raw model output, stripping markdown code fences if present."""
    cleaned = text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.S)
    if fence_match:
        cleaned = fence_match.group(1)
    else:
        brace_match = re.search(r"(\{.*\})", cleaned, re.S)
        if brace_match:
            cleaned = brace_match.group(1)
    try:
        return json.loads(cleaned)
    except Exception:
        return None


def _build_analysis_prompt(
    company_name: str,
    website_url: str,
    domain: DomainReport,
    website: WebsiteReport,
    office: OfficeReport,
    linkedin: LinkedInReport,
    registry: RegistryReport,
    reviews: Optional[ReviewSentimentReport] = None,
    ml_scam: Optional[MLScamPrediction] = None,
) -> str:
    review_snippets = [
        {
            "platform": r.platform,
            "rating": r.rating,
            "sentiment": r.sentiment,
            "snippet": r.snippet[:140],
        }
        for r in (reviews.reviews if reviews else [])[:15]
    ]
    facts = {
        "company_name": company_name,
        "website_url": website_url,
        "domain_age_days": domain.domain_age_days,
        "registrar": domain.registrar,
        "ssl_valid": domain.ssl_valid,
        "has_mx": domain.has_mx_records,
        "has_spf": domain.has_spf_record,
        "has_dmarc": domain.has_dmarc_record,
        "website_title": website.title,
        "website_description": website.description,
        "official_emails": website.official_domain_emails[:5],
        "free_webmail_emails": website.free_webmail_emails[:5],
        "phones": website.phones[:5],
        "addresses": website.addresses[:5],
        "red_flags_detected": website.red_flags,
        "linkedin_url": linkedin.profile_url,
        "linkedin_status": linkedin.status,
        "linkedin_size": linkedin.followers_or_size,
        "linkedin_summary": linkedin.summary,
        "office_verified": office.is_verified,
        "office_address": office.verified_address or office.raw_address,
        "registry_cin": registry.cin,
        "registry_status": registry.company_status,
        "registry_license_status": registry.license_status,
        "registry_gstin": registry.gstin,
        "registry_msme": registry.msme_udyam_id,
        "reviews_summary": {
            "total_analyzed": reviews.total_reviews if reviews else 0,
            "average_rating": reviews.average_rating if reviews else None,
            "overall_sentiment": reviews.overall_sentiment if reviews else "Unknown",
            "positive": reviews.positive_count if reviews else 0,
            "neutral": reviews.neutral_count if reviews else 0,
            "negative": reviews.negative_count if reviews else 0,
            "scam_keywords": reviews.scam_keywords_found if reviews else [],
            "all_snippets": review_snippets,
        },
        "ml_scam_models": {
            "random_forest_scam_prob": ml_scam.random_forest_scam_prob if ml_scam else None,
            "xgboost_scam_prob": ml_scam.xgboost_scam_prob if ml_scam else None,
            "risk_label": ml_scam.risk_label if ml_scam else None,
            "signals": ml_scam.top_signals if ml_scam else [],
        },
    }

    return (
        "You are a senior internship & corporate due-diligence analyst. "
        "Cross-verify ALL collected facts below — including technical domain/SSL/DNS, corporate registry, "
        "LinkedIn, physical office, Random Forest & XGBoost scam scores, AND ALL employee/intern reviews "
        "from Glassdoor, AmbitionBox, Indeed, Google Reviews, and Scam/Intern Reports. "
        "NEVER guess or invent CIN, GSTIN, MSME Udyam, incorporation dates, or director names if they are not in the facts. "
        "Return ONLY a valid JSON object (no extra text) with these keys:\n"
        '- "legitimacy_assessment": thorough 3-4 sentence cross-verified verdict explaining strengths, contradictions, and scam risk.\n'
        '- "review_consensus": 2-3 sentence synthesis of what all the collected Glassdoor/AmbitionBox/Indeed/Google/scam reviews say about work culture, pay, and legitimacy.\n'
        '- "inferred_industry": short industry label or null.\n'
        '- "inferred_headquarters": city, state, country string or null.\n'
        '- "positive_signals": list of up to 6 concise bullet strings.\n'
        '- "risk_signals": list of up to 6 concise bullet strings (empty list if none).\n'
        '- "verification_checklist": list of 3 concrete verification steps an intern should check before accepting.\n'
        '- "recommendation_for_student": 1 clear actionable sentence for an internship applicant.\n\n'
        f"Collected facts:\n{json.dumps(facts, ensure_ascii=False)}"
    )


async def _call_gemini(prompt: str, api_key: str) -> tuple[str, str]:
    models = ["gemini-3-flash-preview", "gemini-3.1-flash-lite-preview"]
    last_exc: Optional[Exception] = None
    async with httpx.AsyncClient(timeout=30.0) as client:
        for model in models:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
            try:
                resp = await client.post(
                    url,
                    json={
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {
                            "temperature": 0.2,
                            "responseMimeType": "application/json",
                        },
                    },
                )
                if resp.status_code == 200:
                    data = resp.json()
                    parts = data["candidates"][0]["content"]["parts"]
                    text = "\n".join(p.get("text", "") for p in parts if p.get("text"))
                    return text, model
                resp.raise_for_status()
            except Exception as exc:
                last_exc = exc
    raise last_exc or RuntimeError("Gemini request failed")


async def _call_openai_compatible(prompt: str, api_key: str, base_url: str, model: str) -> tuple[str, str]:
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            f"{base_url.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={
                "model": model,
                "temperature": 0.2,
                "messages": [{"role": "user", "content": prompt}],
            },
        )
    resp.raise_for_status()
    text = resp.json()["choices"][0]["message"]["content"]
    return text, model


async def _call_anthropic(prompt: str, api_key: str) -> tuple[str, str]:
    model = "claude-3-5-haiku-latest"
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json",
            },
            json={
                "model": model,
                "max_tokens": 600,
                "temperature": 0.2,
                "messages": [{"role": "user", "content": prompt}],
            },
        )
    resp.raise_for_status()
    text = resp.json()["content"][0]["text"]
    return text, model


async def _call_ollama(prompt: str, base_url: str) -> tuple[str, str]:
    model = os.getenv("OLLAMA_MODEL", "llama3.2").strip() or "llama3.2"
    async with httpx.AsyncClient(timeout=25.0) as client:
        resp = await client.post(
            f"{base_url.rstrip('/')}/api/chat",
            json={
                "model": model,
                "stream": False,
                "format": "json",
                "messages": [{"role": "user", "content": prompt}],
            },
        )
    resp.raise_for_status()
    text = resp.json()["message"]["content"]
    return text, model


def _local_rule_based_analysis(
    company_name: str,
    domain: DomainReport,
    website: WebsiteReport,
    office: OfficeReport,
    linkedin: LinkedInReport,
    registry: RegistryReport,
    reviews: Optional[ReviewSentimentReport] = None,
) -> AIAnalysisReport:
    """Zero-key, zero-limit deterministic fallback analyst when no AI API or Ollama is available."""
    positives: list[str] = []
    risks: list[str] = []

    if domain.domain_age_days and domain.domain_age_days >= 730:
        positives.append(f"Established domain ({round(domain.domain_age_days / 365, 1)} years old)")
    elif domain.domain_age_days is not None and domain.domain_age_days < 180:
        risks.append(f"Very new domain ({domain.domain_age_days} days old)")

    if domain.ssl_valid:
        positives.append("Valid HTTPS/SSL certificate")
    else:
        risks.append("Missing or invalid SSL certificate")

    if website.official_domain_emails:
        positives.append("Uses official company domain email(s)")
    elif website.free_webmail_emails:
        risks.append("Uses free webmail (Gmail/Yahoo) instead of corporate email")

    if linkedin.is_verified and linkedin.profile_url:
        positives.append("Verified LinkedIn company profile")
    else:
        risks.append("LinkedIn company profile not verified")

    if office.is_verified:
        positives.append("Physical office address verified on map")
    else:
        risks.append("Physical office address could not be verified")

    if registry.company_status and registry.company_status.lower() == "active":
        positives.append("Active corporate registration status")
    elif registry.company_status and "strike" in registry.company_status.lower():
        risks.append(f"Company registry status: {registry.company_status}")

    if website.red_flags:
        risks.append(f"Detected {len(website.red_flags)} internship scam red flag(s)")

    hq = ", ".join(p for p in [office.city, office.state, office.country] if p) or None
    if len(positives) >= 3 and not website.red_flags:
        assessment = (
            f"{company_name} shows strong legitimacy signals across domain history, web presence, "
            "and verifiable company details with no internship scam red flags detected."
        )
        advice = "Signals look positive; still verify your offer letter via an official company domain email."
    elif website.red_flags or len(risks) >= 3:
        assessment = (
            f"{company_name} has multiple unverified signals or risk indicators. "
            "Proceed cautiously before sharing personal documents or paying any fees."
        )
        advice = "Do not pay any registration/training fee and request an official video interview."
    else:
        assessment = (
            f"{company_name} has moderate verification signals. Some public details were found, "
            "while corporate registry or office records remain partially unverified."
        )
        advice = "Confirm the recruiter's official email and interview with a verifiable team member."

    review_consensus = None
    if reviews and reviews.total_reviews > 0:
        rating_str = f" (avg {reviews.average_rating}/5)" if reviews.average_rating else ""
        review_consensus = (
            f"Analyzed {reviews.total_reviews} public reviews across Glassdoor, AmbitionBox, Indeed, and Google{rating_str}: "
            f"{reviews.positive_count} positive, {reviews.neutral_count} neutral, {reviews.negative_count} negative."
        )

    return AIAnalysisReport(
        status="analyzed",
        provider="InternIQ Local Engine (Zero-Key)",
        model="rule-based-v1",
        legitimacy_assessment=assessment,
        inferred_industry=linkedin.industry,
        inferred_headquarters=hq,
        positive_signals=positives[:6],
        risk_signals=risks[:6],
        review_consensus=review_consensus,
        verification_checklist=[
            f"Confirm recruiter email ends with @{domain.domain} (never Gmail/Yahoo).",
            "Verify your offer letter has an authorized HR signature and does not ask for any fee.",
            "Cross-check the interviewer's profile on the company's official LinkedIn page.",
        ],
        recommendation_for_student=advice,
        notes=["Analyzed locally with zero API keys and no rate limits."],
    )


async def analyze_with_ai(
    company_name: str,
    website_url: str,
    domain: DomainReport,
    website: WebsiteReport,
    office: OfficeReport,
    linkedin: LinkedInReport,
    registry: RegistryReport,
    reviews: Optional[ReviewSentimentReport] = None,
    ml_scam: Optional[MLScamPrediction] = None,
) -> AIAnalysisReport:
    """Run deep AI legitimacy analysis with automatic fallback to Local Ollama or zero-key Local Engine."""
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    openai_key = os.getenv("OPENAI_API_KEY", "").strip()
    anthropic_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    ollama_url = os.getenv("OLLAMA_BASE_URL", "").strip() or "http://localhost:11434"

    prompt = _build_analysis_prompt(
        company_name, website_url, domain, website, office, linkedin, registry, reviews, ml_scam
    )
    provider_label = ""
    raw_text = ""
    model_used = ""

    providers: list[tuple[str, str]] = []
    if gemini_key:
        providers.append(("gemini", gemini_key))
    if groq_key:
        providers.append(("groq", groq_key))
    if openai_key:
        providers.append(("openai", openai_key))
    if anthropic_key:
        providers.append(("anthropic", anthropic_key))
    providers.append(("ollama", ollama_url))

    for kind, cred in providers:
        try:
            if kind == "gemini":
                provider_label = "Google Gemini (Free Tier)"
                raw_text, model_used = await _call_gemini(prompt, cred)
            elif kind == "groq":
                provider_label = "Groq (Free Tier)"
                raw_text, model_used = await _call_openai_compatible(
                    prompt, cred, "https://api.groq.com/openai/v1", "llama-3.3-70b-versatile"
                )
            elif kind == "openai":
                provider_label = "OpenAI GPT"
                raw_text, model_used = await _call_openai_compatible(
                    prompt, cred, "https://api.openai.com/v1", "gpt-4o-mini"
                )
            elif kind == "anthropic":
                provider_label = "Anthropic Claude"
                raw_text, model_used = await _call_anthropic(prompt, cred)
            elif kind == "ollama":
                provider_label = "Local Ollama (Zero-Key)"
                raw_text, model_used = await _call_ollama(prompt, cred)

            parsed = _extract_json_block(raw_text)
            if parsed:
                return AIAnalysisReport(
                    status="analyzed",
                    provider=provider_label,
                    model=model_used,
                    legitimacy_assessment=parsed.get("legitimacy_assessment"),
                    inferred_industry=parsed.get("inferred_industry"),
                    inferred_headquarters=parsed.get("inferred_headquarters"),
                    fetched_cin=parsed.get("fetched_cin"),
                    fetched_company_status=parsed.get("fetched_company_status"),
                    fetched_incorporation_date=parsed.get("fetched_incorporation_date"),
                    fetched_directors=[str(x) for x in (parsed.get("fetched_directors") or [])][:5],
                    fetched_registered_address=parsed.get("fetched_registered_address"),
                    fetched_gstin=parsed.get("fetched_gstin"),
                    fetched_msme_udyam=parsed.get("fetched_msme_udyam"),
                    fetched_linkedin_url=parsed.get("fetched_linkedin_url"),
                    fetched_linkedin_size=parsed.get("fetched_linkedin_size"),
                    positive_signals=[str(x) for x in (parsed.get("positive_signals") or [])][:6],
                    risk_signals=[str(x) for x in (parsed.get("risk_signals") or [])][:6],
                    review_consensus=parsed.get("review_consensus"),
                    verification_checklist=[str(x) for x in (parsed.get("verification_checklist") or [])][:4],
                    recommendation_for_student=parsed.get("recommendation_for_student"),
                    notes=[f"Analyzed live using {provider_label} ({model_used})."],
                )
        except Exception:
            continue

    return _local_rule_based_analysis(company_name, domain, website, office, linkedin, registry, reviews)
