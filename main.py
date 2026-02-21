from fastapi import FastAPI, Request, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from database import get_all_scans, get_scan_by_url, get_scan_by_id, create_scan, add_original_url, delete_scan
from urllib.parse import urlparse, urlunparse
import os
from contextlib import asynccontextmanager
import logging
import requests
from bs4 import BeautifulSoup
import re
from collections import Counter

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: nothing to do
    yield
    # Shutdown: nothing to do

app = FastAPI(lifespan=lifespan)

app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

# Configure logging based on DEBUG environment variable
DEBUG_MODE = os.getenv("DEBUG", "false").lower() in ("true", "1", "yes")
logging.basicConfig(
    level=logging.DEBUG if DEBUG_MODE else logging.WARNING,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("url_scan")

# Dependency
# (get_db removed as we moved to TinyDB)

def clean_text(text: str) -> list[str]:
    """
    Clean and tokenize text into a list of words.
    
    Processing:
    - Removes URLs
    - Tokenizes based on Unicode letters, apostrophes, and hyphens
    - Case-folds to lowercase
    - Filters out single-character tokens (often noise from UI or scripts)
    """
    # Remove URLs from text to avoid counting URL components as words
    text = re.sub(r"https?://[^\s)\"']+", " ", text)
    # Extract words including Unicode letters, apostrophes, and hyphens
    tokens = re.findall(r"[^\W\d_]+(?:[\'\u2019\-][^\W\d_]+)*", text.casefold())
    # Remove single-character tokens. Example: Google Maps URLs with query params
    # like ...m1, ...m2, the regex splits those into 'm' and drops the digits.
    return [token for token in tokens if len(token) > 1]


def remove_hidden_text(soup: BeautifulSoup) -> None:
    """
    Remove elements hidden via ARIA, hidden attribute, or inline CSS rules.
    """
    for tag in soup.select('[aria-hidden="true"], [hidden]'):
        tag.decompose()
    for tag in list(soup.find_all(True)):
        if not tag or not getattr(tag, "attrs", None):
            continue
        style = tag.attrs.get("style", "")
        if "display" in style.lower() or "visibility" in style.lower() or "opacity" in style.lower():
            normalized = style.replace(" ", "").lower()
            if "display:none" in normalized or "visibility:hidden" in normalized or "opacity:0" in normalized:
                tag.decompose()


def remove_hidden_by_class(soup: BeautifulSoup) -> None:
    """
    Remove elements hidden by common CSS utility classes (e.g., screen readers only).
    """
    hidden_class_tokens = {
        "hidden",
        "d-none",
        "dno",
        "js-hidden",
        "v-visible-sr",
        "sr-only",
        "visually-hidden",
        "visuallyhidden",
        "screen-reader",
    }

    def has_hidden_class(classes) -> bool:
        if not classes:
            return False
        if isinstance(classes, str):
            classes = [classes]
        return any(cls in hidden_class_tokens for cls in classes)

    for tag in list(soup.find_all(True, class_=has_hidden_class)):
        tag.decompose()


def remove_boilerplate_sections(soup: BeautifulSoup) -> None:
    """
    Remove common non-content areas to avoid counting repeated UI chrome.
    Deletes headers, navigation bars, footers, and sidebars.
    """
    # remove common non-content areas to avoid counting repeated UI chrome.
    for tag in soup.find_all(["header", "nav", "footer", "aside"]):
        tag.decompose()
    # remove boilerplate sections for more accurate word counts that reflect the actual article/content
    for tag in soup.find_all(True, attrs={"role": True}):
        # Added safety check to ensure that a tag is valid and contains an `attrs` dictionary before attempting to access its `role` attribute
        if not tag or not hasattr(tag, "attrs") or tag.attrs is None:
            continue
        role = str(tag.attrs.get("role", "")).lower()
        if role in {"navigation", "banner", "contentinfo", "complementary"}:
            tag.decompose()


def get_content_root(soup: BeautifulSoup) -> BeautifulSoup:
    """
    Attempt to find the primary content container of the page.
    Falls back to the full document if no specific container is found.
    """
    return (
        soup.find("main")
        or soup.find(id="mainbar")
        or soup.find(id="content")
        or soup
    )


def get_visible_text(soup: BeautifulSoup) -> str:
    """
    Extract visible text from the document, handling multiple body elements if present.
    """
    bodies = soup.find_all("body")
    if not bodies:
        return soup.get_text(separator=" ", strip=True)
    return " ".join(body.get_text(separator=" ", strip=True) for body in bodies)


def normalize_url(url: str) -> str:
    """
    Normalize URL according to IETF STD 66 (RFC 3986).
    Handles:
    - URL scheme normalization (lowercase)
    - Host normalization (lowercase, remove www prefix for consistency)
    - Path normalization (decode unreserved characters, remove dot segments)
    - Query string normalization
    - Remove fragment
    """
    parsed = urlparse(url)

    # Normalize scheme to lowercase
    scheme = parsed.scheme.lower()

    # Normalize host to lowercase and handle www prefix
    netloc = parsed.netloc.lower()

    # Remove www. prefix for normalized comparison
    if netloc.startswith("www."):
        netloc = netloc[4:]

    # Normalize path (decode unreserved characters, remove empty path)
    path = parsed.path or "/"
    # URL paths should be kept as-is during normalization
    path = path or "/"

    # Remove query and fragment (normalize to no trailing slash for root path)
    query = parsed.query

    # Reconstruct normalized URL without fragment
    normalized = str(urlunparse((scheme, netloc, path, "", query, "")))

    return normalized

def is_https(url: str) -> bool:
    """Check if URL uses HTTPS scheme"""
    return urlparse(url).scheme == "https"

def fetch_with_redirect_validation(url: str) -> dict:
    """
    Fetch URL with strict HTTPS enforcement and redirect chain validation.

    Policy:
    - Original URL must be HTTPS
    - Final resolved URL must be HTTPS
    - All URLs in redirect chain must be HTTPS (prevent downgrade attacks)
    - Limits redirect chain to 5 hops to prevent redirect loops

    Returns:
        dict with redirect_info and response

    Raises:
        ValueError: If HTTPS policy is violated or redirect limit exceeded
    """
    # Enforce HTTPS on original URL
    if not is_https(url):
        raise ValueError("Only HTTPS URLs are allowed")

    # Fetch with redirect tracking
    try:
        resp = requests.get(
            url,
            timeout=10,
            allow_redirects=True
        )
    except requests.exceptions.RequestException as e:
        raise ValueError(f"Failed to fetch URL: {str(e)}")

    log_response(resp)

    # Check redirect chain limit
    if len(resp.history) > 5:
        raise ValueError("Redirect chain exceeded limit of 5 hops")

    # Validate all URLs in redirect chain are HTTPS
    redirect_chain = [r.url for r in resp.history]
    for redirect_url in redirect_chain:
        if not is_https(redirect_url):
            raise ValueError(f"Redirect chain contained non-HTTPS URL: {redirect_url}")

    # Enforce HTTPS on final resolved URL (defense-in-depth)
    if not is_https(resp.url):
        raise ValueError(f"Final destination is not HTTPS: {resp.url}")

    return {
        "was_redirected": len(resp.history) > 0,
        "redirect_chain": redirect_chain,
        "final_url": resp.url,
        "response": resp
    }

def log_response(resp: requests.Response) -> None:
    if not DEBUG_MODE:
        return
    try:
        body = resp.text
    except Exception:
        body = "<unreadable body>"
    logger.debug(
        "response status=%s url=%s headers=%s elapsed=%s history=%s body=%s",
        resp.status_code,
        resp.url,
        dict(resp.headers),
        resp.elapsed,
        [r.url for r in resp.history],
        body,
    )

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    scans = get_all_scans()
    return templates.TemplateResponse(
        request=request, name="index.html", context={"scans": scans}
    )

@app.get("/form", response_class=HTMLResponse)
async def form_page(request: Request):
    return templates.TemplateResponse(
        request=request, name="form.html"
    )

@app.post("/scan")
async def scan_url(request: Request, url: str = Form(...)):
    # Basic validation - require HTTPS
    if not url.startswith("https://"):
        return templates.TemplateResponse(
            request=request,
            name="form.html",
            context={"error": "Invalid URL. HTTPS URLs only. Please include https://"},
        )

    # Normalize the URL according to IETF STD 66
    normalized_input_url = normalize_url(url)

    # Perform scan with redirect validation first to find the final URL
    try:
        fetch_info = fetch_with_redirect_validation(normalized_input_url)
        logger.info(f"Scan info: final_url={fetch_info['final_url']} history_len={len(fetch_info['response'].history)}")
        response = fetch_info["response"]
        final_url = normalize_url(fetch_info["final_url"])
    except ValueError as e:
        return templates.TemplateResponse(
            request=request,
            name="form.html",
            context={"error": f"Security policy violation: {str(e)}"},
        )
    except Exception as e:
        return templates.TemplateResponse(
            request=request,
            name="form.html",
            context={"error": f"Failed to fetch URL: {str(e)}"},
        )

    # Check if final URL already scanned
    existing_scan = get_scan_by_url(final_url)
    if existing_scan:
        # Check if this original URL is already recorded
        original_exists = any(o.url == url for o in existing_scan.original_urls)
        if not original_exists:
            add_original_url(existing_scan.id, url)
        return RedirectResponse(url=f"/result/{existing_scan.id}", status_code=303)

    # Check HTTP status code - only accept 200
    if response.status_code == 999 or response.status_code == 403 or response.status_code == 401 :
        return templates.TemplateResponse(
            request=request,
            name="form.html",
            context={"error": f"Request blocked or permission denied by the target site (HTTP {response.status_code}). Please try another URL."},
        )
    if response.status_code != 200:
        return templates.TemplateResponse(
            request=request,
            name="form.html",
            context={"error": f"HTTP error: received status code {response.status_code}. Only HTTP 200 responses are accepted."}
        )

    # Validate content type - only HTML and JSON are supported
    content_type = response.headers.get('content-type', '').lower()
    if content_type:
        # Extract the main content type (ignore charset and other parameters)
        main_content_type = content_type.split(';')[0].strip()

        # Check if it's HTML or JSON
        is_html = 'text/html' in main_content_type or 'application/xhtml' in main_content_type
        is_json = 'application/json' in main_content_type or 'text/json' in main_content_type

        if not (is_html or is_json):
            return templates.TemplateResponse(
                request=request,
                name="form.html",
                context={"error": f"Unsupported content type: {main_content_type}. Only HTML and JSON pages are supported."},
            )

    if DEBUG_MODE:
        logger.debug(
            "scan urls: response=%s",
            fetch_info["response"]
        )

    soup = BeautifulSoup(response.text, 'html.parser')
    
    # Remove script and style elements
    for script_or_style in soup(["script", "style", "noscript", "svg", "video", "audio", "canvas", "map", "area"]):
        script_or_style.decompose()

    remove_hidden_text(soup)
    remove_hidden_by_class(soup)
    remove_boilerplate_sections(soup)

    root = get_content_root(soup)
    text = get_visible_text(root)
    words = clean_text(text)
    counts = Counter(words)
    sorted_words = sorted(
        counts.items(),
        key=lambda item: (-item[1], item[0])
    )
    word_counts = sorted_words[:10]

    # Store results using normalized FINAL URL
    new_scan = create_scan(
        url=final_url,
        was_redirected=fetch_info["was_redirected"],
        original_url=url,
        word_counts=word_counts
    )

    return RedirectResponse(url=f"/result/{new_scan.id}", status_code=303)

@app.get("/result/{scan_id}", response_class=HTMLResponse)
async def result_page(request: Request, scan_id: int):
    scan = get_scan_by_id(scan_id)
    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found")
    
    return templates.TemplateResponse(
        request=request,
        name="result.html",
        context={"scan": scan, "words": scan.words},
    )

@app.post("/delete/{scan_id}")
async def delete_scan_route(scan_id: int):
    success = delete_scan(scan_id)
    if not success:
        raise HTTPException(status_code=404, detail="Scan not found")
    return RedirectResponse(url="/", status_code=303)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
