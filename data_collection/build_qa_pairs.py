"""
Generate synthetic QA pairs from aupp_data.json using Gemini API.
Input:  data/aupp_data.json  (918 chunks)
Output: data/qa_pairs.json   (Alpaca instruction format for LoRA fine-tuning)

Each output entry:
  {
    "id":          source chunk id,
    "source":      "page" | "post" | "event" | "law_blog" | "pdf",
    "instruction": system prompt for the chatbot,
    "input":       question a student/visitor might ask,
    "output":      answer grounded in the chunk
  }

Usage:
  python data_collection/build_qa_pairs.py            # process all 918 chunks
  python data_collection/build_qa_pairs.py --limit 10 # smoke-test on first 10
  python data_collection/build_qa_pairs.py --resume   # continue from last run
  python data_collection/build_qa_pairs.py --model gemini-1.5-flash  # cheaper

Requires: pip install google-generativeai
Set GOOGLE_API_KEY environment variable before running.
"""

import argparse
import asyncio
import json
import os
from pathlib import Path

from dotenv import load_dotenv
import google.generativeai as genai
from google.api_core.exceptions import ResourceExhausted

load_dotenv()

DATA_DIR = Path(__file__).parent.parent / "data"
AUPP_DATA = DATA_DIR / "aupp_data.json"
QA_PAIRS = DATA_DIR / "qa_pairs.json"
PROGRESS_FILE = DATA_DIR / ".qa_pairs_progress.json"

SYSTEM_PROMPT = (
    "You are a helpful assistant for AUPP (American University of Phnom Penh). "
    "Answer questions accurately and concisely based on official university information."
)

GENERATION_PROMPT = """\
Read the following content from the AUPP (American University of Phnom Penh) website:

---
{text}
---

Generate {n} question-answer pairs that a prospective student, current student, or visitor might realistically ask. Each answer must be fully grounded in the text above — do not add information not present.

Respond with a JSON array only, no other text:
[
  {{"question": "...", "answer": "..."}},
  {{"question": "...", "answer": "..."}}
]"""

MAX_CHUNK_CHARS = 4000  # truncate very long chunks before sending


def num_pairs_for(chunk: dict) -> int:
    """Return target QA count based on content length."""
    text_len = len(chunk.get("text", ""))
    if text_len < 300:
        return 1
    if text_len < 1000:
        return 2
    return 3


def _parse_raw(raw: str) -> list[dict]:
    raw = raw.strip()
    if raw.startswith("```"):
        lines = raw.split("\n")
        raw = "\n".join(lines[1:-1]) if lines[-1].strip() == "```" else "\n".join(lines[1:])
    return json.loads(raw)


async def generate_pairs_async(
    client: genai.GenerativeModel,
    chunk: dict,
    semaphore: asyncio.Semaphore,
) -> list[dict]:
    text = chunk["text"][:MAX_CHUNK_CHARS]
    n = num_pairs_for(chunk)
    prompt = GENERATION_PROMPT.format(text=text, n=n)

    async with semaphore:
        for attempt in range(2):
            try:
                response = await client.generate_content_async(prompt)
                return _parse_raw(response.text)
            except ResourceExhausted:
                if attempt == 0:
                    await asyncio.sleep(30)
                else:
                    raise
    return []


def load_progress() -> tuple[set[str], list[dict]]:
    if PROGRESS_FILE.exists():
        data = json.loads(PROGRESS_FILE.read_text(encoding="utf-8"))
        return set(data.get("processed_ids", [])), data.get("pairs", [])
    return set(), []


def save_progress(processed_ids: set[str], pairs: list[dict]) -> None:
    PROGRESS_FILE.write_text(
        json.dumps({"processed_ids": list(processed_ids), "pairs": pairs}, ensure_ascii=False),
        encoding="utf-8",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate QA pairs from AUPP data")
    parser.add_argument("--limit", type=int, help="Cap the number of chunks to process")
    parser.add_argument("--concurrency", type=int, default=10, help="Parallel API requests")
    parser.add_argument("--resume", action="store_true", help="Resume from previous run")
    parser.add_argument("--model", default="gemini-2.5-flash", help="Gemini model to use")
    args = parser.parse_args()

    chunks: list[dict] = json.loads(AUPP_DATA.read_text(encoding="utf-8"))
    if args.limit:
        chunks = chunks[: args.limit]

    processed_ids: set[str] = set()
    all_pairs: list[dict] = []

    if args.resume and PROGRESS_FILE.exists():
        processed_ids, all_pairs = load_progress()
        print(f"Resuming: {len(processed_ids)} chunks done, {len(all_pairs)} pairs so far")

    remaining = [c for c in chunks if c["id"] not in processed_ids]
    total = len(remaining)
    print(f"Model: {args.model}  |  Concurrency: {args.concurrency}")
    print(f"Chunks to process: {total}  (skipping {len(processed_ids)} already done)")

    genai.configure(api_key=os.environ["GOOGLE_API_KEY"])
    client = genai.GenerativeModel(
        model_name=args.model,
        system_instruction=SYSTEM_PROMPT,
    )

    semaphore = asyncio.Semaphore(args.concurrency)
    errors = 0
    done = 0

    async def process(chunk: dict) -> None:
        nonlocal errors, done
        try:
            pairs = await generate_pairs_async(client, chunk, semaphore)
            for pair in pairs:
                all_pairs.append(
                    {
                        "id": chunk["id"],
                        "source": chunk["source"],
                        "instruction": SYSTEM_PROMPT,
                        "input": pair["question"],
                        "output": pair["answer"],
                    }
                )
            processed_ids.add(chunk["id"])
            done += 1
            print(f"[{done}/{total}] {chunk['id']} → {len(pairs)} pairs")
        except json.JSONDecodeError as e:
            print(f"PARSE ERROR {chunk['id']}: {e}")
            errors += 1
        except Exception as e:
            print(f"ERROR {chunk['id']}: {e}")
            errors += 1

        if done % 10 == 0:
            save_progress(processed_ids, all_pairs)

    async def run_all() -> None:
        await asyncio.gather(*[process(c) for c in remaining])

    asyncio.run(run_all())

    # Write final output
    QA_PAIRS.write_text(
        json.dumps(all_pairs, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    if PROGRESS_FILE.exists():
        PROGRESS_FILE.unlink()

    print(f"\nDone: {len(all_pairs)} QA pairs from {len(processed_ids)} chunks")
    print(f"Output: {QA_PAIRS}")
    if errors:
        print(f"Errors: {errors} chunk(s) failed — re-run with --resume to retry")


if __name__ == "__main__":
    main()
