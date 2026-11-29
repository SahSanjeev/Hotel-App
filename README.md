# Hotel-app · Restaurant POS

A tablet-first restaurant order-taking and kitchen-display demo built in Python using only the standard library. It includes a floor service view, kitchen display, QR-style table ordering, pickup ordering, course firing, and manually recorded split payments.

## Screens

- **Floor and orders** — floor plan, open-table status, live ticket list, new checks, and dashboard counts
- **Kitchen display** — New, Preparing, and Ready tickets with prep estimates and course actions
- **Menu and items** — sample menu, categories, prices, modifiers, and variants
- **Guest ordering** — `/online` for pickup and `/order/T1` through `/order/T8` for table orders

## Quick start

Requires Python 3.10 or newer.

From the project directory:

```powershell
python app.py
```

Open <http://127.0.0.1:8080>.

The server creates `restaurant_pos.sqlite3` automatically on first launch.

## Configuration

Environment variables:

| Variable | Default | Purpose |
| --- | --- | --- |
| `PORT` | `8080` | HTTP port |
| `POS_HOST` | `127.0.0.1` | Network interface |
| `POS_DB` | `restaurant_pos.sqlite3` | SQLite database path |

Example:

```powershell
$env:PORT="8090"
$env:POS_DB="C:\temp\restaurant-pos.sqlite3"
python app.py
```

To allow access from another device on a trusted local network:

```powershell
$env:POS_HOST="0.0.0.0"
python app.py
```

### Use from Android on the same Wi-Fi

1. Connect the computer running the backend and the Android phone to the same trusted Wi-Fi network.
2. In PowerShell, start the server so it listens on the local network:

   ```powershell
   $env:POS_HOST="0.0.0.0"
   $env:PORT="8080"
   python app.py
   ```

3. On the computer, run `ipconfig` and note the active Wi-Fi adapter's IPv4 address (for example, `192.168.1.25`).
4. On Android Chrome, open `http://192.168.1.25:8080`, replacing the example address with the computer's IPv4 address.

The browser frontend and JSON API are served from the same origin, so no separate Android installation or CORS setup is needed. The layout supports phone-sized screens and uses touch-friendly controls. If Windows Firewall prompts you, allow Python on **Private networks only**. If the page does not load, check that both devices are on the same network and that the Wi-Fi does not isolate devices.

`POS_HOST=0.0.0.0` makes the development server reachable on the local network. Use it only on a trusted network; do not expose this demo directly to the public internet.

## Android APK

The `android/` project is a small native WebView wrapper around the existing POS web frontend. The Python backend remains on the computer; the Android app asks for the computer's server URL on first launch and remembers it. Use a URL such as `http://192.168.1.25:8080`, with the actual computer IPv4 address.

To build a debug APK, install JDK 17 or newer and Android SDK Platform 35, then run from the project directory:

```powershell
cd android
.\gradlew.bat assembleDebug
```

The APK is written to `android\app\build\outputs\apk\debug\app-debug.apk`. Copy it to the Android device and install it. The app needs network access and permits HTTP for a private-LAN backend; use it only on a trusted Wi-Fi network. This wrapper does not embed or run the Python backend on the phone.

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
