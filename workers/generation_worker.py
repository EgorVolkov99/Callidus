from __future__ import annotations

import shutil
import threading
import traceback
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.logger import logger
from app.db.models import (
    Document,
    DocumentVersion,
    GenerationJob,
    GenerationJobItem,
    JobStatus,
)
from app.db.models.document import DriftStatus
from app.domain.ssot_graph import append_drift_reason
from app.services.context_assembler import ContextAssembler
from app.services.hash_service import (
    build_export_filename,
    compute_template_bundle_hash,
    get_vault_version_dir,
    sha256_file,
)
from app.services.ssot_invalidation_service import (
    invalidate_downstream_for_document,
    is_version_immutable,
)
from engine.converters.docx2pdf import WordComSession
from engine.pipeline import DocumentPipeline, resolve_word_builder_spec


@dataclass
class _ComTask:
    item_id: int
    version_id: int
    docx_path: Path
    pdf_path: Path | None
    export_name: str
    context_hash: str
    builder_backend: str
    builder_version: str
    sources_used: dict[str, Any]


class LocalGenerationWorker:
    """
    Однопоточный фоновый воркер поверх SQLite-очереди GenerationJob.
    Исключает конфликты MS Word COM, фиксирует SSOT-метаданные рендера
    и защищает уже выпущенные утверждённые версии по ГОСТ 2.051.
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
        com_queue: list[_ComTask] = []
        zip_entries: list[tuple[Path, str]] = []

        # === ФАЗА 1: Сборка SSOT-контекста и DOCX (чистый Python) ===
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
                item.stage = "Сборка SSOT-контекста и DOCX..."
                db.commit()

                try:
                    doc = db.get(Document, item.document_id)
                    ver = db.get(DocumentVersion, item.version_id)
                    if not doc or not ver:
                        raise ValueError(f"Документ #{item.document_id} или версия #{item.version_id} не найдены.")

                    proj_backend = doc.project.render_backend if doc.project else None
                    eff_backend, eff_bver = resolve_word_builder_spec(proj_backend)

                    report, spec, _ = assembler.build_resolution_report(
                        document_id=item.document_id,
                        version_id=item.version_id,
                        task_id=job.task_id,
                        master_title_override=job.master_title_override,
                        language_override=job.language_override,
                        issuing_org_override_id=job.issuing_org_override_id,
                        strict_template=True,
                        builder_backend=eff_backend,
                        builder_version=eff_bver,
                    )

                    # Защита ГОСТ 2.051: не перезаписываем уже выпущенный артефакт утверждённой версии
                    if (
                        is_version_immutable(ver)
                        and ver.rendered_context_hash
                        and ver.rendered_context_hash != report.context_hash
                        and (ver.docx_path or ver.pdf_path)
                    ):
                        raise ValueError(
                            f"Версия v{ver.version_num} ({ver.status}) неизменяема по ГОСТ 2.051 "
                            f"и содержит дрифт SSOT. Создайте новую ревизию v{ver.version_num + 1} в статусе DRAFT."
                        )

                    resolved_raw = report.resolved_context
                    prepared = assembler.validate_and_adapt(resolved_raw, spec)

                    meta = prepared.get("metadata", {})
                    doc_type = meta.get("type", doc.doc_type)
                    master_title = meta.get("master_title", "base")
                    language = meta.get("language", "rus-eng")

                    export_name = build_export_filename(prepared, fallback_id=doc.id)
                    item.display_name = export_name

                    temp_stem = f"job_{job_id}_d{doc.id}_v{ver.version_num}"
                    word_payload = resolved_raw if eff_backend == "python_docx" else prepared
                    built_docx: Path = self.pipeline.build_word(
                        data=word_payload,
                        doc_type=doc_type,
                        template_name=master_title,
                        out_filename=temp_stem,
                        builder_backend=eff_backend,
                    )

                    vault_dir = get_vault_version_dir(doc.project_id, doc.id, ver.version_num)
                    final_docx = vault_dir / "doc.docx"
                    shutil.move(str(built_docx), str(final_docx))

                    # Сохраняем DOCX и его SHA-256 сразу (артефакт не теряется при сбое Word COM);
                    # rendered_context_hash и drift_status=SYNCED фиксируются после успешного COM.
                    ver.resolved_snapshot_json = resolved_raw
                    ver.ssot_sources_json = report.sources_used
                    ver.template_bundle_hash = compute_template_bundle_hash(
                        doc_type=doc_type,
                        master_title=master_title,
                        language=language,
                    )
                    ver.docx_path = str(final_docx.relative_to(settings.STORAGE_DIR).as_posix())
                    ver.docx_sha256 = sha256_file(final_docx)

                    final_pdf = (vault_dir / "doc.pdf") if need_pdf else None
                    com_queue.append(
                        _ComTask(
                            item_id=item.id,
                            version_id=ver.id,
                            docx_path=final_docx,
                            pdf_path=final_pdf,
                            export_name=export_name,
                            context_hash=report.context_hash,
                            builder_backend=report.builder_backend,
                            builder_version=report.builder_version,
                            sources_used=report.sources_used,
                        )
                    )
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
                    for task in com_queue:
                        if self._stop_event.is_set():
                            break
                        with SessionLocal() as db:
                            item = db.get(GenerationJobItem, task.item_id)
                            ver = db.get(DocumentVersion, task.version_id)
                            job = db.get(GenerationJob, job_id)
                            try:
                                item.stage = "Обновление полей / экспорт PDF..."
                                db.commit()

                                pages = word_session.update_and_export_pdf(
                                    source_docx=task.docx_path,
                                    output_pdf=task.pdf_path,
                                )

                                ver.page_count = pages
                                ver.docx_sha256 = sha256_file(task.docx_path)
                                if task.pdf_path and task.pdf_path.exists():
                                    ver.pdf_path = str(task.pdf_path.relative_to(settings.STORAGE_DIR).as_posix())
                                    ver.pdf_sha256 = sha256_file(task.pdf_path)

                                ver.rendered_context_hash = task.context_hash
                                ver.rendered_builder_backend = task.builder_backend
                                ver.rendered_builder_version = task.builder_version
                                ver.ssot_sources_json = task.sources_used
                                ver.drift_status = DriftStatus.SYNCED
                                ver.drift_reasons_json = []

                                doc_obj = db.get(Document, ver.document_id)
                                if doc_obj:
                                    doc_obj.needs_rebuild = False

                                try:
                                    invalidate_downstream_for_document(db, ver.document_id)
                                except Exception as prop_exc:
                                    logger.warning(
                                        f"[GenerationWorker] Не удалось распространить дрифт от doc={ver.document_id}: {prop_exc}"
                                    )

                                if need_docx and task.docx_path.exists():
                                    zip_entries.append((task.docx_path, f"{task.export_name}.docx"))
                                if need_pdf and task.pdf_path and task.pdf_path.exists():
                                    zip_entries.append((task.pdf_path, f"{task.export_name}.pdf"))

                                item.status = JobStatus.COMPLETED
                                item.stage = f"Готово ({pages} стр.)"
                                job.completed_items += 1
                                db.commit()

                            except Exception as e:
                                err_tb = traceback.format_exc()
                                logger.error(f"[GenerationWorker] Ошибка Word COM (item={task.item_id}):\n{err_tb}")
                                if ver is not None:
                                    ver.rendered_context_hash = ""
                                    ver.drift_status = DriftStatus.DRIFTED
                                    ver.drift_reasons_json = append_drift_reason(
                                        ver.drift_reasons_json,
                                        {"reason": "com_export_failed", "source": f"job:{job_id}"},
                                    )
                                    doc_obj = db.get(Document, ver.document_id)
                                    if doc_obj:
                                        doc_obj.needs_rebuild = True
                                item.status = JobStatus.FAILED
                                item.stage = "Ошибка Word COM (DOCX сохранён)"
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
