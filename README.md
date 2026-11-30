# Hotel-app · Restaurant POS

A tablet-first restaurant order-taking and kitchen-display demo built in Python using only the standard library. It includes a floor service view, kitchen display, QR-style table ordering, pickup ordering, course firing, and manually recorded split payments.

## Screens

- **Floor and orders** — floor plan, open-table status, live ticket list, new checks, and dashboard counts
- **Kitchen display** — New, Preparing, and Ready tickets with prep estimates and course actions
- **Menu and items** — sample menu, categories, prices, modifiers, and variants
- **Guest ordering** — `/online` for pickup and `/order/T1` through `/order/T8` for table orders

## Quick start

Requires Python 3.10 or newer and OpenSSL (Git for Windows includes OpenSSL).

From the project directory, find the computer's Wi-Fi IPv4 address with `ipconfig`, create a local CA and server certificate for that address, then start the HTTPS server:

```powershell
$env:POS_HOST="0.0.0.0"
$env:PORT="8443"
python tools\generate_local_cert.py --ip 192.168.1.25
python app.py
```

Replace `192.168.1.25` with the computer's actual Wi-Fi IPv4 address. Open `https://192.168.1.25:8443` from a device that trusts the local CA.

The server creates `restaurant_pos.sqlite3` automatically on first launch.

## Configuration

Environment variables:

| Variable | Default | Purpose |
| --- | --- | --- |
| `PORT` | `8443` | HTTPS port |
| `POS_HOST` | `127.0.0.1` | Network interface |
| `POS_DB` | `restaurant_pos.sqlite3` | SQLite database path |
| `POS_TLS_CERT` | `certs/server-cert.pem` | HTTPS server certificate |
| `POS_TLS_KEY` | `certs/server-key.pem` | HTTPS private key |

Example:

```powershell
$env:PORT="8443"
$env:POS_DB="C:\temp\restaurant-pos.sqlite3"
$env:POS_TLS_CERT="certs\server-cert.pem"
$env:POS_TLS_KEY="certs\server-key.pem"
python app.py
```

### Trust the local certificate

The local CA is private to this development setup; Android will not trust it until you install it. After generating the certificate files:

1. Copy `certs\ca-cert.pem` to the Android device using USB or another trusted transfer method.
2. On Android, open **Settings → Security & privacy → More security settings → Encryption & credentials → Install a certificate → CA certificate**. Menu names vary by Android version.
3. Select `ca-cert.pem` and confirm the system prompts. Install only certificates you generated and trust.
4. The Android app's network security configuration trusts user-installed CAs while rejecting unencrypted HTTP.

The generated `certs\ca-key.pem` is the private CA key. Keep it private and never commit or share it. The entire `certs\` directory is ignored by Git.

### Use from Android on the same Wi-Fi

1. Connect the computer running the backend and the Android phone to the same trusted Wi-Fi network.
2. Generate certificates using the computer's active Wi-Fi IPv4 address, then start the server bound to the local network:

```powershell
$env:POS_HOST="0.0.0.0"
$env:PORT="8443"
python tools\generate_local_cert.py --ip 192.168.1.25
python app.py
```

Replace the example IP with the computer's address. Install the CA on Android as described above, then enter `https://192.168.1.25:8443` in the POS app. The frontend and API are served from the same HTTPS origin. If Windows Firewall prompts you, allow Python on **Private networks only**. If the page does not load, check that both devices are on the same network and that Wi-Fi does not isolate devices.

`POS_HOST=0.0.0.0` makes the development server reachable on the local network. Use it only on a trusted network; do not expose this demo directly to the public internet. If your LAN IP changes, generate certificates into a new ignored folder with `python tools\generate_local_cert.py --ip <new-IPv4> --output-dir certs-next`, then point `POS_TLS_CERT` and `POS_TLS_KEY` at the new files and install its CA certificate on Android.

## Android APK

The `android/` project is a small native WebView wrapper around the existing POS web frontend. The Python backend remains on the computer; the Android app asks for the computer's **HTTPS** URL on first launch and remembers it. Use a URL such as `https://192.168.1.25:8443`, with the actual computer IPv4 address. Install the generated CA certificate on Android before connecting.

To build a debug APK, install JDK 17 or newer and Android SDK Platform 35, then run from the project directory:

```powershell
cd android
.\gradlew.bat assembleDebug
```

The APK is written to `android\app\build\outputs\apk\debug\app-debug.apk`. Copy it to the Android device and install it. The app requires HTTPS and does not permit cleartext HTTP. This wrapper does not embed or run the Python backend on the phone.

The debug APK is signed with a development key and is intended for local installation/testing. Rebuild and reinstall it after changing the app. A distributable release requires a separately managed signing key.

## Order workflow

1. Create a dine-in or pickup check.
2. Add menu items, modifiers, variants, seats, courses, and kitchen notes.
3. Send the check to the kitchen.
4. The kitchen accepts or rejects the ticket.
5. Accepted tickets move through `New → Preparing → Ready`.
6. Ready checks can be transferred to another table or paid in one or more manual amounts.
7. Fully paid checks move to `Paid`.

The browser polls `/api/orders` every five seconds. Optional sound alerts can be enabled in the kitchen view.

## API

| Method | Route | Purpose |
| --- | --- | --- |
| `GET` | `/api/menu` | Menu items and categories |
| `GET` | `/api/tables` | Tables and occupied status |
| `GET` | `/api/orders` | Recent orders and line items |
| `GET` | `/api/dashboard` | Live SQLite-backed counts, pickup status, and today's paid sales |
| `POST` | `/api/orders` | Create an order |
| `POST` | `/api/orders/:id/status` | Accept, reject, or advance a ticket |
| `POST` | `/api/orders/:id/fire` | Fire a held course |
| `POST` | `/api/orders/:id/pay` | Record a manual payment amount |
| `POST` | `/api/orders/:id/transfer` | Transfer an open table check |

## Project files

```text
restaurant-pos/
├── app.py                # HTTP server, SQLite schema, APIs, and order lifecycle
├── android/              # Native Android WebView wrapper and Gradle build
├── static/
│   ├── index.html        # Staff, kitchen, and guest interface
│   ├── style.css         # Responsive tablet and phone interface
│   └── app.js            # Client data, cart, polling, dialogs, and alerts
├── restaurant_pos.sqlite3 # Local demo database, created at runtime
└── README.md
```

## Data and persistence

SQLite persists orders, line items, status, prep estimates, course and seat information, source, and recorded payment totals. The default database file is excluded from source control in `.gitignore`.

Before replacing or deleting a database, stop the running server and take a backup of the SQLite file.

## Scope before commercial deployment

This is an original commercial-oriented prototype, not a production POS or payment product. It has sample menu/prices, no user accounts or roles, no tax configuration, no payment processing, no printer driver, no persistent offline outbox, no generated QR graphics, and polling rather than push/WebSockets. Split payments only record manually entered amounts; they do not move money. QR and online pages are local starter endpoints, not a hosted ordering service. Configure local tax and currency rules and secure the service before selling or using it for live service. No standalone software license is included yet; add the license terms you intend before distributing the app. This app does not copy competitor branding or assets.

## Product patterns reviewed

The option profiles translate into these product patterns:

1. **Small cafe / quick service — Square for Restaurants:** menu categories and modifiers, QR/online ordering, and kitchen display routing ([Square restaurant POS](https://squareup.com/us/en/restaurants/fast-casual), [modifier options](https://squareup.com/help/us/en/article/5119-create-and-manage-item-modifiers)).
2. **Online / QR order receiver:** your source brief does not name a specific product; the starter demonstrates a guest order page and a staff accept/reject queue with prep-time selection.
3. **Casual dining — Toast Go:** tableside handheld orders, coursing, and kitchen display workflows ([Toast casual dining](https://pos.toasttab.com/restaurant-pos/casual-dining)).
4. **Floor-plan-focused tableside POS — TouchBistro:** visual table management and tableside ordering, with offline operation depending on its supported hardware ([TouchBistro POS](https://www.touchbistro.com/pos/)).
5. **Budget / modular setup — Loyverse:** separate POS and Kitchen Display apps for consumer phones and tablets ([Loyverse](https://loyverse.com/)).

The starter combines the low-cost touch ordering, modifier, floor, online/QR intake, accept/reject queue, seat and course tags, course firing, manual split checks, and a distinct kitchen screen. The service and guest screens remain part of one codebase.
