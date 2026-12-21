from pathlib import Path
from engine.pipeline import DocumentPipeline
from app.core.database import get_db  # noqa: F401
from workers.generation_worker import LocalGenerationWorker

# Определяем абсолютные пути корня проекта
BASE_DIR = Path(__file__).resolve().parent.parent.parent
TEMPLATES_DIR = BASE_DIR / "templates"
STORAGE_DIR = BASE_DIR / "storage"

def get_pipeline() -> DocumentPipeline:
    """Зависимость (Dependency) для получения настроенного движка генерации."""
    return DocumentPipeline(
        templates_base_dir=TEMPLATES_DIR,
        output_base_dir=STORAGE_DIR
    )

_worker_instance: LocalGenerationWorker | None = None

def get_worker() -> LocalGenerationWorker:
    """Возвращает единый экземпляр локального COM-воркера на всё приложение."""
    global _worker_instance
    if _worker_instance is None:
        _worker_instance = LocalGenerationWorker(pipeline=get_pipeline())
    return _worker_instance