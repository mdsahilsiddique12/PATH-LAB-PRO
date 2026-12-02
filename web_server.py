import json
import mimetypes
import os
import threading
import time
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

os.environ.setdefault("PLP_WEB_MODE", "1")

from app.db import init_db  # noqa: E402
from app.utils import (  # noqa: E402
    PDF_DIR,
    STATE_DIR,
    ensure_dirs,
    get_archive_dir,
    get_backup_dir,
    get_pdf_dir,
    load_settings,
)
from app.webapp import Api, ensure_templates  # noqa: E402

UI_DIR = (Path(__file__).resolve().parent / "app" / "ui").resolve()

ALLOWED_RPC_METHODS = {
    "activate_license",
    "admin_create_user",
    "admin_list_users",
    "admin_regenerate_recovery_key",
    "admin_reset_password",
    "admin_toggle_user_active",
    "admin_update_user_role",
    "admin_update_username",
    "auth_bootstrap_if_needed",
    "backup_now",
    "cancel_whatsapp_send",
    "change_admin_recovery_secret",
    "change_password",
    "check_updates_now",
    "choose_db_file",
    "choose_docx_colored_template_file",
    "choose_docx_template_file",
    "choose_drive_credentials",
    "choose_folder",
    "choose_recovery_key_file",
    "complete_onboarding",
    "connect_google_drive",
    "delete_custom_test",
    "disable_test_pack",
    "download_update_now",
    "export_revenue_csv",
    "export_revenue_excel",
    "generate_report",
    "get_abnormal_preview",
    "get_analytics",
    "get_current_user",
    "get_custom_tests",
    "get_dispatch_center_status",
    "get_drive_status",
    "get_license_status",
    "get_login_options",
    "get_onboarding_status",
    "get_printers",
    "get_recent",
    "get_recent_reports",
    "get_recent_reports_page",
    "get_report_preview",
    "get_report_preview_status",
    "get_revenue",
    "get_revenue_intelligence",
    "get_settings",
    "get_test_defs",
    "get_test_master",
    "get_test_master_profile",
    "get_test_master_profiles",
    "get_test_master_setup",
    "get_test_packs",
    "get_update_status",
    "get_version_catalog",
    "get_whatsapp_status",
    "list_backups",
    "login",
    "logout",
    "open_report",
    "open_report_path",
    "open_report_variant",
    "open_reports_folder",
    "print_report",
    "print_report_path",
    "recover_admin_access",
    "recover_admin_with_key",
    "recover_user_with_key",
    "renew_license_online",
    "resend_whatsapp_send",
    "restore_backup",
    "retry_drive_queue",
    "retry_whatsapp_send",
    "run_setup_wizard_again",
    "save_custom_test",
    "save_email_setup",
    "save_onboarding_clinic",
    "save_settings",
    "save_test_master",
    "save_test_master_profile",
    "save_test_master_setup",
    "save_test_pack",
    "save_update_settings",
    "save_whatsapp_setup",
    "scan_custom_test_template",
    "send_report_path_to_email",
    "send_report_path_to_whatsapp",
    "setup_first_admin",
    "suspend_license_online",
    "sync_device_on_start",
    "sync_reports_from_drive_now",
    "test_printer",
    "upload_current_report_to_drive",
    "upload_report_path_to_drive",
    "validate_license_online",
}


class SessionRegistry:
    def __init__(self, ttl_seconds=24 * 60 * 60):
        self._lock = threading.Lock()
        self._sessions = {}
        self._ttl = ttl_seconds
        self._direct_api = None

    def _prune(self):
        now = time.time()
        expired = [k for k, v in self._sessions.items() if (now - v["last_seen"]) > self._ttl]
        for k in expired:
            self._sessions.pop(k, None)

    def get_api(self, token):
        tok = str(token or "").strip()
        with self._lock:
            self._prune()
            if tok and tok in self._sessions:
                entry = self._sessions[tok]
                entry["last_seen"] = time.time()
                return entry["api"], True
            settings = load_settings()
            if not settings.get("auth_enabled", True):
                if self._direct_api is None:
                    self._direct_api = Api(web_mode=True)
                return self._direct_api, True
        return Api(web_mode=True), False

    def register(self, token, api_obj):
        tok = str(token or "").strip()
        if not tok:
            return
        with self._lock:
            self._prune()
            self._sessions[tok] = {"api": api_obj, "last_seen": time.time()}

    def remove(self, token):
        tok = str(token or "").strip()
        if not tok:
            return
        with self._lock:
            self._sessions.pop(tok, None)


SESSIONS = SessionRegistry()


def _is_allowed_download_path(target: Path) -> bool:
    try:
        resolved = target.resolve()
    except Exception:
        return False
    allowed_roots = [
        Path(get_pdf_dir()),
        Path(PDF_DIR),
        Path(get_archive_dir()),
        Path(get_backup_dir()),
        Path(STATE_DIR),
    ]
    for root in allowed_roots:
        try:
            r_resolved = root.resolve()
            if resolved == r_resolved or resolved.is_relative_to(r_resolved):
                return True
        except Exception:
            continue
    return False


class PathLabWebHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format, *args):
        print(f"[WEB] {self.address_string()} - {format % args}")

    def _extract_token(self):
        hdr = (self.headers.get("X-PLP-Token") or "").strip()
        if hdr:
            return hdr
        auth_hdr = (self.headers.get("Authorization") or "").strip()
        if auth_hdr.lower().startswith("bearer "):
            return auth_hdr[7:].strip()
        cookie_hdr = self.headers.get("Cookie")
        if cookie_hdr:
            c = cookies.SimpleCookie()
            try:
                c.load(cookie_hdr)
                if "plp_session" in c:
                    return (c["plp_session"].value or "").strip()
            except Exception:
                pass
        return ""

    def _send_cors_headers(self):
        origin = self.headers.get("Origin") or "*"
        self.send_header("Access-Control-Allow-Origin", origin)
        self.send_header("Access-Control-Allow-Credentials", "true")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-PLP-Token")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

    def do_OPTIONS(self):
        self.send_response(204)
        self._send_cors_headers()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _send_json(self, status_code, payload, extra_headers=None):
        body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self._send_cors_headers()
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, file_path: Path, download_name="", inline=False):
        if not file_path.exists() or not file_path.is_file():
            self._send_json(404, {"ok": False, "message": "File not found."})
            return
        data = file_path.read_bytes()
        ctype, _ = mimetypes.guess_type(str(file_path))
        if not ctype:
            if file_path.suffix.lower() == ".docx":
                ctype = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            elif file_path.suffix.lower() == ".pdf":
                ctype = "application/pdf"
            else:
                ctype = "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        if download_name:
            disp = "inline" if inline else "attachment"
            safe_name = download_name.replace('"', "")
            self.send_header("Content-Disposition", f'{disp}; filename="{safe_name}"')
        elif file_path.suffix.lower() in {".html", ".js", ".css"}:
            self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urlparse(self.path)
        req_path = unquote(parsed.path or "/")

        if req_path == "/healthz":
            self._send_json(200, {"ok": True, "mode": "web"})
            return

        if req_path == "/api/download":
            token = self._extract_token()
            api_obj, _ = SESSIONS.get_api(token)
            auth = api_obj._auth_required("viewer")
            if not auth.get("ok"):
                self._send_json(401, auth)
                return
            qs = parse_qs(parsed.query or "")
            raw_file = (qs.get("path") or [""])[0]
            inline = ((qs.get("inline") or ["0"])[0] == "1")
            if not raw_file:
                self._send_json(400, {"ok": False, "message": "Missing path parameter."})
                return
            target = Path(raw_file)
            if not _is_allowed_download_path(target):
                self._send_json(403, {"ok": False, "message": "Access denied for requested file path."})
                return
            self._send_file(target.resolve(), download_name=target.name, inline=inline)
            return

        if req_path in {"", "/", "/index.html"}:
            target = UI_DIR / "index.html"
            if target.exists():
                html = target.read_text(encoding="utf-8")
                boot_tag = '<script>window.__PLP_WEB_SERVER__=true;</script>'
                if "</head>" in html:
                    html = html.replace("</head>", f"  {boot_tag}\n</head>", 1)
                else:
                    html = boot_tag + html
                data = html.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                self.wfile.write(data)
                return
        else:
            rel = req_path.lstrip("/")
            target = (UI_DIR / rel).resolve()
            if not target.is_relative_to(UI_DIR):
                self._send_json(403, {"ok": False, "message": "Forbidden"})
                return
        self._send_file(target)

    def do_POST(self):
        parsed = urlparse(self.path)
        req_path = unquote(parsed.path or "")
        if not req_path.startswith("/api/rpc/"):
            self._send_json(404, {"ok": False, "message": "Unknown endpoint."})
            return

        method_name = req_path[len("/api/rpc/"):].strip("/")
        if method_name not in ALLOWED_RPC_METHODS:
            self._send_json(404, {"ok": False, "message": f"Method '{method_name}' is not available."})
            return

        try:
            content_len = int(self.headers.get("Content-Length") or "0")
        except Exception:
            content_len = 0
        if content_len > 25 * 1024 * 1024:
            self._send_json(413, {"ok": False, "message": "Payload too large."})
            return

        raw_body = self.rfile.read(content_len) if content_len > 0 else b"{}"
        try:
            body = json.loads(raw_body.decode("utf-8") or "{}")
        except Exception:
            self._send_json(400, {"ok": False, "message": "Invalid JSON body."})
            return

        args = body.get("args", [])
        if not isinstance(args, list):
            args = [args]

        token = self._extract_token()
        api_obj, _ = SESSIONS.get_api(token)

        fn = getattr(api_obj, method_name, None)
        if not callable(fn):
            self._send_json(404, {"ok": False, "message": f"Method '{method_name}' not found."})
            return

        try:
            result = fn(*args)
        except TypeError as exc:
            self._send_json(400, {"ok": False, "message": f"Invalid arguments for {method_name}: {exc}"})
            return
        except Exception as exc:
            self._send_json(500, {"ok": False, "message": str(exc)})
            return

        extra_headers = {}
        if method_name == "login" and isinstance(result, dict) and result.get("ok") and result.get("token"):
            new_tok = str(result["token"])
            SESSIONS.register(new_tok, api_obj)
            extra_headers["Set-Cookie"] = f"plp_session={new_tok}; Path=/; HttpOnly; SameSite=Lax"
        elif method_name == "logout":
            SESSIONS.remove(token)
            extra_headers["Set-Cookie"] = "plp_session=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax"

        self._send_json(200, result if result is not None else {"ok": True}, extra_headers=extra_headers)


def run_server(host=None, port=None):
    ensure_dirs()
    init_db()
    ensure_templates()
    bind_host = host or os.environ.get("HOST") or "0.0.0.0"
    bind_port = int(port or os.environ.get("PORT") or 8080)
    server = ThreadingHTTPServer((bind_host, bind_port), PathLabWebHandler)
    print(f"Path Lab Pro Web Server running at http://{bind_host}:{bind_port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    run_server()
