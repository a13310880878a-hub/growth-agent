"""Environment-backed application settings."""

from pathlib import Path
from pydantic import Field

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables and `.env`."""

    database_url: str = "postgresql+asyncpg://growth:growth@localhost:5432/growth"
    redis_url: str = "redis://localhost:6379/0"
    openai_api_key: str = ""
    tenant_api_keys: dict[int, str] = Field(default_factory=dict)
    auth_token_secret: str = "development-only-change-this-secret"
    auth_token_ttl_minutes: int = 720
    frontend_base_url: str = "http://localhost:3000"
    openai_model: str = "gpt-4o-mini"
    embedding_model: str = "text-embedding-3-small"
    brief_upload_max_bytes: int = 10 * 1024 * 1024
    brief_max_source_chars: int = 60_000
    demo_data_autoseed: bool = False
    weekly_report_weekday: int = 0
    weekly_report_hour_utc: int = 2
    dashboard_growth_roi_target: float = 1.5
    dashboard_closed_loop_target: float = 0.8
    dashboard_creator_target: int = 100
    dashboard_paid_conversion_target: float = 0.4
    attribution_rules_path: Path = Path("app/skills/attribution/rules.yaml")
    llm_cost_per_1k_tokens_usd: float = 0.0
    eval_p0_latency_ms: float = 5000.0
    eval_p1_latency_ms: float = 15000.0
    eval_p0_token_cost_usd: float = 0.01
    eval_p1_token_cost_usd: float = 0.05
    eval_judge_model: str = "gpt-4o-mini"
    eval_judge_prompt_path: Path = Path("app/eval/judge_prompts/factuality.md")
    eval_report_dir: Path = Path("eval_reports")

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


settings = Settings()
