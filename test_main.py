import pytest
import os

# Set test database path BEFORE importing any modules that use the database
os.environ["DB_PATH"] = "test_db.json"

from fastapi.testclient import TestClient
from main import app
from bs4 import BeautifulSoup
from main import remove_hidden_text
from main import remove_hidden_by_class
from main import get_visible_text, get_content_root, normalize_url

def test_normalize_url():
    """Test URL normalization logic."""
    # Note: path is case-sensitive in URLs, so 'PATH' remains 'PATH'
    assert normalize_url("HTTPS://WWW.EXAMPLE.COM/PATH/") == "https://example.com/PATH/"
    assert normalize_url("https://example.com/path#fragment") == "https://example.com/path"
    assert normalize_url("https://www.google.com/?q=test") == "https://google.com/?q=test"

def test_fetch_with_redirect_validation_security(monkeypatch):
    """Test security policy enforcement in redirect chain."""
    from main import fetch_with_redirect_validation
    import requests

    class MockHistory:
        def __init__(self, url):
            self.url = url

    class MockResponse:
        def __init__(self, url, history_urls):
            self.url = url
            self.history = [MockHistory(u) for u in history_urls]
            self.status_code = 200
            self.text = "content"
            self.elapsed = 0.1
            self.headers = {}

    # 1. Test redirect limit
    def mock_get_limit(*args, **kwargs):
        return MockResponse("https://final.com", ["https://1.com", "https://2.com", "https://3.com", "https://4.com", "https://5.com", "https://6.com"])
    
    monkeypatch.setattr(requests, "get", mock_get_limit)
    with pytest.raises(ValueError, match="Redirect chain exceeded limit"):
        fetch_with_redirect_validation("https://start.com")

    # 2. Test downgrade attack (HTTPS -> HTTP)
    def mock_get_downgrade(*args, **kwargs):
        return MockResponse("https://final.com", ["https://safe.com", "http://unsafe.com"])
    
    monkeypatch.setattr(requests, "get", mock_get_downgrade)
    with pytest.raises(ValueError, match="contained non-HTTPS URL"):
        fetch_with_redirect_validation("https://start.com")

    # 3. Test final destination not HTTPS
    def mock_get_final_http(*args, **kwargs):
        return MockResponse("http://final.com", ["https://safe.com"])
    
    monkeypatch.setattr(requests, "get", mock_get_final_http)
    with pytest.raises(ValueError, match="Final destination is not HTTPS"):
        fetch_with_redirect_validation("https://start.com")

# Setup test database
@pytest.fixture(scope="module", autouse=True)
def setup_test_db():
    # DB_PATH is already set at module level before imports
    yield
    # Clean up test database after all tests
    if os.path.exists("test_db.json"):
        os.remove("test_db.json")

@pytest.fixture(scope="function", autouse=True)
def clean_test_db():
    """Clean test database before each test to ensure test isolation"""
    # Import here to use the test DB_PATH
    from database import scans_table
    scans_table.truncate()
    yield
    # Optionally clean after test as well
    scans_table.truncate()

@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c

@pytest.fixture(scope="function")
def mock_requests(monkeypatch):
    class MockResponse:
        def __init__(self, url, text, status_code=200, history=None):
            self.url = url
            self.text = text
            self.status_code = status_code
            self.history = history or []
            self.elapsed = 0.1
            self.headers = {}

    def mock_get(url, **kwargs):
        return MockResponse(url, "<html><body>Default Mock Content</body></html>")

    import requests
    monkeypatch.setattr(requests, "get", mock_get)
    return mock_get

def test_index_page(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Scanned URLs" in response.text

def test_form_page(client):
    response = client.get("/form")
    assert response.status_code == 200
    assert "New URL Scan" in response.text

def test_scan_invalid_url(client):
    response = client.post("/scan", data={"url": "not-a-url"}, follow_redirects=True)
    assert response.status_code == 200
    assert "Invalid URL" in response.text

def test_scan_valid_url(client, mock_requests):
    # Use a reliable URL for testing
    url = "https://www.google.com"
    response = client.post("/scan", data={"url": url}, follow_redirects=True)
    assert response.status_code == 200
    assert "Scan Results" in response.text
    assert url in response.text

def test_duplicate_scan(client, mock_requests):
    url = "https://www.example.com/unique"
    # First scan
    client.post("/scan", data={"url": url}, follow_redirects=True)
    # Second scan should redirect to the same result
    response = client.post("/scan", data={"url": url}, follow_redirects=True)
    assert response.status_code == 200
    assert "Scan Results" in response.text
    assert url in response.text

def test_hidden_text_is_excluded():
    html = (
        "<html><body>"
        "<div>Visible Text</div>"
        "<div aria-hidden=\"true\">Hidden Aria</div>"
        "<div hidden>Hidden Attr</div>"
        "<div style=\"display:none\">Hidden Style</div>"
        "</body></html>"
    )
    soup = BeautifulSoup(html, "html.parser")
    remove_hidden_text(soup)
    text = soup.get_text(separator=" ", strip=True)
    assert "Visible Text" in text
    assert "Hidden Aria" not in text
    assert "Hidden Attr" not in text
    assert "Hidden Style" not in text

def test_remove_hidden_text_handles_decomposed_elements():
    html = (
        "<html><body>"
        "<div id=\"keep\">Keep</div>"
        "<div id=\"drop\" style=\"display:none\">Drop</div>"
        "</body></html>"
    )
    soup = BeautifulSoup(html, "html.parser")

    # Decompose an element to simulate a partially modified tree
    drop_tag = soup.find(id="drop")
    drop_tag.decompose()

    # Should not raise when iterating remaining nodes
    remove_hidden_text(soup)

    text = soup.get_text(separator=" ", strip=True)
    assert "Keep" in text
    assert "Drop" not in text

def test_hidden_class_text_is_excluded():
    html = (
        "<html><body>"
        "<div>Visible</div>"
        "<div class=\"d-none\">Hidden DNone</div>"
        "<div class=\"sr-only\">Hidden SR</div>"
        "<div class=\"v-visible-sr\">Hidden Vis</div>"
        "</body></html>"
    )
    soup = BeautifulSoup(html, "html.parser")
    remove_hidden_text(soup)
    remove_hidden_by_class(soup)
    text = soup.get_text(separator=" ", strip=True)
    assert "Visible" in text
    assert "Hidden DNone" not in text
    assert "Hidden SR" not in text
    assert "Hidden Vis" not in text

def test_get_visible_text_multiple_bodies():
    html = (
        "<html><body>First Body</body>"
        "<body>Second Body</body></html>"
    )
    soup = BeautifulSoup(html, "html.parser")
    text = get_visible_text(soup)
    assert "First Body" in text
    assert "Second Body" in text

def test_scan_with_multiple_bodies(client, monkeypatch):
    """Test full scan workflow with multiple body elements (based on real-world issue)"""
    # Use a fresh URL to avoid duplicate redirection to old results
    import uuid
    unique_url = f"https://www.horsemotel-{uuid.uuid4()}.com"
    
    html = """
    <html>
    <body onkeypress="return false;"></body>
    <body bgcolor="#ffffff">
        <table><tr><td>Horse Motels International</td></tr></table>
    </body>
    </html>
    """
    
    class MockResponse:
        def __init__(self, url, text):
            self.url = url
            self.text = text
            self.status_code = 200
            self.history = []
            self.elapsed = 0.1
            self.headers = {}
            self.reason = "OK"

        def json(self):
            return {}

    def mock_get(url, **kwargs):
        # We need to return the same text for any URL in this test
        return MockResponse(url, html)

    import requests
    monkeypatch.setattr(requests, "get", mock_get)

    response = client.post("/scan", data={"url": unique_url}, follow_redirects=True)
    
    assert response.status_code == 200
    assert "Scan Results" in response.text
    # Words are stored case-folded in the database, but our template displays them
    # and we want to ensure they are present in the final HTML output.
    assert "horse" in response.text.lower()
    assert "motels" in response.text.lower()
    assert "international" in response.text.lower()

def test_get_content_root_multiple_bodies():
    """Verify get_content_root doesn't truncate multiple bodies"""
    html = "<body>B1</body><body>B2</body>"
    soup = BeautifulSoup(html, "html.parser")
    root = get_content_root(soup)
    # If it works correctly, it should return soup (since no main/content/mainbar)
    # and get_visible_text(root) should find both bodies.
    text = get_visible_text(root)
    assert "B1" in text
    assert "B2" in text

def test_delete_scan(client, mock_requests):
    """Verify that a scan can be deleted"""
    url = "https://www.example.com/to-delete"
    # Create a scan
    response = client.post("/scan", data={"url": url}, follow_redirects=True)
    assert response.status_code == 200
    assert "Scan Results" in response.text
    
    # Extract scan ID from response URL or content
    # In test_main, we can just check the database for the scan
    from database import get_scan_by_url
    from main import normalize_url
    normalized_url = normalize_url(url)
    scan = get_scan_by_url(normalized_url)
    assert scan is not None
    scan_id = scan.id
    
    # Delete the scan
    delete_response = client.post(f"/delete/{scan_id}", follow_redirects=True)
    assert delete_response.status_code == 200
    assert "Scanned URLs" in delete_response.text
    
    # Verify it's gone from database
    assert get_scan_by_url(url) is None
    
def test_delete_nonexistent_scan(client):
    """Verify deleting a nonexistent scan returns 404"""
    response = client.post("/delete/99999", follow_redirects=True)
    assert response.status_code == 404

def test_scan_unsupported_content_type(client, monkeypatch):
    """Verify that non-HTML/JSON content types are rejected"""
    url = "https://www.example.com/image.png"

    class MockResponse:
        def __init__(self):
            self.url = url
            self.text = "binary data"
            self.status_code = 200
            self.history = []
            self.elapsed = 0.1
            self.headers = {'content-type': 'image/png'}

    def mock_get(url, **kwargs):
        return MockResponse()

    import requests
    monkeypatch.setattr(requests, "get", mock_get)

    response = client.post("/scan", data={"url": url}, follow_redirects=True)
    assert response.status_code == 200
    assert "Unsupported content type" in response.text
    assert "image/png" in response.text
    assert "Only HTML and JSON pages are supported" in response.text

