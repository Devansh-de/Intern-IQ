import asyncio
import json
import os
import re
from pathlib import Path
from typing import Optional

import httpx

from app.models.schemas import RegistryReport

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "mca_sample.json"

CIN_PATTERN = re.compile(r"^[LU][0-9]{5}[A-Z]{2}[0-9]{4}[A-Z]{3}[0-9]{6}$")
CIN_SEARCH_RE = re.compile(r"\b([LU][0-9]{5}[A-Z]{2}[0-9]{4}[A-Z]{3}[0-9]{6})\b")
GSTIN_PATTERN = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$")
GSTIN_SEARCH_RE = re.compile(r"\b([0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1})\b")
UDYAM_PATTERN = re.compile(r"^UDYAM-[A-Z]{2}-\d{2}-\d{7}$")
UDYAM_SEARCH_RE = re.compile(r"\b(UDYAM-[A-Z]{2}-\d{2}-\d{7})\b", re.I)
INCORP_DATE_RE = re.compile(
    r"(?:incorporated|incorporation|date of incorporation|registered on)\s*(?:on|:)?\s*"
    r"([0-9]{1,2}\s+[A-Za-z]+,?\s+[0-9]{4}|[0-9]{4}-[0-9]{2}-[0-9]{2}|[0-9]{2}/[0-9]{2}/[0-9]{4})",
    re.I,
)
REG_ADDR_RE = re.compile(
    r"\bAddress\s*(?::|\-|\s+(?=(?:\d|C/O|No\.|Plot|Flat|Floor|H\.?No|Door|Building|Tower|Shop|Office|Suite|Sector)))"
    r"\s*([A-Z0-9#][^.\n]{12,180}(?:\.[^.\n]{3,60})?)",
    re.I,
)
_BAD_ADDR_WORDS = ("date of incorporation", "company details", "registration number", "authorized capital", "paid up capital", "signatories")
DIRECTORS_RE = re.compile(
    r"\b(?:Current\s+board\s+members\s*&\s*)?Directors?\s*(?:of\s+[^.:]+?)?\s*(?:are|is|:)\s*([A-Za-z][A-Za-z .,&'-]{3,220})",
    re.I,
)


def is_valid_cin_format(cin: Optional[str]) -> bool:
    return bool(cin and CIN_PATTERN.match(cin.strip().upper()))


def is_valid_gstin_format(gstin: Optional[str]) -> bool:
    return bool(gstin and GSTIN_PATTERN.match(gstin.strip().upper()))


def is_valid_udyam_format(udyam: Optional[str]) -> bool:
    return bool(udyam and UDYAM_PATTERN.match(udyam.strip().upper()))


def _load_seed_records() -> list[dict]:
    if not DATA_PATH.exists():
        return []
    try:
        return json.loads(DATA_PATH.read_text(encoding="utf-8"))
    except Exception:
        return []


def _match_seed_record(company_name: str, domain: str, extracted_cin: Optional[str]) -> Optional[dict]:
    records = _load_seed_records()
    norm_name = company_name.lower().strip()
    norm_domain = domain.lower().strip()

    for rec in records:
        if extracted_cin and rec.get("cin") == extracted_cin:
            return rec
        if rec.get("domain", "").lower() == norm_domain:
            return rec
        aliases = [a.lower() for a in rec.get("aliases", [])]
        if norm_name == rec.get("company_name", "").lower() or norm_name in aliases:
            return rec
        # Partial token match for common short names like "Infosys" -> "Infosys Limited"
        if any(norm_name in a or a in norm_name for a in aliases if len(a) >= 3):
            return rec
    return None


async def _query_live_kyb_api(
    company_name: str,
    extracted_cin: Optional[str],
    extracted_gstin: Optional[str],
    api_key: str,
    provider_url: str,
) -> Optional[RegistryReport]:
    """
    Call an external Indian KYB endpoint (e.g. Sandbox.co.in / Surepass) if configured.
    Expects JSON fields matching standard MCA/GST/MSME company lookup responses.
    """
    if not provider_url:
        return None
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                provider_url,
                headers={"Authorization": f"Bearer {api_key}", "x-api-key": api_key},
                json={
                    "company_name": company_name,
                    "cin": extracted_cin,
                    "gstin": extracted_gstin,
                },
            )
        if resp.status_code != 200:
            return None
        payload = resp.json()
        data = payload.get("data", payload)
        cin = data.get("cin") or extracted_cin
        status = data.get("company_status") or data.get("status") or "Unknown"
        license_status = "Active" if status.lower() == "active" else ("Expired" if "strike" in status.lower() or "expired" in status.lower() else "Inactive")
        return RegistryReport(
            cin=cin,
            cin_format_valid=is_valid_cin_format(cin),
            company_status=status,
            incorporation_date=data.get("incorporation_date") or data.get("date_of_incorporation"),
            company_class=data.get("company_class"),
            registered_address=data.get("registered_address"),
            directors=data.get("directors") or [],
            license_status=license_status,
            msme_udyam_id=data.get("msme_udyam_id") or data.get("udyam_number"),
            msme_status=data.get("msme_status") or ("Registered" if data.get("udyam_number") else "Not Found"),
            gstin=data.get("gstin") or extracted_gstin,
            gst_status=data.get("gst_status") or ("Active" if data.get("gstin") else "Not Found"),
            source="live_kyb_api",
            is_live_registry_verified=True,
            notes=["Verified live via configured KYB registry API."],
        )
    except Exception:
        return None


def _parse_registry_snippet(
    items: list[dict],
    source_name: str,
    extracted_cin: Optional[str],
    extracted_gstin: Optional[str],
    extracted_udyam: Optional[str],
) -> Optional[RegistryReport]:
    """Extract real CIN, status, incorporation date, GSTIN, and Udyam from public search snippets."""
    found_cin = extracted_cin if is_valid_cin_format(extracted_cin) else None
    found_gstin = extracted_gstin if is_valid_gstin_format(extracted_gstin) else None
    found_udyam = extracted_udyam if is_valid_udyam_format(extracted_udyam) else None
    found_status: Optional[str] = None
    found_date: Optional[str] = None
    found_address: Optional[str] = None
    found_directors: list[str] = []
    matched_url: Optional[str] = None

    for item in items:
        title = item.get("title", "") or ""
        snippet = item.get("snippet", "") or item.get("content", "") or ""
        link = item.get("link", "") or item.get("url", "") or ""
        # Skip ZaubaCorp alphabetical directory pages (/companies-XYZ) which mix unrelated companies
        if "/companies-" in link.lower():
            continue
        blob = f"{title} {snippet} {link}"

        if not found_cin:
            m = CIN_SEARCH_RE.search(blob.upper())
            if m:
                found_cin = m.group(1)
                matched_url = link or matched_url

        if not found_gstin:
            gm = GSTIN_SEARCH_RE.search(blob.upper())
            if gm:
                found_gstin = gm.group(1)

        if not found_udyam:
            um = UDYAM_SEARCH_RE.search(blob.upper())
            if um:
                found_udyam = um.group(1).upper()

        if not found_date:
            dm = INCORP_DATE_RE.search(blob)
            if dm:
                found_date = dm.group(1).strip()

        if not found_address:
            am = REG_ADDR_RE.search(snippet)
            if am:
                cand = am.group(1).strip().rstrip("., ")
                if not any(bad in cand.lower() for bad in _BAD_ADDR_WORDS) and (
                    any(ch.isdigit() for ch in cand) or "," in cand
                ):
                    found_address = cand

        if not found_directors:
            drm = DIRECTORS_RE.search(snippet)
            if drm:
                raw_dirs = re.split(r",|\band\b|&", drm.group(1))
                found_directors = [d.strip(" .") for d in raw_dirs if len(d.strip(" .")) >= 3][:5]

        if not found_status:
            lower_blob = blob.lower()
            if "strike off" in lower_blob or "struck off" in lower_blob:
                found_status = "Strike Off"
            elif "amalgamated" in lower_blob:
                found_status = "Amalgamated"
            elif "dormant" in lower_blob:
                found_status = "Dormant"
            elif re.search(r"\bactive\b", lower_blob):
                found_status = "Active"

    if not any([found_cin, found_gstin, found_udyam]):
        return None

    status_text = found_status or ("Format Valid (Public Listing)" if found_cin else "Unverified")
    license_status = (
        "Active"
        if status_text.lower() == "active"
        else ("Expired" if "strike" in status_text.lower() else ("Inactive" if status_text.lower() in ("dormant", "amalgamated") else "Unverified"))
    )
    company_class = "Public" if found_cin and "PLC" in found_cin else ("Private" if found_cin and "PTC" in found_cin else None)

    return RegistryReport(
        cin=found_cin,
        cin_format_valid=is_valid_cin_format(found_cin),
        company_status=status_text,
        incorporation_date=found_date,
        company_class=company_class,
        registered_address=found_address,
        directors=found_directors,
        license_status=license_status,
        msme_udyam_id=found_udyam,
        msme_status="Registered" if found_udyam else "Unverified",
        gstin=found_gstin,
        gst_status="Format Valid (Unverified)" if found_gstin else "Not Found",
        source=source_name,
        is_live_registry_verified=False,
        notes=[
            f"Extracted from indexed public registry search results ({matched_url or 'ZaubaCorp / Tofler'})."
        ],
    )


async def _search_registry_via_serper(
    company_name: str,
    api_key: str,
    extracted_cin: Optional[str],
    extracted_gstin: Optional[str],
    extracted_udyam: Optional[str],
) -> Optional[RegistryReport]:
    """Search ZaubaCorp / Tofler / MCA and public GST/Udyam listings via Serper Google Search API."""
    try:
        headers = {"X-API-KEY": api_key, "Content-Type": "application/json"}
        async with httpx.AsyncClient(timeout=8.0) as client:
            mca_req = client.post(
                "https://google.serper.dev/search",
                headers=headers,
                json={
                    "q": f'"{company_name}" CIN (site:zaubacorp.com OR site:tofler.in OR site:mca.gov.in)',
                    "num": 5,
                },
            )
            gst_req = client.post(
                "https://google.serper.dev/search",
                headers=headers,
                json={
                    "q": f'"{company_name}" (GSTIN OR "UDYAM-") (site:knowyourgst.com OR site:cleartax.in OR site:mastersindia.co OR site:indiafilings.com)',
                    "num": 4,
                },
            )
            mca_resp, gst_resp = await asyncio.gather(mca_req, gst_req, return_exceptions=True)

        items: list[dict] = []
        if not isinstance(mca_resp, Exception) and mca_resp.status_code == 200:
            items.extend(mca_resp.json().get("organic") or [])
        if not isinstance(gst_resp, Exception) and gst_resp.status_code == 200:
            items.extend(gst_resp.json().get("organic") or [])

        if not items:
            return None
        parsed = _parse_registry_snippet(items, "serper_public_registry", extracted_cin, extracted_gstin, extracted_udyam)
        if parsed and parsed.cin and (not parsed.directors or not parsed.registered_address):
            async with httpx.AsyncClient(timeout=8.0) as client:
                detail_resp = await client.post(
                    "https://google.serper.dev/search",
                    headers=headers,
                    json={"q": f"{parsed.cin} directors address", "num": 4},
                )
            if detail_resp.status_code == 200:
                detail_items = detail_resp.json().get("organic") or []
                detail_parsed = _parse_registry_snippet(
                    detail_items, "serper_public_registry", parsed.cin, parsed.gstin, parsed.msme_udyam_id
                )
                if detail_parsed:
                    if not parsed.directors and detail_parsed.directors:
                        parsed.directors = detail_parsed.directors
                    if not parsed.registered_address and detail_parsed.registered_address:
                        parsed.registered_address = detail_parsed.registered_address
                    if parsed.company_status == "Format Valid (Public Listing)" and detail_parsed.company_status == "Active":
                        parsed.company_status = "Active"
                        parsed.license_status = "Active"
        return parsed
    except Exception:
        return None


async def _search_registry_via_tavily(
    company_name: str,
    api_key: str,
    extracted_cin: Optional[str],
    extracted_gstin: Optional[str],
    extracted_udyam: Optional[str],
) -> Optional[RegistryReport]:
    """Search ZaubaCorp / Tofler / MCA listings via Tavily Search API."""
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(
                "https://api.tavily.com/search",
                json={
                    "api_key": api_key,
                    "query": f'"{company_name}" CIN site:zaubacorp.com OR site:tofler.in',
                    "max_results": 5,
                },
            )
        if resp.status_code != 200:
            return None
        results = resp.json().get("results") or []
        return _parse_registry_snippet(results, "tavily_public_registry", extracted_cin, extracted_gstin, extracted_udyam)
    except Exception:
        return None


async def _query_data_gov_in(
    company_name: str,
    extracted_cin: Optional[str],
    api_key: str,
) -> Optional[RegistryReport]:
    """
    Query Open Government Data Platform India (api.data.gov.in) MCA Company Master Data.
    Uses a short timeout so slow/unavailable upstream responses fall back cleanly.
    """
    resource_id = os.getenv("DATA_GOV_IN_RESOURCE_ID", "4dbe5667-7b6b-41d7-82af-211562424d9a").strip()
    if not resource_id:
        return None
    params: dict[str, str | int] = {
        "api-key": api_key,
        "format": "json",
        "limit": 3,
    }
    if extracted_cin and is_valid_cin_format(extracted_cin):
        params["filters[CIN]"] = extracted_cin.strip().upper()
    else:
        params["filters[CompanyName]"] = company_name.strip().upper()

    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.get(
                f"https://api.data.gov.in/resource/{resource_id}",
                params=params,
                headers={"User-Agent": "InternIQ-Verifier/1.0"},
            )
        if resp.status_code != 200:
            return None
        records = resp.json().get("records") or []
        if not records:
            return None
        rec = records[0]
        cin = rec.get("CIN") or rec.get("cin") or extracted_cin
        status = rec.get("CompanyStatus") or rec.get("company_status") or "Unknown"
        license_status = (
            "Active"
            if status.lower() == "active"
            else ("Expired" if "strike" in status.lower() else "Inactive")
        )
        return RegistryReport(
            cin=cin,
            cin_format_valid=is_valid_cin_format(cin),
            company_status=status,
            incorporation_date=rec.get("CompanyRegistrationdate_date") or rec.get("date_of_registration"),
            company_class=rec.get("CompanyClass") or rec.get("company_class"),
            registered_address=rec.get("Registered_Office_Address") or rec.get("registered_office_address"),
            license_status=license_status,
            source="data_gov_in_api",
            is_live_registry_verified=True,
            notes=["Verified via Open Government Data Platform India (api.data.gov.in)."],
        )
    except Exception:
        return None


async def check_registry(
    company_name: str,
    domain: str,
    extracted_cin: Optional[str],
    extracted_gstin: Optional[str],
    extracted_udyam: Optional[str],
) -> RegistryReport:
    """Resolve MCA/CIN, license status, GSTIN, and MSME/Udyam status."""
    kyb_key = os.getenv("KYB_API_KEY", "").strip()
    kyb_url = os.getenv("KYB_PROVIDER_URL", "").strip()
    if kyb_key and kyb_url:
        live_res = await _query_live_kyb_api(company_name, extracted_cin, extracted_gstin, kyb_key, kyb_url)
        if live_res:
            return live_res

    data_gov_key = os.getenv("DATA_GOV_IN_API_KEY", "").strip()
    if data_gov_key:
        gov_res = await _query_data_gov_in(company_name, extracted_cin, data_gov_key)
        if gov_res:
            return gov_res

    seed = _match_seed_record(company_name, domain, extracted_cin)
    if seed:
        status = seed.get("company_status", "Unknown")
        return RegistryReport(
            cin=seed.get("cin"),
            cin_format_valid=is_valid_cin_format(seed.get("cin")),
            company_status=status,
            incorporation_date=seed.get("incorporation_date"),
            company_class=seed.get("company_class"),
            registered_address=seed.get("registered_address"),
            directors=seed.get("directors") or [],
            license_status=seed.get("license_status", "Unverified"),
            msme_udyam_id=seed.get("msme_udyam_id") or extracted_udyam,
            msme_status=seed.get("msme_status", "Unverified"),
            gstin=seed.get("gstin") or extracted_gstin,
            gst_status=seed.get("gst_status", "Not Found"),
            source="local_mca_seed_dataset",
            is_live_registry_verified=False,
            notes=[
                "Matched from local MCA verification dataset."
            ],
        )

    serper_key = os.getenv("SERPER_API_KEY", "").strip()
    if serper_key:
        serper_res = await _search_registry_via_serper(
            company_name, serper_key, extracted_cin, extracted_gstin, extracted_udyam
        )
        if serper_res:
            return serper_res

    tavily_key = os.getenv("TAVILY_API_KEY", "").strip()
    if tavily_key:
        tavily_res = await _search_registry_via_tavily(
            company_name, tavily_key, extracted_cin, extracted_gstin, extracted_udyam
        )
        if tavily_res:
            return tavily_res

    cin_valid = is_valid_cin_format(extracted_cin)
    gst_valid = is_valid_gstin_format(extracted_gstin)
    udyam_valid = is_valid_udyam_format(extracted_udyam)

    notes: list[str] = []
    if cin_valid or gst_valid or udyam_valid:
        notes.append("Corporate registration ID(s) extracted from company website and passed format validation.")
    else:
        notes.append("No CIN, GSTIN, or Udyam number was published on the website.")

    return RegistryReport(
        cin=extracted_cin if cin_valid else None,
        cin_format_valid=cin_valid,
        company_status="Format Valid (Live Check Pending)" if cin_valid else "Unverified",
        license_status="Unverified",
        msme_udyam_id=extracted_udyam if udyam_valid else None,
        msme_status="Registered" if udyam_valid else "Unverified",
        gstin=extracted_gstin if gst_valid else None,
        gst_status="Format Valid (Unverified)" if gst_valid else "Not Found",
        source="website_extracted_only",
        is_live_registry_verified=False,
        notes=notes,
    )
