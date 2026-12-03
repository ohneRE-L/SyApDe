from datetime import datetime, timezone
from typing import Optional, Tuple
import asyncpg
from internal.config.config import Config
from internal.database.postgres import check_db_health


class HealthService:
    def __init__(self, cfg: Config, db_pool: Optional[asyncpg.Pool] = None):
        self._cfg = cfg
        self._db_pool = db_pool

    def set_db_pool(self, db_pool: Optional[asyncpg.Pool]) -> None:
        self._db_pool = db_pool

    async def get_health_status(self) -> Tuple[dict, bool]:
        """
        Проверяет доступность базы данных (SELECT 1) и возвращает статус
        (200 OK с UP или 503 Service Unavailable с DOWN).
        """
        db_is_up = await check_db_health(self._db_pool)

        payload = {
            "status": "UP" if db_is_up else "DOWN",
            "db": "UP" if db_is_up else "DOWN",
            "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "app_name": self._cfg.app_name,
            "version": self._cfg.app_version,
            "environment": self._cfg.app_env,
        }
        return payload, db_is_up
