import json
import os
import re
import shutil
import threading
from datetime import datetime
from pathlib import Path

APP_DIR = Path.home() / "Documents" / "Path Lab Connect"
OLD_APP_DIR = Path.home() / "Documents" / "UniquePathLabApp"
LEGACY_STATE_DIR = Path(__file__).resolve().parents[1] / "data"
STATE_DIR = APP_DIR / "data"
PDF_DIR = APP_DIR / "reports"
ARCHIVE_DIR = APP_DIR / "archive"
BACKUP_DIR = APP_DIR / "backups"
COUNTER_FILE = STATE_DIR / "lab_counter.txt"
DB_PATH = STATE_DIR / "combined_reports.sqlite3"
RECENT_PATIENTS = STATE_DIR / "recent_patients.json"
SETTINGS_FILE = STATE_DIR / "settings.json"
SETTINGS_BAK_FILE = STATE_DIR / "settings.json.bak"
SETTINGS_TMP_FILE = STATE_DIR / "settings.json.tmp"
_SETTINGS_LOCK = threading.RLock()

DATE_FMT = "%d/%m/%Y"

DEFAULT_SETTINGS = {
    "clinic_name": "Path Lab Pro",
    "clinic_address": "",
    "clinic_phone": "",
    "owner_name": "",
    "license_email": "",
    "lab_region": "",
    "printer_name": "",
    "output_dir": str(PDF_DIR),
    "archive_dir": str(ARCHIVE_DIR),
    "db_path": str(DB_PATH),
    "lab_prefix": "UPL",
    "theme": "aurora_luxe",
    "auth_enabled": True,
    "auth_enabled_user_set": False,
    "backup_enabled": True,
    "drive_auto_upload_enabled": True,
    "backup_retention_days": 30,
    "backup_dir": str(BACKUP_DIR),
    "session_timeout_min": 30,
    "admin_recovery_hash": "",
    "onboarding_completed": False,
    "onboarding_version": 1,
    "test_master_initialized": False,
    "setup_wizard_force_run": False,
    "license_server_url": "https://adminlabupl.onrender.com",
    "license_public_key_path": "",
    "whatsapp_enabled": False,
    "whatsapp_auto_send": True,
    "whatsapp_access_token": "",
    "whatsapp_phone_number_id": "",
    "whatsapp_business_account_id": "",
    "whatsapp_verify_token": "",
    "whatsapp_webhook_public_url": "",
    "whatsapp_webhook_port": 8765,
    "whatsapp_api_version": "v23.0",
    "whatsapp_default_country_code": "91",
    "update_policy": "auto",
    "update_source": "manifest",
    "update_github_owner": "mdsahilsiddique12",
    "update_github_repo": "pathlabpro-updates",
    "update_github_asset": "PathLabPro_update.zip",
    "update_manifest_url": "https://adminlabupl.onrender.com/api/update-manifest",
    "update_public_key_path": "",
    "update_channel": "stable",
    "update_auto_install": False,
}


def _resolve_default_auth_enabled():
    env_auth = str(os.environ.get("PLP_AUTH_ENABLED") or "").strip().lower()
    if env_auth in {"false", "0", "no"}:
        return False
    if env_auth in {"true", "1", "yes"}:
        return True
    env_web = str(os.environ.get("PLP_WEB_MODE") or "").strip().lower()
    if env_web in {"1", "true", "yes"}:
        return False
    return True


def _default_settings_for_runtime():
    data = dict(DEFAULT_SETTINGS)
    data["auth_enabled"] = _resolve_default_auth_enabled()
    data["auth_enabled_user_set"] = False
    return data


def ensure_dirs(base_only=False):
    APP_DIR.mkdir(parents=True, exist_ok=True)
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    _migrate_legacy_files()
    if not COUNTER_FILE.exists():
        COUNTER_FILE.write_text("0", encoding="utf-8")
    if not RECENT_PATIENTS.exists():
        RECENT_PATIENTS.write_text("[]", encoding="utf-8")
    if not SETTINGS_FILE.exists():
        SETTINGS_FILE.write_text(json.dumps(_default_settings_for_runtime(), indent=2), encoding="utf-8")
    if base_only:
        return
    get_pdf_dir().mkdir(parents=True, exist_ok=True)
    get_archive_dir().mkdir(parents=True, exist_ok=True)
    get_db_path().parent.mkdir(parents=True, exist_ok=True)
    get_backup_dir().mkdir(parents=True, exist_ok=True)


def _migrate_legacy_files():
    legacy_counter = APP_DIR / "lab_counter.txt"
    legacy_recent = APP_DIR / "recent_patients.json"
    legacy_settings = APP_DIR / "settings.json"
    old_counter = OLD_APP_DIR / "lab_counter.txt"
    old_recent = OLD_APP_DIR / "recent_patients.json"
    old_settings = OLD_APP_DIR / "settings.json"
    legacy_new_counter = LEGACY_STATE_DIR / "lab_counter.txt"
    legacy_new_recent = LEGACY_STATE_DIR / "recent_patients.json"
    legacy_new_settings = LEGACY_STATE_DIR / "settings.json"
    old_new_counter = OLD_APP_DIR / "data" / "lab_counter.txt"
    old_new_recent = OLD_APP_DIR / "data" / "recent_patients.json"
    old_new_settings = OLD_APP_DIR / "data" / "settings.json"

    if not COUNTER_FILE.exists() and legacy_new_counter.exists():
        COUNTER_FILE.write_text(legacy_new_counter.read_text(encoding="utf-8"), encoding="utf-8")
    if not RECENT_PATIENTS.exists() and legacy_new_recent.exists():
        RECENT_PATIENTS.write_text(legacy_new_recent.read_text(encoding="utf-8"), encoding="utf-8")
    if not SETTINGS_FILE.exists() and legacy_new_settings.exists():
        SETTINGS_FILE.write_text(legacy_new_settings.read_text(encoding="utf-8"), encoding="utf-8")

    if not COUNTER_FILE.exists() and old_new_counter.exists():
        COUNTER_FILE.write_text(old_new_counter.read_text(encoding="utf-8"), encoding="utf-8")
    if not RECENT_PATIENTS.exists() and old_new_recent.exists():
        RECENT_PATIENTS.write_text(old_new_recent.read_text(encoding="utf-8"), encoding="utf-8")
    if not SETTINGS_FILE.exists() and old_new_settings.exists():
        SETTINGS_FILE.write_text(old_new_settings.read_text(encoding="utf-8"), encoding="utf-8")

    if not COUNTER_FILE.exists() and legacy_counter.exists():
        COUNTER_FILE.write_text(legacy_counter.read_text(encoding="utf-8"), encoding="utf-8")
    if not RECENT_PATIENTS.exists() and legacy_recent.exists():
        RECENT_PATIENTS.write_text(legacy_recent.read_text(encoding="utf-8"), encoding="utf-8")
    if not SETTINGS_FILE.exists() and legacy_settings.exists():
        SETTINGS_FILE.write_text(legacy_settings.read_text(encoding="utf-8"), encoding="utf-8")

    if not COUNTER_FILE.exists() and old_counter.exists():
        COUNTER_FILE.write_text(old_counter.read_text(encoding="utf-8"), encoding="utf-8")
    if not RECENT_PATIENTS.exists() and old_recent.exists():
        RECENT_PATIENTS.write_text(old_recent.read_text(encoding="utf-8"), encoding="utf-8")
    if not SETTINGS_FILE.exists() and old_settings.exists():
        SETTINGS_FILE.write_text(old_settings.read_text(encoding="utf-8"), encoding="utf-8")


def load_settings():
    ensure_dirs(base_only=True)
    with _SETTINGS_LOCK:
        try:
            loaded = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except Exception:
            try:
                loaded = json.loads(SETTINGS_BAK_FILE.read_text(encoding="utf-8"))
            except Exception:
                loaded = {}
    merged = dict(DEFAULT_SETTINGS)
    db_changed = False
    if isinstance(loaded, dict):
        merged.update(loaded)
    if not bool(merged.get("auth_enabled_user_set", False)):
        desired_auth = _resolve_default_auth_enabled()
        if (not isinstance(loaded, dict)) or ("auth_enabled" not in loaded) or (desired_auth is False):
            if bool(merged.get("auth_enabled", True)) != desired_auth:
                merged["auth_enabled"] = desired_auth
                db_changed = True
    # One-time normalization: move old app-data DB path to new default.
    legacy_db = APP_DIR / "data" / "combined_reports.sqlite3"
    older_db = OLD_APP_DIR / "data" / "combined_reports.sqlite3"
    desktop_db = Path.home() / "Desktop" / "combined_reports.sqlite3"
    current_db = Path(str(merged.get("db_path") or ""))
    if str(current_db).lower() in {
        str(legacy_db).lower(),
        str(older_db).lower(),
        str(desktop_db).lower(),
    }:
        merged["db_path"] = str(DB_PATH)
        db_changed = True
    # Force DB path to Path Lab Connect\data for consistency across app startup and auth.
    configured_db = Path(str(merged.get("db_path") or DB_PATH))
    if str(configured_db).lower() != str(DB_PATH).lower():
        # One-time migration: if default DB is missing but old configured DB exists, copy it.
        try:
            if (not DB_PATH.exists()) and configured_db.exists():
                DB_PATH.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(configured_db, DB_PATH)
        except Exception:
            pass
        merged["db_path"] = str(DB_PATH)
        db_changed = True
    if str(merged.get("db_path") or "") != str(DB_PATH):
        merged["db_path"] = str(DB_PATH)
        db_changed = True
    # One-time migration: move updater preset from old mixed-use repo to dedicated updates repo.
    if str(merged.get("update_github_repo") or "").strip().lower() in {"", "adminlabupl"}:
        merged["update_source"] = str(merged.get("update_source") or "github")
        merged["update_github_owner"] = str(merged.get("update_github_owner") or "mdsahilsiddique12")
        merged["update_github_repo"] = "pathlabpro-updates"
        if not str(merged.get("update_github_asset") or "").strip():
            merged["update_github_asset"] = "PathLabPro_update.zip"
        db_changed = True
    if merged.get("theme") == "pastel_classic":
        merged["theme"] = "aurora_luxe"
        db_changed = True
    if db_changed:
        try:
            _write_settings_atomic(merged)
        except Exception:
            pass
    return merged


def save_settings(settings):
    with _SETTINGS_LOCK:
        merged = load_settings()
        if isinstance(settings, dict):
            merged.update(settings)
        # Keep DB locked to Path Lab Connect\data\combined_reports.sqlite3.
        merged["db_path"] = str(DB_PATH)
        _write_settings_atomic(merged)
        ensure_dirs()
        return merged


def _write_settings_atomic(data):
    payload = json.dumps(data, indent=2)
    SETTINGS_TMP_FILE.write_text(payload, encoding="utf-8")
    if SETTINGS_FILE.exists():
        try:
            SETTINGS_BAK_FILE.write_text(SETTINGS_FILE.read_text(encoding="utf-8"), encoding="utf-8")
        except Exception:
            pass
    SETTINGS_TMP_FILE.replace(SETTINGS_FILE)


def get_pdf_dir():
    return Path(load_settings().get("output_dir") or PDF_DIR)


def get_archive_dir():
    return Path(load_settings().get("archive_dir") or ARCHIVE_DIR)


def get_db_path():
    return DB_PATH


def get_backup_dir():
    return Path(load_settings().get("backup_dir") or BACKUP_DIR)


def get_lab_prefix():
    prefix = str(load_settings().get("lab_prefix") or "UPL").strip().upper()
    return prefix or "UPL"


def set_lab_counter(value):
    ensure_dirs(base_only=True)
    try:
        n = int(value)
    except Exception:
        n = 0
    if n < 0:
        n = 0
    COUNTER_FILE.write_text(str(n), encoding="utf-8")
    return n


def get_lab_counter():
    ensure_dirs(base_only=True)
    try:
        return int(COUNTER_FILE.read_text(encoding="utf-8").strip() or "0")
    except Exception:
        return 0


def today_str():
    return datetime.now().strftime(DATE_FMT)


def load_recent_patients():
    try:
        return json.loads(RECENT_PATIENTS.read_text(encoding="utf-8"))
    except Exception:
        return []


def save_recent_patients(items):
    RECENT_PATIENTS.write_text(
        json.dumps(items[-100:], ensure_ascii=False, indent=2), encoding="utf-8"
    )


def next_lab_number():
    ensure_dirs(base_only=True)
    n = get_lab_counter() + 1
    COUNTER_FILE.write_text(str(n), encoding="utf-8")
    return f"{get_lab_prefix()}{n:03d}"


_num_re = re.compile(r"[-+]?\d*\.?\d+")


def _parse_range(ref_text):
    if not ref_text:
        return None
    t = ref_text.strip()
    t = t.replace("â€“", "-").replace("â€”", "-")
    if "<" in t:
        m = _num_re.search(t)
        if m:
            return ("lt", float(m.group()))
    if ">" in t:
        m = _num_re.search(t)
        if m:
            return ("gt", float(m.group()))
    if " to " in t.lower():
        nums = _num_re.findall(t)
        if len(nums) >= 2:
            return ("range", float(nums[0]), float(nums[1]))
    nums = _num_re.findall(t)
    if len(nums) >= 2:
        return ("range", float(nums[0]), float(nums[1]))
    return None


def is_abnormal(value, ref_text):
    try:
        v = float(str(value).strip())
    except Exception:
        return False
    r = _parse_range(ref_text or "")
    if not r:
        return False
    if r[0] == "lt":
        return v >= r[1]
    if r[0] == "gt":
        return v <= r[1]
    if r[0] == "range":
        return not (r[1] <= v <= r[2])
    return False
