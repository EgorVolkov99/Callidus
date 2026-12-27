from __future__ import annotations

import shutil
import threading
import traceback
import uuid
import zipfile
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.core.logger import logger
from app.core.database import SessionLocal
from app.db.models import (
    Document,
    DocumentVersion,
    GenerationJob,
    GenerationJobItem,
    JobStatus,
)
from app.services.context_assembler import ContextAssembler
from app.domain.context_hasher import compute_context_hash
from app.services.hash_service import (
    sha256_file,
    compute_template_bundle_hash,
    build_export_filename,
    get_vault_version_dir,
)
from engine.pipeline import DocumentPipeline
from engine.converters.docx2pdf import WordComSession


class LocalGenerationWorker:
    """
    Однопоточный фоновый воркер поверх SQLite-очереди GenerationJob.
    Исключает конфликты MS Word COM и сохраняет прогресс в БД.
    """

    def __init__(self, pipeline: DocumentPipeline) -> None:
        self.pipeline = pipeline
        self._stop_event = threading.Event()
        self._wakeup_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._recover_interrupted_jobs()
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop,
            name="CallidusGenerationWorker",
            daemon=True,
        )
        self._thread.start()
        logger.info("[GenerationWorker] Фоновый воркер запущен.")

    def stop(self) -> None:
        self._stop_event.set()
        self._wakeup_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=5)
        logger.info("[GenerationWorker] Фоновый воркер остановлен.")

    def notify(self) -> None:
        """Мгновенно будит воркер при добавлении новой задачи."""
        self._wakeup_event.set()

    def _recover_interrupted_jobs(self) -> None:
        """При старте помечает прерванные прошлым выключением задачи как interrupted."""
        with SessionLocal() as db:
            stuck_jobs = db.scalars(
                select(GenerationJob).where(GenerationJob.status == JobStatus.PROCESSING)
            ).all()
            for job in stuck_jobs:
                job.status = JobStatus.INTERRUPTED
                job.global_log = "Прервано перезапуском сервера. Можно перезапустить."
            if stuck_jobs:
                db.commit()
                logger.warning(f"[GenerationWorker] Помечено прерванных задач: {len(stuck_jobs)}")

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            job_id = self._pick_next_job_id()
            if job_id is not None:
                self._process_job(job_id)
            else:
                self._wakeup_event.wait(timeout=2.0)
                self._wakeup_event.clear()

    def _pick_next_job_id(self) -> int | None:
        with SessionLocal() as db:
            job = db.scalar(
                select(GenerationJob)
                .where(GenerationJob.status == JobStatus.QUEUED)
                .order_by(GenerationJob.id.asc())
                .limit(1)
            )
            if not job:
                return None
            job.status = JobStatus.PROCESSING
            job.global_log = "Запуск пакетной генерации..."
            db.commit()
            return job.id

    def _process_job(self, job_id: int) -> None:
        logger.info(f"[GenerationWorker] Начало обработки job_id={job_id}")
        # Список (item_id, docx_path, pdf_path, export_base_name) для Фазы 2 (COM)
        com_queue: list[tuple[int, int, Path, Path | None, str]] = []
        zip_entries: list[tuple[Path, str]] = []

        # === ФАЗА 1: Сборка DOCX (чистый Python / docxtpl) ===
        with SessionLocal() as db:
            job = db.scalar(
                select(GenerationJob)
                .where(GenerationJob.id == job_id)
                .options(selectinload(GenerationJob.items))
            )
            if not job:
                return

            assembler = ContextAssembler(db)
            need_docx = job.need_docx
            need_pdf = job.need_pdf
            need_zip = job.need_zip
            batch_uuid = job.batch_uuid

            for item in job.items:
                if self._stop_event.is_set():
                    break
                item.status = JobStatus.PROCESSING
                item.stage = "Сборка контекста и DOCX..."
                db.commit()

                try:
                    resolved_raw, prepared = assembler.assemble(
                        document_id=item.document_id,
                        version_id=item.version_id,
                        task_id=job.task_id,
                        master_title_override=job.master_title_override,
                        language_override=job.language_override,
                        issuing_org_override_id=job.issuing_org_override_id,
                        strict_template=True,
                    )
                    doc = db.get(Document, item.document_id)
                    ver = db.get(DocumentVersion, item.version_id)

                    meta = prepared.get("metadata", {})
                    doc_type = meta.get("type", doc.doc_type)
                    master_title = meta.get("master_title", "base")
                    language = meta.get("language", "rus-eng")

                    export_name = build_export_filename(prepared, fallback_id=doc.id)
                    item.display_name = export_name

                    # Собираем DOCX через существующий pipeline (во временное имя, затем переносим в vault)
                    temp_stem = f"job_{job_id}_d{doc.id}_v{ver.version_num}"
                    built_docx: Path = self.pipeline.build_word(
                        data=prepared,
                        doc_type=doc_type,
                        template_name=master_title,
                        out_filename=temp_stem,
                    )

                    vault_dir = get_vault_version_dir(doc.project_id, doc.id, ver.version_num)
                    final_docx = vault_dir / "doc.docx"
                    shutil.move(str(built_docx), str(final_docx))

                    # Сохраняем снапшот и хэш шаблонов; rendered_context_hash и needs_rebuild=False
                    # фиксируются только ПОСЛЕ успешной обработки в Word COM (чтобы при ошибке COM не показывался старый PDF)
                    ctx_hash = compute_context_hash(resolved_raw)
                    ver.resolved_snapshot_json = resolved_raw
                    ver.template_bundle_hash = compute_template_bundle_hash(
                        doc_type=doc_type,
                        master_title=master_title,
                        language=language,
                    )
                    ver.docx_path = str(final_docx.relative_to(settings.STORAGE_DIR).as_posix())

                    final_pdf = (vault_dir / "doc.pdf") if need_pdf else None
                    com_queue.append((item.id, ver.id, final_docx, final_pdf, export_name, ctx_hash))
                    item.stage = "Ожидание обновления полей Word..."
                    db.commit()

                except Exception as e:
                    err_tb = traceback.format_exc()
                    logger.error(f"[GenerationWorker] Ошибка DOCX (item={item.id}):\n{err_tb}")
                    item.status = JobStatus.FAILED
                    item.stage = "Ошибка сборки DOCX"
                    item.error_message = str(e)
                    item.error_traceback = err_tb
                    job.error_items += 1
                    db.commit()

        # === ФАЗА 2: Один процесс WINWORD.EXE на весь батч (обновление TOC/полей + PDF) ===
        if com_queue:
            try:
                with WordComSession(restart_every=settings.COM_RESTART_EVERY) as word_session:
                    for item_id, ver_id, docx_path, pdf_path, export_name, ctx_hash in com_queue:
                        if self._stop_event.is_set():
                            break
                        with SessionLocal() as db:
                            item = db.get(GenerationJobItem, item_id)
                            ver = db.get(DocumentVersion, ver_id)
                            job = db.get(GenerationJob, job_id)
                            try:
                                item.stage = "Обновление полей / экспорт PDF..."
                                db.commit()

                                pages = word_session.update_and_export_pdf(
                                    source_docx=docx_path,
                                    output_pdf=pdf_path,
                                )

                                ver.page_count = pages
                                ver.docx_sha256 = sha256_file(docx_path)
                                if pdf_path and pdf_path.exists():
                                    ver.pdf_path = str(pdf_path.relative_to(settings.STORAGE_DIR).as_posix())
                                    ver.pdf_sha256 = sha256_file(pdf_path)
                                ver.rendered_context_hash = ctx_hash
                                doc_obj = db.get(Document, ver.document_id)
                                if doc_obj:
                                    doc_obj.needs_rebuild = False

                                if need_docx and docx_path.exists():
                                    zip_entries.append((docx_path, f"{export_name}.docx"))
                                if need_pdf and pdf_path and pdf_path.exists():
                                    zip_entries.append((pdf_path, f"{export_name}.pdf"))

                                item.status = JobStatus.COMPLETED
                                item.stage = f"Готово ({pages} стр.)"
                                job.completed_items += 1
                                db.commit()

                            except Exception as e:
                                err_tb = traceback.format_exc()
                                logger.error(f"[GenerationWorker] Ошибка Word COM (item={item_id}):\n{err_tb}")
                                # Сбрасываем хэш рендера и оставляем needs_rebuild=True, чтобы UI не показывал устаревший PDF
                                if ver is not None:
                                    ver.rendered_context_hash = ""
                                    doc_obj = db.get(Document, ver.document_id)
                                    if doc_obj:
                                        doc_obj.needs_rebuild = True
                                item.status = JobStatus.FAILED
                                item.stage = "Ошибка Word COM"
                                item.error_message = str(e)
                                item.error_traceback = err_tb
                                job.error_items += 1
                                db.commit()
            except Exception as e:
                logger.error(f"[GenerationWorker] Критическая ошибка WordComSession: {e}")

        # === ФАЗА 3: Упаковка ZIP и финализация задачи ===
        with SessionLocal() as db:
            job = db.get(GenerationJob, job_id)
            if not job:
                return

            if zip_entries and (need_zip or len(com_queue) > 1):
                job.global_log = "Упаковка ZIP-архива..."
                db.commit()
                zip_path = settings.ARCHIVES_DIR / f"Batch_{batch_uuid[:8]}.zip"
                used_names: set[str] = set()
                with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
                    for src, arcname in zip_entries:
                        unique_name = self._dedupe_arcname(arcname, used_names)
                        zf.write(src, unique_name)
                job.archive_path = str(zip_path.relative_to(settings.STORAGE_DIR).as_posix())

            job.status = (
                JobStatus.FAILED
                if (job.completed_items == 0 and job.error_items > 0)
                else JobStatus.COMPLETED
            )
            job.global_log = (
                f"Завершено. Успешно: {job.completed_items}, ошибок: {job.error_items}."
            )
            db.commit()
            logger.info(f"[GenerationWorker] Завершение job_id={job_id}: {job.global_log}")

    @staticmethod
    def _dedupe_arcname(arcname: str, used: set[str]) -> str:
        """Защита от коллизии имен файлов внутри одного ZIP-архива."""
        if arcname not in used:
            used.add(arcname)
            return arcname
        p = Path(arcname)
        idx = 2
        while True:
            candidate = f"{p.stem} ({idx}){p.suffix}"
            if candidate not in used:
                used.add(candidate)
                return candidate
            idx += 1


def enqueue_generation_job(
    db: Session,
    version_targets: list[tuple[int, int]],
    *,
    project_id: int | None = None,
    task_id: int | None = None,
    need_docx: bool = True,
    need_pdf: bool = True,
    need_zip: bool = False,
    master_title_override: str | None = None,
    language_override: str | None = None,
    issuing_org_override_id: int | None = None,
    worker: LocalGenerationWorker | None = None,
) -> GenerationJob:
    job = GenerationJob(
        batch_uuid=str(uuid.uuid4()),
        project_id=project_id,
        task_id=task_id,
        status=JobStatus.QUEUED,
        need_docx=need_docx,
        need_pdf=need_pdf,
        need_zip=need_zip,
        master_title_override=master_title_override,
        language_override=language_override,
        issuing_org_override_id=issuing_org_override_id,
        total_items=len(version_targets),
        global_log="Поставлено в очередь...",
    )
    db.add(job)
    db.flush()

    for doc_id, ver_id in version_targets:
        db.add(
            GenerationJobItem(
                job_id=job.id,
                document_id=doc_id,
                version_id=ver_id,
                status=JobStatus.QUEUED,
                stage="В очереди",
            )
        )

    db.commit()
    db.refresh(job)
    if worker is not None:
        worker.notify()
    return job