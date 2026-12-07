"""Settings from `.env`. The only place model and provider defaults live."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = ROOT / "skills" / "customer-story"
KNOWN_CUSTOMERS = ROOT / "config" / "known_customers.txt"

# gemini-2.5-flash is closed to new API keys (404 NOT_FOUND, checked 7 Dec 2026).
DEFAULT_MODELS = {"gemini": "gemini-3.5-flash", "ollama": "qwen2.5:7b"}
# Used when the main model's quota is exhausted. Free-tier quotas are per model.
DEFAULT_FALLBACK_MODELS = {"gemini": "gemini-3.5-flash-lite,gemini-3.1-flash-lite", "ollama": ""}
PROVIDERS = ("gemini", "ollama")
SEARCH_PROVIDERS = ("ddgs", "tavily", "fetch", "pasted")


@dataclass(frozen=True)
class Settings:
    model_provider: str = "gemini"
    model: str = DEFAULT_MODELS["gemini"]
    fallback_model: str = DEFAULT_FALLBACK_MODELS["gemini"]
    thinking_level: str = "low"  # gemini-3 models: minimal | low | medium | high | "" for model default
    gemini_api_key: str = ""
    ollama_url: str = "http://localhost:11434"
    search_provider: str = "ddgs"
    tavily_api_key: str = ""
    research_urls: tuple[str, ...] = field(default_factory=tuple)
    max_regenerations: int = 2  # repair rounds after the first draft
    output_dir: Path = ROOT / "output"
    user_agent: str = "FacilioCustomerStory/1.0"

    def problems(self) -> list[str]:
        """Setup problems a user must fix before a run. Empty list = ready."""
        out = []
        if self.model_provider not in PROVIDERS:
            out.append(f"MODEL_PROVIDER must be one of {PROVIDERS}, got '{self.model_provider}'.")
        if self.model_provider == "gemini" and not self.gemini_api_key:
            out.append("GEMINI_API_KEY is empty. Add a free key from Google AI Studio to .env, "
                       "or set MODEL_PROVIDER=ollama.")
        if self.search_provider not in SEARCH_PROVIDERS:
            out.append(f"SEARCH_PROVIDER must be one of {SEARCH_PROVIDERS}.")
        if self.search_provider == "tavily" and not self.tavily_api_key:
            out.append("SEARCH_PROVIDER=tavily needs TAVILY_API_KEY.")
        return out


def load_settings(env_file: Path | None = None) -> Settings:
    load_dotenv(env_file or ROOT / ".env", override=False)
    provider = os.getenv("MODEL_PROVIDER", "gemini").strip().lower() or "gemini"
    model = os.getenv("MODEL", "").strip() or DEFAULT_MODELS.get(provider, "")
    out = Path(os.getenv("OUTPUT_DIR", "output").strip() or "output")
    if not out.is_absolute():
        out = ROOT / out
    urls = tuple(u.strip() for u in os.getenv("RESEARCH_URLS", "").split(",") if u.strip())
    return Settings(
        model_provider=provider,
        model=model,
        fallback_model=os.getenv("FALLBACK_MODEL", "").strip() or DEFAULT_FALLBACK_MODELS.get(provider, ""),
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        ollama_url=os.getenv("OLLAMA_URL", "http://localhost:11434").strip(),
        search_provider=os.getenv("SEARCH_PROVIDER", "ddgs").strip().lower() or "ddgs",
        tavily_api_key=os.getenv("TAVILY_API_KEY", "").strip(),
        research_urls=urls,
        max_regenerations=int(os.getenv("MAX_REGENERATIONS", "2") or 2),
        thinking_level=os.getenv("THINKING_LEVEL", "low").strip().lower(),
        output_dir=out,
        user_agent=os.getenv("USER_AGENT", "FacilioCustomerStory/1.0").strip(),
    )
