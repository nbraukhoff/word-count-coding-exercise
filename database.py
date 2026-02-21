from tinydb import TinyDB, Query
import datetime
import pytz
import os

DB_PATH = os.getenv("DB_PATH", "db.json")
db = TinyDB(DB_PATH)
scans_table = db.table('scans')

def get_cst_now():
    """Get current time in CST timezone"""
    cst = pytz.timezone('America/Chicago')
    return datetime.datetime.now(pytz.utc).astimezone(cst)

class MockObj:
    def __init__(self, **kwargs):
        for k, v in kwargs.items():
            setattr(self, k, v)

class Scan:
    """
    Wrapper for TinyDB document to provide a consistent object-oriented interface.
    """
    def __init__(self, doc):
        self.id = doc.doc_id
        self.url = doc.get('url')
        self.was_redirected = doc.get('was_redirected', False)
        self.scanned_at_str = doc.get('scanned_at')
        self.last_modified_date_str = doc.get('last_modified_date')
        self._original_urls = doc.get('original_urls', [])
        self._words = doc.get('words', [])

    @property
    def scanned_at(self):
        if not self.scanned_at_str:
            return None
        # TinyDB stores as string, we need to parse it back for the template if it expects a datetime object
        try:
            return datetime.datetime.fromisoformat(self.scanned_at_str)
        except (ValueError, TypeError):
            return None

    @property
    def last_modified_date(self):
        if not self.last_modified_date_str:
            return None
        try:
            return datetime.datetime.fromisoformat(self.last_modified_date_str)
        except (ValueError, TypeError):
            return None

    @property
    def original_urls(self):
        return [MockObj(url=u) for u in self._original_urls]

    @property
    def words(self):
        return [MockObj(word=w['word'], count=w['count']) for w in self._words]

    @property
    def top_word(self):
        words = self.words
        if not words:
            return None
        return max(words, key=lambda w: w.count)

def get_all_scans():
    """Retrieve all scans from the database, sorted by most recently modified."""
    scans = [Scan(doc) for doc in scans_table.all()]
    # Sort by last_modified_date in descending order (most recent first)
    scans.sort(key=lambda s: s.last_modified_date_str or '', reverse=True)
    return scans

def get_scan_by_url(url: str):
    """Retrieve a scan by its canonical final URL."""
    S = Query()
    doc = scans_table.get(S.url == url)
    return Scan(doc) if doc else None

def get_scan_by_id(scan_id: int):
    doc = scans_table.get(doc_id=scan_id)
    return Scan(doc) if doc else None

def create_scan(url: str, was_redirected: bool, original_url: str, word_counts: list):
    """
    Create a new scan record in the database.
    Stores timestamps in ISO format for easy sorting and interoperability.
    """
    now = get_cst_now().isoformat()
    data = {
        'url': url,
        'was_redirected': was_redirected,
        'scanned_at': now,
        'last_modified_date': now,
        'original_urls': [original_url],
        'words': [{'word': w, 'count': c} for w, c in word_counts]
    }
    doc_id = scans_table.insert(data)
    return get_scan_by_id(doc_id)

def add_original_url(scan_id: int, url: str):
    doc = scans_table.get(doc_id=scan_id)
    if doc:
        original_urls = doc.get('original_urls', [])
        if url not in original_urls:
            original_urls.append(url)
            scans_table.update({
                'original_urls': original_urls,
                'last_modified_date': get_cst_now().isoformat()
            }, doc_ids=[scan_id])

def delete_scan(scan_id: int) -> bool:
    """Delete a scan by its ID. Returns True if successful, False if not found."""
    if scans_table.contains(doc_id=scan_id):
        scans_table.remove(doc_ids=[scan_id])
        return True
    return False
