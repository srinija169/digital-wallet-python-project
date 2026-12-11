import os
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    database_url: str = os.getenv("DATABASE_URL", "postgresql://wallet:wallet@localhost:5432/wallet")
    reconciliation_interval_seconds: int = 86400
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
