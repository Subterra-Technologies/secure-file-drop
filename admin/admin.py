#!/usr/bin/env python3
"""Subterra Admin — lightweight admin dashboard for the file upload system."""

import hmac
import json
import os
import re
import shutil
import sys
import time
from datetime import datetime, timezone, timedelta
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse

TOKEN_DIR = Path(os.environ.get("TOKEN_DIR", "./tokens"))
UPLOAD_DIR = Path(os.environ.get("UPLOAD_DIR", "./uploads"))
HTML_FILE = Path(__file__).parent / "index.html"
UPLOAD_DOMAIN = os.environ.get("UPLOAD_DOMAIN", "upload.example.com")
UPLOAD_URL = f"https://{UPLOAD_DOMAIN}"
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")

TOKEN_RE = re.compile(r"^[a-f0-9]{48}$")
FILENAME_RE = re.compile(r"^[a-zA-Z0-9._-]+$")
MAX_BODY = 64 * 1024  # 64 KB

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


def utcnow():
    return datetime.now(timezone.utc)


def parse_iso(s):
    s = s.rstrip("Z") + "+00:00"
    return datetime.fromisoformat(s)


def format_iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def read_json(path):
    with open(path, "r") as f:
        return json.load(f)


def write_json(path, data):
    with open(path, "w") as f:
        json.dump(data, f, indent=2)
        f.write("\n")


# --- API handlers ---


def list_tokens():
    TOKEN_DIR.mkdir(parents=True, exist_ok=True)
    tokens = []
    now = utcnow()
    for p in sorted(TOKEN_DIR.glob("*.json")):
        tid = p.stem
        if not TOKEN_RE.match(tid):
            continue
        try:
            data = read_json(p)
        except (json.JSONDecodeError, OSError):
            continue
        expires = parse_iso(data.get("valid_until", "2000-01-01T00:00:00Z"))
        tokens.append({
            "id": tid,
            "label": data.get("label", ""),
            "created": data.get("created", ""),
            "valid_until": data.get("valid_until", ""),
            "max_size": data.get("max_size", 0),
            "expired": now > expires,
            "url": f"{UPLOAD_URL}/?token={tid}",
        })
    return tokens


def create_token(label, hours, max_gb):
    TOKEN_DIR.mkdir(parents=True, exist_ok=True)
    tid = os.urandom(24).hex()
    now = utcnow()
    valid_until = now + timedelta(hours=hours)
    max_size = int(max_gb * 1024 * 1024 * 1024)
    data = {
        "created": format_iso(now),
        "valid_until": format_iso(valid_until),
        "max_size": max_size,
        "label": label,
    }
    write_json(TOKEN_DIR / f"{tid}.json", data)
    return {
        "id": tid,
        "label": label,
        "created": format_iso(now),
        "valid_until": format_iso(valid_until),
        "max_size": max_size,
        "expired": False,
        "url": f"{UPLOAD_URL}/?token={tid}",
    }


def delete_token(tid):
    if not TOKEN_RE.match(tid):
        return False
    p = TOKEN_DIR / f"{tid}.json"
    try:
        p.unlink()
        return True
    except FileNotFoundError:
        return False


def list_uploads():
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    uploads = []
    seen_info = set()

    for info_path in sorted(UPLOAD_DIR.glob("*.info")):
        # Skip symlinks to prevent symlink attacks
        if info_path.is_symlink():
            continue
        seen_info.add(info_path.name)
        # The data file is the info file minus the .info suffix
        data_name = info_path.name[:-5]  # strip ".info"
        data_path = UPLOAD_DIR / data_name

        # Skip if data file is a symlink
        if data_path.is_symlink():
            continue

        try:
            meta = read_json(info_path)
        except (json.JSONDecodeError, OSError):
            continue

        tus_id = meta.get("ID", "")
        metadata = meta.get("MetaData", {})
        original_name = metadata.get("filename", data_name)
        file_type = metadata.get("filetype", metadata.get("type", ""))
        total_size = meta.get("Size", 0)

        # Determine status: if the data file's name matches a hex TUS ID,
        # the upload is still in progress (not yet renamed by post-finish hook)
        is_hex_name = bool(re.match(r"^[a-f0-9]{32}$", data_name))

        if is_hex_name:
            # In-progress upload — actual size is current file size
            if data_path.exists():
                current_size = data_path.stat().st_size
                progress = (current_size / total_size * 100) if total_size > 0 else 0
                status = "uploading"
            else:
                current_size = 0
                progress = 0
                status = "uploading"
        else:
            # Completed upload (renamed by post-finish hook)
            current_size = data_path.stat().st_size if data_path.exists() else total_size
            progress = 100
            status = "complete"

        # Modification time of the data file (or info file as fallback)
        if data_path.exists():
            mtime = data_path.stat().st_mtime
        else:
            mtime = info_path.stat().st_mtime
        date = datetime.fromtimestamp(mtime, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

        uploads.append({
            "filename": data_name,
            "original_name": original_name,
            "size": current_size,
            "total_size": total_size,
            "type": file_type,
            "status": status,
            "progress": round(progress, 1),
            "date": date,
        })

    return uploads


def delete_upload(filename):
    if not FILENAME_RE.match(filename):
        return False
    data_path = UPLOAD_DIR / filename
    info_path = UPLOAD_DIR / f"{filename}.info"
    lock_path = UPLOAD_DIR / f"{filename}.lock"
    deleted = False
    for p in (data_path, info_path, lock_path):
        try:
            # Refuse to follow symlinks
            if p.is_symlink():
                continue
            p.unlink()
            deleted = True
        except FileNotFoundError:
            pass
    return deleted


def disk_usage():
    usage = shutil.disk_usage(str(UPLOAD_DIR))
    return {
        "total": usage.total,
        "used": usage.used,
        "free": usage.free,
        "percent": round(usage.used / usage.total * 100, 1) if usage.total > 0 else 0,
    }


# --- HTTP server ---


class AdminHandler(BaseHTTPRequestHandler):
    server_version = "Subterra"
    sys_version = ""

    def log_message(self, format, *args):
        # Quieter logging — just method + path + status
        pass

    def check_auth(self):
        if not ADMIN_PASSWORD:
            return True
        auth = self.headers.get("Authorization", "")
        expected = f"Bearer {ADMIN_PASSWORD}"
        if hmac.compare_digest(auth, expected):
            return True
        self.send_response(401)
        self.send_header("Content-Type", "application/json")
        self.send_header("WWW-Authenticate", "Bearer")
        for k, v in SECURITY_HEADERS.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(json.dumps({"error": "Unauthorized"}).encode())
        return False

    def send_json(self, data, status=200):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        for k, v in SECURITY_HEADERS.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def send_error_json(self, status, message):
        self.send_json({"error": message}, status)

    def read_body(self):
        length = int(self.headers.get("Content-Length", 0))
        if length > MAX_BODY:
            raise ValueError("Body too large")
        return self.rfile.read(length) if length > 0 else b""

    def parse_path(self):
        return urlparse(self.path).path

    def do_GET(self):
        if not self.check_auth():
            return
        path = self.parse_path()

        if path == "/" or path == "/index.html":
            try:
                html = HTML_FILE.read_bytes()
            except FileNotFoundError:
                self.send_error_json(500, "index.html not found")
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            for k, v in SECURITY_HEADERS.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(html)

        elif path == "/api/tokens":
            self.send_json(list_tokens())

        elif path == "/api/uploads":
            self.send_json(list_uploads())

        elif path == "/api/disk":
            self.send_json(disk_usage())

        else:
            self.send_error_json(404, "Not found")

    def do_POST(self):
        if not self.check_auth():
            return
        path = self.parse_path()

        if path == "/api/tokens":
            try:
                body = json.loads(self.read_body())
            except ValueError:
                self.send_error_json(400, "Invalid or oversized request body")
                return
            except json.JSONDecodeError:
                self.send_error_json(400, "Invalid JSON")
                return
            label = str(body.get("label", "upload")).strip()[:100]
            hours = body.get("hours", 24)
            max_gb = body.get("max_gb", 15)
            try:
                hours = max(1, min(8760, float(hours)))  # 1h to 1 year
                max_gb = max(0.1, min(100, float(max_gb)))
            except (TypeError, ValueError):
                self.send_error_json(400, "Invalid hours or max_gb")
                return
            token = create_token(label, hours, max_gb)
            self.send_json(token, 201)

        else:
            self.send_error_json(404, "Not found")

    def do_DELETE(self):
        if not self.check_auth():
            return
        path = self.parse_path()

        if path.startswith("/api/tokens/"):
            tid = path[len("/api/tokens/"):]
            if not TOKEN_RE.match(tid):
                self.send_error_json(400, "Invalid token ID")
                return
            if delete_token(tid):
                self.send_json({"deleted": True})
            else:
                self.send_error_json(404, "Token not found")

        elif path.startswith("/api/uploads/"):
            filename = path[len("/api/uploads/"):]
            if not FILENAME_RE.match(filename):
                self.send_error_json(400, "Invalid filename")
                return
            if delete_upload(filename):
                self.send_json({"deleted": True})
            else:
                self.send_error_json(404, "File not found")

        else:
            self.send_error_json(404, "Not found")


def preflight_checks():
    for label, d in [("TOKEN_DIR", TOKEN_DIR), ("UPLOAD_DIR", UPLOAD_DIR)]:
        d.mkdir(parents=True, exist_ok=True)
        test_file = d / ".write_test"
        try:
            test_file.write_text("ok")
            test_file.unlink()
        except OSError as e:
            print(f"Error: {label} ({d}) is not writable: {e}", file=sys.stderr)
            sys.exit(1)


def main():
    preflight_checks()
    host = os.environ.get("ADMIN_HOST", "127.0.0.1")
    port = int(os.environ.get("ADMIN_PORT", "9090"))
    if not ADMIN_PASSWORD:
        print("WARNING: ADMIN_PASSWORD not set — admin dashboard has no authentication!", file=sys.stderr)
    server = HTTPServer((host, port), AdminHandler)
    print(f"Subterra Admin running on http://{host}:{port}")
    print(f"  Tokens dir: {TOKEN_DIR}")
    print(f"  Uploads dir: {UPLOAD_DIR}")
    print("  Press Ctrl+C to stop")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
        server.server_close()


if __name__ == "__main__":
    main()
