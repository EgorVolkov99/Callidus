from __future__ import annotations

import io
import sqlite3
import uuid
from pathlib import Path
import pytest
from fastapi import HTTPException, UploadFile

from app.core.config import settings
from app.db.models import GenerationJob, GenerationJobItem, JobStatus
from app.services.media_service import save_image_file, resolve_stored_media, delete_stored_media
from app.services.job_service import clear_jobs, cleanup_jobs_on_lifecycle, list_jobs
from scripts.backup_db import backup_sqlite_db

# Минимальный валидный 1x1 PNG
TINY_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00"
    b"\x01\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


def test_save_and_resolve_image(tmp_storage: Path):
    upload = UploadFile(filename="valve.png", file=io.BytesIO(TINY_PNG))
    rel_path, short_hash = save_image_file(
        upload,
        target_dir=settings.VAULT_DIR / "equipment" / "eq_1",
        stem="photo",
    )
    assert rel_path.endswith("photo.png")
    assert len(short_hash) == 8

    resp = resolve_stored_media(rel_path, not_found_detail="missing")
    assert Path(resp.path).exists()

    delete_stored_media(rel_path)
    assert not (settings.STORAGE_DIR / rel_path).exists()


def test_reject_fake_image_content(tmp_storage: Path):
    upload = UploadFile(filename="fake.png", file=io.BytesIO(b"not a real png"))
    with pytest.raises(HTTPException) as exc_info:
        save_image_file(upload, target_dir=settings.VAULT_DIR / "p_1", stem="cover")
    assert exc_info.value.status_code == 400


def test_clear_jobs_preserves_processing_and_lifecycle_clears_all(db_session, tmp_storage: Path):
    arc_path = settings.ARCHIVES_DIR / "Batch_test.zip"
    arc_path.write_bytes(b"PK\x05\x06" + b"\x00" * 18)

    j_done = GenerationJob(
        batch_uuid=str(uuid.uuid4()),
        status=JobStatus.COMPLETED,
        archive_path=str(arc_path.relative_to(settings.STORAGE_DIR).as_posix()),
    )
    j_queued = GenerationJob(batch_uuid=str(uuid.uuid4()), status=JobStatus.QUEUED)
    j_active = GenerationJob(batch_uuid=str(uuid.uuid4()), status=JobStatus.PROCESSING)
    db_session.add_all([j_done, j_queued, j_active])
    db_session.flush()
    db_session.add(GenerationJobItem(job_id=j_done.id, display_name="Test"))
    db_session.commit()

    res = clear_jobs(db_session, include_queued=True, force_all=False)
    assert res["deleted_count"] == 2
    assert res["remaining_active"] == 1
    assert not arc_path.exists()
    assert len(list_jobs(db_session)) == 1

    # При закрытии/старте (lifecycle) очищается всё
    cleared = cleanup_jobs_on_lifecycle(db_session, phase="shutdown")
    assert cleared == 1
    assert len(list_jobs(db_session)) == 0


def test_sqlite_wal_backup(tmp_path: Path):
    db_file = tmp_path / "src.db"
    backups = tmp_path / "backups"
    with sqlite3.connect(str(db_file)) as conn:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, val TEXT);")
        conn.execute("INSERT INTO t VALUES (1, 'callidus');")
        conn.commit()

    out = backup_sqlite_db(db_path=db_file, backups_dir=backups, label="test", keep_last=5)
    assert out is not None and out.exists()
    with sqlite3.connect(str(out)) as conn:
        row = conn.execute("SELECT val FROM t WHERE id=1").fetchone()
        assert row == ("callidus",)
