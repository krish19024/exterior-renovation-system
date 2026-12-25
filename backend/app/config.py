"""Application settings, read from environment variables or backend/.env."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
APP_DIR = BACKEND_DIR / "app"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    app_name: str = "Facade Planner"
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'renovation.db').as_posix()}"
    storage_dir: Path = BACKEND_DIR
    models_dir: Path = BACKEND_DIR / "models_cache"
    frontend_dist: Path = BACKEND_DIR.parent / "frontend" / "dist"

    cookie_secure: bool = False
    session_days: int = 30
    # Delete guests, their projects and photos when nobody came back for this many days. 0 keeps everything
    guest_days: int = 0
    api_docs: bool = True  # /docs, /redoc and /openapi.json

    # Upload policy
    max_upload_mb: int = 15
    min_width: int = 480
    min_height: int = 360
    max_megapixels: int = 60
    working_max_side: int = 1600

    ai_segmentation_enabled: bool = True

    image_provider: str = "none"  # none | openai | stability
    openai_api_key: str = ""
    openai_image_model: str = "gpt-image-1"
    stability_api_key: str = ""
    image_timeout_seconds: int = 180

    # Who reads requests to the design assistant: the model on this server, or Claude (paid, sends the sentence only)
    assistant_provider: str = "local"  # local | claude
    anthropic_api_key: str = ""
    assistant_model: str = "claude-opus-5-6"

    # Defaults used only when the user gives no measurement. Always labelled as assumptions.
    default_door_height_ft: float = 7.0
    default_window_height_ft: float = 4.0
    default_storey_height_ft: float = 10.0

    @property
    def uploads_dir(self) -> Path:
        return self.storage_dir / "uploads"

    @property
    def generated_dir(self) -> Path:
        return self.storage_dir / "generated"

    @property
    def reports_dir(self) -> Path:
        return self.storage_dir / "reports"


@lru_cache
def get_settings() -> Settings:
    return Settings()
