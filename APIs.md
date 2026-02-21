### API Documentation

This document describes all available API endpoints in the URL Word Counter application.

#### Endpoints

##### `GET /`
- **Description**: Index page displaying all previously scanned URLs
- **Response**: HTML page listing all scans with:
  - Original URL(s)
  - Most common word
  - Occurrence count
  - Links to view full results
  - Delete button for each scan
- **Data**: Retrieves all scans ordered by `last_modified_date` (most recent first)

##### `GET /form`
- **Description**: Form page for submitting new URLs to scan
- **Response**: HTML page with URL input form
- **Validation**: Client-side and server-side URL validation

##### `POST /scan`
- **Description**: Process a URL scan request
- **Parameters**: 
  - `url` (Form data, required): The URL to scan (must be HTTPS)
- **Process Flow**:
  1. Validates URL is HTTPS-only
  2. Normalizes URL according to IETF STD 66 (RFC 3986)
  3. Fetches content with redirect validation (max 5 hops, HTTPS-only chain)
  4. Checks if normalized final destination was previously scanned
  5. If existing scan found: adds original URL to record and redirects to results
  6. If new scan: processes content, extracts words, stores results
- **Response**: 
  - Success: 303 redirect to `/result/{scan_id}`
  - Error: Returns form page with error message
- **Error Conditions**:
  - Non-HTTPS URL
  - Redirect chain exceeds 5 hops
  - Non-HTTPS URL in redirect chain
  - HTTP status code other than 200
  - Blocked requests (403, 401, 999 status codes)
  - Network/timeout errors

##### `GET /result/{scan_id}`
- **Description**: Display detailed results for a specific scan
- **Parameters**:
  - `scan_id` (path parameter): The ID of the scan to display
- **Response**: HTML page showing:
  - Redirect status
  - Normalized final URL
  - All original input URLs that resolved to this scan
  - Scan timestamp (CST)
  - Top 10 most common words with occurrence counts
  - Navigation buttons (Back to Home, Scan Another URL, Delete)
- **Error**: 404 if scan not found

##### `POST /delete/{scan_id}`
- **Description**: Delete a scan by its ID
- **Parameters**:
  - `scan_id` (path parameter): The ID of the scan to delete
- **Response**: 
  - Success: 303 redirect to index page (`/`)
  - Error: 404 if scan not found
- **Security**: Confirmation dialog on client side before submission

##### Static Assets
- **`/static/*`**: Serves CSS, JavaScript, and other static assets
- **Location**: `static/` directory
- **Includes**: `css/style.css` for application styling

