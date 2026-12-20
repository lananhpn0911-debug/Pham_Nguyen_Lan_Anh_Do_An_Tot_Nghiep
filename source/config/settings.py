import os
from pathlib import Path

from dotenv import dotenv_values, load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
DEFAULTS = dotenv_values(ROOT / ".env.example", interpolate=False)
DEFAULT_MODEL = os.getenv("AI_MODEL", DEFAULTS.get("AI_MODEL", ""))
DB = Path(os.getenv("TESTGEN_DB", ROOT / "storage/database/testgen.sqlite"))
NO_THINKING_MODELS = os.getenv(
    "NO_THINKING_MODELS", DEFAULTS.get("AI_MODEL", "")
).split(",")
DEV = os.getenv("APP_ENV", "development") == "development"
ALLOWED = {x.strip().rstrip("/") for x in os.getenv("ALLOWED_BASE_URLS", "").split(",")}
PROVIDERS = {
    "OpenAI": "https://api.openai.com/v1",
    "Google Gemini": "https://generativelanguage.googleapis.com/v1beta/openai/",
    "OpenRouter": "https://openrouter.ai/api/v1",
    "DeepSeek": "https://api.deepseek.com/v1",
    "Groq": "https://api.groq.com/openai/v1",
    "Local LLM": "http://localhost:11434/v1",
    "Custom": os.getenv("AI_BASE_URL", DEFAULTS.get("AI_BASE_URL", "")),
}
