from __future__ import annotations

import hashlib
import re
from pathlib import Path

from app.core.config import settings
from app.core.doc_registry import doc_registry

_INVALID_WIN_CHARS = re.compile(r'[\\/:*?"<>|\r\n\t]+')
_MULTISPACE = re.compile(r"\s{2,}")


def sha256_file(path: Path) -> str:
    """Вычисляет SHA-256 контрольную сумму файла."""
    if not path.exists():
        return ""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def compute_template_bundle_hash(
    doc_type: str,
    master_title: str = "base",
    language: str = "rus-eng",
) -> str:
    """
    Считает сводный SHA-256 всех .docx шаблонов, участвующих в сборке документа:
    master + body + sections/{type} + sections/common (+ sections/repair).
    Игнорирует временные lock-файлы Word (~$*.docx).
    """
    ms_word_dir = settings.TEMPLATES_DIR / "ms_word"
    spec = doc_registry.get_optional(doc_type)
    sections_subdir = spec.sections_subdir if spec else doc_type
    body_prefix = spec.template_body_prefix if spec else doc_type

    candidate_files: list[Path] = []

    # 1. Мастер-шаблон и тело
    for p in (
        ms_word_dir / "masters" / f"{master_title}_{language}.docx",
        ms_word_dir / "masters" / f"base_{language}.docx",
        ms_word_dir / "bodies" / f"{body_prefix}_{language}.docx",
    ):
        if p.exists():
            candidate_files.append(p)

    # 2. Директории секций
    section_dirs = {
        ms_word_dir / "sections" / sections_subdir,
        ms_word_dir / "sections" / "common",
        ms_word_dir / "sections" / "repair",
    }
    for sdir in sorted(section_dirs):
        if not sdir.exists():
            continue
        for f in sorted(sdir.glob("*.docx")):
            if not f.name.startswith("~$"):
                candidate_files.append(f)

    h = hashlib.sha256()
    for f in sorted(set(candidate_files)):
        rel = f.relative_to(ms_word_dir).as_posix()
        h.update(rel.encode("utf-8"))
        h.update(sha256_file(f).encode("utf-8"))
    return h.hexdigest()


def sanitize_filename(name: str, max_len: int = 160) -> str:
    """Делает строку безопасным именем файла для Windows и ZIP-архивов."""
    cleaned = _INVALID_WIN_CHARS.sub("_", (name or "").strip())
    cleaned = _MULTISPACE.sub(" ", cleaned)
    # Убираем ведущие/замыкающие точки и пробелы (защита от 'S.p.A..docx')
    cleaned = cleaned.strip(" .")
    if len(cleaned) > max_len:
        cleaned = cleaned[:max_len].rstrip(" .")
    return cleaned or "document"


def build_export_filename(context: dict, fallback_id: int | str = "doc") -> str:
    """Формирует красивое имя файла для скачивания и упаковки в ZIP."""
    meta = context.get("metadata") or {}
    unit = context.get("unit") or {}

    parts = [
        str(meta.get("document_name_rus") or "").strip(),
        str(meta.get("document_designation") or "").strip(),
    ]
    left = " ".join(p for p in parts if p)

    right_parts = [
        str(unit.get("product_name_rus") or "").strip(),
        str(unit.get("product_brand") or "").strip(),
    ]
    right = " ".join(p for p in right_parts if p)

    full = f"{left}. {right}" if (left and right) else (left or right or f"document_{fallback_id}")
    return sanitize_filename(full)


def get_vault_version_dir(project_id: int, document_id: int, version_num: int) -> Path:
    """Короткий внутренний путь в хранилище (защита от Windows MAX_PATH 260)."""
    target = settings.VAULT_DIR / f"p_{project_id}" / f"d_{document_id}" / f"v{version_num}"
    target.mkdir(parents=True, exist_ok=True)
    return target