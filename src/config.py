from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import SecretStr, Field

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', env_file_encoding='utf-8')

    BOT_TOKEN: SecretStr
    ADMIN_IDS: List[int]
    TIMEZONE: str = "Asia/Almaty"

    DB_HOST: str = "localhost"
    DB_PORT: int = 5432
    DB_USER: str | None = None
    DB_PASS: SecretStr | None = None
    DB_NAME: str | None = None
    
    RAW_DATABASE_URL: str | None = Field(default=None, validation_alias='DATABASE_URL')

    @property
    def DATABASE_URL(self) -> str:
        
        if self.RAW_DATABASE_URL:
            url = self.RAW_DATABASE_URL
            if url.startswith("postgres://"):
                url = url.replace("postgres://", "postgresql+asyncpg://", 1)
            elif url.startswith("postgresql://") and "+asyncpg" not in url:
                 url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
            return url

        if not self.DB_USER or not self.DB_PASS or not self.DB_NAME:
            raise ValueError("DB_USER, DB_PASS, and DB_NAME must be set if DATABASE_URL is not provided.")

        return f"postgresql+asyncpg://{self.DB_USER}:{self.DB_PASS.get_secret_value()}@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"

settings = Settings()
