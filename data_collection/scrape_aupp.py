"""
Scrapes pages, posts, events, and law-blog entries from https://www.aupp.edu.kh/
via the WordPress REST API.
Outputs:
  data/raw_pages.json
  data/raw_posts.json
  data/raw_events.json
  data/raw_law_blogs.json
"""

import json
import time
from pathlib import Path

import requests

BASE_URL = "https://www.aupp.edu.kh/wp-json/wp/v2"
DATA_DIR = Path(__file__).parent.parent / "data"
PER_PAGE = 100
REQUEST_DELAY = 0.5  # seconds between requests to be polite


def fetch_all(endpoint: str, params: dict | None = None) -> list[dict]:
    """Fetches all items from a paginated WordPress REST API endpoint."""
    params = params or {}
    params["per_page"] = PER_PAGE
    params["page"] = 1

    all_items: list[dict] = []
    session = requests.Session()
    session.headers.update({"User-Agent": "aupp-chatbot-scraper/1.0"})

    while True:
        url = f"{BASE_URL}/{endpoint}"
        print(f"  Fetching {url} (page {params['page']}) ...", end=" ", flush=True)
        resp = session.get(url, params=params, timeout=30)

        if resp.status_code == 400:
            print("done (no more pages)")
            break
        resp.raise_for_status()

        items = resp.json()
        if not items:
            print("done (empty response)")
            break

        all_items.extend(items)
        total_pages = int(resp.headers.get("X-WP-TotalPages", 1))
        total_items = int(resp.headers.get("X-WP-Total", len(items)))
        print(f"got {len(items)} items (total so far: {len(all_items)}/{total_items})")

        if params["page"] >= total_pages:
            break

        params["page"] += 1
        time.sleep(REQUEST_DELAY)

    return all_items


def save(items: list[dict], path: Path, label: str) -> None:
    path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved {len(items)} {label} -> {path}")


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    # --- Pages ---
    print("\nFetching pages...")
    pages = fetch_all("pages", {"status": "publish", "_fields":
        "id,date,modified,slug,title,content,excerpt,link,parent,menu_order,template"
    })
    save(pages, DATA_DIR / "raw_pages.json", "pages")

    # --- Posts ---
    print("\nFetching posts...")
    posts = fetch_all("posts", {"status": "publish", "_fields":
        "id,date,modified,slug,title,content,excerpt,link,categories,tags,author"
    })
    save(posts, DATA_DIR / "raw_posts.json", "posts")

    # --- Events ---
    print("\nFetching events...")
    events = fetch_all("event", {"status": "publish", "_fields":
        "id,date,modified,slug,title,content,excerpt,link,event-category"
    })
    save(events, DATA_DIR / "raw_events.json", "events")

    # --- Law Blogs ---
    print("\nFetching law blogs...")
    law_blogs = fetch_all("law-blog", {"status": "publish", "_fields":
        "id,date,modified,slug,title,content,excerpt,link,author,law-blog-category"
    })
    save(law_blogs, DATA_DIR / "raw_law_blogs.json", "law blogs")


if __name__ == "__main__":
    main()
