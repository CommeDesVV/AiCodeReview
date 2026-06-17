from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    anthropic_api_key: str = ""
    api_base_url: str = ""  # e.g. https://api.deepseek.com/anthropic for DeepSeek
    model: str = "claude-sonnet-4-20250514"
    max_tokens: int = 4096
    context_window: int = 200000

    database_url: str = "sqlite:///./data/reviews.db"

    upload_dir: str = "./data/uploads"
    max_upload_size_mb: int = 50
    diff_context_lines: int = 5
    max_file_diff_tokens: int = 50000
    semantic_context_lines: int = 30

    webhook_timeout_sec: int = 30

    auth_token: str = ""
    cors_origins: str = "http://localhost:5173"  # comma-separated CORS origins

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
