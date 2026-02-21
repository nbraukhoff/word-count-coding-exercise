### Architecture Documentation

The application follows a lightweight, document-based architecture designed for efficient URL content analysis and persistence.

#### 1. Application Stack
- **Web Framework**: FastAPI (Async-capable)
- **Templating**: Jinja2
- **Database**: TinyDB (JSON-based document database)
- **Content Retrieval**: `requests`
- **HTML Parsing**: BeautifulSoup4

#### 2. Components
- **`main.py`**: The entry point, containing route definitions, URL normalization, security validation, and core scanning logic.
- **`database.py`**: TinyDB-based storage layer providing persistence for `Scan` records and their associated input URLs.
- **`templates/`**: Directory containing Jinja2 templates (`layout.html`, `index.html`, `form.html`, `result.html`).
- **`static/css/style.css`**: Application styles and responsive design.

#### 3. Data Model
- **Scan**:
    - `id`: Internal TinyDB document ID.
    - `url`: The final, normalized destination URL (canonical).
    - `original_urls`: A list of all input URLs that resolved to this scan.
    - `was_redirected`: Boolean flag indicating if the input URL underwent redirects.
    - `scanned_at`: Timestamp of the initial scan (CST).
    - `last_modified_date`: Timestamp of the most recent activity (CST).
    - `words`: List of objects containing `word` and `count`, ordered by frequency.

#### 4. Data Flow
1. **User Interaction**: A user submits a URL via the form page (`/form`).
2. **URL Normalization**: The backend converts the input URL to a canonical format (RFC 3986) to identify duplicate scans effectively (e.g., removing `www.` and fragments).
3. **Security Validation**: The system enforces HTTPS-only communication and validates the entire redirect chain for security (maximum 5 hops, no downgrades).
4. **Scan Deduplication**: Before fetching, the system checks if the normalized *final* destination has already been scanned.
5. **Processing**: If a new scan is required:
    - The server fetches content using `requests`.
    - BeautifulSoup processes the HTML, removing non-visible text (CSS hidden, ARIA-hidden, boilerplate like headers/footers).
    - The system identifies the primary content container (`<main>`, `#content`, etc.) to improve word count accuracy.
    - Regular expressions tokenize the text, and `collections.Counter` identifies the top 10 most common words.
6. **Storage**: The scan result is persisted to `db.json`. If a URL redirects to an existing scan, the new input URL is added to the existing record's `original_urls` list.
7. **Result Presentation**: The user views the top 10 words and can see all original URLs that led to this result.

#### 5. Decisions
- **TinyDB over SQLite**: Switched to TinyDB for its lightweight, schema-less nature, which simplifies deployment and handles the many-to-many relationship between input URLs and scans more naturally in JSON format.
- **HTTPS Enforcement**: Strictly enforce HTTPS to ensure data integrity and user security during content retrieval.
- **Content Extraction**: Implemented advanced visibility filtering (CSS-aware, ARIA-aware) to ensure word counts reflect what a human user actually sees on the page.
- **URL Normalization**: Aggressive normalization (including `www.` stripping) ensures that users don't waste resources re-scanning the same content via different entry points.
- **Synchronous Fetching**: Used `requests` for reliability and simplicity in a task-focused application where processing speed is dominated by network I/O.

