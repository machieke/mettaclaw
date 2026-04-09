"""DuckDuckGo HTML search adapter."""

from html.parser import HTMLParser
import urllib.parse
import urllib.request

from runtime.registry import register_component


class _DDGParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self._in_title = False
        self._in_snippet = False
        self._current_title = ""
        self._current_snippet = ""
        self.results = []

    def handle_starttag(self, tag, attrs):
        attrs_dict = dict(attrs or [])
        if tag == "a" and attrs_dict.get("class") == "result__a":
            self._in_title = True
            self._current_title = ""
        elif tag == "a" and attrs_dict.get("class") == "result__snippet":
            self._in_snippet = True
            self._current_snippet = ""

    def handle_endtag(self, tag):
        if tag != "a":
            return
        if self._in_snippet and self._current_title and self._current_snippet:
            self.results.append(
                {
                    "title": self._current_title.strip(),
                    "snippet": self._current_snippet.strip(),
                }
            )
        self._in_title = False
        self._in_snippet = False

    def handle_data(self, data):
        if self._in_title:
            self._current_title += str(data or "")
        elif self._in_snippet:
            self._current_snippet += str(data or "")


@register_component(
    interface="search",
    component_id="duckduckgo",
    api_version="1.0.0",
    description="DuckDuckGo HTML search provider",
    metadata={"priority": 20},
)
class DuckDuckGoSearchProviderV1:
    component_id = "duckduckgo"
    api_version = "1.0.0"

    def _search_rows(self, query, max_results=10):
        url = "https://duckduckgo.com/html/?q=" + urllib.parse.quote_plus(str(query or ""))
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as handle:
            html = handle.read().decode("utf-8", errors="ignore")
        parser = _DDGParser()
        parser.feed(html)
        limit = int(max_results) if int(max_results) > 0 else 10
        return list(parser.results[:limit])

    def search(self, query, max_results=10):
        try:
            rows = self._search_rows(query, max_results=max_results)
        except Exception:
            return ""
        out = "("
        for row in rows:
            title = str(row.get("title", "") or "")
            snippet = str(row.get("snippet", "") or "")
            out += f"(TITLE: {title} SNIPPET: {snippet}) "
        out += ")"
        return out
