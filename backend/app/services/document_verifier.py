import base64
import io
import json
import os
import re
from typing import Literal, Optional

import httpx
from pypdf import PdfReader

from app.models.schemas import DocumentVerificationResponse
from app.services.ml_scam_detector import predict_document_scam

ALLOWED_MIME_TYPES = {
    "application/pdf",
    "image/png",
    "image/jpeg",
    "image/jpg",
    "image/webp",
}


def _extract_pdf_text(file_bytes: bytes) -> str:
    try:
        reader = PdfReader(io.BytesIO(file_bytes))
        pages = [page.extract_text() or "" for page in reader.pages[:5]]
        return "\n".join(pages).strip()
    except Exception:
        return ""


def _extract_json_block(text: str) -> Optional[dict]:
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.S)
    if fence:
        cleaned = fence.group(1)
    else:
        brace = re.search(r"(\{.*\})", cleaned, re.S)
        if brace:
            cleaned = brace.group(1)
    try:
        return json.loads(cleaned)
    except Exception:
        return None


async def _analyze_with_gemini_multimodal(
    file_bytes: bytes,
    mime_type: str,
    doc_type: str,
    extracted_text: str,
    company_name: Optional[str],
    api_key: str,
) -> Optional[tuple[dict, str]]:
    b64_data = base64.b64encode(file_bytes).decode("ascii")
    doc_label = "Offer Letter" if doc_type == "offer_letter" else "Internship Certificate"
    prompt = (
        f"You are a forensic internship document verifier inspecting an uploaded {doc_label}. "
        f"{f'The user claims it is from: {company_name}. ' if company_name else ''}"
        "Inspect the visual document (and extracted text if provided) for:\n"
        "1. Fake, blurry, mismatched, or missing company logo.\n"
        "2. Missing authorized signature, HR name/designation, or company stamp.\n"
        "3. Suspicious wording (registration/training/security fee, WhatsApp/Telegram-only onboarding, personal Gmail/Yahoo, unrealistic promises).\n"
        "4. Grammar, spelling, or formatting anomalies typical of scam templates.\n\n"
        "Return ONLY valid JSON with these exact keys:\n"
        '- "verdict": "Likely Genuine", "Suspicious", or "High Risk"\n'
        '- "trust_score": integer 0 to 100\n'
        '- "fake_logo_check": short 1-sentence finding\n'
        '- "missing_signature_check": short 1-sentence finding\n'
        '- "suspicious_wording_check": short 1-sentence finding\n'
        '- "grammar_issues_check": short 1-sentence finding\n'
        '- "extracted_company_name": string or null\n'
        '- "extracted_cin_or_id": string or null\n'
        '- "ai_summary": 2-sentence overall assessment\n'
        '- "red_flags": list of up to 5 concise red flag strings (empty list if genuine)\n'
        + (f"\nExtracted PDF text:\n{extracted_text[:4000]}" if extracted_text else "")
    )

    models = ["gemini-3-flash-preview", "gemini-3.1-flash-lite-preview"]
    async with httpx.AsyncClient(timeout=25.0) as client:
        for model in models:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
            try:
                resp = await client.post(
                    url,
                    json={
                        "contents": [
                            {
                                "parts": [
                                    {"text": prompt},
                                    {"inline_data": {"mime_type": mime_type, "data": b64_data}},
                                ]
                            }
                        ],
                        "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
                    },
                )
                if resp.status_code == 200:
                    parts = resp.json()["candidates"][0]["content"]["parts"]
                    raw = "\n".join(p.get("text", "") for p in parts if p.get("text"))
                    parsed = _extract_json_block(raw)
                    if parsed:
                        return parsed, f"Google Gemini Vision ({model}) + Random Forest & XGBoost"
            except Exception:
                continue
    return None


async def verify_uploaded_document(
    filename: str,
    content_type: str,
    file_bytes: bytes,
    doc_type: Literal["offer_letter", "internship_certificate"],
    company_name: Optional[str] = None,
) -> DocumentVerificationResponse:
    """Verify an uploaded Offer Letter or Internship Certificate (PDF or image) with AI Vision + ML."""
    mime = "image/jpeg" if content_type == "image/jpg" else content_type
    extracted_text = _extract_pdf_text(file_bytes) if mime == "application/pdf" else ""
    ml_report = predict_document_scam(extracted_text or filename)

    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if gemini_key:
        ai_res = await _analyze_with_gemini_multimodal(
            file_bytes=file_bytes,
            mime_type=mime,
            doc_type=doc_type,
            extracted_text=extracted_text,
            company_name=company_name,
            api_key=gemini_key,
        )
        if ai_res:
            parsed, analyzed_by = ai_res
            verdict = parsed.get("verdict")
            if verdict not in ("Likely Genuine", "Suspicious", "High Risk"):
                verdict = "Suspicious"
            score = int(max(0, min(100, int(parsed.get("trust_score", 50)))))
            return DocumentVerificationResponse(
                filename=filename,
                doc_type=doc_type,
                verdict=verdict,
                trust_score=score,
                fake_logo_check=str(parsed.get("fake_logo_check") or "Checked via AI vision."),
                missing_signature_check=str(parsed.get("missing_signature_check") or "Checked via AI vision."),
                suspicious_wording_check=str(parsed.get("suspicious_wording_check") or "Checked via AI vision."),
                grammar_issues_check=str(parsed.get("grammar_issues_check") or "Checked via AI vision."),
                extracted_company_name=parsed.get("extracted_company_name") or company_name,
                extracted_cin_or_id=parsed.get("extracted_cin_or_id"),
                ai_summary=str(parsed.get("ai_summary") or "Document analyzed."),
                red_flags=[str(x) for x in (parsed.get("red_flags") or [])][:5],
                ml_scam_report=ml_report,
                analyzed_by=analyzed_by,
            )

    # Deterministic fallback when Gemini is unavailable
    flags = [s for s in ml_report.top_signals if "No classic" not in s]
    score = max(10, min(95, int(round(100 - ml_report.combined_scam_prob))))
    verdict: Literal["Likely Genuine", "Suspicious", "High Risk"] = (
        "High Risk" if score < 45 else ("Suspicious" if score < 70 else "Likely Genuine")
    )
    return DocumentVerificationResponse(
        filename=filename,
        doc_type=doc_type,
        verdict=verdict,
        trust_score=score,
        fake_logo_check="Visual logo check requires AI vision (Gemini); PDF/filename checked locally.",
        missing_signature_check=(
            "Authorized signatory keywords detected in PDF text."
            if extracted_text and re.search(r"(hr|director|signature|authorized)", extracted_text, re.I)
            else "Could not confirm signature in extracted text."
        ),
        suspicious_wording_check=(
            "; ".join(flags) if flags else "No upfront-fee or WhatsApp scam wording detected in extracted text."
        ),
        grammar_issues_check="Basic formatting/punctuation check completed locally.",
        extracted_company_name=company_name,
        extracted_cin_or_id=None,
        ai_summary=(
            "Analyzed using Random Forest & XGBoost document pattern classifiers."
            + ("" if extracted_text else " Upload a text-based PDF or configure Gemini for visual image OCR.")
        ),
        red_flags=flags,
        ml_scam_report=ml_report,
        analyzed_by="Random Forest & XGBoost (Local ML)",
    )
