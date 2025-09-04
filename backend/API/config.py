from pydantic_settings import BaseSettings
from pathlib import Path

class Settings(BaseSettings):
    # google oauth settings
    OUATH_GOOGLE_CLIENT_ID: str
    OUATH_GOOGLE_CLIENT_SECRET: str
    # database settings
    DB_NAME: str
    DB_USER: str
    DB_PASS: str
    DB_HOST: str
    DB_PORT: str
    # jwt settings
    JWT_ALGORITHM: str
    JWT_SECRET_KEY: str
    ACCESS_TOKEN_EXPIRE_MINUTES: int
    # email settings
    SMTP_SERVER: str
    SMTP_PORT: int
    SMTP_PASSWORD: str
    EMAIL_SENDER: str

    # model_config = SettingsConfigDict(env_file="../.env")

    class Config:
        env_file = Path(__file__).resolve().parent.parent / ".env"  # backend/.env
        extra = "ignore"

settings = Settings()
