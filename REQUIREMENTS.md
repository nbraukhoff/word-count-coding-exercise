### Requirements Specification

#### 1. Functional Requirements
- **Index Page**:
    - Display a list of all previously scanned URLs.
    - Show the most frequent word and its occurrence count for each URL.
    - Provide a link to the detailed result page for each scan.
- **Form Page**:
    - Provide a single input field for a URL.
    - Implement validation for the URL (e.g., must include `http://` or `https://`).
    - Redirect to the result page if the URL has been scanned before.
    - Initiate a new scan if the URL is new.
- **Result/Form Response Page**:
    - Check if the URL was previously scanned.
    - If previously scanned, display stored results.
    - If a new scan, fetch the URL content, analyze word frequency, and store results.
    - Display the 10 most common words found in the text content along with their counts.

#### 2. Technical Requirements
- **Language**: Python
- **Web Framework**: FastAPI
- **Templating Engine**: Jinja2
- **Database**: TinyDB (JSON-based document database)
- **Scanning Logic**:
    - Fetch content from the provided URL.
    - Extract text from HTML, removing irrelevant tags (scripts, styles).
    - Tokenize text into words (minimum 2 characters, case-insensitive).
    - Identify and count the top 10 most frequent words.
- **Persistence**: Store scan metadata and word counts in a persistent database.
- **Styling**: Include CSS to enhance visual presentation beyond browser defaults.

#### 3. Assumptions

##### Word Extraction
- The application focuses on counting words visible in common content containers of the page
- **Content Type**: HTML and JSON pages are processed; other content types (images, PDFs, videos, binary files, etc.) are not supported
- Text hidden via CSS (`display: none`, `visibility: hidden`) or ARIA attributes (`aria-hidden="true"`) is excluded
- Non-content areas (navigation, header, footer, aside) are automatically removed from word counting
- Content prioritization: `<main>` element or common content containers (like `#content`) are preferred when available
- Legacy HTML support: Correctly handles non-standard HTML, including pages with multiple `<body>` elements
- Minimum word length: 2 characters, case-insensitive

##### Security
- **HTTPS-Only**: All submitted URLs must use HTTPS protocol; HTTP URLs are rejected
- **Redirect Chain Validation**: 
  - Original URL, all intermediate redirects, and final destination must be HTTPS
  - Maximum of 5 redirect hops allowed to prevent redirect loops
  - Prevents scheme downgrade attacks
- **URL Normalization**: URLs normalized per IETF STD 66 (RFC 3986)
  - Scheme and hostname converted to lowercase
  - `www.` prefix removed for deduplication
  - Fragments and unnecessary query parameters normalized
- **Authentication/Authorization**: No authentication or authorization is implemented for the application or its API endpoints. All endpoints are publicly accessible.

##### Word Ranking
- Top ten words ordered by:
  1. Count (descending)
  2. Alphabetical order (ascending) when counts are equal

##### Timezone
- All timestamps stored and displayed in CST (Central Standard Time)

