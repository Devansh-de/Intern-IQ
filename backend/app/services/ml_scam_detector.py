from functools import lru_cache
import re
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from xgboost import XGBClassifier

from app.models.schemas import (
    DomainReport,
    LinkedInReport,
    MLScamPrediction,
    OfficeReport,
    RegistryReport,
    ReviewSentimentReport,
    WebsiteReport,
)


@lru_cache(maxsize=1)
def _train_company_models() -> tuple[RandomForestClassifier, XGBClassifier]:
    """
    Train Random Forest & XGBoost classifiers on structured legitimacy/scam feature prototypes.
    Features:
      [domain_age_yrs, ssl_valid, has_mx, has_spf_dmarc, official_emails, free_webmail,
       red_flags, compliance_pages, linkedin_verified, office_verified, has_cin, neg_review_ratio]
    Label: 0 = Genuine, 1 = Scam / High Risk
    """
    X = np.array([
        # Genuine established companies
        [10.0, 1, 1, 1, 2, 0, 0, 1, 1, 1, 1, 0.0],
        [5.0,  1, 1, 1, 1, 0, 0, 1, 1, 1, 1, 0.1],
        [12.0, 1, 1, 0, 1, 0, 0, 1, 1, 1, 1, 0.0],
        [3.0,  1, 1, 1, 1, 0, 0, 1, 1, 0, 1, 0.2],
        [8.0,  1, 1, 1, 0, 0, 0, 1, 1, 1, 1, 0.1],
        [2.0,  1, 1, 0, 1, 0, 0, 1, 1, 1, 0, 0.0],
        [1.5,  1, 1, 0, 1, 0, 0, 0, 1, 1, 0, 0.2],
        [4.0,  1, 1, 1, 0, 0, 0, 0, 1, 1, 1, 0.0],
        # Scam / High-risk internship patterns
        [0.1,  0, 0, 0, 0, 2, 2, 0, 0, 0, 0, 0.8],
        [0.2,  1, 0, 0, 0, 1, 3, 0, 0, 0, 0, 0.9],
        [0.05, 0, 0, 0, 0, 1, 1, 0, 0, 0, 0, 0.7],
        [0.4,  1, 1, 0, 0, 2, 2, 0, 0, 0, 0, 0.6],
        [0.3,  0, 1, 0, 0, 1, 2, 0, 0, 0, 0, 0.5],
        [1.0,  1, 0, 0, 0, 1, 2, 0, 0, 0, 0, 0.8],
        [0.2,  1, 0, 0, 0, 0, 3, 0, 0, 0, 0, 0.7],
        [0.1,  0, 0, 0, 0, 3, 1, 0, 0, 0, 0, 1.0],
    ], dtype=float)
    y = np.array([0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1], dtype=int)

    rf = RandomForestClassifier(n_estimators=100, random_state=42)
    rf.fit(X, y)

    xgb = XGBClassifier(
        n_estimators=60,
        max_depth=3,
        learning_rate=0.15,
        eval_metric="logloss",
        random_state=42,
    )
    xgb.fit(X, y)
    return rf, xgb


@lru_cache(maxsize=1)
def _train_document_models() -> tuple[RandomForestClassifier, XGBClassifier]:
    """
    Train Random Forest & XGBoost classifiers for Offer Letter / Certificate scam patterns.
    Features:
      [fee_demand_hits, whatsapp_telegram_hits, free_webmail_hits, urgency_hits,
       has_corporate_email, has_signature_words, has_reg_id, grammar_anomaly_score]
    Label: 0 = Genuine Document, 1 = Suspicious / Fake Document
    """
    X = np.array([
        # Genuine offer letters / certificates
        [0, 0, 0, 0, 1, 1, 1, 0.0],
        [0, 0, 0, 0, 1, 1, 0, 0.1],
        [0, 0, 0, 0, 1, 1, 1, 0.05],
        [0, 0, 0, 0, 0, 1, 1, 0.1],
        [0, 0, 0, 0, 1, 1, 0, 0.0],
        # Fake / scam offer letters
        [2, 1, 1, 2, 0, 0, 0, 0.7],
        [1, 1, 1, 1, 0, 0, 0, 0.6],
        [2, 0, 1, 1, 0, 0, 0, 0.5],
        [1, 1, 0, 2, 0, 0, 0, 0.8],
        [1, 0, 1, 1, 0, 1, 0, 0.6],
    ], dtype=float)
    y = np.array([0, 0, 0, 0, 0, 1, 1, 1, 1, 1], dtype=int)

    rf = RandomForestClassifier(n_estimators=100, random_state=42)
    rf.fit(X, y)

    xgb = XGBClassifier(
        n_estimators=50,
        max_depth=3,
        learning_rate=0.15,
        eval_metric="logloss",
        random_state=42,
    )
    xgb.fit(X, y)
    return rf, xgb


def predict_company_scam(
    domain: DomainReport,
    website: WebsiteReport,
    office: OfficeReport,
    linkedin: LinkedInReport,
    registry: RegistryReport,
    reviews: ReviewSentimentReport,
) -> MLScamPrediction:
    """Run Random Forest and XGBoost scam pattern prediction on company verification signals."""
    age_yrs = min(20.0, (domain.domain_age_days or 0) / 365.0)
    neg_ratio = (
        reviews.negative_count / reviews.total_reviews
        if reviews.total_reviews > 0
        else 0.0
    )
    features = np.array([[
        age_yrs,
        1.0 if domain.ssl_valid else 0.0,
        1.0 if domain.has_mx_records else 0.0,
        1.0 if (domain.has_spf_record or domain.has_dmarc_record) else 0.0,
        float(len(website.official_domain_emails)),
        float(len(website.free_webmail_emails)),
        float(len(website.red_flags)),
        1.0 if (website.has_privacy_policy or website.has_terms_of_service) else 0.0,
        1.0 if linkedin.is_verified else 0.0,
        1.0 if office.is_verified else 0.0,
        1.0 if registry.cin_format_valid else 0.0,
        float(neg_ratio),
    ]], dtype=float)

    rf, xgb = _train_company_models()
    rf_prob = float(rf.predict_proba(features)[0][1]) * 100.0
    xgb_prob = float(xgb.predict_proba(features)[0][1]) * 100.0
    combined = round((rf_prob + xgb_prob) / 2.0, 1)

    signals: list[str] = []
    if len(website.red_flags) > 0:
        signals.append(f"{len(website.red_flags)} scam keyword pattern(s) on website")
    if len(website.free_webmail_emails) > 0 and len(website.official_domain_emails) == 0:
        signals.append("Uses free webmail instead of corporate domain email")
    if not domain.ssl_valid:
        signals.append("Missing/invalid SSL certificate")
    if (domain.domain_age_days or 0) < 180 and domain.domain_age_days is not None:
        signals.append("Young domain (< 6 months)")
    if reviews.scam_keywords_found:
        signals.append(f"Review scam mentions: {', '.join(reviews.scam_keywords_found[:3])}")
    if not signals:
        signals.append("No high-risk scam patterns detected by Random Forest / XGBoost")

    risk_label = "High Scam Risk" if combined >= 60 else ("Moderate Risk" if combined >= 30 else "Low Scam Risk")
    return MLScamPrediction(
        random_forest_scam_prob=round(rf_prob, 1),
        xgboost_scam_prob=round(xgb_prob, 1),
        combined_scam_prob=combined,
        risk_label=risk_label,
        top_signals=signals[:4],
    )


def predict_document_scam(text: str) -> MLScamPrediction:
    """Run Random Forest and XGBoost scam pattern prediction on extracted offer letter / certificate text."""
    lower = text.lower()
    fee_hits = len(re.findall(r"(registration fee|security deposit|training fee|processing fee|pay rs|pay inr|upi|paytm)", lower))
    wa_hits = len(re.findall(r"(whatsapp|telegram|dm us)", lower))
    free_mail_hits = len(re.findall(r"@(gmail|yahoo|outlook|hotmail)\.com", lower))
    urgency_hits = len(re.findall(r"(pay within|urgent|limited seats|offer expires|last chance|immediately)", lower))
    has_corp_email = 1.0 if re.search(r"[a-z0-9._%+-]+@(?!gmail|yahoo|outlook|hotmail)[a-z0-9.-]+\.[a-z]{2,}", lower) else 0.0
    has_sig = 1.0 if re.search(r"(hr manager|human resources|authorized signatory|director|signature|regards)", lower) else 0.0
    has_reg = 1.0 if re.search(r"([LU][0-9]{5}[A-Z]{2}[0-9]{4}[A-Z]{3}[0-9]{6}|UDYAM-[A-Z]{2}-\d{2}-\d{7})", text, re.I) else 0.0

    # Simple heuristic grammar anomaly score (excessive ALL CAPS or repeated punctuation)
    caps_words = len(re.findall(r"\b[A-Z]{5,}\b", text))
    exclamations = text.count("!")
    grammar_score = min(1.0, (caps_words * 0.05) + (exclamations * 0.15))

    features = np.array([[
        float(fee_hits),
        float(wa_hits),
        float(free_mail_hits),
        float(urgency_hits),
        has_corp_email,
        has_sig,
        has_reg,
        grammar_score,
    ]], dtype=float)

    rf, xgb = _train_document_models()
    rf_prob = float(rf.predict_proba(features)[0][1]) * 100.0
    xgb_prob = float(xgb.predict_proba(features)[0][1]) * 100.0
    combined = round((rf_prob + xgb_prob) / 2.0, 1)

    signals: list[str] = []
    if fee_hits:
        signals.append("Mentions registration / security / training fee payment")
    if wa_hits:
        signals.append("Requests onboarding via WhatsApp / Telegram")
    if free_mail_hits and not has_corp_email:
        signals.append("Uses personal Gmail/Yahoo instead of official company email")
    if urgency_hits:
        signals.append("Uses high-pressure urgency wording")
    if not has_sig:
        signals.append("No clear authorized signatory / HR designation detected")
    if not signals:
        signals.append("No classic offer-letter scam patterns detected by ML models")

    risk_label = "High Scam Risk" if combined >= 60 else ("Moderate Risk" if combined >= 30 else "Low Scam Risk")
    return MLScamPrediction(
        random_forest_scam_prob=round(rf_prob, 1),
        xgboost_scam_prob=round(xgb_prob, 1),
        combined_scam_prob=combined,
        risk_label=risk_label,
        top_signals=signals[:4],
    )
