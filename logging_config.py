# logging_config.py — تسجيل منظّم JSON لكل خدمات TD-K
import json
import logging
import sys
from datetime import datetime, timezone

_EXTRA_FIELDS = ("symbol", "signal_id", "event_code", "reason", "duration_ms", "job")


class JsonFormatter(logging.Formatter):
    def format(self, record):
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "event": getattr(record, "event", record.getMessage()),
            "message": record.getMessage(),
        }
        for key in _EXTRA_FIELDS:
            if key in record.__dict__:
                payload[key] = record.__dict__[key]
        if record.exc_info:
            payload["error"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


def setup_logging(level=None):
    """يُهيئ الجذر مرة واحدة؛ يُستدعى في نقاط الدخول فقط."""
    root = logging.getLogger()
    if not root.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JsonFormatter())
        root.addHandler(handler)
    root.setLevel(level or logging.INFO)
    logging.getLogger("tdk").propagate = True
    return root


def get_logger(name):
    return logging.getLogger(f"tdk.{name}")