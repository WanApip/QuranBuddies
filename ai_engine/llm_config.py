
import os
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[1]

load_dotenv(PROJECT_ROOT / ".env")

MODEL_VERSION_REFERENCE = "DeepSeek-V4.1-Flash-1017"

PRICE_REFERENCE_DATE = "2026-12-13"


def get_llm_config():

    return {
        "provider": "deepseek",
        "base_url": os.getenv(
            "DEEPSEEK_BASE_URL",
            "https://api.deepseek.com"
        ).rstrip("/"),

        "model": os.getenv(
            "QURANBUDDIES_LLM_MODEL",
            "deepseek-flash"
        ),

        "thinking": False,
        "max_tokens": 512,
        "timeout_seconds": 120,
        "max_retries": 0,

        "model_version_reference":
            MODEL_VERSION_REFERENCE,

        "price_reference_date":
            PRICE_REFERENCE_DATE,

        "prices_per_million_tokens": {
            "off_peak": {
                "cache_hit": 0.003,
                "cache_miss": 0.15,
                "output": 0.60
            },
            "peak": {
                "cache_hit": 0.006,
                "cache_miss": 0.30,
                "output": 1.20
            }
        }
    }


def get_api_key():

    key = os.getenv(
        "DEEPSEEK_API_KEY", ""
    ).strip()

    if (
        not key
        or key == "your_actual_api_key_here"
    ):

        raise RuntimeError(
            "DEEPSEEK_API_KEY is missing. "
            "Configure your root .env file."
        )

    return key
