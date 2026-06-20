"""Structured (JSON) логирование.

Без внешних зависимостей: один JSON-объект на строку — удобно собирать в ELK/Loki.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: str = "INFO") -> None:
    """Настроить корневой логгер на JSON-вывод (идемпотентно)."""
    root = logging.getLogger()
    root.setLevel(level)
    # Снимаем прежние хендлеры, чтобы не дублировать строки при повторной настройке.
    for handler in list(root.handlers):
        root.removeHandler(handler)
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root.addHandler(handler)
