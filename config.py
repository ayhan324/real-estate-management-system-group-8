import os


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY")
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "false").lower() == "true"
    MAX_CONTENT_LENGTH = 64 * 1024

    DATABASE_URL = os.environ.get("DATABASE_URL", "")
    DB_HOST = os.environ.get("DB_HOST", "127.0.0.1")
    DB_PORT = os.environ.get("DB_PORT", "5432")
    POSTGRES_DB = os.environ.get("POSTGRES_DB", "estate_desk")
    POSTGRES_USER = os.environ.get("POSTGRES_USER", "estate_desk")
    POSTGRES_PASSWORD = os.environ.get("POSTGRES_PASSWORD", "local-estate-db")
