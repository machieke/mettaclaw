"""Search capability dispatcher."""

from ..dispatch.core import dispatch_component, dispatch_default


def dispatch_search(component_id, query_text, max_results=10):
    """Dispatch search query to the selected search provider.

    Returns:
      - str result when handled
      - None when no search provider is available
    """
    try:
        limit = int(str(max_results or "").strip())
    except Exception:
        limit = 10
    if limit <= 0:
        limit = 10

    target_component = str(component_id or "").strip().lower()
    if target_component:
        result = dispatch_component("search", target_component, "search", str(query_text or ""), limit)
    else:
        result = dispatch_default("search", "search", str(query_text or ""), limit)
    if result is None:
        return None
    return str(result or "")
