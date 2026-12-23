from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./dev.db"
    # Signs login tokens. If empty, a random one is made at start-up (everyone is signed out on restart).
    jwt_secret: str = ""
    token_hours: int = 12
    # Shared secret for the home generator script (header X-Generator-Key). Empty = generator access off.
    generator_api_key: str = ""
    first_admin_username: str = ""
    first_admin_password: str = ""
    cors_origins: str = "http://localhost:5173"
    options_per_question: int = 4
    answer_grace_seconds: int = 5
    max_seconds_per_save: float = 600
    login_max_failures: int = 5
    login_window_seconds: int = 600
    # Uploaded paper pages (local disk). Render free has no persistent disk: use Supabase Storage there (MLP 4).
    upload_dir: str = str(Path(__file__).resolve().parent.parent / "uploads")
    max_file_bytes: int = 20 * 1024 * 1024
    max_upload_bytes: int = 50 * 1024 * 1024
    max_upload_files: int = 30
    max_pages: int = 60
    max_image_pixels: int = 40_000_000
    page_width_px: int = 1600


settings = Settings()
