from pydantic import field_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    BOT_TOKEN: str
    DATABASE_URL: str = "sqlite+aiosqlite:///./cookplan.db"
    ADMIN_IDS: list[int] = []
    GROQ_API_KEY: str | None = None

    @field_validator("ADMIN_IDS", mode="before")
    @classmethod
    def parse_admin_ids(cls, value):
        if isinstance(value, int):
            return [value]
        if isinstance(value, str):
            if not value.strip():
                return []
            return [int(x.strip()) for x in value.split(",") if x.strip()]
        return value

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
