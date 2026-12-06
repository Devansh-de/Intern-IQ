from datetime import datetime, timezone
from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator


class VerifyRequest(BaseModel):
    company_name: str = Field(..., min_length=2, max_length=200)
    website_url: str = Field(..., min_length=4, max_length=500)

    @field_validator("company_name")
    @classmethod
    def clean_company_name(cls, v: str) -> str:
        cleaned = " ".join(v.strip().split())
        if len(cleaned) < 2:
            raise ValueError("Company name must be at least 2 characters.")
        return cleaned

    @field_validator("website_url")
    @classmethod
    def normalize_url(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned.startswith(("http://", "https://")):
            cleaned = f"https://{cleaned}"
        return cleaned


class DomainReport(BaseModel):
    domain: str
    is_reachable: bool = False
    http_status: Optional[int] = None
    final_url: Optional[str] = None
    domain_age_days: Optional[int] = None
    created_date: Optional[str] = None
    expiry_date: Optional[str] = None
    registrar: Optional[str] = None
    ssl_valid: bool = False
    ssl_issuer: Optional[str] = None
    ssl_expiry: Optional[str] = None
    has_mx_records: bool = False
    has_spf_record: bool = False
    has_dmarc_record: bool = False
    notes: list[str] = Field(default_factory=list)


class WebsiteReport(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    pages_scanned: list[str] = Field(default_factory=list)
    emails: list[str] = Field(default_factory=list)
    official_domain_emails: list[str] = Field(default_factory=list)
    free_webmail_emails: list[str] = Field(default_factory=list)
    phones: list[str] = Field(default_factory=list)
    addresses: list[str] = Field(default_factory=list)
    social_links: dict[str, str] = Field(default_factory=dict)
    extracted_cin: Optional[str] = None
    extracted_gstin: Optional[str] = None
    extracted_udyam: Optional[str] = None
    has_privacy_policy: bool = False
    has_terms_of_service: bool = False
    red_flags: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class OfficeReport(BaseModel):
    raw_address: Optional[str] = None
    verified_address: Optional[str] = None
    all_addresses: list[str] = Field(default_factory=list)
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    city: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = None
    is_verified: bool = False
    confidence: Literal["high", "medium", "low", "none"] = "none"
    source: str = "none"
    notes: list[str] = Field(default_factory=list)


class LinkedInReport(BaseModel):
    profile_url: Optional[str] = None
    company_title: Optional[str] = None
    summary: Optional[str] = None
    industry: Optional[str] = None
    followers_or_size: Optional[str] = None
    website_match: bool = False
    is_verified: bool = False
    status: Literal["verified", "discovered_from_website", "not_found", "limited_without_search_api"] = "not_found"
    source: str = "website_discovery"
    notes: list[str] = Field(default_factory=list)


class RegistryReport(BaseModel):
    cin: Optional[str] = None
    cin_format_valid: bool = False
    company_status: Optional[str] = None  # Active, Strike Off, Dormant, Expired, Unknown
    incorporation_date: Optional[str] = None
    company_class: Optional[str] = None
    registered_address: Optional[str] = None
    directors: list[str] = Field(default_factory=list)
    license_status: Literal["Active", "Expired", "Inactive", "Unverified"] = "Unverified"
    msme_udyam_id: Optional[str] = None
    msme_status: Literal["Registered", "Expired", "Not Found", "Unverified"] = "Unverified"
    gstin: Optional[str] = None
    gst_status: Literal["Active", "Format Valid (Unverified)", "Not Found", "Invalid"] = "Not Found"
    source: str = "website_and_local_seed"
    is_live_registry_verified: bool = False
    notes: list[str] = Field(default_factory=list)


class ScoreFactor(BaseModel):
    category: str
    label: str
    points: int
    max_points: int
    status: Literal["pass", "warn", "fail", "info"]
    detail: str


class ReviewItem(BaseModel):
    platform: str
    title: str
    snippet: str
    url: Optional[str] = None
    rating: Optional[float] = None
    sentiment: Literal["Positive", "Neutral", "Negative"] = "Neutral"
    sentiment_score: float = 0.0


class ReviewSentimentReport(BaseModel):
    status: Literal["analyzed", "no_reviews_found", "unavailable"] = "unavailable"
    total_reviews: int = 0
    average_rating: Optional[float] = None
    overall_sentiment: Literal["Positive", "Mixed", "Negative", "Scam Warning", "Unknown"] = "Unknown"
    sentiment_score: float = 0.0
    positive_count: int = 0
    neutral_count: int = 0
    negative_count: int = 0
    scam_keywords_found: list[str] = Field(default_factory=list)
    reviews: list[ReviewItem] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class MLScamPrediction(BaseModel):
    random_forest_scam_prob: float = 0.0
    xgboost_scam_prob: float = 0.0
    combined_scam_prob: float = 0.0
    risk_label: Literal["Low Scam Risk", "Moderate Risk", "High Scam Risk"] = "Low Scam Risk"
    top_signals: list[str] = Field(default_factory=list)


class DocumentVerificationResponse(BaseModel):
    filename: str
    doc_type: Literal["offer_letter", "internship_certificate"]
    verdict: Literal["Likely Genuine", "Suspicious", "High Risk"]
    trust_score: int = Field(..., ge=0, le=100)
    fake_logo_check: str
    missing_signature_check: str
    suspicious_wording_check: str
    grammar_issues_check: str
    extracted_company_name: Optional[str] = None
    extracted_cin_or_id: Optional[str] = None
    ai_summary: str
    red_flags: list[str] = Field(default_factory=list)
    ml_scam_report: MLScamPrediction
    analyzed_by: str


class AIAnalysisReport(BaseModel):
    status: Literal["analyzed", "not_configured", "error"] = "not_configured"
    provider: Optional[str] = None
    model: Optional[str] = None
    legitimacy_assessment: Optional[str] = None
    inferred_industry: Optional[str] = None
    inferred_headquarters: Optional[str] = None
    fetched_cin: Optional[str] = None
    fetched_company_status: Optional[str] = None
    fetched_incorporation_date: Optional[str] = None
    fetched_directors: list[str] = Field(default_factory=list)
    fetched_registered_address: Optional[str] = None
    fetched_gstin: Optional[str] = None
    fetched_msme_udyam: Optional[str] = None
    fetched_linkedin_url: Optional[str] = None
    fetched_linkedin_size: Optional[str] = None
    positive_signals: list[str] = Field(default_factory=list)
    risk_signals: list[str] = Field(default_factory=list)
    review_consensus: Optional[str] = None
    verification_checklist: list[str] = Field(default_factory=list)
    recommendation_for_student: Optional[str] = None
    notes: list[str] = Field(default_factory=list)


class VerificationResponse(BaseModel):
    id: Optional[int] = None
    checked_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"))
    company_name: str
    website_url: str
    trust_score: int = Field(..., ge=0, le=100)
    verdict: Literal["Likely Genuine", "Moderate Risk", "High Risk"]
    summary: str
    domain_report: DomainReport
    website_report: WebsiteReport
    office_report: OfficeReport
    linkedin_report: LinkedInReport
    registry_report: RegistryReport
    ai_report: Optional[AIAnalysisReport] = None
    review_report: Optional[ReviewSentimentReport] = None
    ml_scam_report: Optional[MLScamPrediction] = None
    score_factors: list[ScoreFactor] = Field(default_factory=list)


class HistorySummary(BaseModel):
    id: int
    company_name: str
    website_url: str
    trust_score: int
    verdict: str
    checked_at: str
