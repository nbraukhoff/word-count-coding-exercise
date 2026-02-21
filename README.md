# URL Word Counter

A 3-page web application that scans URLs and provides a list of the 10 most common words found in the text content.

## Features
- **Index Page**: Lists previously scanned URLs, their most frequent word, and word count.
- **Form Page**: Submit a URL for scanning (with validation).
- **Result Page**: Shows the top 10 most common words and their occurrence counts from the scanned URL.

## Tech Stack
- **Python** (FastAPI)
- **Jinja2** (Templating)
- **TinyDB** (JSON-based document database)
- **BeautifulSoup4** (HTML parsing)
- **Requests** (HTTP client)

## Setup and Running

### 1. Create Virtual Environment
Create a Python virtual environment to isolate project dependencies:
```bash
python3 -m venv .venv
```

### 2. Activate Virtual Environment
Activate the virtual environment:

**macOS/Linux:**
```bash
source .venv/bin/activate
```

**Windows:**
```bash
.venv\Scripts\activate
```

You should see `(.venv)` prefix in your terminal prompt when activated.

### 3. Installation
Install the required dependencies:
```bash
pip install fastapi uvicorn jinja2 tinydb requests beautifulsoup4 python-multipart pytz
```

### 4. Running the Application
Start the FastAPI server:
```bash
python3 main.py
```
The application will be available at `http://localhost:8000`.

#### Debug Mode
To enable debug logging (including redirect chain details), set the `DEBUG` environment variable:
```bash
DEBUG=true python3 main.py
```

By default, debug logging is disabled and only warnings and errors are logged.

### 5. Database
The application uses **TinyDB** with a JSON file (`db.json`) for data persistence. This provides a lightweight, zero-configuration storage solution.

### 6. Running Tests
The project includes tests verified with `pytest`:
```bash
pip install pytest httpx
pytest test_main.py
```

## Documentation
- [Requirements](REQUIREMENTS.md)
- [Architecture](ARCHITECTURE.md)
- [API Documentation](APIs.md)

## Technical Features/Decisions

### Word Extraction
The application focuses on counting words that are visible in the common content containers of the page:
- **Content Type Validation**: Only HTML and JSON content types are supported. Attempts to scan images, PDFs, videos, or other binary files are rejected with a clear error message.
- **Visibility Aware**: Excludes text hidden via CSS (`display: none`, `visibility: hidden`), ARIA attributes (hidden from screen readers) (`aria-hidden="true"`), or common utility classes (e.g., `sr-only`).
- **Boilerplate Removal**: Automatically identifies and removes non-content areas like `<nav>`, `<header>`, `<footer>`, and `<aside>` to ensure word counts reflect the actual content of the page.
- **Content Prioritization**: Focuses on the `<main>` element or common content containers (like `#content`) when available.
- **Legacy Support**: Correctly handles non-standard HTML, such as pages with multiple `<body>` elements.

### Security

#### HTTPS-Only Enforcement
The application reads only from **HTTPS** URLs
- All submitted URLs must start with `https://`
- HTTP URLs are explicitly rejected with a clear error message.

#### Redirect Chain Validation
HTTP redirects are automatically followed and validated for security:
- **Original URL** must be HTTPS.
- **All URLs in the redirect chain** must be HTTPS (prevents scheme downgrade attacks).
- **Final resolved destination** must be HTTPS (defense-in-depth check).
- **Redirect limit**: Maximum of 5 hops allowed (prevents redirect loops).

#### URL Normalization
URLs are normalized according to **IETF STD 66 (RFC 3986)** to prevent duplicate scans:
- Scheme and hostname converted to lowercase.
- `www.` prefix is removed for deduplication (e.g., `https://google.com` and `https://www.google.com` are treated as identical).
- Fragments and unnecessary query parameters are normalized.

### Word Ranking
Top ten words are ordered by:
1. Count (descending)
2. Alphabetical (ascending)

When all counts are equal, alphabetical order is the most predictable and user-friendly.
