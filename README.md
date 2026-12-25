# Deconstruct (`backtaking`)

**Deconstruct** is a local-first Application Architecture Backtracker & Free-Stack Blueprint Generator. Paste a product URL or describe an application, and it breaks the product down into core features, a strictly free and open-source stack matrix, an ASCII folder structure, ordered build steps with copyable terminal commands, and an exportable `.zip` starter archive.

## Project Structure

```text
backtaking/
├── backend/
│   ├── __init__.py
│   ├── main.py          # FastAPI routes (/api/health, /api/analyze, /api/export-zip)
│   ├── schemas.py       # Pydantic request/response & Gemini structured schema
│   ├── scraper.py       # Safe httpx + BeautifulSoup HTML & tech-clue extractor
│   ├── analyzer.py      # Google Gemini API integration (structured JSON output)
│   └── zipper.py        # ASCII tree parser & streaming zipfile builder
├── frontend/
│   ├── index.html       # Single-column developer-tool workspace
│   ├── css/
│   │   ├── tokens.css   # Design tokens (palette, typography, hairline borders)
│   │   ├── layout.css   # Header, container, footer, responsive rules
│   │   └── components.css
│   └── js/
│       ├── api.js       # API client helpers
│       ├── presets.js   # One-click sample inputs
│       ├── clipboard.js # Copy-to-clipboard feedback
│       ├── render.js    # Safe DOM renderers for each tab
│       └── app.js       # App state, tabs, progress stages, checklist persistence
├── requirements.txt
├── .env.example
└── README.md
```

## Prerequisites

- Python **3.11+** (tested with 3.12 / 3.14)
- A Google Gemini API key (`GEMINI_API_KEY`)

## Windows Setup (PowerShell)

1. **Create and activate a virtual environment** inside the project folder:

   ```powershell
   cd C:\Users\LENOVA\.gemini\antigravity\scratch\backtaking
   py -3.12 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

   *(If `py -3.12` is unavailable, use `py -m venv .venv` or `python -m venv .venv`.)*

2. **Install dependencies:**

   ```powershell
   pip install -r requirements.txt
   ```

3. **Configure environment variables:**

   ```powershell
   Copy-Item .env.example .env
   ```

   Open `.env` and set your `GEMINI_API_KEY`.

## Running the App

### Option A — Single server (recommended)

FastAPI automatically serves `/frontend` at the root URL alongside `/api/*`:

```powershell
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000** in your browser.

### Option B — Separate backend and frontend servers

Terminal 1 (Backend API):

```powershell
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

Terminal 2 (Static frontend):

```powershell
cd frontend
py -m http.server 5500 --bind 127.0.0.1
```

Open **http://127.0.0.1:5500** in your browser. (The frontend automatically sends API requests to `http://127.0.0.1:8000`.)

## API Reference

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Health status, active model, and whether `GEMINI_API_KEY` is configured. |
| `POST` | `/api/analyze` | Accepts `{ "input_type": "url" \| "text", "value": "..." }` and returns a structured JSON blueprint. |
| `POST` | `/api/export-zip` | Accepts a generated blueprint JSON object and streams back `<app-slug>-blueprint.zip` with `README.md` and empty starter folders. |
