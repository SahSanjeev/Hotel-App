"""Small, dependency-free restaurant POS starter. Run with: python app.py"""
from __future__ import annotations

import json
import os
import sqlite3
import ssl
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("POS_DB", ROOT / "restaurant_pos.sqlite3")).expanduser()
PORT = int(os.environ.get("PORT", "8443"))
HOST = os.environ.get("POS_HOST", "127.0.0.1")
TLS_CERT_FILE = Path(os.environ.get("POS_TLS_CERT", ROOT / "certs" / "server-cert.pem")).expanduser()
TLS_KEY_FILE = Path(os.environ.get("POS_TLS_KEY", ROOT / "certs" / "server-key.pem")).expanduser()
DB_LOCK = __import__("threading").RLock()

MENU = [
    {"id": "smash-burger", "name": "Double smash burger", "description": "Two patties · house sauce · brioche", "category": "Mains", "price": 12.5, "emoji": "🍔", "mods": ["No onions", "Extra cheese", "Gluten-free bun"]},
    {"id": "crispy-chicken", "name": "Crispy chicken", "description": "Buttermilk chicken · slaw · pickles", "category": "Mains", "price": 13.0, "emoji": "🍗", "mods": ["No pickles", "Extra slaw", "Make it spicy"]},
    {"id": "veggie-bowl", "name": "Green market bowl", "description": "Grains · avocado · lemon tahini", "category": "Mains", "price": 11.5, "emoji": "🥗", "mods": ["No avocado", "Add tofu", "Dressing on side"]},
    {"id": "margherita", "name": "Margherita flatbread", "description": "Tomato · mozzarella · fresh basil", "category": "Mains", "price": 14.0, "emoji": "🍕", "mods": ["Extra cheese", "No basil", "Gluten-free base"]},
    {"id": "fries", "name": "Rosemary fries", "description": "Crispy potatoes · herb salt", "category": "Sides", "price": 4.5, "emoji": "🍟", "mods": ["Add parmesan", "Sauce on side"]},
    {"id": "salad", "name": "Little gem salad", "description": "Crunchy greens · green goddess", "category": "Sides", "price": 5.0, "emoji": "🥬", "mods": ["No dressing", "Add avocado"]},
    {"id": "lemonade", "name": "House lemonade", "description": "Fresh lemon · just enough fizz", "category": "Drinks", "price": 3.5, "variants": [{"name":"Small","price":3.5},{"name":"Large","price":4.5}], "emoji": "🍋", "mods": ["No ice", "Light ice"]},
    {"id": "cold-brew", "name": "Vanilla cold brew", "description": "Slow-steeped · oat milk", "category": "Drinks", "price": 4.0, "variants": [{"name":"Small","price":4.0},{"name":"Large","price":5.0}], "emoji": "🧋", "mods": ["No vanilla", "Extra shot"]},
    {"id": "cookie", "name": "Sea salt cookie", "description": "Brown butter · baked today", "category": "Sweets", "price": 3.0, "emoji": "🍪", "mods": ["Warm it up"]},
    {"id": "cheesecake", "name": "Basque cheesecake", "description": "Caramelized top · berry compote", "category": "Sweets", "price": 6.0, "emoji": "🍰", "mods": ["No compote", "Extra compote"]},
]
TABLES = ["T1", "T2", "T3", "T4", "T5", "T6", "T7", "T8"]
MENU_BY_ID = {item["id"]: item for item in MENU}


def connect():
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    return con


def initialize():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with DB_LOCK, connect() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT NOT NULL UNIQUE,
            mode TEXT NOT NULL, table_name TEXT, status TEXT NOT NULL,
            total REAL NOT NULL, created_at TEXT NOT NULL, paid_at TEXT,
            source TEXT NOT NULL DEFAULT 'pos', prep_minutes INTEGER,
            paid_total REAL NOT NULL DEFAULT 0
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INTEGER NOT NULL,
            item_id TEXT NOT NULL, name TEXT NOT NULL, emoji TEXT NOT NULL,
            quantity INTEGER NOT NULL, unit_price REAL NOT NULL,
            modifiers TEXT NOT NULL, note TEXT NOT NULL DEFAULT '',
            course TEXT NOT NULL DEFAULT 'Mains', seat TEXT NOT NULL DEFAULT '',
            fired INTEGER NOT NULL DEFAULT 1, variant TEXT NOT NULL DEFAULT '',
            completed INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY(order_id) REFERENCES orders(id)
        )""")
        order_columns = {row["name"] for row in con.execute("PRAGMA table_info(orders)")}
        if "source" not in order_columns:
            con.execute("ALTER TABLE orders ADD COLUMN source TEXT NOT NULL DEFAULT 'pos'")
        if "prep_minutes" not in order_columns:
            con.execute("ALTER TABLE orders ADD COLUMN prep_minutes INTEGER")
        if "paid_total" not in order_columns:
            con.execute("ALTER TABLE orders ADD COLUMN paid_total REAL NOT NULL DEFAULT 0")
        item_columns = {row["name"] for row in con.execute("PRAGMA table_info(order_items)")}
        for column, declaration in (("course", "TEXT NOT NULL DEFAULT 'Mains'"), ("seat", "TEXT NOT NULL DEFAULT ''"), ("fired", "INTEGER NOT NULL DEFAULT 1"), ("variant", "TEXT NOT NULL DEFAULT ''"), ("completed", "INTEGER NOT NULL DEFAULT 0")):
            if column not in item_columns:
                con.execute(f"ALTER TABLE order_items ADD COLUMN {column} {declaration}")


def serialize_order(con, row):
    items = con.execute("SELECT * FROM order_items WHERE order_id=? ORDER BY id", (row["id"],)).fetchall()
    return {"id": row["id"], "code": row["code"], "mode": row["mode"], "table": row["table_name"],
            "status": row["status"], "total": row["total"], "createdAt": row["created_at"],
            "paidAt": row["paid_at"], "source": row["source"], "prepMinutes": row["prep_minutes"], "paidTotal": row["paid_total"], "items": [{"name": i["name"], "emoji": i["emoji"], "quantity": i["quantity"],
            "unitPrice": i["unit_price"], "modifiers": json.loads(i["modifiers"]), "note": i["note"], "course": i["course"], "seat": i["seat"], "fired": bool(i["fired"]), "variant": i["variant"], "completed": bool(i["completed"])} for i in items]}


def read_json(handler):
    length = int(handler.headers.get("Content-Length", "0"))
    if length > 64_000:
        raise ValueError("Request is too large")
    try:
        body = json.loads(handler.rfile.read(length) or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise ValueError("Invalid JSON request") from None
    if not isinstance(body, dict):
        raise ValueError("Expected a JSON object")
    return body


class Handler(BaseHTTPRequestHandler):
    server_version = "ServiceDeskPOS/0.1"

    def send_json(self, data, status=200):
        raw = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/menu":
            return self.send_json({"items": MENU, "categories": list(dict.fromkeys(x["category"] for x in MENU))})
        if path == "/api/tables":
            with DB_LOCK, connect() as con:
                rows = con.execute("SELECT table_name, COUNT(*) AS n FROM orders WHERE mode IN ('dine-in','qr-table') AND status NOT IN ('Paid','Rejected') GROUP BY table_name").fetchall()
            occupied = {r["table_name"]: r["n"] for r in rows}
            return self.send_json({"tables": [{"name": t, "occupied": t in occupied} for t in TABLES]})
        if path == "/api/orders":
            with DB_LOCK, connect() as con:
                rows = con.execute("SELECT * FROM orders ORDER BY id DESC LIMIT 100").fetchall()
                return self.send_json({"orders": [serialize_order(con, r) for r in rows]})
        if path == "/api/dashboard":
            today = datetime.now(timezone.utc).date().isoformat()
            with DB_LOCK, connect() as con:
                open_tables = con.execute(
                    """SELECT COUNT(DISTINCT table_name) FROM orders
                       WHERE mode IN ('dine-in','qr-table')
                       AND status NOT IN ('Paid','Rejected')"""
                ).fetchone()[0]
                active_tickets = con.execute(
                    "SELECT COUNT(*) FROM orders WHERE status IN ('New','Preparing')"
                ).fetchone()[0]
                ready_tickets = con.execute(
                    "SELECT COUNT(*) FROM orders WHERE status='Ready'"
                ).fetchone()[0]
                pickup_active = con.execute(
                    "SELECT COUNT(*) FROM orders WHERE mode='pickup' AND status IN ('New','Preparing')"
                ).fetchone()[0]
                pickup_ready = con.execute(
                    "SELECT COUNT(*) FROM orders WHERE mode='pickup' AND status='Ready'"
                ).fetchone()[0]
                preparing_tickets = con.execute(
                    "SELECT COUNT(*) FROM orders WHERE status='Preparing'"
                ).fetchone()[0]
                new_tickets = con.execute(
                    "SELECT COUNT(*) FROM orders WHERE status='New'"
                ).fetchone()[0]
                today_sales_row = con.execute(
                    """SELECT COALESCE(SUM(CASE
                           WHEN paid_total > 0 THEN paid_total
                           ELSE total
                       END), 0)
                       FROM orders
                       WHERE status='Paid'
                       AND substr(COALESCE(paid_at, created_at), 1, 10)=?""",
                    (today,),
                ).fetchone()
                today_paid_orders = con.execute(
                    """SELECT COUNT(*) FROM orders
                       WHERE status='Paid'
                       AND substr(COALESCE(paid_at, created_at), 1, 10)=?""",
                    (today,),
                ).fetchone()[0]
            return self.send_json({
                "openTables": open_tables,
                "activeTickets": active_tickets,
                "readyTickets": ready_tickets,
                "pickupActive": pickup_active,
                "pickupReady": pickup_ready,
                "preparingTickets": preparing_tickets,
                "newTickets": new_tickets,
                "todaySales": round(float(today_sales_row[0]), 2),
                "todayPaidOrders": today_paid_orders,
                "totalTables": len(TABLES),
                "date": today,
            })
        if path == "/":
            return self.serve_file(ROOT / "static" / "index.html", "text/html; charset=utf-8")
        if path in ("/online", "/kitchen") or (path.startswith("/order/") and path.split("/")[-1] in TABLES):
            return self.serve_file(ROOT / "static" / "index.html", "text/html; charset=utf-8")
        if path.startswith("/static/"):
            candidate = (ROOT / path.lstrip("/")).resolve()
            if ROOT / "static" not in candidate.parents:
                return self.send_json({"error": "Not found"}, 404)
            content_type = "text/css; charset=utf-8" if candidate.suffix == ".css" else "application/javascript; charset=utf-8" if candidate.suffix == ".js" else "application/octet-stream"
            return self.serve_file(candidate, content_type)
        return self.send_json({"error": "Not found"}, 404)

    def serve_file(self, path, content_type):
        try:
            raw = path.read_bytes()
        except OSError:
            return self.send_json({"error": "Not found"}, 404)
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            body = read_json(self)
            if path == "/api/orders":
                return self.create_order(body)
            if path.startswith("/api/orders/"):
                parts = path.strip("/").split("/")
                if len(parts) == 4 and parts[3] == "status":
                    return self.update_status(parts[2], body)
                if len(parts) == 4 and parts[3] == "fire":
                    return self.fire_course(parts[2], body)
                if len(parts) == 4 and parts[3] == "pay":
                    return self.pay_order(parts[2], body)
                if len(parts) == 4 and parts[3] == "transfer":
                    return self.transfer_order(parts[2], body)
            return self.send_json({"error": "Not found"}, 404)
        except ValueError as exc:
            return self.send_json({"error": str(exc)}, 400)

    def create_order(self, body):
        mode = body.get("mode")
        table = body.get("table")
        source = body.get("source", "pos")
        if source not in ("pos", "qr", "online"):
            raise ValueError("Unknown order source")
        items = body.get("items")
        if mode not in ("dine-in", "pickup", "online", "qr-table"):
            raise ValueError("Choose dine-in, pickup, online, or QR-table")
        if mode in ("dine-in", "qr-table") and table not in TABLES:
            raise ValueError("Choose an available table")
        if not isinstance(items, list) or not items or len(items) > 50:
            raise ValueError("Add between 1 and 50 items")
        normalized, total = [], 0
        for raw in items:
            if not isinstance(raw, dict) or raw.get("itemId") not in MENU_BY_ID:
                raise ValueError("Unknown menu item")
            item = MENU_BY_ID[raw["itemId"]]
            variant_name = raw.get("variant", "")
            unit_price = item["price"]
            variants = item.get("variants", [])
            if variants:
                variant = next((entry for entry in variants if entry["name"] == variant_name), None)
                if not variant:
                    raise ValueError("Choose a valid size for this item")
                unit_price = variant["price"]
            elif variant_name:
                raise ValueError("This menu item does not have size options")
            try:
                quantity = int(raw.get("quantity", 1))
            except (TypeError, ValueError):
                raise ValueError("Quantity must be a whole number") from None
            if quantity < 1 or quantity > 25:
                raise ValueError("Quantity must be between 1 and 25")
            modifiers = raw.get("modifiers", [])
            if not isinstance(modifiers, list) or any(m not in item["mods"] for m in modifiers):
                raise ValueError("Invalid item modifier")
            note = str(raw.get("note", ""))[:120]
            course = raw.get("course", "Mains")
            if course not in ("Starters", "Mains", "Desserts"):
                raise ValueError("Choose Starters, Mains or Desserts as the course")
            seat = raw.get("seat", "")
            if seat and seat not in tuple(f"Seat {number}" for number in range(1, 5)):
                raise ValueError("Choose a valid seat")
            normalized.append((item, quantity, list(dict.fromkeys(modifiers)), note, course, seat, variant_name, unit_price))
            total += unit_price * quantity
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with DB_LOCK, connect() as con:
            if mode == "dine-in":
                exists = con.execute("SELECT 1 FROM orders WHERE table_name=? AND mode='dine-in' AND status!='Paid'", (table,)).fetchone()
                if exists:
                    raise ValueError("That table already has an open order")
            cur = con.execute("INSERT INTO orders(code,mode,table_name,status,total,created_at,source) VALUES(?,?,?,?,?,?,?)",
                              (f"pending-{uuid.uuid4().hex}", mode, table if mode in ("dine-in", "qr-table") else None, "New", round(total, 2), now, source))
            order_id = cur.lastrowid
            code = f"#{order_id:03d}"
            con.execute("UPDATE orders SET code=? WHERE id=?", (code, order_id))
            for item, quantity, modifiers, note, course, seat, variant_name, unit_price in normalized:
                con.execute("INSERT INTO order_items(order_id,item_id,name,emoji,quantity,unit_price,modifiers,note,course,seat,fired,variant) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                            (order_id, item["id"], item["name"], item["emoji"], quantity, unit_price, json.dumps(modifiers), note, course, seat, 0, variant_name))
            row = con.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
            order = serialize_order(con, row)
        return self.send_json({"order": order}, 201)

    def update_status(self, order_id, body):
        try:
            order_id = int(order_id)
        except ValueError:
            return self.send_json({"error": "Invalid order ID"}, 400)
        status = body.get("status")
        transitions = {"New": {"Preparing", "Rejected"}, "Preparing": {"Ready"}, "Ready": set()}
        if status not in ("Preparing", "Ready", "Rejected"):
            raise ValueError("Accept, reject, or mark the order ready")
        prep_minutes = None
        if status == "Preparing":
            try:
                prep_minutes = int(body.get("prepMinutes", 20))
            except (ValueError, TypeError):
                raise ValueError("Prep time must be a whole number of minutes") from None
            if prep_minutes < 5 or prep_minutes > 180:
                raise ValueError("Prep time must be between 5 and 180 minutes")
        with DB_LOCK, connect() as con:
            row = con.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
            if not row:
                return self.send_json({"error": "Order not found"}, 404)
            if status not in transitions.get(row["status"], set()):
                raise ValueError(f"Cannot move order from {row['status']} to {status}")
            paid_at = datetime.now(timezone.utc).isoformat(timespec="seconds") if status == "Paid" else row["paid_at"]
            con.execute("UPDATE orders SET status=?,paid_at=?,prep_minutes=? WHERE id=?", (status, paid_at, prep_minutes if status == "Preparing" else row["prep_minutes"], order_id))
            if status == "Preparing":
                first_course = con.execute("SELECT course FROM order_items WHERE order_id=? ORDER BY CASE course WHEN 'Starters' THEN 1 WHEN 'Mains' THEN 2 ELSE 3 END LIMIT 1", (order_id,)).fetchone()
                if first_course:
                    con.execute("UPDATE order_items SET fired=1 WHERE order_id=? AND course=?", (order_id, first_course["course"]))
            if status == "Ready":
                con.execute("UPDATE order_items SET completed=1 WHERE order_id=? AND fired=1 AND completed=0", (order_id,))
            row = con.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
            order = serialize_order(con, row)
        return self.send_json({"order": order})

    def fire_course(self, order_id, body):
        try:
            order_id = int(order_id)
        except ValueError:
            return self.send_json({"error": "Invalid order ID"}, 400)
        course = body.get("course")
        if course not in ("Starters", "Mains", "Desserts"):
            raise ValueError("Choose a valid course")
        with DB_LOCK, connect() as con:
            row = con.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
            if not row:
                return self.send_json({"error": "Order not found"}, 404)
            if row["status"] not in ("Preparing", "Ready"):
                raise ValueError("Accept the order before firing a course")
            cur = con.execute("UPDATE order_items SET fired=1 WHERE order_id=? AND course=? AND fired=0", (order_id, course))
            if not cur.rowcount:
                raise ValueError("There are no held items in that course")
            con.execute("UPDATE orders SET status='Preparing' WHERE id=? AND status='Ready'", (order_id,))
            row = con.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
            order = serialize_order(con, row)
        return self.send_json({"order": order})

    def pay_order(self, order_id, body):
        try:
            order_id = int(order_id)
            amount = round(float(body.get("amount", 0)), 2)
        except (ValueError, TypeError):
            raise ValueError("Enter a valid payment amount") from None
        if amount <= 0:
            raise ValueError("Payment must be greater than zero")
        with DB_LOCK, connect() as con:
            row = con.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
            if not row:
                return self.send_json({"error": "Order not found"}, 404)
            if row["status"] != "Ready":
                raise ValueError("Only ready checks can be paid")
            remaining = round(row["total"] - row["paid_total"], 2)
            if amount > remaining:
                raise ValueError(f"Payment exceeds remaining balance of {remaining:.2f}")
            paid_total = round(row["paid_total"] + amount, 2)
            status = "Paid" if paid_total >= row["total"] else "Ready"
            paid_at = datetime.now(timezone.utc).isoformat(timespec="seconds") if status == "Paid" else None
            con.execute("UPDATE orders SET paid_total=?,status=?,paid_at=? WHERE id=?", (paid_total, status, paid_at, order_id))
            row = con.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
            order = serialize_order(con, row)
        return self.send_json({"order": order, "remaining": round(order["total"]-order["paidTotal"], 2)})

    def transfer_order(self, order_id, body):
        try:
            order_id = int(order_id)
        except ValueError:
            return self.send_json({"error": "Invalid order ID"}, 400)
        table = body.get("table")
        if table not in TABLES:
            raise ValueError("Choose a valid destination table")
        with DB_LOCK, connect() as con:
            row = con.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
            if not row:
                return self.send_json({"error": "Order not found"}, 404)
            if row["mode"] not in ("dine-in", "qr-table") or row["status"] in ("Paid", "Rejected"):
                raise ValueError("Only open table checks can be transferred")
            occupied = con.execute("SELECT 1 FROM orders WHERE table_name=? AND status NOT IN ('Paid','Rejected') AND id!=?", (table, order_id)).fetchone()
            if occupied:
                raise ValueError("The destination table already has an open check")
            con.execute("UPDATE orders SET table_name=? WHERE id=?", (table, order_id))
            row=con.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
            order=serialize_order(con,row)
        return self.send_json({"order":order})

    def log_message(self, fmt, *args):
        print(f"{self.log_date_time_string()} {self.address_string()} {fmt % args}")


if __name__ == "__main__":
    tls_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    try:
        tls_context.load_cert_chain(certfile=TLS_CERT_FILE, keyfile=TLS_KEY_FILE)
    except (OSError, ssl.SSLError) as exc:
        raise SystemExit(
            "Unable to load the HTTPS certificate/key. Run "
            "`python tools/generate_local_cert.py --ip <computer-LAN-IPv4>` first."
        ) from exc
    initialize()
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    server.socket = tls_context.wrap_socket(server.socket, server_side=True)
    print(f"Restaurant POS demo running at https://{HOST}:{PORT}")
    server.serve_forever()
