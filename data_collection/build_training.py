"""
Builds aupp_data.json from all cleaned chunk files.
Inputs:  data/chunk_pages.json, data/chunk_posts.json,
         data/chunk_events.json, data/chunk_law_blogs.json
Output:  data/aupp_data.json

Each training entry:
  {
    "id":     unique string  (e.g. "page_22", "event_5"),
    "source": "page" | "post" | "event" | "law_blog",
    "title":  plain-text title,
    "url":    canonical URL,
    "date":   ISO date string,
    "text":   "Title: <title>\n\n<body text>"
  }
"""

import json
from pathlib import Path

DATA_DIR = Path(__file__).parent.parent / "data"

CHUNK_FILES = [
    DATA_DIR / "chunk_pages.json",
    DATA_DIR / "chunk_posts.json",
    DATA_DIR / "chunk_events.json",
    DATA_DIR / "chunk_law_blogs.json",
    DATA_DIR / "chunk_pdfs.json",
]


def build_entry(chunk: dict) -> dict:
    source = chunk["type"]
    title = chunk.get("title", "").strip()
    body = chunk.get("text", "").strip()

    parts = []
    if title:
        parts.append(f"Title: {title}")
    if body:
        parts.append(body)

    return {
        "id": f"{source}_{chunk['id']}",
        "source": source,
        "title": title,
        "url": chunk.get("url", ""),
        "date": chunk.get("date", ""),
        "text": "\n\n".join(parts),
    }


def main() -> None:
    all_entries: list[dict] = []
    counts: dict[str, int] = {}

    for path in CHUNK_FILES:
        chunks = json.loads(path.read_text(encoding="utf-8"))
        entries = [build_entry(c) for c in chunks]
        entries = [e for e in entries if e["text"].strip()]
        all_entries.extend(entries)
        counts[path.stem] = len(entries)
        print(f"  {path.name}: {len(entries)} entries")

    out = DATA_DIR / "aupp_data.json"
    out.write_text(json.dumps(all_entries, ensure_ascii=False, indent=2), encoding="utf-8")

    breakdown = " + ".join(f"{v} {k.replace('chunk_', '')}" for k, v in counts.items())
    print(f"\naupp_data.json: {len(all_entries)} total entries  ({breakdown})")


if __name__ == "__main__":
    main()
