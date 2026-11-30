# Agent Guide: Restaurant POS

## Project purpose

This is a dependency-free restaurant POS prototype. Keep changes focused on the existing floor, kitchen, menu, QR/table, and pickup workflows. Do not add a framework or external package unless it is explicitly requested.

## Tech constraints

- Backend: Python 3.10+ standard library
- Database: SQLite
- Frontend: plain HTML, CSS, and JavaScript
- HTTP server: `ThreadingHTTPServer`
- Android wrapper: native Java WebView app under `android/`
- No build step for the web frontend; the Android wrapper is built with Gradle.
- No application framework or JavaScript dependency

## Key files

- `app.py` owns HTTP routes, validation, SQLite schema, and order state transitions.
- `static/index.html` owns staff, kitchen, and guest markup.
- `static/style.css` owns responsive presentation.
- `static/app.js` owns browser state, API calls, polling, dialogs, and rendering.
- `android/app/` owns the installable Android wrapper; it connects to the computer-hosted backend and does not embed the Python service.
- `restaurant_pos.sqlite3` is runtime data and must not be committed.

## Development rules

- Preserve the state lifecycle: `New -> Preparing -> Ready -> Paid` or `New -> Rejected`.
- Validate every API field in `app.py`; do not rely only on browser validation.
- Keep menu item and category data in `app.py` unless a durable menu schema is requested.
- Keep SQLite writes serialized with `DB_LOCK` and keep database operations in short transactions.
- Preserve support for dine-in, pickup, online, and QR-table modes.
- Keep staff and guest surfaces in the existing single-page HTML.
- Use the existing `/api/...` JSON response conventions and return useful HTTP errors.
- Do not claim that payments move real money. Payment endpoints only record demo amounts.
- Do not expose the server publicly by default.

## CSS and UI

- Use the existing neutral, warm-green visual system.
- Preserve tablet-first behavior and the compact mobile bottom navigation.
- Keep the staff, kitchen, order dialogs, and guest flows usable in Android Chrome at narrow viewport widths.
- For same-Wi-Fi access, preserve the configurable `POS_HOST` binding, HTTPS server certificate paths, and document that the phone uses the computer's LAN IP and same-origin API.
- Keep the Android server address configurable and persisted locally; don't hardcode a developer's LAN IP into the APK.
- Require HTTPS in the Android app and keep WebView navigation limited to the configured backend origin.
- Never commit local CA private keys or server private keys; keep generated certificates in ignored `certs*` directories.
- Test staff floor, kitchen, order dialogs, payment dialog, menu view, `/online`, and `/order/T1`.
- Avoid adding global styles that break dialogs or guest views.
- Preserve keyboard and basic dialog close behavior.

## Validation

For backend changes, run:

```powershell
python app.py
```

Then verify relevant pages and API routes with a browser or HTTP client.

For SQLite-affecting changes, test against a disposable database using `POS_DB`, for example:

```powershell
$env:POS_DB="C:\temp\restaurant-pos-test.sqlite3"
python app.py
```

After testing, stop the server and remove disposable database files if they are no longer needed.
