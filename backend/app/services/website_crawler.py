import json
import re
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from app.models.schemas import WebsiteReport
from app.services.url_safety import extract_hostname, is_safe_public_url

USER_AGENT = "InternIQ-Verifier/1.0 (+https://interniq.local)"

EMAIL_REGEX = re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b")
PHONE_REGEX = re.compile(r"(?:\+91[\s-]?)?[6-9]\d{9}\b|\+\d{1,3}[\s.-]?\(?\d{2,4}\)?[\s.-]?\d{3,4}[\s.-]?\d{4}")
CIN_REGEX = re.compile(r"\b[LU][0-9]{5}[A-Z]{2}[0-9]{4}[A-Z]{3}[0-9]{6}\b")
GSTIN_REGEX = re.compile(r"\b[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}\b")
UDYAM_REGEX = re.compile(r"\bUDYAM-[A-Z]{2}-\d{2}-\d{7}\b", re.IGNORECASE)
LINKEDIN_COMPANY_REGEX = re.compile(r"https?://(?:[a-z]{2,3}\.)?linkedin\.com/company/[A-Za-z0-9_.-]+", re.I)

FREE_EMAIL_DOMAINS = {
    "gmail.com",
    "yahoo.com",
    "outlook.com",
    "hotmail.com",
    "protonmail.com",
    "rediffmail.com",
    "ymail.com",
}

SCAM_PATTERNS = [
    (re.compile(r"\bpay\s+(?:a\s+)?(?:registration|security|training|certificate|processing)\s+fee\b", re.I), "Asks applicants to pay a registration/training/certificate fee"),
    (re.compile(r"\b(?:pay|deposit)\s+(?:Rs\.?|INR|₹)\s*\d+\s+(?:to|for)\s+(?:get|join|start|your)\b", re.I), "Asks applicants to pay money to join or get the internship"),
    (re.compile(r"\brefundable\s+(?:security\s+)?deposit\s+(?:of\s+)?(?:Rs\.?|INR|₹)\s*\d+\b", re.I), "Requires a refundable security deposit upfront"),
    (re.compile(r"\bpay\s+(?:for|to\s+get)\s+(?:your\s+)?(?:internship\s+offer|internship\s+certificate|joining\s+letter)\b", re.I), "Asks to pay for internship offer or certificate"),
    (re.compile(r"\bwhatsapp\s+only\s+(?:contact|recruitment|hiring|apply)\b", re.I), "Recruits exclusively via WhatsApp with no official channel"),
]

# Pages that legitimately use business fee terminology — skip red-flag scan on these
_SKIP_SCAM_SCAN_PATH_PATTERNS = re.compile(r"/(terms|pricing|fees|legal|refund|policy|charges|payment-terms)", re.I)

TARGET_PATHS = ("/contact", "/contact-us", "/about", "/about-us", "/careers", "/internships", "/privacy-policy", "/terms")


def _extract_json_ld_details(soup: BeautifulSoup) -> tuple[list[str], list[str], list[str], list[str]]:
    """Extract addresses, emails, phones, and sameAs social URLs from JSON-LD Organization scripts."""
    addresses: list[str] = []
    emails: list[str] = []
    phones: list[str] = []
    same_as: list[str] = []

    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw = script.string or ""
        if not raw.strip():
            continue
        try:
            data = json.loads(raw)
        except Exception:
            continue

        items = data if isinstance(data, list) else [data]
        for item in items:
            if not isinstance(item, dict):
                continue
            if "@graph" in item and isinstance(item["@graph"], list):
                items.extend([g for g in item["@graph"] if isinstance(g, dict)])
                continue

            if item.get("email"):
                emails.append(str(item["email"]).replace("mailto:", "").strip())
            if item.get("telephone"):
                phones.append(str(item["telephone"]).strip())
            if isinstance(item.get("sameAs"), list):
                same_as.extend(str(u).strip() for u in item["sameAs"] if u)
            elif isinstance(item.get("sameAs"), str):
                same_as.append(item["sameAs"].strip())

            addr = item.get("address")
            if isinstance(addr, str) and len(addr.strip()) > 10:
                addresses.append(addr.strip())
            elif isinstance(addr, dict):
                parts = [
                    addr.get("streetAddress"),
                    addr.get("addressLocality"),
                    addr.get("addressRegion"),
                    addr.get("postalCode"),
                    addr.get("addressCountry"),
                ]
                joined = ", ".join(str(p).strip() for p in parts if p)
                if len(joined) > 10:
                    addresses.append(joined)

    return addresses, emails, phones, same_as


def _extract_address_candidates(soup: BeautifulSoup) -> list[str]:
    """Heuristically extract physical office addresses from <address> tags and footer text."""
    candidates: list[str] = []
    for tag in soup.find_all("address"):
        text = " ".join(tag.get_text(" ", strip=True).split())
        if 12 <= len(text) <= 260:
            candidates.append(text)

    # Look for blocks near 'Address' or 'Office' keywords containing pin/postal patterns
    pin_pattern = re.compile(r"\b\d{5,6}\b")
    for el in soup.find_all(["p", "div", "li", "span"]):
        if el.find(["p", "div", "section"]):
            continue
        txt = " ".join(el.get_text(" ", strip=True).split())
        if 20 <= len(txt) <= 240 and pin_pattern.search(txt):
            lower = txt.lower()
            if any(k in lower for k in ("road", "street", "floor", "tower", "park", "nagar", "bengaluru", "bangalore", "mumbai", "delhi", "pune", "hyderabad", "chennai", "noida", "gurgaon", "gurugram", "india", "office", "plot", "sector")):
                candidates.append(txt)

    # Deduplicate preserving order
    seen: set[str] = set()
    unique: list[str] = []
    for c in candidates:
        if c not in seen:
            seen.add(c)
            unique.append(c)
    return unique[:5]


def parse_html_into_report(html: str, page_url: str, domain: str, report: WebsiteReport) -> list[str]:
    """Parse HTML page and merge extracted signals into WebsiteReport. Returns candidate internal links."""
    soup = BeautifulSoup(html, "html.parser")
    report.pages_scanned.append(page_url)

    if not report.title and soup.title and soup.title.string:
        report.title = " ".join(soup.title.string.strip().split())

    if not report.description:
        meta_desc = soup.find("meta", attrs={"name": "description"})
        if meta_desc and meta_desc.get("content"):
            report.description = meta_desc["content"].strip()

    ld_addrs, ld_emails, ld_phones, ld_same_as = _extract_json_ld_details(soup)
    for addr in ld_addrs + _extract_address_candidates(soup):
        if addr not in report.addresses:
            report.addresses.append(addr)

    for social_url in ld_same_as:
        if "linkedin.com/company" in social_url.lower() and "linkedin" not in report.social_links:
            report.social_links["linkedin"] = social_url.split("?")[0]

    if "linkedin" not in report.social_links:
        li_match = LINKEDIN_COMPANY_REGEX.search(html)
        if li_match:
            report.social_links["linkedin"] = li_match.group(0).rstrip("/")

    # Strip script/style tags before extracting text — avoids false positives from embedded JSON
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()

    text_content = soup.get_text(" ", strip=True)
    domain_root = domain.split(".")[0] if domain else ""

    # Extract emails from mailto links + text
    found_emails = set(ld_emails)
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if href.lower().startswith("mailto:"):
            found_emails.add(href[7:].split("?")[0].strip())

    for email in EMAIL_REGEX.findall(text_content):
        if not email.lower().endswith((".png", ".jpg", ".jpeg", ".svg", ".webp")):
            found_emails.add(email.lower())

    for email in sorted(found_emails):
        if email not in report.emails:
            report.emails.append(email)
        email_domain = email.split("@")[-1].lower()
        is_related_corp = bool(domain_root and len(domain_root) >= 3 and domain_root in email_domain and email_domain not in FREE_EMAIL_DOMAINS)
        if email_domain == domain or email_domain.endswith(f".{domain}") or is_related_corp:
            if email not in report.official_domain_emails:
                report.official_domain_emails.append(email)
        elif email_domain in FREE_EMAIL_DOMAINS and email not in report.free_webmail_emails:
            report.free_webmail_emails.append(email)

    # Phones
    for ph in ld_phones + PHONE_REGEX.findall(text_content):
        cleaned = " ".join(ph.split())
        if cleaned not in report.phones and len(report.phones) < 5:
            report.phones.append(cleaned)

    # Corporate identifiers
    if not report.extracted_cin:
        cin_match = CIN_REGEX.search(text_content)
        if cin_match:
            report.extracted_cin = cin_match.group(0)
    if not report.extracted_gstin:
        gst_match = GSTIN_REGEX.search(text_content)
        if gst_match:
            report.extracted_gstin = gst_match.group(0)
    if not report.extracted_udyam:
        udyam_match = UDYAM_REGEX.search(text_content)
        if udyam_match:
            report.extracted_udyam = udyam_match.group(0).upper()

    # Scam / red flag phrase checks — skip on legal/pricing/terms pages
    page_path = page_url.lower()
    if not _SKIP_SCAM_SCAN_PATH_PATTERNS.search(page_path):
        for pattern, label in SCAM_PATTERNS:
            if pattern.search(text_content) and label not in report.red_flags:
                report.red_flags.append(label)

    # Social links & internal links
    internal_candidates: list[str] = []
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        lower_href = href.lower()
        link_text = a.get_text(" ", strip=True).lower()

        if "linkedin.com/company" in lower_href and "linkedin" not in report.social_links:
            report.social_links["linkedin"] = href.split("?")[0]
        elif "twitter.com/" in lower_href or "x.com/" in lower_href:
            report.social_links.setdefault("x", href.split("?")[0])
        elif "instagram.com/" in lower_href:
            report.social_links.setdefault("instagram", href.split("?")[0])
        elif "github.com/" in lower_href:
            report.social_links.setdefault("github", href.split("?")[0])

        if "privacy" in lower_href or "privacy policy" in link_text:
            report.has_privacy_policy = True
        if "terms" in lower_href or "terms of" in link_text or "terms & conditions" in link_text:
            report.has_terms_of_service = True

        abs_url = urljoin(page_url, href)
        parsed = urlparse(abs_url)
        if extract_hostname(abs_url) == domain and parsed.scheme in ("http", "https"):
            path = parsed.path.rstrip("/").lower()
            if any(path == p or path.startswith(p) for p in TARGET_PATHS):
                clean_url = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
                if clean_url not in internal_candidates:
                    internal_candidates.append(clean_url)

    return internal_candidates


async def crawl_website(website_url: str) -> WebsiteReport:
    """Fetch homepage and up to 5 relevant subpages to extract company and red-flag signals."""
    domain = extract_hostname(website_url)
    report = WebsiteReport()

    safe, reason = is_safe_public_url(website_url)
    if not safe:
        report.notes.append(reason)
        return report

    async with httpx.AsyncClient(headers={"User-Agent": USER_AGENT}, follow_redirects=True, timeout=8.0) as client:
        try:
            home_resp = await client.get(website_url)
        except Exception:
            report.notes.append("Unable to fetch website homepage for content analysis.")
            return report

        if home_resp.status_code >= 400:
            report.notes.append(f"Homepage returned HTTP {home_resp.status_code}.")
            return report

        candidates = parse_html_into_report(home_resp.text, str(home_resp.url), domain, report)

        # Add fallback standard paths if not discovered in nav/footer
        base = f"{home_resp.url.scheme}://{home_resp.url.host}"
        for fallback_path in ("/contact", "/about", "/privacy-policy"):
            candidate = f"{base}{fallback_path}"
            if candidate not in candidates and candidate.rstrip("/") != str(home_resp.url).rstrip("/"):
                candidates.append(candidate)

        for sub_url in candidates[:5]:
            if sub_url in report.pages_scanned:
                continue
            try:
                sub_resp = await client.get(sub_url)
                if sub_resp.status_code == 200 and "text/html" in sub_resp.headers.get("content-type", ""):
                    parse_html_into_report(sub_resp.text, str(sub_resp.url), domain, report)
            except Exception:
                continue

    if report.free_webmail_emails and not report.official_domain_emails:
        report.red_flags.append("Uses free webmail contact address without an official domain email")

    return report
