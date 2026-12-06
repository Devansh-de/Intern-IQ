import os
import re
from typing import Optional

import httpx

from app.models.schemas import LinkedInReport
from app.services.public_enrichment import fetch_wikipedia_company_summary


def _infer_industry(title: Optional[str], description: Optional[str]) -> Optional[str]:
    """Infer industry category from crawled website title and description."""
    text = f"{title or ''} {description or ''}".lower()
    if not text.strip():
        return None
    mapping = [
        (("e-commerce", "ecommerce", "retail commerce", "online store", "marketplace"), "E-Commerce & Retail Technology"),
        (("fintech", "payment", "banking", "upi", "lending", "insurance"), "FinTech & Financial Services"),
        (("edtech", "learning", "courses", "university", "students", "training"), "EdTech & Education"),
        (("healthtech", "healthcare", "medical", "pharma", "clinic", "hospital"), "Healthcare & MedTech"),
        (("ai", "machine learning", "cloud", "saas", "software", "technology", "it services", "platform"), "Software & Information Technology"),
        (("consulting", "advisory", "outsourcing"), "Consulting & Professional Services"),
        (("manufacturing", "industrial", "automotive", "engineering"), "Manufacturing & Engineering"),
    ]
    for keywords, label in mapping:
        if any(kw in text for kw in keywords):
            return label
    return None


def _extract_metrics_from_snippet(text: str) -> tuple[Optional[str], Optional[str]]:
    """Parse employee count or follower strings from search snippets."""
    followers = None
    emp_match = re.search(r"(\d[\d,+]*\s+(?:employees|followers|associates))", text, re.I)
    if emp_match:
        followers = emp_match.group(1)

    industry = None
    ind_match = re.search(r"Industry:\s*([A-Za-z &/,]+)", text, re.I)
    if ind_match:
        industry = ind_match.group(1).strip()

    return followers, industry


async def _search_via_serper(company_name: str, domain: str, api_key: str) -> Optional[LinkedInReport]:
    """Query Serper.dev Google Search API for LinkedIn company metadata."""
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(
                "https://google.serper.dev/search",
                headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
                json={"q": f'site:linkedin.com/company "{company_name}" OR "{domain}"', "num": 3},
            )
        if resp.status_code != 200:
            return None
        organic = resp.json().get("organic") or []
        for item in organic:
            link = item.get("link", "")
            if "linkedin.com/company" in link.lower():
                snippet = item.get("snippet", "")
                followers, industry = _extract_metrics_from_snippet(snippet)
                return LinkedInReport(
                    profile_url=link.split("?")[0],
                    company_title=item.get("title", "").replace(" | LinkedIn", "").strip(),
                    summary=snippet,
                    industry=industry,
                    followers_or_size=followers,
                    website_match=domain.lower() in snippet.lower() or company_name.lower().split()[0] in link.lower(),
                    is_verified=True,
                    status="verified",
                    source="serper_search_api",
                    notes=["Fetched company profile summary from indexed search metadata."],
                )
    except Exception:
        pass
    return None


async def _search_via_tavily(company_name: str, domain: str, api_key: str) -> Optional[LinkedInReport]:
    """Query Tavily Search API for LinkedIn company metadata."""
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(
                "https://api.tavily.com/search",
                json={
                    "api_key": api_key,
                    "query": f'site:linkedin.com/company "{company_name}" {domain}',
                    "max_results": 3,
                },
            )
        if resp.status_code != 200:
            return None
        for item in resp.json().get("results") or []:
            link = item.get("url", "")
            if "linkedin.com/company" in link.lower():
                content = item.get("content", "")
                followers, industry = _extract_metrics_from_snippet(content)
                return LinkedInReport(
                    profile_url=link.split("?")[0],
                    company_title=item.get("title", "").replace(" | LinkedIn", "").strip(),
                    summary=content[:320],
                    industry=industry,
                    followers_or_size=followers,
                    website_match=domain.lower() in content.lower() or company_name.lower().split()[0] in link.lower(),
                    is_verified=True,
                    status="verified",
                    source="tavily_search_api",
                    notes=["Fetched company profile summary from Tavily search metadata."],
                )
    except Exception:
        pass
    return None


async def check_linkedin(
    company_name: str,
    domain: str,
    discovered_linkedin_url: Optional[str],
    website_title: Optional[str] = None,
    website_description: Optional[str] = None,
) -> LinkedInReport:
    """Resolve LinkedIn presence via configured Search API or website discovery."""
    serper_key = os.getenv("SERPER_API_KEY", "").strip()
    if serper_key:
        res = await _search_via_serper(company_name, domain, serper_key)
        if res:
            return res

    tavily_key = os.getenv("TAVILY_API_KEY", "").strip()
    if tavily_key:
        res = await _search_via_tavily(company_name, domain, tavily_key)
        if res:
            return res

    wiki = await fetch_wikipedia_company_summary(company_name)
    inferred_industry = (wiki or {}).get("description") or _infer_industry(website_title, website_description)
    employees = (wiki or {}).get("employees")
    resolved_linkedin_url = discovered_linkedin_url or (wiki or {}).get("linkedin_url")

    if resolved_linkedin_url:
        slug = resolved_linkedin_url.rstrip("/").split("/")[-1].replace("-", " ").title()
        first_token = company_name.lower().split()[0]
        matches_name = first_token in resolved_linkedin_url.lower()
        notes = []
        if discovered_linkedin_url:
            notes.append("Official LinkedIn link found on company website.")
        else:
            notes.append("Official LinkedIn link resolved via public Wikidata registry.")
        if wiki:
            notes.append("Company profile enriched via public Wikipedia & Wikidata APIs.")
        return LinkedInReport(
            profile_url=resolved_linkedin_url,
            company_title=(wiki or {}).get("title") or slug or company_name,
            summary=(wiki or {}).get("summary") or website_description or f"LinkedIn profile linked directly from {domain}.",
            industry=inferred_industry,
            followers_or_size=employees,
            website_match=matches_name,
            is_verified=True,
            status="verified" if (discovered_linkedin_url and wiki) else "discovered_from_website",
            source="website_and_wikidata" if (discovered_linkedin_url and wiki) else ("wikidata_public" if not discovered_linkedin_url else "website_discovery"),
            notes=notes,
        )

    return LinkedInReport(
        profile_url=None,
        company_title=(wiki or {}).get("title") or website_title,
        summary=(wiki or {}).get("summary"),
        industry=inferred_industry,
        followers_or_size=employees,
        is_verified=False,
        status="limited_without_search_api" if not (serper_key or tavily_key) else "not_found",
        source="wikipedia_public" if wiki else "none",
        notes=[
            "No LinkedIn link was found on the company website.",
            *(["Enriched company overview via public Wikipedia API."] if wiki else []),
        ],
    )
