import os
import tempfile
from fastapi.testclient import TestClient

from app.main import app
from app.models.schemas import (
    DomainReport,
    LinkedInReport,
    OfficeReport,
    RegistryReport,
    WebsiteReport,
)
from app.services.registry_provider import (
    check_registry,
    is_valid_cin_format,
    is_valid_gstin_format,
    is_valid_udyam_format,
)
from app.services.scoring_engine import compute_trust_score
from app.services.url_safety import is_safe_public_url
from app.services.website_crawler import parse_html_into_report


def test_corporate_id_validators():
    assert is_valid_cin_format("L85110KA1981PLC013115") is True
    assert is_valid_cin_format("INVALIDCIN123") is False
    assert is_valid_gstin_format("29AAACI4798L1Z2") is True
    assert is_valid_gstin_format("12345") is False
    assert is_valid_udyam_format("UDYAM-DL-01-0001234") is True
    assert is_valid_udyam_format("UDYAM-99-01") is False


def test_ssrf_url_safety_blocks_private_and_localhost():
    ok, _ = is_safe_public_url("http://localhost:8000")
    assert ok is False
    ok, _ = is_safe_public_url("http://127.0.0.1/admin")
    assert ok is False
    ok, _ = is_safe_public_url("ftp://example.com")
    assert ok is False
    ok, _ = is_safe_public_url("https://example.com")
    assert ok is True


def test_html_parser_extracts_ids_emails_social_and_scam_flags():
    html = """
    <html>
      <head>
        <title>FakeBoost Internships</title>
        <script type="application/ld+json">
          {"@type": "Organization", "sameAs": ["https://www.linkedin.com/company/fakeboost-jsonld"]}
        </script>
      </head>
      <body>
        <p>Contact us at hr.fakeboost@gmail.com or sales@fakeboostcorp.com or +91 9876543210.</p>
        <p>CIN: U80904DL2019PTC349012 | GSTIN: 29AAGCR4375J1Z0 | UDYAM-DL-01-0001234</p>
        <p>Students must pay a registration fee of Rs 999 for certificate verification.</p>
        <address>123 MG Road, Bengaluru, Karnataka 560001</address>
        <a href="https://www.linkedin.com/company/fakeboost">LinkedIn</a>
        <a href="/privacy-policy">Privacy Policy</a>
      </body>
    </html>
    """
    report = WebsiteReport()
    # Use a non-terms page URL so scam scan runs
    parse_html_into_report(html, "https://fakeboost.example/careers", "fakeboost.example", report)

    assert report.title == "FakeBoost Internships"
    assert "hr.fakeboost@gmail.com" in report.free_webmail_emails
    assert "sales@fakeboostcorp.com" in report.official_domain_emails
    assert report.extracted_cin == "U80904DL2019PTC349012"
    assert report.extracted_gstin == "29AAGCR4375J1Z0"
    assert report.extracted_udyam == "UDYAM-DL-01-0001234"
    assert report.social_links.get("linkedin") == "https://www.linkedin.com/company/fakeboost-jsonld"
    assert report.has_privacy_policy is True
    assert any("fee" in f.lower() for f in report.red_flags), f"Expected fee red flag, got: {report.red_flags}"
    assert len(report.addresses) >= 1


def test_scoring_engine_genuine_vs_high_risk():
    genuine_score, genuine_verdict, _, _ = compute_trust_score(
        domain=DomainReport(
            domain="infosys.com",
            is_reachable=True,
            http_status=200,
            domain_age_days=8000,
            created_date="1995-01-01",
            ssl_valid=True,
            has_mx_records=True,
            has_spf_record=True,
        ),
        website=WebsiteReport(
            official_domain_emails=["careers@infosys.com"],
            has_privacy_policy=True,
            has_terms_of_service=True,
        ),
        office=OfficeReport(is_verified=True, verified_address="Bengaluru, India", source="openstreetmap_nominatim"),
        linkedin=LinkedInReport(is_verified=True, website_match=True, profile_url="https://linkedin.com/company/infosys"),
        registry=RegistryReport(
            cin="L85110KA1981PLC013115",
            cin_format_valid=True,
            company_status="Active",
            gstin="29AAACI4798L1Z2",
            gst_status="Active",
        ),
    )
    assert genuine_score >= 90
    assert genuine_verdict == "Likely Genuine"

    scam_score, scam_verdict, _, _ = compute_trust_score(
        domain=DomainReport(
            domain="scam-intern.example",
            is_reachable=True,
            http_status=200,
            domain_age_days=12,
            ssl_valid=False,
            has_mx_records=False,
        ),
        website=WebsiteReport(
            free_webmail_emails=["internships123@gmail.com"],
            red_flags=["Mentions upfront registration, training, or certificate fee"],
        ),
        office=OfficeReport(is_verified=False),
        linkedin=LinkedInReport(is_verified=False),
        registry=RegistryReport(
            cin="U80904DL2019PTC349012",
            cin_format_valid=True,
            company_status="Strike Off",
            msme_status="Expired",
        ),
    )
    assert scam_score <= 20
    assert scam_verdict == "High Risk"


async def _run_seed_registry_check():
    return await check_registry("Infosys Limited", "infosys.com", None, None, None)


def test_seed_registry_lookup(monkeypatch):
    import asyncio
    monkeypatch.delenv("KYB_API_KEY", raising=False)
    monkeypatch.delenv("DATA_GOV_IN_API_KEY", raising=False)
    res = asyncio.run(_run_seed_registry_check())
    assert res.cin == "L85110KA1981PLC013115"
    assert res.company_status == "Active"
    assert res.source == "local_mca_seed_dataset"


def test_api_verify_and_history_endpoints(monkeypatch):
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
        db_file = tf.name
    monkeypatch.setenv("DATABASE_PATH", db_file)

    async def fake_check_domain(url: str):
        return DomainReport(
            domain="zoho.com",
            is_reachable=True,
            http_status=200,
            domain_age_days=5000,
            created_date="2005-01-01",
            ssl_valid=True,
            has_mx_records=True,
            has_spf_record=True,
        )

    async def fake_crawl_website(url: str):
        return WebsiteReport(
            title="Zoho Corporation",
            official_domain_emails=["hello@zoho.com"],
            addresses=["Estancia IT Park, Chennai, Tamil Nadu 603202"],
            social_links={"linkedin": "https://www.linkedin.com/company/zoho"},
            has_privacy_policy=True,
            has_terms_of_service=True,
        )

    async def fake_verify_office(company_name, extracted_addresses, registry_address=None):
        return OfficeReport(
            raw_address="Estancia IT Park, Chennai",
            verified_address="Estancia IT Park, Chengalpattu, Tamil Nadu, India",
            latitude=12.823,
            longitude=80.044,
            is_verified=True,
            confidence="medium",
            source="openstreetmap_nominatim",
        )

    monkeypatch.setattr("app.main.check_domain", fake_check_domain)
    monkeypatch.setattr("app.main.crawl_website", fake_crawl_website)
    monkeypatch.setattr("app.main.verify_office", fake_verify_office)

    with TestClient(app) as client:
        resp = client.post(
            "/api/verify",
            json={"company_name": "Zoho Corporation", "website_url": "zoho.com"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["trust_score"] >= 80
        assert body["verdict"] == "Likely Genuine"
        assert body["registry_report"]["cin"] == "U72900TN2010PTC075684"
        assert body["office_report"]["latitude"] == 12.823

        hist_resp = client.get("/api/history")
        assert hist_resp.status_code == 200
        assert len(hist_resp.json()) == 1

        item_resp = client.get(f"/api/history/{body['id']}")
        assert item_resp.status_code == 200
        assert item_resp.json()["company_name"] == "Zoho Corporation"

    try:
        os.remove(db_file)
    except OSError:
        pass


def test_public_registry_snippet_parser():
    from app.services.registry_provider import _parse_registry_snippet

    items = [
        {
            "title": "Prop Times Realty Private Limited - ZaubaCorp",
            "link": "https://www.zaubacorp.com/company/PROP-TIMES/U70109DL2020PTC361234",
            "snippet": "CIN U70109DL2020PTC361234. Company status is Active, incorporated on 15 Feb 2020.",
        }
    ]
    res = _parse_registry_snippet(items, "serper_public_registry", None, None, None)
    assert res is not None
    assert res.cin == "U70109DL2020PTC361234"
    assert res.cin_format_valid is True
    assert res.company_status == "Active"
    assert res.license_status == "Active"
    assert res.incorporation_date == "15 Feb 2020"
    assert res.source == "serper_public_registry"


def test_ml_scam_detector_and_review_sentiment():
    from app.services.ml_scam_detector import predict_document_scam
    from app.services.review_sentiment import _score_text_sentiment

    scam_doc = predict_document_scam(
        "URGENT! Pay registration fee Rs 1500 via UPI and contact HR on WhatsApp hr123@gmail.com!!!"
    )
    assert scam_doc.combined_scam_prob >= 60.0
    assert scam_doc.risk_label == "High Scam Risk"

    genuine_doc = predict_document_scam(
        "Dear Candidate, We are pleased to offer you an internship at Zoho Corporation. "
        "Please reply to careers@zohocorp.com. Regards, HR Manager, Authorized Signatory. CIN U72900TN2010PTC075684."
    )
    assert genuine_doc.combined_scam_prob < 40.0

    score, label, hits = _score_text_sentiment("Great supportive mentors and timely stipend, totally genuine company!")
    assert label == "Positive"
    assert score > 0
    assert hits == []
