"""arq worker entrypoint: feature modules register their jobs here."""

from typing import Any, ClassVar

from arq.connections import RedisSettings

from app.core.config import get_settings
from app.modules.school.imports import process_csv_import


async def ping(_ctx: dict[str, Any]) -> str:
    return "pong"


class WorkerSettings:
    functions: ClassVar[list[Any]] = [ping, process_csv_import]
    redis_settings = RedisSettings.from_dsn(str(get_settings().redis_url))
