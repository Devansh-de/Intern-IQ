from app.models.schemas import (
    DomainReport,
    LinkedInReport,
    OfficeReport,
    RegistryReport,
    ScoreFactor,
    WebsiteReport,
)


def compute_trust_score(
    domain: DomainReport,
    website: WebsiteReport,
    office: OfficeReport,
    linkedin: LinkedInReport,
    registry: RegistryReport,
) -> tuple[int, str, str, list[ScoreFactor]]:
    """Compute a transparent 0-100 genuineness score and point-by-point breakdown."""
    factors: list[ScoreFactor] = []
    raw_score = 0

    # 1. Domain & Technical Security (max 25 pts)
    if domain.is_reachable:
        raw_score += 5
        factors.append(ScoreFactor(
            category="Domain & Security",
            label="Website Reachable",
            points=5,
            max_points=5,
            status="pass",
            detail=f"Responded with HTTP {domain.http_status}.",
        ))
    else:
        factors.append(ScoreFactor(
            category="Domain & Security",
            label="Website Reachable",
            points=0,
            max_points=5,
            status="fail",
            detail="Website could not be reached over HTTP/HTTPS.",
        ))

    if domain.ssl_valid:
        raw_score += 5
        factors.append(ScoreFactor(
            category="Domain & Security",
            label="Valid SSL/TLS Certificate",
            points=5,
            max_points=5,
            status="pass",
            detail=f"Issued by {domain.ssl_issuer or 'Trusted CA'} (expires {domain.ssl_expiry or 'N/A'}).",
        ))
    else:
        factors.append(ScoreFactor(
            category="Domain & Security",
            label="Valid SSL/TLS Certificate",
            points=0,
            max_points=5,
            status="fail",
            detail="Missing or invalid HTTPS SSL certificate.",
        ))

    if domain.domain_age_days is not None:
        if domain.domain_age_days >= 365:
            raw_score += 10
            factors.append(ScoreFactor(
                category="Domain & Security",
                label="Domain Maturity",
                points=10,
                max_points=10,
                status="pass",
                detail=f"Domain is {domain.domain_age_days} days old (registered {domain.created_date}).",
            ))
        elif domain.domain_age_days >= 90:
            raw_score += 5
            factors.append(ScoreFactor(
                category="Domain & Security",
                label="Domain Maturity",
                points=5,
                max_points=10,
                status="warn",
                detail=f"Domain is moderately new ({domain.domain_age_days} days old).",
            ))
        else:
            raw_score -= 15
            factors.append(ScoreFactor(
                category="Domain & Security",
                label="Newly Registered Domain Penalty",
                points=-15,
                max_points=10,
                status="fail",
                detail=f"High-risk signal: domain is only {domain.domain_age_days} days old.",
            ))
    else:
        factors.append(ScoreFactor(
            category="Domain & Security",
            label="Domain Maturity",
            points=0,
            max_points=10,
            status="info",
            detail="Domain creation date could not be retrieved from RDAP.",
        ))

    if domain.has_mx_records and (domain.has_spf_record or domain.has_dmarc_record):
        raw_score += 5
        factors.append(ScoreFactor(
            category="Domain & Security",
            label="Corporate Email DNS (MX/SPF/DMARC)",
            points=5,
            max_points=5,
            status="pass",
            detail="Domain has active MX mail servers and SPF/DMARC authentication.",
        ))
    elif domain.has_mx_records:
        raw_score += 3
        factors.append(ScoreFactor(
            category="Domain & Security",
            label="Corporate Email DNS (MX)",
            points=3,
            max_points=5,
            status="warn",
            detail="MX records found, but SPF/DMARC email security records are missing.",
        ))
    else:
        factors.append(ScoreFactor(
            category="Domain & Security",
            label="Corporate Email DNS",
            points=0,
            max_points=5,
            status="fail",
            detail="No MX mail records found for this domain.",
        ))

    # 2. Corporate, MCA & MSME Verification (max 30 pts)
    if registry.cin_format_valid:
        if registry.company_status and registry.company_status.lower() == "active":
            raw_score += 20
            factors.append(ScoreFactor(
                category="MCA & Legal Registration",
                label="Active MCA / CIN Registration",
                points=20,
                max_points=20,
                status="pass",
                detail=f"CIN {registry.cin} is Active ({registry.source}).",
            ))
        elif registry.company_status and any(k in registry.company_status.lower() for k in ("strike", "expired", "dormant", "inactive")):
            raw_score -= 25
            factors.append(ScoreFactor(
                category="MCA & Legal Registration",
                label="Inactive / Expired License Penalty",
                points=-25,
                max_points=20,
                status="fail",
                detail=f"CIN {registry.cin} status is '{registry.company_status}' (license not active).",
            ))
        else:
            raw_score += 10
            factors.append(ScoreFactor(
                category="MCA & Legal Registration",
                label="CIN Found on Website",
                points=10,
                max_points=20,
                status="warn",
                detail=f"Valid CIN format ({registry.cin}) found; live MCA status unverified.",
            ))
    else:
        factors.append(ScoreFactor(
            category="MCA & Legal Registration",
            label="MCA / CIN Registration",
            points=0,
            max_points=20,
            status="info",
            detail="No verified CIN found via website or configured MCA registry.",
        ))

    if registry.msme_status == "Registered" or registry.gst_status == "Active":
        raw_score += 10
        factors.append(ScoreFactor(
            category="MCA & Legal Registration",
            label="MSME / GST Tax Registration",
            points=10,
            max_points=10,
            status="pass",
            detail=f"Verified MSME/GST registration ({registry.msme_udyam_id or registry.gstin}).",
        ))
    elif registry.msme_status == "Expired":
        raw_score -= 10
        factors.append(ScoreFactor(
            category="MCA & Legal Registration",
            label="Expired MSME Registration",
            points=-10,
            max_points=10,
            status="fail",
            detail=f"MSME Udyam {registry.msme_udyam_id} is marked expired.",
        ))
    elif registry.gstin:
        raw_score += 6
        factors.append(ScoreFactor(
            category="MCA & Legal Registration",
            label="GSTIN Found on Website",
            points=6,
            max_points=10,
            status="warn",
            detail=f"GSTIN {registry.gstin} passed format check.",
        ))
    else:
        factors.append(ScoreFactor(
            category="MCA & Legal Registration",
            label="MSME / Udyam & GST",
            points=0,
            max_points=10,
            status="info",
            detail="No MSME/Udyam or GSTIN record verified.",
        ))

    # 3. LinkedIn & Social Footprint (max 20 pts)
    if linkedin.is_verified and linkedin.website_match:
        raw_score += 20
        factors.append(ScoreFactor(
            category="LinkedIn & Presence",
            label="LinkedIn Company Profile Match",
            points=20,
            max_points=20,
            status="pass",
            detail=f"Matched LinkedIn profile ({linkedin.profile_url}).",
        ))
    elif linkedin.is_verified:
        raw_score += 12
        factors.append(ScoreFactor(
            category="LinkedIn & Presence",
            label="LinkedIn Profile Discovered",
            points=12,
            max_points=20,
            status="warn",
            detail=f"LinkedIn profile found ({linkedin.profile_url}), match confidence moderate.",
        ))
    else:
        factors.append(ScoreFactor(
            category="LinkedIn & Presence",
            label="LinkedIn Company Profile",
            points=0,
            max_points=20,
            status="warn",
            detail="No verified LinkedIn company profile discovered.",
        ))

    # 4. Physical Office & Contact Transparency (max 15 pts)
    if office.is_verified:
        raw_score += 10
        factors.append(ScoreFactor(
            category="Physical Office & Contact",
            label="Verified Physical Office",
            points=10,
            max_points=10,
            status="pass",
            detail=f"Geocoded via {office.source}: {office.verified_address}",
        ))
    elif office.raw_address:
        raw_score += 4
        factors.append(ScoreFactor(
            category="Physical Office & Contact",
            label="Office Address Listed",
            points=4,
            max_points=10,
            status="warn",
            detail="Address found on website but could not be geocoded.",
        ))
    else:
        factors.append(ScoreFactor(
            category="Physical Office & Contact",
            label="Physical Office",
            points=0,
            max_points=10,
            status="fail",
            detail="No physical office address found.",
        ))

    non_free_emails = [e for e in website.emails if e not in website.free_webmail_emails]
    if website.official_domain_emails:
        raw_score += 5
        factors.append(ScoreFactor(
            category="Physical Office & Contact",
            label="Official Domain Email",
            points=5,
            max_points=5,
            status="pass",
            detail=f"Uses corporate email ({website.official_domain_emails[0]}).",
        ))
    elif non_free_emails:
        raw_score += 4
        factors.append(ScoreFactor(
            category="Physical Office & Contact",
            label="Corporate Contact Email",
            points=4,
            max_points=5,
            status="pass",
            detail=f"Uses custom corporate email ({non_free_emails[0]}).",
        ))
    elif website.free_webmail_emails:
        raw_score -= 10
        factors.append(ScoreFactor(
            category="Physical Office & Contact",
            label="Free Webmail Contact Penalty",
            points=-10,
            max_points=5,
            status="fail",
            detail=f"Uses personal/free email ({website.free_webmail_emails[0]}) with no corporate email.",
        ))
    else:
        factors.append(ScoreFactor(
            category="Physical Office & Contact",
            label="Contact Email",
            points=0,
            max_points=5,
            status="info",
            detail="No public email address found on scanned pages.",
        ))

    # 5. Website Trust & Scam Red-Flag Detector (max 10 pts, penalties up to -20)
    if website.has_privacy_policy and website.has_terms_of_service:
        raw_score += 5
        factors.append(ScoreFactor(
            category="Website & Scam Audit",
            label="Legal & Compliance Pages",
            points=5,
            max_points=5,
            status="pass",
            detail="Both Privacy Policy and Terms of Service links detected.",
        ))
    elif website.has_privacy_policy or website.has_terms_of_service:
        raw_score += 2
        factors.append(ScoreFactor(
            category="Website & Scam Audit",
            label="Partial Legal Pages",
            points=2,
            max_points=5,
            status="warn",
            detail="Only one of Privacy Policy / Terms of Service detected.",
        ))

    scam_flags = [f for f in website.red_flags if "free webmail" not in f.lower()]
    if scam_flags:
        raw_score -= 20
        factors.append(ScoreFactor(
            category="Website & Scam Audit",
            label="Internship Scam Red Flags",
            points=-20,
            max_points=5,
            status="fail",
            detail="; ".join(scam_flags),
        ))
    elif domain.is_reachable:
        raw_score += 5
        factors.append(ScoreFactor(
            category="Website & Scam Audit",
            label="No Upfront-Fee Scam Signals",
            points=5,
            max_points=5,
            status="pass",
            detail="No payment/registration-fee red flags detected in crawled pages.",
        ))

    final_score = max(0, min(100, raw_score))

    if final_score >= 75:
        verdict = "Likely Genuine"
        summary = "Strong technical, corporate, and transparency signals support this company's legitimacy."
    elif final_score >= 45:
        verdict = "Moderate Risk"
        summary = "Some legitimacy signals were found, but key corporate or registry details need closer verification."
    else:
        verdict = "High Risk"
        summary = "Multiple risk signals or missing corporate/technical verifications detected. Proceed with extreme caution."

    return final_score, verdict, summary, factors
