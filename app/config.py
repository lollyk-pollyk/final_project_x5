from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    postgres_password: str
    postgres_host: str = "localhost"
    calendar_base_url: str = "http://localhost:9000"
    calendar_cache_seconds: int = 86400

    @property
    def url(self):
        return URL.create(
            "postgresql+asyncpg",
            username="booking",
            password=self.postgres_password,
            host=self.postgres_host,
            database="booking",
        )


settings = Settings()
