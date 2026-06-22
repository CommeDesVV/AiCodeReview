import json

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    anthropic_api_key: str = ""
    deepseek_api_key: str = ""  # separate key for DeepSeek proxy
    api_base_url: str = ""  # e.g. https://api.deepseek.com/anthropic for DeepSeek
    model: str = "claude-sonnet-4-20250514"
    max_tokens: int = 8192
    context_window: int = 200000

    model_presets_json: str = ""  # JSON array: [{"id":"","name":"","model":"","base_url":""}]

    @property
    def model_presets(self) -> list[dict]:
        """Return available model presets for the frontend selector."""
        if self.model_presets_json.strip():
            try:
                return json.loads(self.model_presets_json)
            except json.JSONDecodeError:
                pass
        # Default presets
        # When api_base_url is set (DeepSeek proxy), the Claude presets also route through it.
        # Presets with "api_key": "deepseek" use deepseek_api_key; others use anthropic_api_key.
        if self.api_base_url:
            # DeepSeek proxy mode — default to DeepSeek preset
            presets = [
                {"id": "deepseek", "name": "DeepSeek", "model": "deepseek-v4-pro", "base_url": self.api_base_url, "api_key": "deepseek"},
            ]
        else:
            # Direct Anthropic mode
            presets = [
                {"id": "claude-sonnet", "name": "Claude Sonnet 4", "model": "claude-sonnet-4-20250514", "base_url": ""},
                {"id": "claude-opus", "name": "Claude Opus 4", "model": "claude-opus-4-20250514", "base_url": ""},
            ]
        return presets

    database_url: str = "sqlite:///./data/reviews.db"

    upload_dir: str = "./data/uploads"
    max_upload_size_mb: int = 50
    diff_context_lines: int = 5
    max_file_diff_tokens: int = 50000
    semantic_context_lines: int = 30

    webhook_timeout_sec: int = 30

    # Safeguards
    review_timeout_sec: int = 600         # max duration per review in seconds
    max_concurrent_reviews: int = 2       # max reviews running simultaneously
    rate_limit_per_minute: int = 10       # max review submissions per minute

    auth_token: str = ""
    cors_origins: str = "http://localhost:5173"  # comma-separated CORS origins

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
