from __future__ import annotations

import hashlib
from pathlib import Path
from fastapi import HTTPException, UploadFile
from fastapi.responses import FileResponse

from app.core.config import settings

ALLOWED_IMAGE_EXTS: dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}

_MAGIC_SIGNATURES: tuple[tuple[bytes, set[str]], ...] = (
    (b"\x89PNG\r\n\x1a\n", {".png"}),
    (b"\xff\xd8\xff", {".jpg", ".jpeg"}),
    (b"RIFF", {".webp"}),
)


def _validate_image_bytes(raw: bytes, ext: str) -> None:
    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    if not raw:
        raise HTTPException(status_code=400, detail="Загруженный файл пуст.")
    if len(raw) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"Размер изображения превышает лимит {settings.MAX_UPLOAD_MB} МБ.",
        )

    matched = False
    for sig, valid_exts in _MAGIC_SIGNATURES:
        if raw.startswith(sig):
            if sig == b"RIFF" and raw[8:12] != b"WEBP":
                continue
            if ext in valid_exts:
                matched = True
                break
    if not matched:
        raise HTTPException(
            status_code=400,
            detail="Содержимое файла не соответствует формату PNG, JPG или WEBP.",
        )


def save_image_file(
    upload: UploadFile,
    *,
    target_dir: Path,
    stem: str,
) -> tuple[str, str]:
    """
    Валидирует и сохраняет изображение в target_dir/<stem><ext>,
    удаляя предыдущие версии с другими расширениями.
    Возвращает (relative_storage_path, sha256_short_8).
    """
    filename = Path(upload.filename or f"{stem}.png").name
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTS:
        raise HTTPException(status_code=400, detail="Допустимы только PNG, JPG, JPEG и WEBP.")

    raw = upload.file.read()
    _validate_image_bytes(raw, ext)

    target_dir.mkdir(parents=True, exist_ok=True)
    for old_file in target_dir.glob(f"{stem}.*"):
        old_file.unlink(missing_ok=True)

    target_path = target_dir / f"{stem}{ext}"
    target_path.write_bytes(raw)

    rel_path = str(target_path.relative_to(settings.STORAGE_DIR).as_posix())
    short_hash = hashlib.sha256(raw).hexdigest()[:8]
    return rel_path, short_hash


def resolve_stored_media(rel_path: str | None, *, not_found_detail: str) -> FileResponse:
    """Безопасно отдаёт сохранённый медиафайл из STORAGE_DIR."""
    if not rel_path:
        raise HTTPException(status_code=404, detail=not_found_detail)

    storage_root = settings.STORAGE_DIR.resolve()
    full_path = (storage_root / rel_path).resolve()
    try:
        full_path.relative_to(storage_root)
    except ValueError:
        raise HTTPException(status_code=403, detail="Недопустимый путь к медиафайлу.")

    if not full_path.exists() or not full_path.is_file():
        raise HTTPException(status_code=404, detail="Файл изображения отсутствует на диске.")

    media_type = ALLOWED_IMAGE_EXTS.get(full_path.suffix.lower())
    return FileResponse(
        path=full_path,
        media_type=media_type,
        headers={"Cache-Control": "no-cache"},
    )


def delete_stored_media(rel_path: str | None) -> None:
    """Удаляет файл из STORAGE_DIR (используется при очистке корзины)."""
    if not rel_path:
        return
    storage_root = settings.STORAGE_DIR.resolve()
    full_path = (storage_root / rel_path).resolve()
    try:
        full_path.relative_to(storage_root)
    except ValueError:
        return
    full_path.unlink(missing_ok=True)
