import argparse
import base64
import collections
import csv
import getpass
import hashlib
import hmac
import io
import json
import mimetypes
import os
import re
import secrets
import sqlite3
import sys
import threading
import time
import webbrowser
from contextlib import closing
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit


SOURCE_DIRECTORY = Path(__file__).resolve().parent
BUNDLE_DIRECTORY = Path(getattr(sys, "_MEIPASS", SOURCE_DIRECTORY))
WEB_DIRECTORY = BUNDLE_DIRECTORY / "web"
DATABASE_PATH = Path(
    r"C:\26KG2365-X45C7-4CEF-G3FA-AWQ44R7YE325\W_A_E_C_D_a_t_a_b_a_s_e.cnt"
)
HOSTED_APP_URL = "https://nelsonict.com.ng/"
HOSTED_APP_ORIGINS = {
    "https://nelsonict.com.ng",
    "https://www.nelsonict.com.ng",
}
NO_REGISTRATION_MESSAGE = (
    "WAEC 2026 student data was not found on this PC. This means no students "
    "have been registered on this computer for the WAEC 2026 examination."
)
NO_ACCOUNTS_MESSAGE = (
    "No VeriForm staff account is configured for this Windows user. "
    "Run VeriFormCompanion.exe --add-user to create one."
)
PASSWORD_ITERATIONS = 310_000
SESSION_LIFETIME_SECONDS = 8 * 60 * 60
MAX_LOGIN_ATTEMPTS = 5
LOGIN_WINDOW_SECONDS = 60
MAX_REQUEST_BYTES = 4096

active_sessions = {}
session_lock = threading.Lock()
failed_login_times = collections.deque()
login_lock = threading.Lock()

mimetypes.add_type("application/manifest+json", ".webmanifest")


def user_store_path():
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        root = Path(local_app_data)
    else:
        root = Path.home() / "AppData" / "Local"
    return root / "VeriForm" / "users.json"


def load_local_users():
    path = user_store_path()
    try:
        users = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError("Could not read the local VeriForm staff accounts.") from exc

    if not isinstance(users, list) or any(
        not isinstance(user, dict)
        or not all(isinstance(user.get(key), str) for key in (
            "username", "salt", "password_hash",
        ))
        for user in users
    ):
        raise RuntimeError("The local VeriForm staff account file is invalid.")
    return users


def password_hash(password, salt):
    return hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        PASSWORD_ITERATIONS,
    )


def add_local_user(username, password):
    username = username.strip()
    if not username or len(username) > 64:
        raise ValueError("Username must be between 1 and 64 characters.")
    if len(password) < 12:
        raise ValueError("Password must be at least 12 characters.")

    users = load_local_users()
    if any(user["username"].casefold() == username.casefold() for user in users):
        raise ValueError("That username already exists on this PC.")

    salt = secrets.token_bytes(16)
    users.append({
        "username": username,
        "salt": salt.hex(),
        "password_hash": password_hash(password, salt).hex(),
    })
    path = user_store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_suffix(".tmp")
    try:
        temporary_path.write_text(
            json.dumps(users, indent=2),
            encoding="utf-8",
        )
        os.replace(temporary_path, path)
        if os.name != "nt":
            os.chmod(path, 0o600)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()
    return username


def verify_local_password(user, password):
    try:
        salt = bytes.fromhex(user["salt"])
        expected_hash = bytes.fromhex(user["password_hash"])
    except ValueError as exc:
        raise RuntimeError("The local VeriForm staff account file is invalid.") from exc
    return hmac.compare_digest(password_hash(password, salt), expected_hash)


def login_is_rate_limited():
    cutoff = time.monotonic() - LOGIN_WINDOW_SECONDS
    with login_lock:
        while failed_login_times and failed_login_times[0] <= cutoff:
            failed_login_times.popleft()
        return len(failed_login_times) >= MAX_LOGIN_ATTEMPTS


def record_failed_login():
    with login_lock:
        failed_login_times.append(time.monotonic())


def clear_failed_logins():
    with login_lock:
        failed_login_times.clear()


def create_session(username):
    token = secrets.token_urlsafe(32)
    expires_at = time.time() + SESSION_LIFETIME_SECONDS
    with session_lock:
        active_sessions[token] = (username, expires_at)
    return token


def authenticated_username(token):
    if not token:
        return None
    now = time.time()
    with session_lock:
        expired = [
            session_token
            for session_token, (_, expires_at) in active_sessions.items()
            if expires_at <= now
        ]
        for session_token in expired:
            del active_sessions[session_token]
        session = active_sessions.get(token)
    return session[0] if session else None


def connect_database(database_path):
    database_uri = database_path.resolve().as_uri() + "?mode=ro"
    connection = sqlite3.connect(database_uri, uri=True, timeout=5)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA query_only = ON")
    return connection


def fetch_centres(database_path):
    with closing(connect_database(database_path)) as connection:
        rows = connection.execute("""
            SELECT e.CentreCode, COALESCE(MAX(c.Centre), '') AS CentreName
            FROM Entries AS e
            LEFT JOIN Centres AS c ON c.CentreCode = e.CentreCode
            WHERE e.CentreCode IS NOT NULL
              AND TRIM(CAST(e.CentreCode AS TEXT)) <> ''
            GROUP BY e.CentreCode
            ORDER BY e.CentreCode COLLATE NOCASE
        """).fetchall()
    return [
        {"code": row["CentreCode"], "name": row["CentreName"]}
        for row in rows
    ]


def fetch_entries(database_path, centre_code, search_name=""):
    search_value = search_name.strip().casefold()
    if len(search_value) > 200:
        raise ValueError("Name search must be 200 characters or fewer.")

    with closing(connect_database(database_path)) as connection:
        rows = connection.execute("""
            SELECT e.CentreCode, e.CandID, e.CASSRefNo, e.NIN,
                   e.Surname, e.FirstName, e.OtherName, e.DateOfBirth,
                   e.Sex, e.Disability, e.UseBraille, e.GSMNo,
                   COALESCE(length(e.Image), 0) AS ImageSize
            FROM Entries AS e
            WHERE e.CentreCode = ?
            ORDER BY e.Surname COLLATE NOCASE, e.FirstName COLLATE NOCASE,
                     e.OtherName COLLATE NOCASE, e.CandID
        """, (centre_code,)).fetchall()

    records = []
    for row in rows:
        name_parts = [
            str(value).strip()
            for value in (row["Surname"], row["FirstName"], row["OtherName"])
            if value and str(value).strip()
        ]
        name = " ".join(name_parts)
        if search_value and not any(
            search_value in str(value or "").casefold()
            for value in (row["Surname"], row["FirstName"], row["OtherName"])
        ):
            continue

        passport_query = urlencode({
            "centre": row["CentreCode"],
            "candidate": row["CandID"],
        })
        sex_value = str(row["Sex"])
        records.append({
            "centre_code": row["CentreCode"],
            "candidate_id": row["CandID"],
            "cass_reference": row["CASSRefNo"],
            "nin": row["NIN"],
            "name": name,
            "date_of_birth": row["DateOfBirth"],
            "sex": {"1": "Male", "2": "Female"}.get(sex_value, sex_value),
            "disability": row["Disability"],
            "use_braille": bool(row["UseBraille"]),
            "phone": row["GSMNo"] or "",
            "image_size": row["ImageSize"],
            "passport_url": f"/api/passport?{passport_query}",
        })
    return records


def fetch_passport(database_path, centre_code, candidate_id):
    try:
        candidate_id = int(candidate_id)
    except ValueError as exc:
        raise ValueError("Candidate ID must be an integer.") from exc

    with closing(connect_database(database_path)) as connection:
        row = connection.execute("""
            SELECT Image
            FROM Entries
            WHERE CentreCode = ? AND CandID = ?
        """, (centre_code, candidate_id)).fetchone()
    if row is None or not row["Image"]:
        raise LookupError("Passport image not found.")
    return row["Image"]


def image_content_type(image_data):
    if image_data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if image_data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if image_data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if image_data.startswith(b"BM"):
        return "image/bmp"
    if image_data.startswith(b"RIFF") and image_data[8:12] == b"WEBP":
        return "image/webp"
    return "application/octet-stream"


def export_txt(records):
    output = io.StringIO(newline="")
    writer = csv.writer(output, delimiter="\t", lineterminator="\n")
    writer.writerow(("CentreNo", "Names", "DOB", "NIN", "Phone"))
    for record in records:
        writer.writerow((
            record["centre_code"],
            record["name"],
            record["date_of_birth"] or "",
            record["nin"] or "",
            record["phone"],
        ))
    return output.getvalue().encode("utf-8")


def export_pdf(records, centre_code, centre_name):
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
        from xml.sax.saxutils import escape
    except ImportError as exc:
        raise RuntimeError(
            "PDF export requires ReportLab. Install it with "
            "'python -m pip install reportlab'."
        ) from exc

    if not records:
        raise LookupError("No candidates match the selected CentreNo and name filter.")

    buffer = io.BytesIO()
    page_width, _ = landscape(A4)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "StudentListTitle",
        parent=styles["Title"],
        alignment=1,
        fontSize=15,
    )
    cell_style = ParagraphStyle(
        "StudentListCell",
        parent=styles["BodyText"],
        fontSize=7,
        leading=9,
    )
    header_style = ParagraphStyle(
        "StudentListHeader",
        parent=cell_style,
        textColor=colors.white,
    )
    headings = (
        "Candidate ID", "CASS Reference", "Name", "Date of Birth",
        "Sex", "NIN", "Phone",
    )
    table_data = [[Paragraph(escape(value), header_style) for value in headings]]
    for record in records:
        values = (
            record["candidate_id"],
            record["cass_reference"],
            record["name"],
            record["date_of_birth"],
            record["sex"],
            record["nin"],
            record["phone"],
        )
        table_data.append([
            Paragraph(escape(str(value or "")), cell_style)
            for value in values
        ])

    base_widths = [58, 105, 195, 86, 45, 115, 90]
    available_width = page_width - 24 * mm
    scale = available_width / sum(base_widths)
    table = Table(
        table_data,
        colWidths=[width * scale for width in base_widths],
        repeatRows=1,
    )
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1d4ed8")),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cbd5e1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [
            colors.white, colors.HexColor("#eff6ff"),
        ]),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))

    title = f"Student List - CentreNo {centre_code}"
    if centre_name:
        title += f" - {centre_name}"
    document = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        rightMargin=12 * mm,
        leftMargin=12 * mm,
        topMargin=12 * mm,
        bottomMargin=12 * mm,
        title=title,
    )
    document.build([
        Paragraph(escape(title), title_style),
        Spacer(1, 5 * mm),
        table,
    ])
    return buffer.getvalue()


def safe_filename(value):
    return re.sub(r"[^A-Za-z0-9_-]+", "_", str(value)).strip("_") or "centre"


def make_handler(database_path):
    class VeriFormHandler(SimpleHTTPRequestHandler):
        server_version = "VeriFormLocal/1.0"
        sys_version = ""

        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(WEB_DIRECTORY), **kwargs)

        def local_request(self):
            host = self.headers.get("Host", "").split(":", 1)[0].strip("[]").lower()
            return self.client_address[0] in {"127.0.0.1", "::1"} and host in {
                "127.0.0.1",
                "localhost",
            }

        def allowed_origin(self, origin):
            if origin in HOSTED_APP_ORIGINS:
                return origin
            if not origin:
                return None
            try:
                parsed = urlsplit(origin)
                port = parsed.port
            except ValueError:
                return None
            if (
                parsed.scheme == "http"
                and parsed.hostname in {"127.0.0.1", "localhost"}
                and port == self.server.server_port
            ):
                return origin
            return None

        def end_headers(self):
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; img-src 'self' blob: data:; style-src 'self'; "
                "script-src 'self'; connect-src 'self'; manifest-src 'self'; "
                "object-src 'none'; base-uri 'self'; frame-ancestors 'none'",
            )
            origin = self.allowed_origin(self.headers.get("Origin"))
            if origin:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Access-Control-Expose-Headers", "Content-Disposition")
                self.send_header("Vary", "Origin")
                if self.headers.get("Access-Control-Request-Private-Network") == "true":
                    self.send_header("Access-Control-Allow-Private-Network", "true")
            super().end_headers()

        def log_message(self, format_string, *args):
            request_path = urlsplit(self.path).path
            print(
                f"{self.address_string()} {request_path} "
                f"{format_string % args}",
                file=sys.stderr,
            )

        def send_json(self, status_code, payload):
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status_code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def send_download(self, content, content_type, filename):
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header(
                "Content-Disposition", f'attachment; filename="{filename}"'
            )
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def query_value(self, query, name):
            return parse_qs(query, keep_blank_values=True).get(name, [""])[0]

        def require_session(self):
            scheme, separator, token = self.headers.get("Authorization", "").partition(" ")
            username = (
                authenticated_username(token.strip())
                if separator and scheme.casefold() == "bearer"
                else None
            )
            if not username:
                self.send_json(401, {"error": "Sign in with a local VeriForm staff account."})
                return False
            return True

        def read_json_body(self):
            content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip()
            if content_type.casefold() != "application/json":
                self.send_json(415, {"error": "Content-Type must be application/json."})
                return None
            try:
                content_length = int(self.headers.get("Content-Length", ""))
            except ValueError:
                self.send_json(400, {"error": "A valid Content-Length is required."})
                return None
            if not 1 <= content_length <= MAX_REQUEST_BYTES:
                self.send_json(413, {"error": "Request body is empty or too large."})
                return None
            try:
                payload = json.loads(self.rfile.read(content_length))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self.send_json(400, {"error": "Request body must be valid JSON."})
                return None
            if not isinstance(payload, dict):
                self.send_json(400, {"error": "Request body must be a JSON object."})
                return None
            return payload

        def do_OPTIONS(self):
            if not self.local_request():
                self.send_error(403, "VeriForm is available only on this computer.")
                return
            origin = self.allowed_origin(self.headers.get("Origin"))
            if not origin:
                self.send_error(403, "Website origin is not allowed.")
                return
            self.send_response(204)
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
            self.send_header("Access-Control-Max-Age", "600")
            self.end_headers()

        def do_POST(self):
            if not self.local_request():
                self.send_error(403, "VeriForm is available only on this computer.")
                return
            if not self.allowed_origin(self.headers.get("Origin")):
                self.send_json(403, {"error": "Website origin is not allowed."})
                return

            try:
                request = urlsplit(self.path)
                if request.path == "/api/login":
                    self.serve_login()
                elif request.path == "/api/logout":
                    if self.require_session():
                        _, _, token = self.headers["Authorization"].partition(" ")
                        with session_lock:
                            active_sessions.pop(token.strip(), None)
                        self.send_json(200, {"logged_out": True})
                else:
                    self.send_json(404, {"error": "API route not found."})
            except RuntimeError as exc:
                self.send_json(500, {"error": str(exc)})
            except OSError as exc:
                self.send_json(500, {"error": f"Request failed: {exc}"})

        def serve_login(self):
            if not database_path.is_file():
                self.send_json(404, {"error": NO_REGISTRATION_MESSAGE})
                return
            users = load_local_users()
            if not users:
                self.send_json(503, {"error": NO_ACCOUNTS_MESSAGE})
                return
            if login_is_rate_limited():
                self.send_json(429, {"error": "Too many sign-in attempts. Try again in one minute."})
                return

            payload = self.read_json_body()
            if payload is None:
                return
            username = payload.get("username")
            password = payload.get("password")
            if (
                not isinstance(username, str)
                or not isinstance(password, str)
                or not 1 <= len(username) <= 64
                or not 1 <= len(password) <= 256
            ):
                self.send_json(400, {"error": "Enter a valid username and password."})
                return

            user = next(
                (
                    candidate for candidate in users
                    if candidate["username"].casefold() == username.strip().casefold()
                ),
                None,
            )
            if not user or not verify_local_password(user, password):
                record_failed_login()
                self.send_json(401, {"error": "Username or password is incorrect."})
                return

            clear_failed_logins()
            self.send_json(200, {
                "access_token": create_session(user["username"]),
                "username": user["username"],
                "expires_in": SESSION_LIFETIME_SECONDS,
            })

        def do_GET(self):
            if not self.local_request():
                self.send_error(403, "VeriForm is available only on this computer.")
                return

            request = urlsplit(self.path)
            origin = self.headers.get("Origin")
            if request.path.startswith("/api/") and origin and not self.allowed_origin(origin):
                self.send_json(403, {"error": "Website origin is not allowed."})
                return
            if request.path.startswith("/api/") and not database_path.is_file():
                self.send_json(404, {"error": NO_REGISTRATION_MESSAGE})
                return

            try:
                if request.path.startswith("/api/") and not self.require_session():
                    return
                if request.path == "/api/centres":
                    self.send_json(200, {"centres": fetch_centres(database_path)})
                elif request.path == "/api/entries":
                    self.serve_entries(request.query)
                elif request.path == "/api/passport":
                    self.serve_passport(request.query)
                elif request.path == "/api/export/txt":
                    self.serve_txt_export(request.query)
                elif request.path == "/api/export/pdf":
                    self.serve_pdf_export(request.query)
                elif request.path.startswith("/api/"):
                    self.send_json(404, {"error": "API route not found."})
                else:
                    super().do_GET()
            except ValueError as exc:
                self.send_json(400, {"error": str(exc)})
            except LookupError as exc:
                self.send_json(404, {"error": str(exc)})
            except sqlite3.Error as exc:
                self.send_json(500, {"error": f"Database request failed: {exc}"})
            except OSError as exc:
                self.send_json(500, {"error": f"Request failed: {exc}"})
            except RuntimeError as exc:
                self.send_json(500, {"error": str(exc)})

        def selected_centre_and_search(self, query):
            centre_code = self.query_value(query, "centre").strip()
            if not centre_code:
                raise ValueError("Select a CentreNo first.")
            search_name = self.query_value(query, "q")
            return centre_code, search_name

        def serve_entries(self, query):
            centre_code, search_name = self.selected_centre_and_search(query)
            records = fetch_entries(database_path, centre_code, search_name)
            self.send_json(200, {
                "centre_code": centre_code,
                "search_name": search_name,
                "records": records,
            })

        def serve_passport(self, query):
            parameters = parse_qs(query, keep_blank_values=True)
            centre_code = parameters.get("centre", [""])[0].strip()
            candidate_id = parameters.get("candidate", [""])[0]
            if not centre_code or not candidate_id:
                raise ValueError("CentreNo and Candidate ID are required.")
            image_data = fetch_passport(database_path, centre_code, candidate_id)
            self.send_response(200)
            self.send_header("Content-Type", image_content_type(image_data))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(image_data)))
            self.end_headers()
            self.wfile.write(image_data)

        def serve_txt_export(self, query):
            centre_code, search_name = self.selected_centre_and_search(query)
            records = fetch_entries(database_path, centre_code, search_name)
            if not records:
                raise LookupError("No candidates match the selected CentreNo and name filter.")
            filename = f"Students_{safe_filename(centre_code)}.txt"
            self.send_download(
                export_txt(records),
                "text/plain; charset=utf-8",
                filename,
            )

        def serve_pdf_export(self, query):
            centre_code, search_name = self.selected_centre_and_search(query)
            records = fetch_entries(database_path, centre_code, search_name)
            with closing(connect_database(database_path)) as connection:
                centre = connection.execute(
                    "SELECT Centre FROM Centres WHERE CentreCode = ?",
                    (centre_code,),
                ).fetchone()
            centre_name = centre["Centre"] if centre else ""
            try:
                content = export_pdf(records, centre_code, centre_name)
            except RuntimeError as exc:
                self.send_json(503, {"error": str(exc)})
                return
            filename = f"Students_{safe_filename(centre_code)}.pdf"
            self.send_download(content, "application/pdf", filename)

    return VeriFormHandler


def parse_port(value):
    try:
        port = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Port must be an integer.") from exc
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("Port must be between 1 and 65535.")
    return port


def prompt_add_user():
    username = input("Staff username: ").strip()
    password = getpass.getpass("Password (at least 12 characters): ")
    confirmation = getpass.getpass("Confirm password: ")
    if password != confirmation:
        raise ValueError("Passwords do not match.")
    return add_local_user(username, password)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Run the local VeriForm companion for the hosted browser app."
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=DATABASE_PATH,
        help="SQLite database path (defaults to the fixed Windows database location).",
    )
    parser.add_argument("--port", type=parse_port, default=8765)
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Start the local server without opening a browser tab.",
    )
    parser.add_argument(
        "--add-user",
        action="store_true",
        help="Add a local staff login for this Windows user.",
    )
    args = parser.parse_args(argv)

    if args.add_user:
        try:
            username = prompt_add_user()
        except (EOFError, OSError, RuntimeError, ValueError) as exc:
            parser.error(str(exc))
        except KeyboardInterrupt:
            print("\nStaff account creation cancelled.", file=sys.stderr)
            return 1
        print(f"Staff account '{username}' created for this Windows user.")
        return 0

    if not WEB_DIRECTORY.is_dir():
        parser.error(f"Web assets folder not found: {WEB_DIRECTORY}")

    try:
        if not load_local_users():
            print(NO_ACCOUNTS_MESSAGE, file=sys.stderr)
    except RuntimeError as exc:
        parser.error(str(exc))

    if args.db.is_file():
        try:
            with closing(connect_database(args.db)) as connection:
                connection.execute("SELECT CentreCode FROM Entries LIMIT 0")
        except sqlite3.Error as exc:
            parser.error(f"Could not open Entries database: {exc}")
    else:
        print(NO_REGISTRATION_MESSAGE, file=sys.stderr)

    server = ThreadingHTTPServer(
        ("127.0.0.1", args.port),
        make_handler(args.db.resolve()),
    )
    server.daemon_threads = True
    address = f"http://127.0.0.1:{server.server_port}/"
    print(f"VeriForm local companion is listening on {address}")
    print(f"Open {HOSTED_APP_URL} to access the hosted browser app.")
    print("The companion is available only on this computer. Press Ctrl+C to stop.")
    if not args.no_browser:
        threading.Timer(0.7, webbrowser.open, args=(HOSTED_APP_URL,)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping VeriForm browser app.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
