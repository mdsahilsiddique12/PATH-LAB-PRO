import json
import mimetypes
from datetime import datetime, timedelta
from pathlib import Path

import requests

from .utils import STATE_DIR

WHATSAPP_ACTIVITY_FILE = STATE_DIR / "whatsapp_activity.json"
WHATSAPP_SESSIONS_FILE = STATE_DIR / "whatsapp_sessions.json"
WHATSAPP_PENDING_FILE = STATE_DIR / "whatsapp_pending.json"
WHATSAPP_REPORT_STATUS_FILE = STATE_DIR / "whatsapp_report_status.json"


def _read_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return default


def _write_json(path, data):
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def normalize_phone(value, default_country_code=""):
    raw = str(value or "").strip()
    if not raw:
        return ""
    digits = "".join(ch for ch in raw if ch.isdigit())
    if digits.startswith("00"):
        digits = digits[2:]
    default_code = "".join(ch for ch in str(default_country_code or "").strip() if ch.isdigit())
    if default_code and digits and len(digits) <= 10 and not digits.startswith(default_code):
        digits = f"{default_code}{digits}"
    return digits


def load_sessions():
    data = _read_json(WHATSAPP_SESSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def save_sessions(data):
    _write_json(WHATSAPP_SESSIONS_FILE, data if isinstance(data, dict) else {})


def record_inbound_message(phone, text=""):
    sessions = load_sessions()
    now = datetime.now().isoformat(timespec="seconds")
    item = sessions.get(phone) if isinstance(sessions.get(phone), dict) else {}
    item["phone"] = phone
    item["last_inbound_at"] = now
    item["last_message"] = str(text or "").strip()
    item["count"] = int(item.get("count") or 0) + 1
    sessions[phone] = item
    save_sessions(sessions)
    return item


def has_open_session(phone, window_hours=24):
    phone_key = normalize_phone(phone)
    if not phone_key:
        return False
    sessions = load_sessions()
    item = sessions.get(phone_key)
    if not isinstance(item, dict):
        return False
    try:
        last_inbound = datetime.fromisoformat(str(item.get("last_inbound_at") or ""))
    except Exception:
        return False
    return last_inbound >= (datetime.now() - timedelta(hours=max(1, int(window_hours or 24))))


def list_open_sessions(window_hours=24):
    sessions = load_sessions()
    threshold = datetime.now() - timedelta(hours=max(1, int(window_hours or 24)))
    rows = []
    for phone, item in sessions.items():
        if not isinstance(item, dict):
            continue
        try:
            last_inbound = datetime.fromisoformat(str(item.get("last_inbound_at") or ""))
        except Exception:
            continue
        if last_inbound < threshold:
            continue
        rows.append(
            {
                "phone": phone,
                "last_inbound_at": last_inbound.strftime("%Y-%m-%d %H:%M:%S"),
                "last_message": item.get("last_message", ""),
                "count": int(item.get("count") or 0),
            }
        )
    rows.sort(key=lambda row: row.get("last_inbound_at", ""), reverse=True)
    return rows


def load_activity():
    data = _read_json(WHATSAPP_ACTIVITY_FILE, [])
    return data if isinstance(data, list) else []


def append_activity(event):
    rows = load_activity()
    payload = dict(event or {})
    payload.setdefault("time", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    rows.append(payload)
    _write_json(WHATSAPP_ACTIVITY_FILE, rows[-200:])
    return payload


def load_report_statuses():
    data = _read_json(WHATSAPP_REPORT_STATUS_FILE, {})
    return data if isinstance(data, dict) else {}


def save_report_statuses(items):
    _write_json(WHATSAPP_REPORT_STATUS_FILE, items if isinstance(items, dict) else {})


def upsert_report_status(item):
    payload = dict(item or {})
    lab_number = str(payload.get("lab_number") or "").strip()
    if not lab_number:
        return payload
    rows = load_report_statuses()
    current = rows.get(lab_number) if isinstance(rows.get(lab_number), dict) else {}
    merged = dict(current)
    merged.update(payload)
    merged["lab_number"] = lab_number
    merged["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    rows[lab_number] = merged
    save_report_statuses(rows)
    return merged


def get_report_status(lab_number):
    key = str(lab_number or "").strip()
    rows = load_report_statuses()
    item = rows.get(key)
    return item if isinstance(item, dict) else {}


def list_report_statuses(limit=50):
    rows = []
    for lab_number, item in load_report_statuses().items():
        if not isinstance(item, dict):
            continue
        payload = dict(item)
        payload["lab_number"] = lab_number
        rows.append(payload)
    rows.sort(key=lambda row: str(row.get("updated_at") or ""), reverse=True)
    return rows[: max(1, int(limit or 50))]


def load_pending_deliveries():
    data = _read_json(WHATSAPP_PENDING_FILE, [])
    return data if isinstance(data, list) else []


def save_pending_deliveries(items):
    _write_json(WHATSAPP_PENDING_FILE, items if isinstance(items, list) else [])


def queue_pending_delivery(item):
    pending = load_pending_deliveries()
    payload = dict(item or {})
    payload["phone"] = normalize_phone(
        payload.get("phone"), payload.get("default_country_code", "")
    )
    payload["queued_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    payload["status"] = payload.get("status") or "pending"
    lab_number = str(payload.get("lab_number") or "").strip()
    replaced = False
    for idx, current in enumerate(list(pending)):
        if str((current or {}).get("lab_number") or "").strip() == lab_number and lab_number:
            pending[idx] = payload
            replaced = True
            break
    if not replaced:
        pending.append(payload)
    save_pending_deliveries(pending[-200:])
    return payload


def remove_pending_delivery(lab_number):
    lab_key = str(lab_number or "").strip()
    if not lab_key:
        return
    pending = [
        row for row in load_pending_deliveries()
        if str((row or {}).get("lab_number") or "").strip() != lab_key
    ]
    save_pending_deliveries(pending)


def get_pending_for_phone(phone, default_country_code=""):
    phone_key = normalize_phone(phone, default_country_code)
    rows = []
    for item in load_pending_deliveries():
        if normalize_phone((item or {}).get("phone"), default_country_code) == phone_key:
            rows.append(item)
    rows.sort(key=lambda row: str(row.get("queued_at") or ""))
    return rows


def _api_base(config):
    version = str((config or {}).get("api_version") or "v23.0").strip() or "v23.0"
    return f"https://graph.facebook.com/{version}"


def _headers(config, json_mode=True):
    token = str((config or {}).get("access_token") or "").strip()
    headers = {"Authorization": f"Bearer {token}"}
    if json_mode:
        headers["Content-Type"] = "application/json"
    return headers


def is_config_complete(config):
    cfg = config or {}
    required = ("access_token", "phone_number_id")
    return all(str(cfg.get(key) or "").strip() for key in required)


def upload_media(file_path, config):
    phone_number_id = str((config or {}).get("phone_number_id") or "").strip()
    if not phone_number_id:
        return {"ok": False, "message": "Missing WhatsApp phone number ID."}
    target = Path(str(file_path or ""))
    if not target.exists():
        return {"ok": False, "message": "Report file not found."}
    mime_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
    url = f"{_api_base(config)}/{phone_number_id}/media"
    with target.open("rb") as handle:
        files = {"file": (target.name, handle, mime_type)}
        data = {"messaging_product": "whatsapp", "type": mime_type}
        try:
            response = requests.post(
                url,
                headers=_headers(config, json_mode=False),
                files=files,
                data=data,
                timeout=60,
            )
        except Exception as exc:
            return {"ok": False, "message": str(exc)}
    if response.status_code >= 300:
        return {"ok": False, "message": response.text or "Media upload failed."}
    body = response.json() if response.content else {}
    media_id = str((body or {}).get("id") or "").strip()
    if not media_id:
        return {"ok": False, "message": "WhatsApp media upload did not return a media ID."}
    return {"ok": True, "media_id": media_id}


def send_document_message(file_path, to_phone, config, caption=""):
    media = upload_media(file_path, config)
    if not media.get("ok"):
        return media
    phone_number_id = str((config or {}).get("phone_number_id") or "").strip()
    to_value = normalize_phone(to_phone, (config or {}).get("default_country_code", ""))
    if not phone_number_id or not to_value:
        return {"ok": False, "message": "Missing WhatsApp phone number or destination."}
    url = f"{_api_base(config)}/{phone_number_id}/messages"
    payload = {
        "messaging_product": "whatsapp",
        "to": to_value,
        "type": "document",
        "document": {
            "id": media.get("media_id"),
            "caption": str(caption or "").strip(),
            "filename": Path(str(file_path or "")).name,
        },
    }
    try:
        response = requests.post(url, json=payload, headers=_headers(config), timeout=45)
    except Exception as exc:
        return {"ok": False, "message": str(exc)}
    if response.status_code >= 300:
        return {"ok": False, "message": response.text or "Document send failed."}
    body = response.json() if response.content else {}
    messages = body.get("messages") if isinstance(body, dict) else []
    message_id = ""
    if isinstance(messages, list) and messages:
        message_id = str((messages[0] or {}).get("id") or "").strip()
    return {"ok": True, "message_id": message_id, "response": body}


def send_text_message(to_phone, config, text):
    phone_number_id = str((config or {}).get("phone_number_id") or "").strip()
    to_value = normalize_phone(to_phone, (config or {}).get("default_country_code", ""))
    if not phone_number_id or not to_value:
        return {"ok": False, "message": "Missing WhatsApp phone number or destination."}
    url = f"{_api_base(config)}/{phone_number_id}/messages"
    payload = {
        "messaging_product": "whatsapp",
        "to": to_value,
        "type": "text",
        "text": {"body": str(text or "").strip()},
    }
    try:
        response = requests.post(url, json=payload, headers=_headers(config), timeout=45)
    except Exception as exc:
        return {"ok": False, "message": str(exc)}
    if response.status_code >= 300:
        return {"ok": False, "message": response.text or "Text send failed."}
    body = response.json() if response.content else {}
    messages = body.get("messages") if isinstance(body, dict) else []
    message_id = ""
    if isinstance(messages, list) and messages:
        message_id = str((messages[0] or {}).get("id") or "").strip()
    return {"ok": True, "message_id": message_id, "response": body}
