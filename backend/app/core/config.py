"""应用配置：统一从环境变量 / .env 读取，前缀 JIT_。"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """后端与离线分析共用的运行配置。"""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="JIT_",
        extra="ignore",
    )

    app_name: str = "JIT Defect Prediction API"
    api_prefix: str = "/api/v1"
    debug: bool = False

    database_url: str = "sqlite+pysqlite:///:memory:"
    database_echo: bool = False

    default_max_commits: int = 2000
    min_max_commits: int = 100
    max_max_commits: int = 10000

    risk_threshold_high: float = 0.7
    risk_threshold_medium: float = 0.3

    page_size_default: int = 20
    page_size_max: int = 100

    hf_endpoint: str = "https://hf-mirror.com"


@lru_cache
def get_settings() -> Settings:
    """返回进程内缓存的配置单例。"""
    return Settings()
