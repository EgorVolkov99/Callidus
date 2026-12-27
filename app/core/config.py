from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "Callidus"
    APP_VERSION: str = "2.0.0-alpha"
    HOST: str = "127.0.0.1"
    PORT: int = 8000
    OPEN_BROWSER: bool = True

    BASE_DIR: Path = Path(__file__).resolve().parent.parent.parent

    # Переопределяемые пути и БД (можно задать в .env)
    DATABASE_URL: str | None = None
    COM_RESTART_EVERY: int = 30  # Перезапуск WINWORD.EXE каждые N документов

    # Политики Фазы 0 (медиа и очередь генерации)
    MAX_UPLOAD_MB: int = 10
    CLEAR_QUEUE_ON_LIFECYCLE: bool = True

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def STORAGE_DIR(self) -> Path:
        return self.BASE_DIR / "storage"

    @property
    def DB_DIR(self) -> Path:
        return self.STORAGE_DIR / "db"

    @property
    def DB_PATH(self) -> Path:
        return self.DB_DIR / "callidus.db"

    @property
    def BACKUPS_DIR(self) -> Path:
        return self.STORAGE_DIR / "backups"

    @property
    def VAULT_DIR(self) -> Path:
        return self.STORAGE_DIR / "vault"

    @property
    def ARCHIVES_DIR(self) -> Path:
        return self.STORAGE_DIR / "archives"

    @property
    def CACHE_DIR(self) -> Path:
        return self.STORAGE_DIR / "cache"

    @property
    def LOGS_DIR(self) -> Path:
        return self.STORAGE_DIR / "logs"

    @property
    def TEMPLATES_DIR(self) -> Path:
        return self.BASE_DIR / "templates"

    @property
    def WORKSPACE_DIR(self) -> Path:
        return self.BASE_DIR / "workspace"

    @property
    def FRONTEND_DIR(self) -> Path:
        return self.BASE_DIR / "frontend"

    @property
    def db_url(self) -> str:
        if self.DATABASE_URL:
            return self.DATABASE_URL
        return f"sqlite:///{self.DB_PATH.as_posix()}"

    def ensure_directories(self) -> None:
        for path in (
            self.DB_DIR,
            self.BACKUPS_DIR,
            self.VAULT_DIR,
            self.ARCHIVES_DIR,
            self.CACHE_DIR,
            self.LOGS_DIR,
            self.WORKSPACE_DIR,
        ):
            path.mkdir(parents=True, exist_ok=True)


settings = Settings()
