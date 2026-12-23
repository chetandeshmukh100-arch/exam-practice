from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./dev.db"
    # Signs login tokens. If empty, a random one is made at start-up (everyone is signed out on restart).
    jwt_secret: str = ""
    token_hours: int = 12
    first_admin_username: str = ""
    first_admin_password: str = ""
    cors_origins: str = "http://localhost:5173"
    options_per_question: int = 4
    answer_grace_seconds: int = 5
    max_seconds_per_save: float = 600
    login_max_failures: int = 5
    login_window_seconds: int = 600


settings = Settings()
