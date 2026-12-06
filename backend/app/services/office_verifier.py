import os
import re
from typing import Optional

import httpx

from app.models.schemas import OfficeReport

USER_AGENT = "InternIQ-Verifier/1.0 (+https://interniq.local)"

# Strip corporate boilerplate appended to addresses
_ADDR_CLEAN_RE = re.compile(
    r"\b(CIN|GSTIN|PAN|GST|Founded|Incorporated|Tel|Phone|Email|Website|www)\s*[:.].*",
    re.I | re.DOTALL,
)
_COMPANY_NAME_PREFIX_RE = re.compile(
    r"^[A-Za-z\s]+(Private|Public|Pvt|Ltd|Limited|LLP|LLC|Inc|Corp|Corporation)[.\s]*",
    re.I,
)


def _clean_address(raw: str) -> str:
    """Remove corporate ID suffixes and company name prefixes from raw address strings."""
    cleaned = _ADDR_CLEAN_RE.sub("", raw).strip().rstrip(".,;")
    # Remove leading company-name token (e.g. "Razorpay Software Limited. 1st Floor..." -> "1st Floor...")
    name_match = _COMPANY_NAME_PREFIX_RE.match(cleaned)
    if name_match:
        cleaned = cleaned[name_match.end():].lstrip(" .,").strip()
    return cleaned


async def _verify_via_google_places(query: str, api_key: str, client: httpx.AsyncClient) -> Optional[OfficeReport]:
    """Query Google Places Text Search API when GOOGLE_PLACES_API_KEY is configured."""
    try:
        resp = await client.get(
            "https://maps.googleapis.com/maps/api/place/textsearch/json",
            params={"query": query, "key": api_key},
            timeout=8.0,
        )
        if resp.status_code != 200:
            return None
        data = resp.json()
        results = data.get("results") or []
        if not results:
            return None
        top = results[0]
        loc = top.get("geometry", {}).get("location", {})
        return OfficeReport(
            raw_address=query,
            verified_address=top.get("formatted_address"),
            latitude=loc.get("lat"),
            longitude=loc.get("lng"),
            is_verified=True,
            confidence="high",
            source="google_places_api",
            notes=[f"Matched place: {top.get('name')} ({top.get('business_status', 'OPERATIONAL')})"],
        )
    except Exception:
        return None


async def _verify_via_nominatim(query: str, client: httpx.AsyncClient) -> Optional[OfficeReport]:
    """Geocode address via free OpenStreetMap Nominatim API."""
    try:
        resp = await client.get(
            "https://nominatim.openstreetmap.org/search",
            params={"q": query, "format": "jsonv2", "addressdetails": 1, "limit": 1},
            headers={"User-Agent": USER_AGENT},
            timeout=8.0,
        )
        if resp.status_code != 200:
            return None
        results = resp.json()
        if not results:
            return None
        top = results[0]
        addr = top.get("address", {})
        city = addr.get("city") or addr.get("town") or addr.get("state_district")
        return OfficeReport(
            raw_address=query,
            verified_address=top.get("display_name"),
            latitude=float(top["lat"]) if top.get("lat") else None,
            longitude=float(top["lon"]) if top.get("lon") else None,
            city=city,
            state=addr.get("state"),
            country=addr.get("country"),
            is_verified=True,
            confidence="medium",
            source="openstreetmap_nominatim",
            notes=["Address geocoded via OpenStreetMap Nominatim."],
        )
    except Exception:
        return None


async def verify_office(company_name: str, extracted_addresses: list[str], registry_address: Optional[str] = None) -> OfficeReport:
    """Verify physical office address using extracted site addresses or registry address."""
    candidate = extracted_addresses[0] if extracted_addresses else registry_address
    if not candidate:
        return OfficeReport(
            is_verified=False,
            confidence="none",
            source="none",
            notes=["No physical office address was found on the company website."],
        )

    candidate = _clean_address(candidate)

    google_key = os.getenv("GOOGLE_PLACES_API_KEY", "").strip()
    async with httpx.AsyncClient() as client:
        if google_key:
            places_res = await _verify_via_google_places(f"{company_name} {candidate}", google_key, client)
            if places_res:
                return places_res

        osm_res = await _verify_via_nominatim(candidate, client)
        if osm_res:
            return osm_res

        # Retry with simplified tail (city/pincode) if full street string failed to geocode
        parts = [p.strip() for p in candidate.split(",") if p.strip()]
        if len(parts) >= 2:
            short_query = ", ".join(parts[-3:])
            osm_retry = await _verify_via_nominatim(short_query, client)
            if osm_retry:
                osm_retry.raw_address = candidate
                osm_retry.confidence = "low"
                osm_retry.notes.append("Matched city/region level from address.")
                return osm_retry

    return OfficeReport(
        raw_address=candidate,
        is_verified=False,
        confidence="none",
        source="unverified_address",
        notes=["Address was found on the website, but could not be geocoded automatically."],
    )
