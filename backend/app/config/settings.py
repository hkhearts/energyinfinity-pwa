from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "ENERGY INFINITY PWA API"
    app_env: str = "development"
    allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173,https://energyinfinity-pwa.vercel.app"
    max_upload_mb: int = 10
    temp_file_ttl_seconds: int = 900
    rate_limit_per_minute: int = 60

    # Interchangeable OCR provider: "auto", "local", "google_vision", or "gemini_vision"
    ocr_provider: str = "auto"
    google_cloud_vision_api_key: str = ""
    gemini_api_key: str = ""
    solariq_config_dir: str = ""

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
