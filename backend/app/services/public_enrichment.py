from typing import Optional

import httpx

HEADERS = {"User-Agent": "InternIQ-Verifier/1.0 (https://localhost)"}


async def _fetch_wikidata_claims(qid: str, client: httpx.AsyncClient) -> dict:
    """Fetch LinkedIn company ID (P4264) and employee count (P1128) from Wikidata."""
    out: dict = {}
    if not qid:
        return out
    try:
        resp = await client.get(
            "https://www.wikidata.org/w/api.php",
            params={
                "action": "wbgetentities",
                "ids": qid,
                "props": "claims",
                "format": "json",
            },
        )
        if resp.status_code != 200:
            return out
        claims = ((resp.json().get("entities") or {}).get(qid) or {}).get("claims") or {}

        li_claims = claims.get("P4264") or []
        if li_claims:
            slug = ((li_claims[0].get("mainsnak") or {}).get("datavalue") or {}).get("value")
            if isinstance(slug, str) and slug.strip():
                out["linkedin_url"] = f"https://www.linkedin.com/company/{slug.strip()}/"

        emp_claims = claims.get("P1128") or []
        if emp_claims:
            # Take the last/most recent employee claim
            val = ((emp_claims[-1].get("mainsnak") or {}).get("datavalue") or {}).get("value")
            if isinstance(val, dict) and val.get("amount"):
                num = int(str(val["amount"]).lstrip("+").split(".")[0])
                out["employees"] = f"{num:,} employees"

        hq_claims = claims.get("P159") or []
        if hq_claims:
            hq_id = (((hq_claims[0].get("mainsnak") or {}).get("datavalue") or {}).get("value") or {}).get("id")
            if isinstance(hq_id, str) and hq_id:
                hq_resp = await client.get(
                    "https://www.wikidata.org/w/api.php",
                    params={
                        "action": "wbgetentities",
                        "ids": hq_id,
                        "props": "labels",
                        "languages": "en",
                        "format": "json",
                    },
                )
                if hq_resp.status_code == 200:
                    hq_label = ((((hq_resp.json().get("entities") or {}).get(hq_id) or {}).get("labels") or {}).get("en") or {}).get("value")
                    if hq_label:
                        out["headquarters"] = hq_label
    except Exception:
        pass
    return out


async def fetch_wikipedia_company_summary(company_name: str) -> Optional[dict]:
    """
    Fetch free public company overview + Wikidata LinkedIn/headcount (no API key required).
    Returns {title, description, summary, url, linkedin_url, employees} when matched.
    """
    query = company_name.strip()
    if len(query) < 2:
        return None
    try:
        async with httpx.AsyncClient(timeout=12.0, headers=HEADERS) as client:
            search_resp = await client.get(
                "https://en.wikipedia.org/w/api.php",
                params={
                    "action": "query",
                    "list": "search",
                    "srsearch": query,
                    "srlimit": 3,
                    "format": "json",
                },
            )
            if search_resp.status_code != 200:
                return None
            results = (search_resp.json().get("query") or {}).get("search") or []
            if not results:
                return None

            first_token = query.lower().split()[0]
            chosen_title = None
            for item in results:
                title = item.get("title", "")
                snippet = item.get("snippet", "").lower()
                if first_token in title.lower() and any(
                    kw in snippet
                    for kw in (
                        "company",
                        "corporation",
                        "software",
                        "limited",
                        "inc",
                        "founded",
                        "multinational",
                        "technology",
                        "fintech",
                        "services",
                    )
                ):
                    chosen_title = title
                    break

            if not chosen_title:
                return None

            slug = chosen_title.replace(" ", "_")
            summary_resp = await client.get(
                f"https://en.wikipedia.org/api/rest_v1/page/summary/{slug}"
            )
            if summary_resp.status_code != 200:
                return None
            data = summary_resp.json()
            qid = data.get("wikibase_item")
            wd = await _fetch_wikidata_claims(qid, client) if qid else {}

            return {
                "title": data.get("title"),
                "description": data.get("description"),
                "summary": data.get("extract"),
                "url": (data.get("content_urls") or {}).get("desktop", {}).get("page"),
                "linkedin_url": wd.get("linkedin_url"),
                "employees": wd.get("employees"),
                "headquarters": wd.get("headquarters"),
            }
    except Exception:
        return None
