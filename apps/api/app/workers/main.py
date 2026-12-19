"""arq worker entrypoint: feature modules register their jobs here."""

from typing import Any, ClassVar

from arq import cron
from arq.connections import RedisSettings

from app.core.config import get_settings
from app.modules.communication.jobs import purge_conversations, summarize_conversation
from app.modules.content.documents import extract_document_text
from app.modules.content.generation import run_ai_generation
from app.modules.notifications.jobs import daily_reminders, send_pushes
from app.modules.platform.jobs import purge_audit_logs
from app.modules.school.imports import process_csv_import


async def ping(_ctx: dict[str, Any]) -> str:
    return "pong"


class WorkerSettings:
    functions: ClassVar[list[Any]] = [
        ping,
        process_csv_import,
        extract_document_text,
        run_ai_generation,
        summarize_conversation,
    ]
    # Raw conversation messages past their retention date, every night (DEC-042).
    # Reminders at the learners' local times and the Web Push queue (§33, DEC-076).
    cron_jobs: ClassVar[list[Any]] = [
        cron(purge_conversations, hour=3, minute=17),  # type: ignore[arg-type]
        # Audit entries past their retention (REQ-PRIV-003), every night.
        cron(purge_audit_logs, hour=3, minute=41),  # type: ignore[arg-type]
        cron(daily_reminders, minute={0, 15, 30, 45}),  # type: ignore[arg-type]
        cron(send_pushes, minute=set(range(60)), run_at_startup=False),  # type: ignore[arg-type]
    ]
    redis_settings = RedisSettings.from_dsn(str(get_settings().redis_url))
    # An AI generation may chain retries, a repair and the fallback model (each call is bounded
    # by its feature timeout); arq's default 300 s would cut a slow provider mid-job.
    job_timeout = 900
