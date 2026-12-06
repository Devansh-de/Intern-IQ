import os
from pathlib import Path

from dotenv import dotenv_values, load_dotenv
from fastapi import Body, FastAPI
from pydantic import BaseModel

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"

CONFIGURABLE_KEYS = [
    {
        "key": "GEMINI_API_KEY",
        "label": "Google Gemini API Key (Free Tier)",
        "description": "Free AI model (no credit card required) to analyze website content, scam signals & company legitimacy.",
        "url": "https://aistudio.google.com/apikey",
    },
    {
        "key": "GROQ_API_KEY",
        "label": "Groq API Key (Free Tier)",
        "description": "Free fast Llama 3.3 AI analysis (no credit card required) for internship & company legitimacy review.",
        "url": "https://console.groq.com/keys",
    },
    {
        "key": "OPENAI_API_KEY",
        "label": "OpenAI GPT API Key (Optional)",
        "description": "Use OpenAI GPT-4o-mini for AI-powered internship & company legitimacy analysis.",
        "url": "https://platform.openai.com/api-keys",
    },
    {
        "key": "ANTHROPIC_API_KEY",
        "label": "Anthropic Claude API Key (Optional)",
        "description": "Use Claude Haiku for AI-powered internship & company legitimacy analysis.",
        "url": "https://console.anthropic.com/settings/keys",
    },
    {
        "key": "OLLAMA_BASE_URL",
        "label": "Local Ollama URL (100% Free, No Key)",
        "description": "Run local AI completely free & offline via Ollama (e.g. http://localhost:11434).",
        "url": "https://ollama.com",
    },
    {
        "key": "SERPER_API_KEY",
        "label": "Serper API Key (Free 2,500/mo)",
        "description": "Live LinkedIn company profile, headcount & follower enrichment via Google Search.",
        "url": "https://serper.dev",
    },
    {
        "key": "TAVILY_API_KEY",
        "label": "Tavily API Key (Free Tier)",
        "description": "Alternative LinkedIn enrichment search API.",
        "url": "https://tavily.com",
    },
    {
        "key": "GOOGLE_PLACES_API_KEY",
        "label": "Google Places API Key",
        "description": "High-accuracy physical office geocoding & business verification.",
        "url": "https://console.cloud.google.com/apis/library/places-backend.googleapis.com",
    },
    {
        "key": "KYB_API_KEY",
        "label": "KYB API Key (MCA / MSME Live)",
        "description": "Live MCA CIN, company status, directors & MSME/Udyam registry verification (e.g. Sandbox.co.in or Surepass).",
        "url": "https://sandbox.co.in",
    },
    {
        "key": "KYB_PROVIDER_URL",
        "label": "KYB Provider Endpoint URL",
        "description": "Full API endpoint URL for your KYB provider (e.g. https://api.sandbox.co.in/kyc/registry/mca/company).",
        "url": "https://sandbox.co.in/docs",
    },
    {
        "key": "DATA_GOV_IN_API_KEY",
        "label": "data.gov.in API Key",
        "description": "Open Government Data Platform India API key for MCA Company Master Data.",
        "url": "https://data.gov.in",
    },
]


class SettingsKey(BaseModel):
    key: str
    value: str


class SettingsPayload(BaseModel):
    keys: list[SettingsKey]


def _read_env_file() -> dict[str, str]:
    if not ENV_PATH.exists():
        return {}
    return dict(dotenv_values(ENV_PATH))


def _write_env_file(data: dict[str, str]) -> None:
    lines = []
    for k, v in data.items():
        # Quote values containing spaces
        if " " in v and not (v.startswith('"') and v.endswith('"')):
            v = f'"{v}"'
        lines.append(f"{k}={v}")
    ENV_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def get_settings_router() -> list[dict]:
    """Return current key status (masked) for all configurable keys."""
    current = _read_env_file()
    # Also check live environment (already loaded at startup)
    result = []
    for item in CONFIGURABLE_KEYS:
        raw = current.get(item["key"]) or os.getenv(item["key"], "")
        configured = bool(raw and raw.strip())
        # Mask: show first 6 chars + ****
        masked = (raw[:6] + "••••••••••") if configured and len(raw) > 6 else ("••••••••••" if configured else "")
        result.append({
            **item,
            "configured": configured,
            "masked_value": masked,
        })
    return result


def save_settings(payload: SettingsPayload) -> dict:
    """Write provided keys to backend/.env and reload into os.environ."""
    current = _read_env_file()
    changed = []
    for entry in payload.keys:
        if entry.key not in [k["key"] for k in CONFIGURABLE_KEYS]:
            continue  # Only allow known keys
        value = entry.value.strip()
        if value:
            current[entry.key] = value
            os.environ[entry.key] = value  # Hot-reload into live process
            changed.append(entry.key)
        elif entry.key in current and not value:
            # Empty value = clear the key
            del current[entry.key]
            os.environ.pop(entry.key, None)
            changed.append(f"{entry.key} (cleared)")
    _write_env_file(current)
    # Reload dotenv so the process picks up changes
    load_dotenv(ENV_PATH, override=True)
    return {"saved": changed, "total_configured": sum(1 for v in current.values() if v.strip())}
