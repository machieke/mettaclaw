"""Self-contained Chroma memory adapter implementing MemoryProviderV1 directly."""

import hashlib
import math
import os
import re
import threading
import uuid
from datetime import datetime, timezone

from capability_types.memory_v1 import MemoryQueryHit
from runtime.registry import register_component

try:
    import chromadb
except Exception:
    chromadb = None

_STORE_LOCK = threading.Lock()
_STORE_COLLECTION = None
_TS_RE = re.compile(r'^\("(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})"')


def _repo_root():
    here = os.path.dirname(__file__)
    return os.path.abspath(os.path.join(here, "..", ".."))


def _chroma_path():
    configured = str(os.getenv("METTACLAW_CHROMA_PATH", "") or "").strip()
    if configured:
        return configured
    return os.path.join(_repo_root(), "memory", "chroma_db")


def _history_path():
    configured = str(os.getenv("METTACLAW_HISTORY_PATH", "") or "").strip()
    if configured:
        return configured
    return os.path.join(_repo_root(), "memory", "history.metta")


def _create_collection(path):
    if chromadb is None:
        raise RuntimeError("chromadb is not installed")
    os.makedirs(path, exist_ok=True)
    client = chromadb.PersistentClient(path=path)
    return client.get_or_create_collection(
        name="memories",
        embedding_function=None,
    )


def _collection():
    global _STORE_COLLECTION
    with _STORE_LOCK:
        if _STORE_COLLECTION is None:
            primary = _chroma_path()
            try:
                _STORE_COLLECTION = _create_collection(primary)
            except Exception as exc:
                fallback = "/tmp/mettaclaw_chroma_db"
                try:
                    _STORE_COLLECTION = _create_collection(fallback)
                    print(
                        f"[memory] fallback chroma path: primary='{primary}' fallback='{fallback}' cause='{exc}'",
                        flush=True,
                    )
                except Exception:
                    _STORE_COLLECTION = None
        return _STORE_COLLECTION


def _tokenize(text):
    return re.findall(r"[a-z0-9]+", str(text or "").lower())


def _deterministic_embedding(text, dims=96):
    values = [0.0] * int(dims)
    for token in _tokenize(text):
        digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
        hashed = int.from_bytes(digest, "big", signed=False)
        idx = hashed % int(dims)
        sign = 1.0 if ((hashed >> 63) & 1) == 0 else -1.0
        values[idx] += sign
    norm = math.sqrt(sum(v * v for v in values))
    if norm <= 0:
        values[0] = 1.0
        norm = 1.0
    return [v / norm for v in values]


def _timestamp_text(value=""):
    text = str(value or "").strip()
    if text:
        return text
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def _timestamp_text_no_tz():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _last_chars(text, max_chars):
    content = str(text or "")
    try:
        limit = int(str(max_chars).strip())
    except Exception:
        limit = 30000
    if limit <= 0:
        limit = 30000
    if len(content) <= limit:
        return content
    return content[-limit:]


def _is_true(value):
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def _extract_timestamp(line):
    match = _TS_RE.search(str(line or ""))
    if match is None:
        return None
    try:
        return datetime.strptime(match.group(1), "%Y-%m-%d %H:%M:%S")
    except Exception:
        return None


def _episodes_around(needle_time_str, k):
    path = _history_path()
    if not os.path.exists(path):
        return ""

    needle = str(needle_time_str or "").strip()
    if needle.endswith(" UTC"):
        needle = needle[:-4].strip()
    try:
        target = datetime.strptime(needle, "%Y-%m-%d %H:%M:%S")
    except Exception:
        return ""

    try:
        radius = int(str(k or "").strip())
    except Exception:
        radius = 20
    if radius < 0:
        radius = 0

    best_diff = None
    best_idx = None
    lines = []
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            for lineno, line in enumerate(handle, 1):
                lines.append((lineno, line))
                stamp = _extract_timestamp(line)
                if stamp is None:
                    continue
                diff = abs((stamp - target).total_seconds())
                if best_diff is None or diff < best_diff:
                    best_diff = diff
                    best_idx = len(lines) - 1
    except Exception:
        return ""

    if best_idx is None:
        return ""

    start = max(0, best_idx - radius)
    end = min(len(lines), best_idx + radius + 1)
    out = ""
    for lineno, line in lines[start:end]:
        out += f"{lineno}:{line}"
    return out


def _compact(text, max_chars=280):
    line = " ".join(str(text or "").split())
    if len(line) <= max_chars:
        return line
    if max_chars <= 3:
        return line[:max_chars]
    return line[: max_chars - 3] + "..."


@register_component(
    interface="memory",
    component_id="chroma",
    api_version="1.0.0",
    description="Native Chroma memory adapter",
    metadata={"priority": 10},
)
class ChromaMemoryProviderV1:
    component_id = "chroma"
    api_version = "1.0.0"

    def getHistory(self, max_chars=30000):
        path = _history_path()
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                content = handle.read()
        except Exception:
            return "[]"
        tail = _last_chars(content, max_chars)
        return tail if str(tail or "").strip() else "[]"

    def appendToHistory(self, addition):
        path = _history_path()
        text = str(addition or "")
        if not text:
            return False
        if not text.endswith("\n"):
            text += "\n"
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
        except Exception:
            pass
        try:
            with open(path, "a", encoding="utf-8", errors="replace") as handle:
                handle.write(text)
            return True
        except Exception:
            return False

    def addToHistory(self, lastmessage, response, sexpr="", msgnew=False, error_feedback=""):
        del sexpr
        stamp = _timestamp_text_no_tz()
        message = str(lastmessage or "")
        reply = str(response or "")
        error_text = str(error_feedback or "").strip()
        if error_text in {"()", "_"}:
            error_text = ""

        if _is_true(msgnew):
            addition = f'("{stamp}"\nHUMAN_MESSAGE: {message}\n{reply}\n'
        else:
            addition = f'("{stamp}"\n{reply}\n'
        if error_text:
            addition += f"ERROR_FEEDBACK: {error_text}\n"
        return bool(self.appendToHistory(addition))

    def remember(self, content, time_text=""):
        collection = _collection()
        if collection is None:
            return ""
        body = str(content or "").strip()
        stamp = _timestamp_text(time_text)
        item_id = str(uuid.uuid4())
        try:
            collection.add(
                ids=[item_id],
                documents=[body],
                embeddings=[_deterministic_embedding(body)],
                metadatas=[{"time": stamp}],
            )
        except Exception:
            return ""
        return item_id

    def query_rows(self, query_text, k):
        collection = _collection()
        if collection is None:
            return []
        text = str(query_text or "").strip()
        try:
            limit = int(str(k or "").strip())
        except Exception:
            limit = 20
        if limit <= 0:
            limit = 20
        if not text:
            return []

        try:
            result = collection.query(
                query_embeddings=[_deterministic_embedding(text)],
                n_results=limit,
                include=["documents", "metadatas", "distances"],
            )
        except Exception:
            return []

        docs = (result.get("documents") or [[]])[0]
        metas = (result.get("metadatas") or [[]])[0]
        dists = (result.get("distances") or [[]])[0]

        out = []
        for idx, doc in enumerate(docs):
            meta = metas[idx] if idx < len(metas) else {}
            dist = dists[idx] if idx < len(dists) else None
            time_text = ""
            if isinstance(meta, dict):
                time_text = str(meta.get("time") or "").strip()
            try:
                distance = float(dist)
            except Exception:
                distance = 0.0
            out.append(MemoryQueryHit(time_text=time_text, document=str(doc or ""), distance=distance))
        return out

    def query_text(self, query_text, k):
        rows = self.query_rows(query_text, k)
        if not rows:
            return "[]"
        lines = []
        for row in rows:
            stamp = str(getattr(row, "time_text", "") or "").strip() or "unknown-time"
            doc = str(getattr(row, "document", "") or "")
            try:
                score = f" d={float(getattr(row, 'distance', 0.0)):.3f}"
            except Exception:
                score = ""
            lines.append(f"{stamp}{score} | {_compact(doc, max_chars=320)}")
        return "\n".join(lines)

    def query(self, query_text, k=20):
        return self.query_text(query_text, k)

    def episodes(self, needle_time_str, k=20):
        return _episodes_around(needle_time_str, k)
