import asyncio
import datetime
import socket
import ssl
from typing import Optional

import dns.resolver
import httpx

from app.models.schemas import DomainReport
from app.services.url_safety import extract_hostname, is_safe_public_url

USER_AGENT = "InternIQ-Verifier/1.0 (+https://interniq.local)"


def _parse_iso_date(value: Optional[str]) -> Optional[datetime.datetime]:
    if not value:
        return None
    try:
        cleaned = value.replace("Z", "+00:00")
        return datetime.datetime.fromisoformat(cleaned)
    except ValueError:
        return None


async def _fetch_rdap(domain: str, client: httpx.AsyncClient) -> dict:
    """Query public RDAP bootstrap endpoint for domain registration metadata."""
    try:
        resp = await client.get(f"https://rdap.org/domain/{domain}", timeout=8.0, follow_redirects=True)
        if resp.status_code == 200:
            return resp.json()
    except Exception:
        pass
    return {}


def _inspect_ssl(hostname: str) -> tuple[bool, Optional[str], Optional[str], list[str]]:
    """Inspect TLS certificate on port 443 synchronously (run in threadpool)."""
    notes: list[str] = []
    ctx = ssl.create_default_context()
    try:
        with socket.create_connection((hostname, 443), timeout=5.0) as sock:
            with ctx.wrap_socket(sock, server_hostname=hostname) as ssock:
                cert = ssock.getpeercert()
                issuer_parts = dict(x[0] for x in cert.get("issuer", ()))
                issuer = issuer_parts.get("organizationName") or issuer_parts.get("commonName")
                not_after = cert.get("notAfter")
                expiry_iso = None
                if not_after:
                    dt = datetime.datetime.strptime(not_after, "%b %d %H:%M:%S %Y %Z")
                    expiry_iso = dt.strftime("%Y-%m-%d")
                return True, issuer, expiry_iso, notes
    except ssl.SSLError as exc:
        notes.append(f"SSL verification failed: {exc.reason if hasattr(exc, 'reason') else str(exc)}")
    except Exception:
        notes.append("Could not establish HTTPS/TLS connection on port 443.")
    return False, None, None, notes


async def _query_doh(domain: str, record_type: str, client: httpx.AsyncClient) -> list[str]:
    """Query Google DNS-over-HTTPS JSON API for reliable DNS resolution across networks."""
    try:
        resp = await client.get(
            "https://dns.google/resolve",
            params={"name": domain, "type": record_type},
            timeout=5.0,
        )
        if resp.status_code == 200:
            answers = resp.json().get("Answer") or []
            return [str(a.get("data", "")) for a in answers if a.get("data")]
    except Exception:
        pass
    return []


async def _inspect_dns(domain: str, client: httpx.AsyncClient) -> tuple[bool, bool, bool]:
    """Check MX, SPF, and DMARC DNS records via DoH with dnspython fallback."""
    mx_records, txt_records, dmarc_records = await asyncio.gather(
        _query_doh(domain, "MX", client),
        _query_doh(domain, "TXT", client),
        _query_doh(f"_dmarc.{domain}", "TXT", client),
    )

    has_mx = len(mx_records) > 0
    has_spf = any("v=spf1" in t.lower() for t in txt_records)
    has_dmarc = any("v=dmarc1" in t.lower() for t in dmarc_records)

    if has_mx or has_spf or has_dmarc:
        return has_mx, has_spf, has_dmarc

    def _sync_dns_fallback() -> tuple[bool, bool, bool]:
        resolver = dns.resolver.Resolver()
        resolver.lifetime = 3.0
        mx_ok, spf_ok, dmarc_ok = False, False, False
        try:
            mx_ok = len(resolver.resolve(domain, "MX")) > 0
        except Exception:
            pass
        try:
            for rdata in resolver.resolve(domain, "TXT"):
                txt = "".join(part.decode("utf-8", errors="ignore") for part in rdata.strings).lower()
                if "v=spf1" in txt:
                    spf_ok = True
                    break
        except Exception:
            pass
        try:
            for rdata in resolver.resolve(f"_dmarc.{domain}", "TXT"):
                txt = "".join(part.decode("utf-8", errors="ignore") for part in rdata.strings).lower()
                if "v=dmarc1" in txt:
                    dmarc_ok = True
                    break
        except Exception:
            pass
        return mx_ok, spf_ok, dmarc_ok

    return await asyncio.to_thread(_sync_dns_fallback)


async def check_domain(website_url: str) -> DomainReport:
    """Run reachability, RDAP domain age, SSL, and DNS email checks for a URL."""
    domain = extract_hostname(website_url)
    report = DomainReport(domain=domain)

    safe, reason = is_safe_public_url(website_url)
    if not safe:
        report.notes.append(reason)
        return report

    async with httpx.AsyncClient(headers={"User-Agent": USER_AGENT}, follow_redirects=True) as client:
        reach_task = client.get(website_url, timeout=8.0)
        rdap_task = _fetch_rdap(domain, client)
        ssl_task = asyncio.to_thread(_inspect_ssl, domain)
        dns_task = _inspect_dns(domain, client)

        results = await asyncio.gather(reach_task, rdap_task, ssl_task, dns_task, return_exceptions=True)

    reach_res, rdap_res, ssl_res, dns_res = results

    if isinstance(reach_res, httpx.Response):
        report.http_status = reach_res.status_code
        report.final_url = str(reach_res.url)
        report.is_reachable = 200 <= reach_res.status_code < 400
        if not report.is_reachable:
            report.notes.append(f"Website returned HTTP {reach_res.status_code}.")
    else:
        report.notes.append("Website did not respond to HTTP request.")

    if isinstance(rdap_res, dict) and rdap_res:
        for event in rdap_res.get("events", []):
            action = (event.get("eventAction") or "").lower()
            event_date = event.get("eventDate")
            if action == "registration" and event_date:
                dt = _parse_iso_date(event_date)
                if dt:
                    report.created_date = dt.strftime("%Y-%m-%d")
                    now = datetime.datetime.now(datetime.timezone.utc)
                    dt_utc = dt if dt.tzinfo else dt.replace(tzinfo=datetime.timezone.utc)
                    report.domain_age_days = max(0, (now - dt_utc).days)
            elif action == "expiration" and event_date:
                dt = _parse_iso_date(event_date)
                if dt:
                    report.expiry_date = dt.strftime("%Y-%m-%d")

        for entity in rdap_res.get("entities", []):
            if "registrar" in (entity.get("roles") or []):
                vcard = entity.get("vcardArray")
                if isinstance(vcard, list) and len(vcard) > 1:
                    for item in vcard[1]:
                        if isinstance(item, list) and item[0] == "fn" and len(item) >= 4:
                            report.registrar = str(item[3])
                            break
                if report.registrar:
                    break
    else:
        report.notes.append("RDAP domain registration record unavailable for this TLD.")

    if isinstance(ssl_res, tuple):
        ssl_valid, ssl_issuer, ssl_expiry, ssl_notes = ssl_res
        report.ssl_valid = ssl_valid
        report.ssl_issuer = ssl_issuer
        report.ssl_expiry = ssl_expiry
        report.notes.extend(ssl_notes)

    if isinstance(dns_res, tuple):
        has_mx, has_spf, has_dmarc = dns_res
        report.has_mx_records = has_mx
        report.has_spf_record = has_spf
        report.has_dmarc_record = has_dmarc

    return report
