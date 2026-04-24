import json
import os
import sqlite3
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "ai666.db")
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "ai666-admin")
COURSE_PRICE = 666
HOST = "0.0.0.0"
PORT = 8000


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_conn()
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS enrollments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            phone TEXT NOT NULL,
            wechat TEXT,
            experience_level TEXT,
            learning_goal TEXT,
            created_at TEXT NOT NULL,
            payment_status TEXT NOT NULL DEFAULT 'pending',
            payment_ref TEXT,
            amount INTEGER NOT NULL
        )
        """
    )
    conn.commit()
    conn.close()


def load_html(name: str) -> str:
    with open(os.path.join(BASE_DIR, "templates", name), "r", encoding="utf-8") as f:
        return f.read()


def render(name: str, context: dict) -> str:
    content = load_html(name)
    for key, value in context.items():
        content = content.replace(f"{{{{ {key} }}}}", str(value))
    return content


class Handler(BaseHTTPRequestHandler):
    def _write(self, status: int, body: str, content_type: str = "text/html; charset=utf-8"):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _json(self, status: int, payload: dict):
        self._write(status, json.dumps(payload, ensure_ascii=False), "application/json; charset=utf-8")

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/":
            html = render("index.html", {"price": COURSE_PRICE})
            return self._write(200, html)

        if path.startswith("/static/"):
            static_path = os.path.join(BASE_DIR, path[1:])
            if not os.path.exists(static_path):
                return self._write(404, "Not found")
            with open(static_path, "rb") as f:
                data = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/css; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        if path.startswith("/pay/"):
            try:
                enrollment_id = int(path.split("/")[2])
            except Exception:
                return self._write(404, "订单不存在")
            conn = get_conn()
            row = conn.execute("SELECT * FROM enrollments WHERE id = ?", (enrollment_id,)).fetchone()
            conn.close()
            if not row:
                return self._write(404, "订单不存在")
            html = render(
                "payment.html",
                {
                    "id": row["id"],
                    "name": row["name"],
                    "amount": row["amount"],
                    "payment_status": row["payment_status"],
                },
            )
            return self._write(200, html)

        if path.startswith("/success/"):
            try:
                enrollment_id = int(path.split("/")[2])
            except Exception:
                return self._write(404, "订单不存在")
            conn = get_conn()
            row = conn.execute("SELECT * FROM enrollments WHERE id = ?", (enrollment_id,)).fetchone()
            conn.close()
            if not row:
                return self._write(404, "订单不存在")
            html = render("success.html", {"id": row["id"], "payment_ref": row["payment_ref"] or ""})
            return self._write(200, html)

        if path == "/admin":
            token = parse_qs(parsed.query).get("token", [""])[0]
            if token != ADMIN_TOKEN:
                return self._json(401, {"error": "unauthorized"})
            conn = get_conn()
            rows = conn.execute(
                "SELECT * FROM enrollments ORDER BY id DESC"
            ).fetchall()
            conn.close()
            trs = []
            for r in rows:
                trs.append(
                    f"<tr><td>{r['id']}</td><td>{r['name']}</td><td>{r['phone']}</td><td>{r['wechat'] or ''}</td>"
                    f"<td>{r['experience_level'] or ''}</td><td>{r['learning_goal'] or ''}</td><td>{r['payment_status']}</td>"
                    f"<td>{r['payment_ref'] or ''}</td><td>¥{r['amount']}</td><td>{r['created_at']}</td></tr>"
                )
            html = render("admin.html", {"rows_html": "".join(trs)})
            return self._write(200, html)

        self._write(404, "Not found")

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/enroll":
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8")
            payload = json.loads(raw or "{}")
            name = (payload.get("name") or "").strip()
            phone = (payload.get("phone") or "").strip()
            if not name or not phone:
                return self._json(400, {"error": "姓名和手机号为必填项"})

            created_at = datetime.utcnow().isoformat(timespec="seconds") + "Z"
            conn = get_conn()
            cursor = conn.execute(
                """
                INSERT INTO enrollments (name, phone, wechat, experience_level, learning_goal, created_at, amount)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    name,
                    phone,
                    (payload.get("wechat") or "").strip(),
                    (payload.get("experience_level") or "").strip(),
                    (payload.get("learning_goal") or "").strip(),
                    created_at,
                    COURSE_PRICE,
                ),
            )
            enrollment_id = cursor.lastrowid
            conn.commit()
            conn.close()
            payment_url = f"http://{self.headers.get('Host', f'127.0.0.1:{PORT}')}/pay/{enrollment_id}"
            return self._json(200, {"id": enrollment_id, "payment_url": payment_url, "amount": COURSE_PRICE})

        if path.startswith("/pay/") and path.endswith("/confirm"):
            try:
                enrollment_id = int(path.split("/")[2])
            except Exception:
                return self._write(404, "订单不存在")
            payment_ref = f"AI666-{enrollment_id}-{int(datetime.utcnow().timestamp())}"
            conn = get_conn()
            conn.execute(
                "UPDATE enrollments SET payment_status='paid', payment_ref=? WHERE id=?",
                (payment_ref, enrollment_id),
            )
            conn.commit()
            conn.close()
            self.send_response(HTTPStatus.SEE_OTHER)
            self.send_header("Location", f"/success/{enrollment_id}")
            self.end_headers()
            return

        self._write(404, "Not found")


def run():
    init_db()
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Server running at http://127.0.0.1:{PORT}")
    server.serve_forever()


if __name__ == "__main__":
    run()
