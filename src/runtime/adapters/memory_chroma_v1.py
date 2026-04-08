"""Memory adapter for the existing Chroma-backed memory_store module."""

import os
import sys

from runtime.contracts.memory_v1 import MemoryQueryHit
from runtime.registry import register_component


def _memory_store_module():
    try:
        import memory_store
    except Exception:
        here = os.path.dirname(__file__)
        src_dir = os.path.join(os.path.dirname(os.path.dirname(here)), "src")
        if src_dir and src_dir not in sys.path:
            sys.path.append(src_dir)
        import memory_store
    return memory_store


@register_component(
    interface="memory",
    component_id="chroma",
    api_version="1.0.0",
    description="Compatibility adapter over memory_store",
    metadata={"priority": 10},
)
class ChromaMemoryProviderV1:
    component_id = "chroma"
    api_version = "1.0.0"

    def remember(self, content, time_text=""):
        store = _memory_store_module()
        return str(store.remember_text(str(content or ""), str(time_text or "")))

    def query_rows(self, query_text, k):
        store = _memory_store_module()
        rows = store.query_rows(str(query_text or ""), int(k))
        out = []
        for row in rows:
            if isinstance(row, (list, tuple)) and len(row) >= 3:
                time_text = str(row[0] or "")
                document = str(row[1] or "")
                try:
                    distance = float(row[2])
                except Exception:
                    distance = 0.0
                out.append(MemoryQueryHit(time_text=time_text, document=document, distance=distance))
        return out

    def query_text(self, query_text, k):
        store = _memory_store_module()
        return str(store.query_text(str(query_text or ""), int(k)))
