"""
Cleans raw WordPress JSON into plain-text chunks.
Inputs:  data/raw_pages.json, data/raw_posts.json,
         data/raw_events.json, data/raw_law_blogs.json,
         data/raw_pdfs.json
Outputs: data/chunk_pages.json, data/chunk_posts.json,
         data/chunk_events.json, data/chunk_law_blogs.json,
         data/chunk_pdfs.json
"""

import json
import re
from html.parser import HTMLParser
from pathlib import Path

DATA_DIR = Path(__file__).parent.parent / "data"


class _TextExtractor(HTMLParser):
    """Extracts visible text from HTML, collapsing whitespace."""

    def __init__(self):
        super().__init__()
        self._parts: list[str] = []
        self._skip = False

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript"}:
            self._skip = True

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript"}:
            self._skip = False
        if tag in {"p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "br", "tr"}:
            self._parts.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self._parts.append(data)

    def get_text(self) -> str:
        raw = "".join(self._parts)
        lines = [re.sub(r"[ \t]+", " ", line).strip() for line in raw.splitlines()]
        cleaned = "\n".join(lines)
        cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
        return cleaned.strip()


def html_to_text(html: str) -> str:
    if not html:
        return ""
    parser = _TextExtractor()
    parser.feed(html)
    return parser.get_text()


def _base(raw: dict, type_name: str) -> dict:
    return {
        "id": raw["id"],
        "type": type_name,
        "title": html_to_text(raw.get("title", {}).get("rendered", "")),
        "slug": raw.get("slug", ""),
        "url": raw.get("link", ""),
        "date": raw.get("date", ""),
        "modified": raw.get("modified", ""),
        "excerpt": html_to_text(raw.get("excerpt", {}).get("rendered", "")),
        "text": html_to_text(raw.get("content", {}).get("rendered", "")),
    }


def chunk_page(raw: dict) -> dict:
    c = _base(raw, "page")
    c["parent"] = raw.get("parent", 0)
    c["menu_order"] = raw.get("menu_order", 0)
    return c


def chunk_post(raw: dict) -> dict:
    c = _base(raw, "post")
    c["author"] = raw.get("author", 0)
    c["categories"] = raw.get("categories", [])
    c["tags"] = raw.get("tags", [])
    return c


def chunk_event(raw: dict) -> dict:
    c = _base(raw, "event")
    c["event_categories"] = raw.get("event-category", [])
    return c


def chunk_law_blog(raw: dict) -> dict:
    c = _base(raw, "law_blog")
    c["author"] = raw.get("author", 0)
    c["law_blog_categories"] = raw.get("law-blog-category", [])
    return c


def _drop_empty(chunks: list[dict]) -> list[dict]:
    return [c for c in chunks if c["text"] or c["title"]]


def process(raw_file: Path, chunk_fn, out_file: Path, label: str) -> None:
    raw = json.loads(raw_file.read_text(encoding="utf-8"))
    chunks = _drop_empty([chunk_fn(r) for r in raw])
    out_file.write_text(json.dumps(chunks, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{out_file.name}: {len(chunks)} chunks  (dropped {len(raw) - len(chunks)} empty)")


def chunk_pdf(raw: dict) -> dict:
    # PDFs are already plain text after extraction — just normalize whitespace
    text = raw.get("text", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return {
        "id": raw["id"],
        "type": "pdf",
        "title": raw.get("title", ""),
        "slug": raw.get("slug", ""),
        "url": raw.get("url", ""),
        "source_url": raw.get("source_url", ""),
        "date": raw.get("date", ""),
        "modified": raw.get("modified", ""),
        "excerpt": "",
        "text": text,
    }


def main() -> None:
    process(DATA_DIR / "raw_pages.json",     chunk_page,     DATA_DIR / "chunk_pages.json",     "pages")
    process(DATA_DIR / "raw_posts.json",     chunk_post,     DATA_DIR / "chunk_posts.json",     "posts")
    process(DATA_DIR / "raw_events.json",    chunk_event,    DATA_DIR / "chunk_events.json",    "events")
    process(DATA_DIR / "raw_law_blogs.json", chunk_law_blog, DATA_DIR / "chunk_law_blogs.json", "law blogs")
    process(DATA_DIR / "raw_pdfs.json",      chunk_pdf,      DATA_DIR / "chunk_pdfs.json",      "pdfs")


if __name__ == "__main__":
    main()
