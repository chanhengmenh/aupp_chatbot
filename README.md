# AUPP Chatbot

A chatbot for the American University of Phnom Penh (AUPP), built on data collected from [aupp.edu.kh](https://www.aupp.edu.kh/).

---

## Project Structure

```
aupp_chatbot/
├── data_collection/
│   ├── scrape_aupp.py      # Fetch pages, posts, events, law-blog via WP REST API
│   ├── scrape_pdfs.py      # Download PDFs and extract text
│   ├── clean_chunks.py     # Strip HTML, normalize whitespace
│   └── build_training.py   # Merge all chunks into aupp_data.json
├── data/
│   ├── raw_pages.json
│   ├── raw_posts.json
│   ├── raw_events.json
│   ├── raw_law_blogs.json
│   ├── raw_pdfs.json
│   ├── chunk_pages.json
│   ├── chunk_posts.json
│   ├── chunk_events.json
│   ├── chunk_law_blogs.json
│   ├── chunk_pdfs.json
│   ├── aupp_data.json      # Final merged training data
│   └── pdfs/               # Cached PDF files
└── requirements.txt
```

---

## Setup

```bash
pip install -r requirements.txt
```

**requirements.txt**
```
requests
pypdf
```

---

## Data Collection Pipeline

Run the four scripts in order from the project root:

### Step 1 — Scrape web content

```bash
python data_collection/scrape_aupp.py
```

Fetches all published content from the WordPress REST API (`/wp-json/wp/v2/`):

| Content type | Endpoint | Output |
|---|---|---|
| Pages | `/pages` | `data/raw_pages.json` |
| Posts | `/posts` | `data/raw_posts.json` |
| Events | `/event` | `data/raw_events.json` |
| Law Blog | `/law-blog` | `data/raw_law_blogs.json` |

All endpoints are paginated (`per_page=100`). The script stops when `X-WP-TotalPages` is reached.

### Step 2 — Scrape PDFs

```bash
python data_collection/scrape_pdfs.py
```

Queries the WordPress media API (`/wp-json/wp/v2/media?media_type=application`) to discover all PDF attachments, downloads them, and extracts text using `pypdf`.

- PDFs are cached to `data/pdfs/` — re-running skips already-downloaded files.
- Image-based PDFs (graphic-only brochures) extract 0 words; they are retained with their title metadata.
- Output: `data/raw_pdfs.json`

**PDFs collected include:**
- AUPP Student Handbooks (2023–2026)
- Academic Calendars (2023–2026, all terms)
- Faculty Brochures (Law, Business, Digital Technologies, Social Sciences, MLS, MBA, LL.M.)
- PGCE Prospectus
- IBTSS Program Books and Conference Proceedings
- AUPP Establishment Sub-Decree
- Exam Rules and Regulations
- Scholarship Examination Agenda

### Step 3 — Clean and chunk

```bash
python data_collection/clean_chunks.py
```

Strips HTML from all raw JSON files using Python's built-in `html.parser`. Normalizes whitespace (collapses tabs/spaces per line, collapses 3+ blank lines to 2). Drops entries where both title and text are empty.

| Input | Output |
|---|---|
| `raw_pages.json` | `chunk_pages.json` |
| `raw_posts.json` | `chunk_posts.json` |
| `raw_events.json` | `chunk_events.json` |
| `raw_law_blogs.json` | `chunk_law_blogs.json` |
| `raw_pdfs.json` | `chunk_pdfs.json` |

### Step 4 — Build training data

```bash
python data_collection/build_training.py
```

Merges all five chunk files into a single `data/aupp_data.json`. Each entry has:

```json
{
  "id":     "page_22",
  "source": "page",
  "title":  "About AUPP",
  "url":    "https://www.aupp.edu.kh/about/",
  "date":   "2024-09-01T00:00:00",
  "text":   "Title: About AUPP\n\n<body text>"
}
```

---

## Data Summary

| Source | Count |
|---|---|
| Pages | 291 |
| Posts | 556 |
| Events | 38 |
| Law Blog | 1 |
| PDFs | 32 |
| **Total** | **918** |

---

## Notes

- **Inaccessible endpoints**: `/users`, `/menus`, and `/menu-items` return HTTP 401 (authentication required) and are not collected.
- **Image-based PDFs**: Several faculty brochures are graphic-only and yield no extractable text. OCR would be needed to extract text from these.
- **Large documents**: The IBTSS 2024 Conference Proceedings extracts ~138,000 words. Downstream RAG systems should chunk this further before embedding.
- **PDFs excluded from training**: Files in `data/pdfs/` are not used directly — text is extracted and merged into `aupp_data.json` via the pipeline above.

---

## Methodology

### Architecture Overview

```
aupp_data.json (918 chunks)
        │
        ▼
[ Step 1 ] build_qa_pairs.py
  Synthetic QA generation (Claude API)
  → data/qa_pairs.json
        │
        ▼
[ Step 2 ] build_index.py
  Embed chunks → FAISS vector index
  → data/faiss_index/
        │
        ├─────────────────────────────────┐
        ▼                                 ▼
[ Step 3 ] Fine-tune                 RAG retrieval (runtime)
  Base: Llama 3.1 8B                 Query → top-k chunks → prompt
  Method: Unsloth + QLoRA (4-bit)
  Data: qa_pairs.json
  → checkpoints/lora_adapter/
        │
        ▼
[ Step 4 ] Export
  Merge LoRA + base → GGUF Q4_K_M
  via llama.cpp
  → models/aupp_chatbot.Q4_K_M.gguf
        │
        ▼
[ Step 5 ] Serve
  Quantized model + FAISS RAG → chatbot API
```

### Design Decisions

| Concern | Choice | Reason |
|---|---|---|
| Base model | Llama 3.1 8B | Strong instruction-following, large community |
| Fine-tuning | Unsloth LoRA (QLoRA 4-bit) | Low VRAM, fast training |
| Fine-tune goal | Behavior/format alignment | RAG handles facts; fine-tune handles tone and prompt format |
| Knowledge source | RAG (FAISS) | Data changes over time; RAG avoids retraining for updates |
| Inference speed | GGUF Q4_K_M quantization | Best balance of speed and quality |
| QA generation | Synthetic via LLM | Scales to all 918 chunks without manual labeling |

### Planned Scripts

| Script | Purpose |
|---|---|
| `data_collection/build_qa_pairs.py` | Generate instruction-tuning QA pairs from `aupp_data.json` |
| `data_collection/build_index.py` | Embed chunks and build FAISS index |
| `training/finetune.py` | Unsloth LoRA fine-tune on QA pairs |
| `training/export_gguf.py` | Merge adapter and export to GGUF Q4_K_M |
| `serve/api.py` | Chatbot API with RAG retrieval + quantized model |
