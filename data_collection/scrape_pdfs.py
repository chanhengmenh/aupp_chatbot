"""
Downloads all PDF attachments from https://www.aupp.edu.kh/ and extracts text.
Inputs:  WordPress media API (/wp-json/wp/v2/media?media_type=application)
Outputs: data/raw_pdfs.json
         data/pdfs/  (downloaded PDF files, kept for reference)
"""

import io
import json
import re
import time
from pathlib import Path

import requests
import pypdf

BASE_URL = "https://www.aupp.edu.kh/wp-json/wp/v2"
DATA_DIR = Path(__file__).parent.parent / "data"
PDF_DIR = DATA_DIR / "pdfs"
REQUEST_DELAY = 0.5


def fetch_pdf_list(session: requests.Session) -> list[dict]:
    all_items: list[dict] = []
    page = 1
    while True:
        r = session.get(f"{BASE_URL}/media", params={
            "media_type": "application",
            "per_page": 100,
            "page": page,
            "_fields": "id,date,modified,slug,title,source_url,link",
        }, timeout=30)
        if r.status_code == 400 or not r.json():
            break
        r.raise_for_status()
        all_items.extend(r.json())
        if page >= int(r.headers.get("X-WP-TotalPages", 1)):
            break
        page += 1
        time.sleep(REQUEST_DELAY)
    return all_items


def clean_text(text: str) -> str:
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_text(pdf_bytes: bytes) -> str:
    try:
        reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
        pages_text = []
        for page in reader.pages:
            t = page.extract_text() or ""
            if t.strip():
                pages_text.append(t)
        return clean_text("\n\n".join(pages_text))
    except Exception as e:
        return f"[extraction error: {e}]"


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    PDF_DIR.mkdir(parents=True, exist_ok=True)

    session = requests.Session()
    session.headers.update({"User-Agent": "aupp-chatbot-scraper/1.0"})

    print("Fetching PDF list...")
    pdf_items = fetch_pdf_list(session)
    # Filter to actual PDFs only
    pdf_items = [p for p in pdf_items if p["source_url"].lower().endswith(".pdf")]
    print(f"Found {len(pdf_items)} PDFs")

    results: list[dict] = []
    for i, item in enumerate(pdf_items, 1):
        title = item["title"]["rendered"]
        url = item["source_url"]
        filename = Path(url).name
        local_path = PDF_DIR / filename

        print(f"  [{i}/{len(pdf_items)}] {title[:60]} ...", end=" ", flush=True)

        # Download (use cached file if already present)
        if local_path.exists():
            pdf_bytes = local_path.read_bytes()
            print("(cached)", end=" ", flush=True)
        else:
            try:
                r = session.get(url, timeout=60)
                r.raise_for_status()
                pdf_bytes = r.content
                local_path.write_bytes(pdf_bytes)
            except Exception as e:
                print(f"FAILED: {e}")
                continue
            time.sleep(REQUEST_DELAY)

        text = extract_text(pdf_bytes)
        word_count = len(text.split())
        print(f"{word_count} words")

        results.append({
            "id": item["id"],
            "type": "pdf",
            "title": title,
            "slug": item.get("slug", ""),
            "url": item.get("link", url),
            "source_url": url,
            "date": item.get("date", ""),
            "modified": item.get("modified", ""),
            "text": text,
        })

    out = DATA_DIR / "raw_pdfs.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved {len(results)} PDFs -> {out}")


if __name__ == "__main__":
    main()
