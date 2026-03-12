"""
Curiosity Engine - Application Configuration

Loads settings from .env file and provides typed access
to all configuration values across the application.
"""

from pydantic_settings import BaseSettings
from pathlib import Path


class Settings(BaseSettings):
    """Application settings loaded from environment variables / .env file."""

    # --- Ollama / LLM ---
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "mistral"
    # Fallback to mistral if .env not loaded, but we expect mistral:7b

    # --- Scraping ---
    max_scrape_pages: int = 10
    scrape_timeout: int = 30  # seconds

    # --- Pipeline ---
    chunk_max_tokens: int = 1500
    chunk_overlap_tokens: int = 100

    # --- General ---
    app_name: str = "Curiosity Engine"
    debug: bool = True

    model_config = {
        # Fix: Point correctly to miniproject/.env
        # app/config.py -> app -> backend -> miniproject -> .env
        "env_file": str(Path(__file__).resolve().parent.parent.parent / ".env"),
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


# Singleton instance
settings = Settings()
