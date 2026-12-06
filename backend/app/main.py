import asyncio
from contextlib import asynccontextmanager
import re

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from app.db import delete_verification, get_verification_by_id, init_db, list_history, save_verification
from app.models.schemas import (
    DocumentVerificationResponse,
    HistorySummary,
    VerificationResponse,
    VerifyRequest,
)
from app.services.ai_analyzer import analyze_with_ai
from app.services.document_verifier import ALLOWED_MIME_TYPES, verify_uploaded_document
from app.services.domain_checker import check_domain
from app.services.linkedin_provider import check_linkedin
from app.services.ml_scam_detector import predict_company_scam
from app.services.office_verifier import verify_office
from app.services.registry_provider import check_registry, is_valid_cin_format
from app.services.review_sentiment import analyze_company_reviews
from app.services.scoring_engine import compute_trust_score
from app.services.url_safety import extract_hostname
from app.services.website_crawler import crawl_website
from app.settings_manager import SettingsPayload, get_settings_router, save_settings

load_dotenv()


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="InternIQ Verification API",
    description="Verify company & internship legitimacy directly from company name and website URL.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000", "http://localhost:3001", "http://127.0.0.1:3001"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
async def health_check() -> dict:
    return {"status": "ok", "service": "InternIQ"}


@app.get("/api/settings")
async def get_settings() -> list:
    return get_settings_router()


@app.post("/api/settings")
async def update_settings(payload: SettingsPayload) -> dict:
    return save_settings(payload)


@app.post("/api/verify", response_model=VerificationResponse)
async def verify_company(payload: VerifyRequest) -> VerificationResponse:
    domain = extract_hostname(payload.website_url)

    # Phase 1: Domain technical checks + website content crawl in parallel
    domain_report, website_report = await asyncio.gather(
        check_domain(payload.website_url),
        crawl_website(payload.website_url),
    )

    # Phase 2: Registry + LinkedIn + Review Sentiment (Glassdoor, AmbitionBox, Indeed, Google) in parallel
    registry_report, linkedin_report, review_report = await asyncio.gather(
        check_registry(
            company_name=payload.company_name,
            domain=domain,
            extracted_cin=website_report.extracted_cin,
            extracted_gstin=website_report.extracted_gstin,
            extracted_udyam=website_report.extracted_udyam,
        ),
        check_linkedin(
            company_name=payload.company_name,
            domain=domain,
            discovered_linkedin_url=website_report.social_links.get("linkedin"),
            website_title=website_report.title,
            website_description=website_report.description,
        ),
        analyze_company_reviews(company_name=payload.company_name, domain=domain),
    )

    # Phase 3: Office verification using extracted site addresses or MCA registered address
    office_report = await verify_office(
        company_name=payload.company_name,
        extracted_addresses=website_report.addresses,
        registry_address=registry_report.registered_address,
    )

    ml_scam_report = predict_company_scam(
        domain=domain_report,
        website=website_report,
        office=office_report,
        linkedin=linkedin_report,
        registry=registry_report,
        reviews=review_report,
    )

    # Phase 4: Deep AI Legitimacy Analysis (cross-verifying reviews, ML scam scores, registry & domain signals)
    ai_report = await analyze_with_ai(
        company_name=payload.company_name,
        website_url=payload.website_url,
        domain=domain_report,
        website=website_report,
        office=office_report,
        linkedin=linkedin_report,
        registry=registry_report,
        reviews=review_report,
        ml_scam=ml_scam_report,
    )

    # Merge only non-registry qualitative enrichment (industry / HQ fallback) from AI;
    # never overwrite MCA CIN/GSTIN/MSME with ungrounded LLM guesses.
    hq_fallback: str | None = None
    if linkedin_report.summary:
        hq_match = re.search(r"Headquarters\s*:\s*([^;\n.]+)", linkedin_report.summary, re.I)
        if hq_match:
            hq_fallback = hq_match.group(1).strip()

    if ai_report and ai_report.status == "analyzed":
        if not linkedin_report.industry and ai_report.inferred_industry:
            linkedin_report.industry = ai_report.inferred_industry
        if not hq_fallback and ai_report.inferred_headquarters:
            hq_fallback = ai_report.inferred_headquarters

    if not office_report.is_verified and hq_fallback:
        office_report = await verify_office(
            company_name=payload.company_name,
            extracted_addresses=[],
            registry_address=hq_fallback,
        )

    # Collect all unique discovered addresses (website + MCA registered + geocoded)
    seen_addrs: set[str] = set()
    all_addrs: list[str] = []
    for addr in [
        registry_report.registered_address,
        *website_report.addresses,
        office_report.raw_address,
        office_report.verified_address,
    ]:
        if addr and addr.strip():
            norm = addr.strip()
            if norm.lower() not in seen_addrs:
                seen_addrs.add(norm.lower())
                all_addrs.append(norm)
    office_report.all_addresses = all_addrs

    score, verdict, summary, factors = compute_trust_score(
        domain=domain_report,
        website=website_report,
        office=office_report,
        linkedin=linkedin_report,
        registry=registry_report,
    )

    response = VerificationResponse(
        company_name=payload.company_name,
        website_url=payload.website_url,
        trust_score=score,
        verdict=verdict,
        summary=summary,
        domain_report=domain_report,
        website_report=website_report,
        office_report=office_report,
        linkedin_report=linkedin_report,
        registry_report=registry_report,
        ai_report=ai_report,
        review_report=review_report,
        ml_scam_report=ml_scam_report,
        score_factors=factors,
    )
    response.id = save_verification(response)
    return response


@app.get("/api/history", response_model=list[HistorySummary])
async def get_history() -> list[HistorySummary]:
    return list_history(limit=4)


@app.get("/api/history/{report_id}", response_model=VerificationResponse)
async def get_history_item(report_id: int) -> VerificationResponse:
    report = get_verification_by_id(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Verification report not found.")
    return report


@app.delete("/api/history/{report_id}")
async def remove_history_item(report_id: int) -> dict:
    deleted = delete_verification(report_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Verification report not found.")
    return {"deleted": True, "id": report_id}


@app.post("/api/verify-document", response_model=DocumentVerificationResponse)
async def verify_document_endpoint(
    file: UploadFile = File(...),
    doc_type: str = Form("offer_letter"),
    company_name: str = Form(""),
) -> DocumentVerificationResponse:
    if doc_type not in ("offer_letter", "internship_certificate"):
        raise HTTPException(status_code=400, detail="doc_type must be offer_letter or internship_certificate.")
    content_type = (file.content_type or "").lower()
    if content_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=400,
            detail="Unsupported file type. Upload a PDF, PNG, JPG, or WEBP file.",
        )
    file_bytes = await file.read()
    if not file_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(file_bytes) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File size exceeds 10 MB limit.")
    return await verify_uploaded_document(
        filename=file.filename or "document",
        content_type=content_type,
        file_bytes=file_bytes,
        doc_type=doc_type,  # type: ignore[arg-type]
        company_name=company_name.strip() or None,
    )
