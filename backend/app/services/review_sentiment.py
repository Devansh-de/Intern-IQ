import asyncio
import os
import re
from typing import Optional

import httpx

from app.models.schemas import ReviewItem, ReviewSentimentReport

RATING_RE = re.compile(r"\b([1-5](?:\.[0-9])?)\s*(?:/\s*5|out of 5|stars?|★)", re.I)

POSITIVE_WORDS = {
    "good", "great", "excellent", "supportive", "helpful", "learning", "friendly",
    "legit", "genuine", "transparent", "professional", "flexible", "growth",
    "positive", "recommended", "best", "culture", "stipend", "timely", "mentor",
}
NEGATIVE_WORDS = {
    "bad", "worst", "toxic", "poor", "terrible", "pathetic", "horrible", "waste",
    "rude", "unprofessional", "overwork", "unpaid", "delayed", "harassment",
    "misleading", "disorganized", "pressure", "avoid",
}
SCAM_WORDS = {
    "scam", "fake", "fraud", "fraudulent", "registration fee", "security deposit",
    "training fee", "paid internship fee", "cheating", "loot", "ponzi",
}


def _score_text_sentiment(text: str) -> tuple[float, str, list[str]]:
    """Compute lexicon-based NLP sentiment score (-1.0 to +1.0) and scam keyword hits."""
    lower = text.lower()
    tokens = re.findall(r"[a-z]+", lower)
    pos_hits = sum(1 for t in tokens if t in POSITIVE_WORDS)
    neg_hits = sum(1 for t in tokens if t in NEGATIVE_WORDS)
    scam_hits = [kw for kw in SCAM_WORDS if kw in lower]

    raw = (pos_hits - neg_hits - 2 * len(scam_hits)) / max(1, pos_hits + neg_hits + len(scam_hits) + 2)
    score = round(max(-1.0, min(1.0, raw)), 2)

    if scam_hits or score <= -0.2:
        label = "Negative"
    elif score >= 0.15:
        label = "Positive"
    else:
        label = "Neutral"
    return score, label, scam_hits


async def _fetch_platform_reviews(
    client: httpx.AsyncClient,
    api_key: str,
    platform: str,
    query: str,
) -> list[ReviewItem]:
    try:
        resp = await client.post(
            "https://google.serper.dev/search",
            headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
            json={"q": query, "num": 10},
        )
        if resp.status_code != 200:
            return []
        items: list[ReviewItem] = []
        for row in resp.json().get("organic") or []:
            snippet = (row.get("snippet") or "").strip()
            title = (row.get("title") or "").strip()
            if not snippet:
                continue
            rating_match = RATING_RE.search(f"{title} {snippet}")
            rating = float(rating_match.group(1)) if rating_match else None
            score, sentiment, _ = _score_text_sentiment(f"{title} {snippet}")
            items.append(
                ReviewItem(
                    platform=platform,
                    title=title,
                    snippet=snippet,
                    url=row.get("link"),
                    rating=rating,
                    sentiment=sentiment,
                    sentiment_score=score,
                )
            )
        return items
    except Exception:
        return []


async def analyze_company_reviews(company_name: str, domain: str) -> ReviewSentimentReport:
    """Collect all available Glassdoor, AmbitionBox, Indeed, Google & Scam-report snippets and run NLP sentiment analysis."""
    serper_key = os.getenv("SERPER_API_KEY", "").strip()
    if not serper_key:
        return ReviewSentimentReport(
            status="unavailable",
            notes=["Add SERPER_API_KEY in backend/.env to collect Glassdoor, AmbitionBox, Indeed & Google Reviews."],
        )

    queries = [
        ("Glassdoor", f'"{company_name}" reviews (site:glassdoor.co.in OR site:glassdoor.com)'),
        ("AmbitionBox", f'"{company_name}" reviews site:ambitionbox.com'),
        ("Indeed", f'"{company_name}" reviews (site:indeed.com OR site:in.indeed.com)'),
        ("Google Reviews", f'"{company_name}" {domain} reviews rating'),
        ("Scam & Intern Reports", f'"{company_name}" (scam OR fake OR fraud OR "registration fee" OR "intern review") (site:reddit.com OR site:quora.com OR site:trustpilot.com OR site:glassdoor.co.in OR site:ambitionbox.com)'),
    ]

    async with httpx.AsyncClient(timeout=10.0) as client:
        batches = await asyncio.gather(
            *[_fetch_platform_reviews(client, serper_key, plat, q) for plat, q in queries]
        )

    # Deduplicate by URL/snippet across all 5 sources while analyzing 100% of returned results
    seen_keys: set[str] = set()
    all_reviews: list[ReviewItem] = []
    for batch in batches:
        for item in batch:
            dedup_key = (item.url or item.snippet[:80]).lower()
            if dedup_key not in seen_keys:
                seen_keys.add(dedup_key)
                all_reviews.append(item)
    if not all_reviews:
        return ReviewSentimentReport(
            status="no_reviews_found",
            notes=["No public review snippets found across Glassdoor, AmbitionBox, Indeed, or Google Reviews."],
        )

    pos = sum(1 for r in all_reviews if r.sentiment == "Positive")
    neu = sum(1 for r in all_reviews if r.sentiment == "Neutral")
    neg = sum(1 for r in all_reviews if r.sentiment == "Negative")

    scam_mentions: list[str] = []
    for r in all_reviews:
        _, _, hits = _score_text_sentiment(f"{r.title} {r.snippet}")
        for h in hits:
            if h not in scam_mentions:
                scam_mentions.append(h)

    ratings = [r.rating for r in all_reviews if r.rating is not None]
    avg_rating = round(sum(ratings) / len(ratings), 2) if ratings else None
    avg_score = round(sum(r.sentiment_score for r in all_reviews) / len(all_reviews), 2)

    scam_hit_count = sum(
        1 for r in all_reviews if _score_text_sentiment(f"{r.title} {r.snippet}")[2]
    )
    if scam_mentions and scam_hit_count >= 3:
        overall = "Scam Warning"
    elif avg_score >= 0.15 and pos >= neg:
        overall = "Positive"
    elif neg > pos:
        overall = "Negative"
    else:
        overall = "Mixed"

    return ReviewSentimentReport(
        status="analyzed",
        total_reviews=len(all_reviews),
        average_rating=avg_rating,
        overall_sentiment=overall,
        sentiment_score=avg_score,
        positive_count=pos,
        neutral_count=neu,
        negative_count=neg,
        scam_keywords_found=scam_mentions,
        reviews=all_reviews,
        notes=[f"Analyzed {len(all_reviews)} public review snippets using NLP sentiment scoring."],
    )
