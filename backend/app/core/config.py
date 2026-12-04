from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[3]
BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    app_name: str = "Hakili-hub"
    app_env: str = "development"
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'hakili_hub.db').as_posix()}"
    storage_backend: str = "local"
    storage_local_dir: str = (BACKEND_DIR / "storage").as_posix()
    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket: str = "hakili-evidence"
    minio_secure: bool = False
    redis_url: str = ""
    jwt_secret: str = "dev-only-change-before-production-secret"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 720
    ai_enabled: bool = True
    llm_provider: str = "auto"  # auto | openai | gemini | stub
    llm_primary_provider: str = "openai"  # openai | gemini

    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_base_url: str = "https://api.openai.com/v1"

    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta"

    msingi_api_key: str = ""
    msingi_api_base_url: str = "https://api.msingiai.com/v1"
    msingi_asr_model: str = "sauti-asr"
    msingi_tts_model: str = "sauti-tts"

    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), str(BACKEND_DIR / ".env")),
        extra="ignore",
    )


settings = Settings()
