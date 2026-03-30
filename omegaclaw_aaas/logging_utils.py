import json
import logging
import time
from typing import Any, Dict


class JsonFormatter(logging.Formatter):
    def format(self, record):
        payload: Dict[str, Any] = {
            "ts": int(time.time()),
            "level": record.levelname.lower(),
            "name": record.name,
            "message": record.getMessage(),
        }
        if hasattr(record, "trace_id"):
            payload["trace_id"] = record.trace_id
        if hasattr(record, "event") and isinstance(record.event, dict):
            payload["event"] = record.event
        return json.dumps(payload, separators=(",", ":"))


def get_logger(name: str = "omegaclaw"):
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logger.addHandler(handler)
    logger.propagate = False
    return logger
