from dataclasses import dataclass
from typing import Any, Dict, Optional


@dataclass
class DomainError(Exception):
    code: str
    message: str
    status_code: int = 400
    details: Optional[Dict[str, Any]] = None

    def as_dict(self):
        payload = {
            "ok": False,
            "error": self.code,
            "message": self.message,
            "status_code": self.status_code,
        }
        if self.details:
            payload["details"] = self.details
        return payload
