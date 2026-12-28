from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND = Path(__file__).resolve().parents[1]
# .env lives at the repo root, one level above backend/.
_ROOT_ENV = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    # env_ignore_empty: a blank MONGODB_URI= in .env falls back to the default below.
    model_config = SettingsConfigDict(
        env_file=_ROOT_ENV, env_file_encoding="utf-8", env_ignore_empty=True, extra="ignore"
    )

    mongodb_uri: str = "mongodb://localhost:27017/css_compass"
    app_env: str = "development"
    # Comma-separated origins allowed to make state-changing calls (CSRF Origin check).
    allowed_origins: str = "http://localhost:5173,http://localhost:8000"

    # The sentence-transformers model is optional until M05/M09 ship; /health/ready reports it.
    semantic_model_enabled: bool = False

    # Private uploads. Never served as static files. backend/storage/ is gitignored.
    file_storage_dir: Path = _BACKEND / "storage" / "files"
    # A1.3: append-only copy of the deletion ledger, kept OUTSIDE MongoDB and outside
    # file_storage_dir, so restoring an older database or file backup cannot roll it back.
    deletion_ledger_copy: Path = _BACKEND / "storage" / "deletion-ledger.jsonl"

    # A1.13: where `python -m scripts.backup create` writes backups. Gitignored, but on the same
    # disk by default: copy them to another disk or machine too (docs/runbooks/backup-restore.md).
    backup_dir: Path = _BACKEND / "storage" / "backups"

    # M07: the ONE allowlisted RSS feed an admin may import. Blank = import is turned off and
    # items are entered by hand. Only title, excerpt, link and date are ever kept.
    news_feed_url: str = ""
    news_feed_name: str = "Approved news feed"
    # M07: sort imported news with the trained classifier (D39). It also needs
    # SEMANTIC_MODEL_ENABLED and the model file, which scripts/m07_classifier builds and which is
    # not in Git. Without any of these the keyword rules sort the news.
    news_classifier_enabled: bool = False
    news_classifier_path: Path = _BACKEND / "storage" / "models" / "news-classifier.npz"

    @field_validator(
        "file_storage_dir", "deletion_ledger_copy", "backup_dir", "news_classifier_path"
    )
    @classmethod
    def _anchor_relative_dir(cls, value: Path) -> Path:
        return value if value.is_absolute() else _BACKEND / value

    @property
    def allowed_origin_set(self) -> frozenset[str]:
        return frozenset(
            o.strip().rstrip("/") for o in self.allowed_origins.split(",") if o.strip()
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
