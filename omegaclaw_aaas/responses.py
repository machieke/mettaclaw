from typing import Any, Dict, Optional


def ok(data: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    payload = {"ok": True}
    if data:
        payload.update(data)
    return payload


def error(code: str, message: str, details: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    payload = {
        "ok": False,
        "error": code,
        "message": message,
    }
    if details:
        payload["details"] = details
    return payload
