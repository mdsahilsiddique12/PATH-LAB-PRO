import base64
import datetime
import io
import json
import os
import socket
import threading
from pathlib import Path

from ..utils import STATE_DIR

SCOPES = ["https://www.googleapis.com/auth/drive.file"]
ROOT_FOLDER_NAME = "Path Lab Pro Reports"

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = PROJECT_ROOT / "config"
CREDENTIALS_DIR = PROJECT_ROOT / "credentials"
TOKENS_DIR = PROJECT_ROOT / "tokens"
LOGS_DIR = PROJECT_ROOT / "logs"
LICENSE_FILE = CONFIG_DIR / "license.json"

# Runtime-safe fallback locations
RUNTIME_CONFIG_DIR = STATE_DIR / "config"
RUNTIME_TOKENS_DIR = STATE_DIR / "tokens"
RUNTIME_LICENSE_FILE = RUNTIME_CONFIG_DIR / "license.json"
QUEUE_FILE = STATE_DIR / "drive_queue.json"


def _ensure_dirs():
    for p in [CONFIG_DIR, CREDENTIALS_DIR, TOKENS_DIR, LOGS_DIR, RUNTIME_CONFIG_DIR, RUNTIME_TOKENS_DIR]:
        p.mkdir(parents=True, exist_ok=True)
    QUEUE_FILE.parent.mkdir(parents=True, exist_ok=True)


def _env_json_dict(var_name):
    raw = str(os.environ.get(var_name) or "").strip()
    if not raw:
        return None
    for candidate in (raw,):
        try:
            data = json.loads(candidate)
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    try:
        decoded = base64.b64decode(raw).decode("utf-8")
        data = json.loads(decoded)
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return None


def _license_path():
    _ensure_dirs()
    if LICENSE_FILE.exists():
        return LICENSE_FILE
    return RUNTIME_LICENSE_FILE


def save_license_cache(plan, expiry, features=None):
    path = _license_path()
    payload = {
        "plan": str(plan or "").upper(),
        "expiry": str(expiry or ""),
        "features": features or {},
        "updated_at": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    try:
        LICENSE_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    except Exception:
        pass
    try:
        RUNTIME_LICENSE_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    except Exception:
        pass


def load_license_cache():
    path = _license_path()
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def is_drive_enabled(license_obj=None):
    if isinstance(license_obj, dict):
        features = license_obj.get("features") or {}
        if isinstance(features, dict) and "drive_enabled" in features:
            return bool(features.get("drive_enabled"))
        plan = str(license_obj.get("plan") or "").lower()
        if plan in {"professional", "enterprise", "pro", "premium"}:
            return True
    cached = load_license_cache()
    plan = str(cached.get("plan") or "").upper()
    return plan in {"PRO", "PROFESSIONAL", "PREMIUM", "ENTERPRISE"}


def _token_path():
    _ensure_dirs()
    p1 = TOKENS_DIR / "token.json"
    if p1.exists():
        return p1
    return RUNTIME_TOKENS_DIR / "token.json"


def _credentials_path():
    _ensure_dirs()
    p1 = CREDENTIALS_DIR / "credentials.json"
    if p1.exists():
        return p1
    return RUNTIME_CONFIG_DIR / "credentials.json"


def has_credentials():
    return (
        _credentials_path().exists()
        or _env_json_dict("GOOGLE_DRIVE_CREDENTIALS_JSON") is not None
        or _env_json_dict("GOOGLE_DRIVE_SERVICE_ACCOUNT_JSON") is not None
    )


def has_token():
    return (
        _token_path().exists()
        or _env_json_dict("GOOGLE_DRIVE_TOKEN_JSON") is not None
        or _env_json_dict("GOOGLE_DRIVE_SERVICE_ACCOUNT_JSON") is not None
    )


def _clear_token_file():
    try:
        p = _token_path()
        if p.exists():
            p.unlink()
    except Exception:
        pass


def load_queue():
    _ensure_dirs()
    if not QUEUE_FILE.exists():
        return []
    try:
        data = json.loads(QUEUE_FILE.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return [str(x) for x in data if str(x)]
    except Exception:
        pass
    return []


def save_queue(items):
    _ensure_dirs()
    QUEUE_FILE.write_text(json.dumps(items, indent=2), encoding="utf-8")


def enqueue_report(file_path):
    p = str(file_path or "").strip()
    if not p:
        return
    items = load_queue()
    if p not in items:
        items.append(p)
        save_queue(items)


def dequeue_report(file_path):
    p = str(file_path or "").strip()
    if not p:
        return
    items = [x for x in load_queue() if x != p]
    save_queue(items)


def queued_count():
    return len(load_queue())


def is_online(timeout_sec=2.5):
    try:
        sock = socket.create_connection(("8.8.8.8", 53), timeout=timeout_sec)
        sock.close()
        return True
    except Exception:
        return False


def authenticate_drive(allow_interactive=None):
    try:
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
        from google.auth.transport.requests import Request
    except Exception as exc:
        raise RuntimeError(
            "Google Drive dependencies missing. Install: google-api-python-client google-auth google-auth-oauthlib google-auth-httplib2"
        ) from exc

    if allow_interactive is None:
        allow_interactive = os.environ.get("PLP_WEB_MODE") != "1"

    sa_info = _env_json_dict("GOOGLE_DRIVE_SERVICE_ACCOUNT_JSON")
    if sa_info is not None:
        from google.oauth2 import service_account

        creds = service_account.Credentials.from_service_account_info(sa_info, scopes=SCOPES)
        return build("drive", "v3", credentials=creds)

    token_file = _token_path()
    creds = None
    env_token = _env_json_dict("GOOGLE_DRIVE_TOKEN_JSON")
    if token_file.exists():
        creds = Credentials.from_authorized_user_file(str(token_file), SCOPES)
    elif env_token is not None:
        creds = Credentials.from_authorized_user_info(env_token, SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not allow_interactive:
                raise RuntimeError(
                    "Google Drive token missing/expired for headless web mode. "
                    "Authenticate once on the desktop app and copy tokens/token.json or set GOOGLE_DRIVE_TOKEN_JSON."
                )
            creds_file = _credentials_path()
            env_creds = _env_json_dict("GOOGLE_DRIVE_CREDENTIALS_JSON")
            if creds_file.exists():
                flow = InstalledAppFlow.from_client_secrets_file(str(creds_file), SCOPES)
            elif env_creds is not None:
                flow = InstalledAppFlow.from_client_config(env_creds, SCOPES)
            else:
                raise RuntimeError(f"Missing credentials file: {creds_file}")
            creds = flow.run_local_server(port=0)
        try:
            token_file.parent.mkdir(parents=True, exist_ok=True)
            token_file.write_text(creds.to_json(), encoding="utf-8")
        except Exception:
            pass

    return build("drive", "v3", credentials=creds)


def get_or_create_folder(service, name, parent_id=None):
    safe_name = str(name or "").replace("'", "\\'")
    query = (
        f"name='{safe_name}' and mimeType='application/vnd.google-apps.folder' and trashed=false"
    )
    if parent_id:
        query += f" and '{parent_id}' in parents"
    result = service.files().list(q=query, fields="files(id,name)").execute()
    folders = result.get("files", [])
    if folders:
        return folders[0]["id"]
    metadata = {"name": name, "mimeType": "application/vnd.google-apps.folder"}
    if parent_id:
        metadata["parents"] = [parent_id]
    folder = service.files().create(body=metadata, fields="id").execute()
    return folder["id"]


def get_root_folder(service):
    configured_id = str(os.environ.get("GOOGLE_DRIVE_ROOT_FOLDER_ID") or "").strip()
    if configured_id:
        return configured_id
    return get_or_create_folder(service, ROOT_FOLDER_NAME)


def get_date_folder(service, when_dt=None):
    today = when_dt or datetime.datetime.now()
    year = str(today.year)
    month = today.strftime("%B")
    root = get_root_folder(service)
    year_folder = get_or_create_folder(service, year, root)
    return get_or_create_folder(service, month, year_folder)


def _upload_file_with_service(service, folder_id, p: Path, share_public=True):
    from googleapiclient.http import MediaFileUpload

    safe_name = str(p.name).replace("'", "\\'")
    existing = (
        service.files()
        .list(
            q=f"name='{safe_name}' and '{folder_id}' in parents and trashed=false",
            fields="files(id,name)",
        )
        .execute()
        .get("files", [])
    )
    media = MediaFileUpload(str(p), resumable=True)
    if existing:
        file_id = existing[0]["id"]
        service.files().update(fileId=file_id, media_body=media).execute()
    else:
        metadata = {"name": p.name, "parents": [folder_id]}
        file_obj = service.files().create(body=metadata, media_body=media, fields="id").execute()
        file_id = file_obj["id"]
    if share_public:
        try:
            service.permissions().create(fileId=file_id, body={"type": "anyone", "role": "reader"}).execute()
        except Exception:
            pass
    return file_id, f"https://drive.google.com/file/d/{file_id}/view"


def _upload_bytes_with_service(service, folder_id, filename, content_bytes, mime_type="application/json"):
    from googleapiclient.http import MediaIoBaseUpload

    safe_name = str(filename).replace("'", "\\'")
    existing = (
        service.files()
        .list(
            q=f"name='{safe_name}' and '{folder_id}' in parents and trashed=false",
            fields="files(id,name)",
        )
        .execute()
        .get("files", [])
    )
    media = MediaIoBaseUpload(io.BytesIO(content_bytes), mimetype=mime_type, resumable=False)
    if existing:
        file_id = existing[0]["id"]
        service.files().update(fileId=file_id, media_body=media).execute()
        return file_id
    metadata = {"name": filename, "parents": [folder_id]}
    file_obj = service.files().create(body=metadata, media_body=media, fields="id").execute()
    return file_obj["id"]


def upload_file_to_drive(file_path, when_dt=None):
    p = Path(file_path)
    if not p.exists():
        raise RuntimeError(f"File not found: {p}")
    try:
        service = authenticate_drive()
        folder_id = get_date_folder(service, when_dt=when_dt)
        _, link = _upload_file_with_service(service, folder_id, p, share_public=True)
        return link
    except Exception as exc:
        msg = str(exc or "").lower()
        if "invalid_grant" in msg or ("token" in msg and "expired" in msg):
            _clear_token_file()
            service = authenticate_drive()
            folder_id = get_date_folder(service, when_dt=when_dt)
            _, link = _upload_file_with_service(service, folder_id, p, share_public=True)
            return link
        raise


def upload_report_bundle_to_drive(docx_path="", colored_pdf_path="", metadata=None, when_dt=None):
    service = authenticate_drive()
    folder_id = get_date_folder(service, when_dt=when_dt)
    primary_link = ""
    docx_id = ""
    pdf_id = ""
    meta_id = ""

    dp = Path(str(docx_path)) if docx_path else None
    cp = Path(str(colored_pdf_path)) if colored_pdf_path else None

    if dp and dp.exists():
        docx_id, docx_link = _upload_file_with_service(service, folder_id, dp, share_public=True)
        primary_link = docx_link

    if cp and cp.exists() and (not dp or cp.resolve() != dp.resolve()):
        pdf_id, pdf_link = _upload_file_with_service(service, folder_id, cp, share_public=True)
        primary_link = pdf_link or primary_link

    if isinstance(metadata, dict):
        meta_copy = dict(metadata)
        if primary_link and not meta_copy.get("drive_link"):
            meta_copy["drive_link"] = primary_link
        if dp and dp.exists():
            meta_copy["docx_filename"] = dp.name
        if cp and cp.exists():
            meta_copy["colored_pdf_filename"] = cp.name
        stem = (dp.stem if dp else "") or (cp.stem if cp else "") or str(meta_copy.get("lab_number") or "report")
        meta_name = f"{stem}.meta.json"
        meta_bytes = json.dumps(meta_copy, ensure_ascii=False, indent=2).encode("utf-8")
        meta_id = _upload_bytes_with_service(service, folder_id, meta_name, meta_bytes, "application/json")

    return {
        "link": primary_link,
        "docx_file_id": docx_id,
        "pdf_file_id": pdf_id,
        "meta_file_id": meta_id,
    }


def _list_drive_files_recursive(service, folder_id, max_depth=3):
    results = []

    def _walk(fid, depth):
        page_token = None
        while True:
            resp = (
                service.files()
                .list(
                    q=f"'{fid}' in parents and trashed=false",
                    fields="nextPageToken, files(id, name, mimeType, modifiedTime, size)",
                    pageSize=200,
                    pageToken=page_token,
                )
                .execute()
            )
            for item in resp.get("files", []):
                if item.get("mimeType") == "application/vnd.google-apps.folder":
                    if depth < max_depth:
                        _walk(item["id"], depth + 1)
                else:
                    results.append(item)
            page_token = resp.get("nextPageToken")
            if not page_token:
                break

    _walk(folder_id, 0)
    return results


def _download_drive_file_bytes(service, file_id):
    from googleapiclient.http import MediaIoBaseDownload

    buf = io.BytesIO()
    req = service.files().get_media(fileId=file_id)
    downloader = MediaIoBaseDownload(buf, req)
    done = False
    while not done:
        _, done = downloader.next_chunk()
    return buf.getvalue()


def _download_drive_file_to_path(service, file_id, dest_path: Path):
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    data = _download_drive_file_bytes(service, file_id)
    tmp = dest_path.with_suffix(dest_path.suffix + ".part")
    tmp.write_bytes(data)
    tmp.replace(dest_path)
    return dest_path


def sync_reports_from_drive(
    target_dir,
    known_lab_numbers=None,
    on_report_synced=None,
    allow_interactive=False,
):
    if not is_online():
        return {"ok": False, "downloaded": 0, "message": "Offline. Drive sync skipped."}
    if not (has_credentials() and has_token()):
        return {"ok": False, "downloaded": 0, "message": "Drive is not authenticated."}

    known = {str(x).strip() for x in (known_lab_numbers or set()) if str(x).strip()}
    out_dir = Path(target_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    colored_dir = out_dir / "coloured reports"
    colored_dir.mkdir(parents=True, exist_ok=True)

    service = authenticate_drive(allow_interactive=allow_interactive)
    root_id = get_root_folder(service)
    files = _list_drive_files_recursive(service, root_id, max_depth=3)

    by_name = {f.get("name", ""): f for f in files if f.get("name")}
    meta_files = [f for f in files if str(f.get("name", "")).endswith(".meta.json")]

    downloaded = 0
    imported = 0
    synced_names = []
    handled_docx_names = set()

    # 1. Process reports that have .meta.json sidecar (from web or enhanced desktop uploads)
    for mf in meta_files:
        try:
            raw = _download_drive_file_bytes(service, mf["id"])
            meta = json.loads(raw.decode("utf-8"))
        except Exception:
            continue
        if not isinstance(meta, dict):
            continue
        lab_no = str(meta.get("lab_number") or "").strip()
        docx_name = str(meta.get("docx_filename") or "").strip()
        pdf_name = str(meta.get("colored_pdf_filename") or "").strip()
        if docx_name:
            handled_docx_names.add(docx_name)

        local_docx = (out_dir / docx_name) if docx_name else None
        local_pdf = (colored_dir / pdf_name) if pdf_name else None

        need_docx = bool(docx_name and docx_name in by_name and (not local_docx.exists()))
        need_pdf = bool(pdf_name and pdf_name in by_name and (not local_pdf.exists()))
        need_db = bool(lab_no and lab_no not in known)

        if not (need_docx or need_pdf or need_db):
            continue

        if need_docx:
            _download_drive_file_to_path(service, by_name[docx_name]["id"], local_docx)
            downloaded += 1
            synced_names.append(docx_name)
        if need_pdf:
            _download_drive_file_to_path(service, by_name[pdf_name]["id"], local_pdf)
            downloaded += 1

        if local_docx and local_docx.exists():
            meta["file_path"] = str(local_docx.resolve())
        elif local_pdf and local_pdf.exists():
            meta["file_path"] = str(local_pdf.resolve())

        if not meta.get("drive_link") and docx_name in by_name:
            meta["drive_link"] = f"https://drive.google.com/file/d/{by_name[docx_name]['id']}/view"

        if callable(on_report_synced) and (need_db or need_docx):
            try:
                on_report_synced(meta)
                if need_db and lab_no:
                    known.add(lab_no)
                    imported += 1
            except Exception:
                pass

    # 2. Also download any standalone .docx files on Drive missing locally
    for df in files:
        fname = str(df.get("name") or "")
        if not fname.lower().endswith(".docx") or fname in handled_docx_names:
            continue
        dest = out_dir / fname
        if dest.exists():
            continue
        try:
            _download_drive_file_to_path(service, df["id"], dest)
            downloaded += 1
            synced_names.append(fname)
        except Exception:
            continue

    return {
        "ok": True,
        "downloaded": downloaded,
        "imported": imported,
        "files": synced_names,
        "message": (
            f"Synced {downloaded} file(s) and {imported} report record(s) from Google Drive."
            if (downloaded or imported)
            else "Already up to date with Google Drive."
        ),
    }


def upload_report_async(file_path, callback=None, error_callback=None, when_dt=None):
    def worker():
        try:
            link = upload_file_to_drive(file_path, when_dt=when_dt)
            if callback:
                callback(link)
        except Exception as exc:
            if error_callback:
                error_callback(str(exc))

    threading.Thread(target=worker, daemon=True).start()


def process_queue_once(on_success=None, on_error=None):
    items = load_queue()
    if not items:
        return {"ok": True, "processed": 0}
    processed = 0
    for path in list(items):
        try:
            if not Path(path).exists():
                dequeue_report(path)
                if on_error:
                    on_error(path, "File missing, removed from queue.")
                continue
            link = upload_file_to_drive(path)
            dequeue_report(path)
            processed += 1
            if on_success:
                on_success(path, link)
        except Exception as exc:
            if on_error:
                on_error(path, str(exc))
            continue
    return {"ok": True, "processed": processed}
