import base64
import ctypes
import hashlib
import hmac
import json
import os
import platform
import secrets
import socket
import subprocess
import ssl
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlparse
import threading

from .db import append_license_event, get_license_action_attempts, upsert_license_snapshot
from .services.drive_service import save_license_cache
from .utils import STATE_DIR, load_settings, save_settings

try:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding
except Exception:
    AESGCM = None
    hashes = None
    serialization = None
    padding = None

DEFAULT_LICENSE_SERVER_URL = "https://adminlabupl.onrender.com"
PROGRAMDATA_DIR = Path(os.environ.get("PROGRAMDATA") or "C:\\ProgramData") / "PathLabPro"
PROGRAMDATA_STATE_DIR = PROGRAMDATA_DIR / "data"
LICENSE_FILE = PROGRAMDATA_STATE_DIR / "license.dat"
LEGACY_LICENSE_FILE = STATE_DIR / "license.lic"
OLD_LICENSE_FILE = STATE_DIR / "license.dat"
DEVICE_ID_CACHE_FILE = STATE_DIR / "device_id_cache.json"
LEGACY_DEVICE_ID_CACHE_FILE = PROGRAMDATA_STATE_DIR / "device_id_cache.json"
LICENSE_PUBLIC_KEY_FILE = PROGRAMDATA_STATE_DIR / "license_public.pem"

# IMPORTANT: keep this same as your website HMAC signing key.
# If not configured, app falls back to server-validated mode (no local HMAC check).
HMAC_VERIFY_KEY = "a1b2c3d4e5f6g7h8i9j10werfd123d2e34241dree3214254dr57ytr56htgfe34"
LOCAL_ENC_SALT = "UPL_LOCAL_AES_SALT_V1_CHANGE_ME"

MAX_CLOCK_SKEW_SEC = 300
NETWORK_TIMEOUT_SEC = 10
NETWORK_PROBE_TIMEOUT_SEC = 0.8
NETWORK_PROBE_CACHE_SEC = 45
SILENT_VALIDATE_MIN_DAYS = 5
SILENT_VALIDATE_MAX_DAYS = 7
SILENT_VALIDATE_RETRY_HOURS = 24
DEVICE_MATCH_THRESHOLD = 3
DEVICE_CACHE_MAX_AGE_SEC = 7 * 24 * 3600

_net_probe_lock = threading.Lock()
_net_probe_cache = {"at": None, "host": "", "online": False}
_device_cache_lock = threading.Lock()
_device_cache_mem = {"fingerprint": "", "profile": None, "at": 0.0}
_public_key_mem = {"pem": "", "key": None}

PLAN_DEFAULTS = {
    "basic": {
        "name": "Basic",
        "device_limit": 1,
        "offline_days": 30,
        "require_online": False,
        "features": {
            "multi_user_enabled": False,
            "drive_enabled": False,
            "auto_sync_enabled": False,
            "preview_enabled": False,
            "whatsapp_enabled": False,
            "email_enabled": False,
            "advanced_analytics": False,
            "export_enabled": False,
        },
    },
    "professional": {
        "name": "Professional",
        "device_limit": 3,
        "offline_days": 30,
        "require_online": False,
        "features": {
            "multi_user_enabled": True,
            "drive_enabled": True,
            "auto_sync_enabled": False,
            "preview_enabled": True,
            "whatsapp_enabled": True,
            "email_enabled": True,
            "advanced_analytics": True,
            "export_enabled": True,
        },
    },
    "enterprise": {
        "name": "Enterprise",
        "device_limit": -1,
        "offline_days": 30,
        "require_online": False,
        "features": {
            "multi_user_enabled": True,
            "drive_enabled": True,
            "auto_sync_enabled": True,
            "preview_enabled": True,
            "whatsapp_enabled": True,
            "email_enabled": True,
            "advanced_analytics": True,
            "export_enabled": True,
        },
    },
}


def _license_file_path():
    try:
        PROGRAMDATA_STATE_DIR.mkdir(parents=True, exist_ok=True)
        test_file = PROGRAMDATA_STATE_DIR / ".w"
        test_file.write_text("1", encoding="utf-8")
        test_file.unlink(missing_ok=True)
        _mark_hidden(PROGRAMDATA_DIR)
        return LICENSE_FILE
    except Exception:
        return OLD_LICENSE_FILE


def _mark_hidden(path):
    try:
        if os.name != "nt":
            return
        p = str(path)
        FILE_ATTRIBUTE_HIDDEN = 0x02
        attrs = ctypes.windll.kernel32.GetFileAttributesW(p)
        if attrs == -1:
            return
        if attrs & FILE_ATTRIBUTE_HIDDEN:
            return
        ctypes.windll.kernel32.SetFileAttributesW(p, attrs | FILE_ATTRIBUTE_HIDDEN)
    except Exception:
        pass


def _normalized_plan_key(raw_plan):
    plan = str(raw_plan or "").strip().lower()
    if plan in {"professional", "premium", "pro"}:
        return "professional"
    if plan == "enterprise":
        return "enterprise"
    return "basic"


def _merged_features_for_plan(plan_key, raw_features):
    defaults = dict(PLAN_DEFAULTS.get(_normalized_plan_key(plan_key), PLAN_DEFAULTS["basic"])["features"])
    if isinstance(raw_features, dict):
        defaults.update(raw_features)
    return defaults


def _friendly_error(exc):
    msg = str(exc or "").strip()
    low = msg.lower()
    if "verifier key not configured" in low:
        return "License verifier key is not configured in app."
    if "did not return license signature" in low:
        return "License server response missing signature."
    if "bound to another device" in low:
        return "This license is bound to another device."
    if "device does not match this license" in low:
        return "Device mismatch detected. Reconnecting license to this device."
    if "device is not approved by admin" in low or "device is pending admin approval" in low:
        return "Device access was reset on server. Reconnecting this device."
    if "unable to reach license server" in low:
        return "Unable to reach license server. Check internet and retry."
    if "expiry missing or invalid" in low:
        return "License expiry is missing or invalid on server payload."
    return msg or "License verification failed."


def _is_rebind_recoverable_error(msg):
    low = str(msg or "").strip().lower()
    if not low:
        return False
    recoverable = (
        "device does not match this license",
        "device is not approved by admin",
        "device is pending admin approval",
        "already activated on another device",
    )
    return any(token in low for token in recoverable)


def _now_utc():
    return datetime.utcnow()


def _iso_now():
    return _now_utc().strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_iso(value):
    txt = str(value or "").strip()
    if not txt:
        return None
    try:
        return datetime.fromisoformat(txt.replace("Z", "+00:00")).replace(tzinfo=None)
    except Exception:
        return None


def _parse_date(value):
    txt = str(value or "").strip()
    if not txt:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(txt, fmt).date()
        except Exception:
            continue
    if "T" in txt:
        try:
            return datetime.fromisoformat(txt.replace("Z", "+00:00")).date()
        except Exception:
            pass
    return None


def _stable_device_id():
    now_ts = time.time()
    with _device_cache_lock:
        mem_fp = str(_device_cache_mem.get("fingerprint") or "").strip()
        if mem_fp and (now_ts - float(_device_cache_mem.get("at") or 0.0) <= 600):
            return mem_fp
    cached = _read_device_cache()
    if cached and cached.get("fingerprint"):
        fp = str(cached.get("fingerprint"))
        with _device_cache_lock:
            _device_cache_mem["fingerprint"] = fp
            _device_cache_mem["profile"] = cached.get("profile")
            _device_cache_mem["at"] = now_ts
        return fp
    profile = _collect_device_profile()
    fp = _fingerprint_from_profile(profile)
    _save_device_cache({"fingerprint": fp, "profile": profile, "updated_at": _iso_now()})
    with _device_cache_lock:
        _device_cache_mem["fingerprint"] = fp
        _device_cache_mem["profile"] = profile
        _device_cache_mem["at"] = now_ts
    return fp


def _run_cmd_no_shell(cmd):
    try:
        out = subprocess.check_output(cmd, stderr=subprocess.DEVNULL, timeout=4)
        lines = [x.strip() for x in out.decode("utf-8", errors="ignore").splitlines() if x.strip()]
        if len(lines) >= 2:
            return lines[1]
        return lines[0] if lines else ""
    except Exception:
        return ""


def _wmic_value(alias, field):
    return _run_cmd_no_shell(["wmic", alias, "get", field])


def _windows_sid():
    # Example output: S-1-5-21-...
    txt = _run_cmd_no_shell(["whoami", "/user"])
    for token in str(txt).split():
        if token.startswith("S-1-5-"):
            return token.strip()
    return ""


def _collect_device_profile():
    host = socket.gethostname() or ""
    machine = os.environ.get("COMPUTERNAME", host)
    node = hex(uuid.getnode())
    cpu = _wmic_value("cpu", "ProcessorId")
    board = _wmic_value("baseboard", "SerialNumber")
    disk = _wmic_value("diskdrive", "SerialNumber")
    sid = _windows_sid()
    return {
        "machine": str(machine or "").strip(),
        "host": str(host or "").strip(),
        "node": str(node or "").strip(),
        "cpu": str(cpu or "").strip(),
        "board": str(board or "").strip(),
        "disk": str(disk or "").strip(),
        "sid": str(sid or "").strip(),
    }


def _fingerprint_from_profile(profile):
    p = dict(profile or {})
    raw = "|".join(
        [
            str(p.get("machine") or "").strip().lower(),
            str(p.get("host") or "").strip().lower(),
            str(p.get("node") or "").strip().lower(),
            str(p.get("cpu") or "").strip().lower(),
            str(p.get("board") or "").strip().lower(),
            str(p.get("disk") or "").strip().lower(),
            str(p.get("sid") or "").strip().lower(),
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _read_device_cache():
    try:
        for path in (DEVICE_ID_CACHE_FILE, LEGACY_DEVICE_ID_CACHE_FILE):
            if not path.exists():
                continue
            txt = path.read_text(encoding="utf-8").strip()
            if not txt:
                continue
            obj = json.loads(txt)
            if path != DEVICE_ID_CACHE_FILE:
                _save_device_cache(obj)
            return obj
        return {}
    except Exception:
        return {}


def _save_device_cache(obj):
    try:
        DEVICE_ID_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        _mark_hidden(PROGRAMDATA_DIR)
        DEVICE_ID_CACHE_FILE.write_text(json.dumps(obj, separators=(",", ":")), encoding="utf-8")
    except Exception:
        pass


def _device_profile_match_score(old_profile, new_profile):
    keys = ("cpu", "board", "disk", "sid", "machine", "node")
    score = 0
    for k in keys:
        a = str((old_profile or {}).get(k) or "").strip().lower()
        b = str((new_profile or {}).get(k) or "").strip().lower()
        if a and b and a == b:
            score += 1
    return score


def _active_binary_hash():
    try:
        if getattr(sys, "frozen", False):
            target = os.path.abspath(sys.executable)
        else:
            target = os.path.abspath(os.path.join(os.getcwd(), "main.py"))
        if not os.path.exists(target):
            return ""
        h = hashlib.sha256()
        with open(target, "rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return ""


def _canonical_payload(payload):
    data = {}
    for k, v in dict(payload or {}).items():
        lk = str(k).strip()
        if lk in {"signature", "sig", "hmac"}:
            continue
        data[lk] = v
    return data


def _hmac_hex(payload):
    if HMAC_VERIFY_KEY.endswith("CHANGE_ME"):
        return ""
    msg = json.dumps(_canonical_payload(payload), separators=(",", ":"), sort_keys=True).encode("utf-8")
    return hmac.new(HMAC_VERIFY_KEY.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def _verify_hmac(payload, signature):
    calc = _hmac_hex(payload)
    if not calc:
        return False
    sig = str(signature or "").strip().lower()
    if not sig:
        return False
    return hmac.compare_digest(calc, sig)


def _load_public_key():
    if serialization is None:
        return None
    env_key = str(os.environ.get("UPL_LICENSE_PUBLIC_KEY") or "").strip()
    settings = load_settings()
    configured_path = str(settings.get("license_public_key_path") or "").strip()
    pem = env_key
    candidate_files = []
    if configured_path:
        candidate_files.append(Path(configured_path))
    candidate_files.extend(
        [
            LICENSE_PUBLIC_KEY_FILE,
            STATE_DIR / "license_public.pem",
            Path(__file__).resolve().parents[1] / "config" / "license_public.pem",
            Path(__file__).resolve().parents[1] / "config" / "public_key.pem",
        ]
    )
    if not pem:
        for candidate in candidate_files:
            try:
                if candidate.exists():
                    pem = candidate.read_text(encoding="utf-8").strip()
                    if pem:
                        break
            except Exception:
                continue
    if not pem:
        return None
    if _public_key_mem.get("pem") == pem and _public_key_mem.get("key") is not None:
        return _public_key_mem.get("key")
    try:
        key = serialization.load_pem_public_key(pem.encode("utf-8"))
        _public_key_mem["pem"] = pem
        _public_key_mem["key"] = key
        return key
    except Exception:
        return None


def _verify_rsa(payload, signature):
    key = _load_public_key()
    if key is None or hashes is None or padding is None:
        return False
    sig = str(signature or "").strip()
    if not sig:
        return False
    try:
        sig_raw = base64.b64decode(sig)
    except Exception:
        return False
    msg = json.dumps(_canonical_payload(payload), separators=(",", ":"), sort_keys=True).encode("utf-8")
    try:
        key.verify(sig_raw, msg, padding.PKCS1v15(), hashes.SHA256())
        return True
    except Exception:
        return False


def _derive_local_key():
    seed = f"{_stable_device_id()}|{LOCAL_ENC_SALT}".encode("utf-8")
    return hashlib.sha256(seed).digest()


def _xor_bytes(data, key):
    out = bytearray(len(data))
    counter = 0
    pos = 0
    while pos < len(data):
        block = hashlib.sha256(key + counter.to_bytes(8, "big")).digest()
        chunk = min(len(block), len(data) - pos)
        for i in range(chunk):
            out[pos + i] = data[pos + i] ^ block[i]
        pos += chunk
        counter += 1
    return bytes(out)


def _encrypt_state(obj):
    state_obj = dict(obj or {})
    state_for_mac = dict(state_obj)
    state_for_mac.pop("local_mac", None)
    state_obj["local_mac"] = hmac.new(_derive_local_key(), json.dumps(state_for_mac, separators=(",", ":"), sort_keys=True).encode("utf-8"), hashlib.sha256).hexdigest()
    raw = json.dumps(state_obj, separators=(",", ":"), sort_keys=True).encode("utf-8")
    key = _derive_local_key()
    if AESGCM is not None:
        nonce = secrets.token_bytes(12)
        ct = AESGCM(key).encrypt(nonce, raw, b"upl-license-v2")
        return json.dumps(
            {
                "v": 2,
                "alg": "AESGCM",
                "nonce": base64.b64encode(nonce).decode("ascii"),
                "data": base64.b64encode(ct).decode("ascii"),
            }
        )
    # Fallback encryption if cryptography is unavailable.
    ct = _xor_bytes(raw, key)
    return json.dumps({"v": 1, "alg": "XOR", "data": base64.b64encode(ct).decode("ascii")})


def _decrypt_state(text):
    obj = json.loads(text or "{}")
    ver = int(obj.get("v") or 0)
    key = _derive_local_key()
    if ver == 2 and str(obj.get("alg")) == "AESGCM":
        nonce = base64.b64decode(obj.get("nonce") or "")
        ct = base64.b64decode(obj.get("data") or "")
        raw = AESGCM(key).decrypt(nonce, ct, b"upl-license-v2")
        out = json.loads(raw.decode("utf-8"))
        _verify_local_state_integrity(out)
        return out
    if ver == 1 and str(obj.get("alg")) == "XOR":
        ct = base64.b64decode(obj.get("data") or "")
        raw = _xor_bytes(ct, key)
        out = json.loads(raw.decode("utf-8"))
        _verify_local_state_integrity(out)
        return out
    raise ValueError("Invalid license storage format.")


def _verify_local_state_integrity(state):
    if not isinstance(state, dict):
        raise ValueError("Invalid license state.")
    expected = str(state.get("local_mac") or "").strip().lower()
    if not expected:
        return
    check = dict(state)
    check.pop("local_mac", None)
    calc = hmac.new(_derive_local_key(), json.dumps(check, separators=(",", ":"), sort_keys=True).encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calc, expected):
        raise ValueError("License state integrity check failed.")


def _save_state(state):
    _license_file_path().write_text(_encrypt_state(state), encoding="utf-8")


def _read_state():
    current_file = _license_file_path()
    # Migration from old plain file name.
    if not current_file.exists() and OLD_LICENSE_FILE.exists() and current_file != OLD_LICENSE_FILE:
        try:
            old_txt = OLD_LICENSE_FILE.read_text(encoding="utf-8").strip()
            if old_txt:
                current_file.parent.mkdir(parents=True, exist_ok=True)
                current_file.write_text(old_txt, encoding="utf-8")
        except Exception:
            pass
    if not current_file.exists() and LEGACY_LICENSE_FILE.exists():
        try:
            old = LEGACY_LICENSE_FILE.read_text(encoding="utf-8")
            if old.strip().startswith("{"):
                _save_state(json.loads(old))
            LEGACY_LICENSE_FILE.unlink(missing_ok=True)
        except Exception:
            pass
    if not current_file.exists():
        return {}
    txt = current_file.read_text(encoding="utf-8").strip()
    if not txt:
        return {}
    return _decrypt_state(txt)


def _resolve_server_url(override_url=""):
    settings = load_settings()
    url = (override_url or settings.get("license_server_url") or "").strip()
    if not url:
        url = DEFAULT_LICENSE_SERVER_URL
    return url.rstrip("/")


def _extract_plan_code_from_key(key_text):
    key = str(key_text or "").strip().upper()
    parts = [p for p in key.split("-") if p]
    if len(parts) >= 2 and parts[0] == "LIC":
        code = parts[1].strip()
        if code and code.isalnum():
            return code.lower()
    return ""


def _request_license_api(path, payload, server_url):
    req = urllib.request.Request(
        url=f"{server_url}{path}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=NETWORK_TIMEOUT_SEC, context=ssl.create_default_context()) as resp:
            body = resp.read().decode("utf-8", errors="ignore")
            return json.loads(body or "{}")
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", errors="ignore")
        except Exception:
            pass
        raise RuntimeError(detail or f"Server returned {exc.code}")
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Unable to reach license server: {exc.reason}")


def _extract_license_blob(response_obj):
    if not isinstance(response_obj, dict):
        raise ValueError("Invalid server response.")
    data = response_obj.get("data")
    if isinstance(data, dict) and isinstance(data.get("license"), dict):
        data = data.get("license")
    if isinstance(response_obj.get("license"), dict):
        data = response_obj.get("license")
    if not isinstance(data, dict):
        data = response_obj
    signature = str(data.get("signature") or data.get("hmac") or data.get("sig") or response_obj.get("signature") or "").strip()
    sig_alg = str(data.get("signature_alg") or data.get("sig_alg") or response_obj.get("signature_alg") or "").strip().lower()
    payload = dict(data or {})
    # Merge plan block from APIs returning { license: {...}, plan: {...} }.
    plan_obj = response_obj.get("plan")
    if isinstance(plan_obj, dict):
        payload["_plan_obj"] = plan_obj
    for k in ("signature", "hmac", "sig"):
        payload.pop(k, None)
    if not signature:
        # Accept signature-less payloads for transitional server modes.
        signature = ""
    return payload, signature, sig_alg


def _normalize_plan(payload):
    plan_obj = payload.get("_plan_obj") if isinstance(payload.get("_plan_obj"), dict) else {}
    raw = str(
        payload.get("plan")
        or payload.get("plan_name")
        or plan_obj.get("name")
        or "basic"
    ).strip().lower()
    code = str(payload.get("plan_code") or payload.get("planCode") or "").strip().lower()
    text = f"{raw} {code}"
    if "enterprise" in text or code in {"ent", "enterprise"}:
        plan = "enterprise"
    elif "pro" in text or "premium" in text or "professional" in text or code in {"pro", "premium", "professional"}:
        plan = "professional"
    else:
        plan = "basic"
    defaults = PLAN_DEFAULTS[plan]
    features = payload.get("features")
    if not isinstance(features, dict) and isinstance(plan_obj.get("features"), dict):
        features = dict(plan_obj.get("features"))
    if not isinstance(features, dict):
        features = dict(defaults["features"])
    else:
        merged_features = dict(defaults["features"])
        merged_features.update(features)
        features = merged_features
    plan_name = str(payload.get("plan_name") or plan_obj.get("name") or defaults["name"])
    return plan, plan_name, features


def _resolve_policy(payload, plan):
    defaults = PLAN_DEFAULTS.get(plan, PLAN_DEFAULTS["basic"])
    require_online = bool(
        payload.get("require_online")
        or payload.get("alwaysOnline")
        or payload.get("always_online")
        or defaults["require_online"]
    )
    max_offline_hours = payload.get("max_offline_hours")
    if max_offline_hours is None:
        max_offline_hours = payload.get("offline_grace_hours")
    if max_offline_hours is None:
        max_offline_hours = defaults["offline_days"] * 24
    try:
        max_offline_hours = max(0, int(max_offline_hours))
    except Exception:
        max_offline_hours = defaults["offline_days"] * 24
    # Stability-first offline tolerance: allow at least 30 days offline window.
    if max_offline_hours < (30 * 24):
        max_offline_hours = 30 * 24
    return {"require_online": require_online, "max_offline_hours": max_offline_hours}


def _looks_like_uuid(value):
    txt = str(value or "").strip()
    return len(txt) >= 32 and txt.count("-") >= 2


def _to_state(payload, signature, license_key, expected_device_id="", signature_alg=""):
    plan, plan_name, features = _normalize_plan(payload)
    exp = _parse_date(
        payload.get("expires_on")
        or payload.get("expiresAt")
        or payload.get("expires_at")
        or payload.get("expiry")
    )
    if exp is None:
        raise ValueError("License expiry missing or invalid.")
    device_obj = payload.get("device") if isinstance(payload.get("device"), dict) else {}
    device = str(
        payload.get("device_id")
        or payload.get("deviceFingerprint")
        or payload.get("deviceId")
        or payload.get("fingerprint")
        or device_obj.get("id")
        or device_obj.get("fingerprint")
        or ""
    ).strip()
    local_device = str(expected_device_id or _stable_device_id()).strip()
    if not device:
        # Some server responses omit fingerprint and only confirm activation server-side.
        device = local_device
    elif device != local_device:
        # If server returns internal UUID for device instead of fingerprint, trust local id.
        if _looks_like_uuid(device):
            device = local_device
        else:
            raise ValueError("License is bound to another device.")
    policy = _resolve_policy(payload, plan)
    normalized_sig_alg = str(signature_alg or "").strip().lower()
    if normalized_sig_alg in {"rsa", "rsa_sha256", "rsa-sha256"} and signature:
        mode = "rsa_signed"
    elif signature and not HMAC_VERIFY_KEY.endswith("CHANGE_ME"):
        mode = "hmac_signed"
    else:
        mode = "server_validated"
    state = {
        "v": 2,
        "mode": mode,
        "license_key": str(license_key or "").strip(),
        "payload": payload,
        "signature": signature,
        "signature_alg": normalized_sig_alg,
        "plan": plan,
        "plan_name": plan_name,
        "features": features,
        "status": str(payload.get("status") or "active").lower(),
        "device_id": device,
        "local_device_id": local_device,
        "device_limit": int(payload.get("device_limit") or PLAN_DEFAULTS[plan]["device_limit"]),
        "expires_on": exp.strftime("%Y-%m-%d"),
        "verified_at": _iso_now(),
        "last_online_check": _iso_now(),
        "last_seen_at": _iso_now(),
        "connectivity_policy": policy,
        "app_hash": _active_binary_hash(),
        "device_profile": _collect_device_profile(),
        "silent_validate_after": (
            _now_utc() + timedelta(days=secrets.randbelow(SILENT_VALIDATE_MAX_DAYS - SILENT_VALIDATE_MIN_DAYS + 1) + SILENT_VALIDATE_MIN_DAYS)
        ).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    return state


def _server_device_fingerprint_from_state(state):
    st = state if isinstance(state, dict) else {}
    fp = str(st.get("device_id") or "").strip()
    if fp:
        return fp
    return _stable_device_id()


def _internet_to_server(server_url, timeout_sec=2):
    host = urlparse(server_url).hostname or ""
    if not host:
        return False
    now = _now_utc()
    with _net_probe_lock:
        cached_at = _net_probe_cache.get("at")
        cached_host = _net_probe_cache.get("host")
        if cached_at and cached_host == host:
            age = (now - cached_at).total_seconds()
            if age <= NETWORK_PROBE_CACHE_SEC:
                return bool(_net_probe_cache.get("online"))
    try:
        with socket.create_connection((host, 443), timeout=min(timeout_sec, NETWORK_PROBE_TIMEOUT_SEC)):
            online = True
    except Exception:
        online = False
    with _net_probe_lock:
        _net_probe_cache["at"] = now
        _net_probe_cache["host"] = host
        _net_probe_cache["online"] = bool(online)
    return bool(online)


def _status_from_state(state):
    if not state:
        return {
            "ok": False,
            "status": "missing",
            "message": "License required.",
            "plan": "basic",
            "plan_name": "Basic",
            "features": PLAN_DEFAULTS["basic"]["features"],
        }

    plan_key = _normalized_plan_key(state.get("plan", "basic"))
    plan_name = state.get("plan_name", PLAN_DEFAULTS[plan_key]["name"])
    features = _merged_features_for_plan(plan_key, state.get("features"))

    # Self-heal older cached states that are missing newly-added feature flags.
    state["plan"] = plan_key
    state["plan_name"] = plan_name
    state["features"] = features

    # Verify server signature when a signed local license is present.
    mode = str(state.get("mode") or "")
    if mode in {"hmac_signed", "rsa_signed"}:
        payload = state.get("payload", {})
        signature = state.get("signature", "")
        sig_alg = str(state.get("signature_alg") or "").strip().lower()
        verified = False
        if mode == "rsa_signed" or sig_alg in {"rsa", "rsa_sha256", "rsa-sha256"}:
            verified = _verify_rsa(payload, signature)
        if (not verified) and mode != "rsa_signed":
            verified = _verify_hmac(payload, signature)
        if not verified:
            return {
                "ok": False,
                "status": "tampered",
                "message": "License signature invalid. Re-activate license.",
                "plan": "basic",
                "plan_name": "Basic",
                "features": PLAN_DEFAULTS["basic"]["features"],
            }

    now = _now_utc()
    last_seen = _parse_iso(state.get("last_seen_at"))
    if last_seen and (last_seen - now).total_seconds() > MAX_CLOCK_SKEW_SEC:
        return {
            "ok": False,
            "status": "clock_tamper",
            "message": "System clock rollback detected.",
            "plan": plan_key,
            "plan_name": plan_name,
            "features": features,
        }

    # Device lock with tolerant composite-profile matching for minor hardware changes.
    current_device_id = _stable_device_id()
    stored_local_device_id = str(state.get("local_device_id") or state.get("device_id") or "").strip()
    if stored_local_device_id != current_device_id:
        stored_profile = state.get("device_profile") if isinstance(state.get("device_profile"), dict) else {}
        current_profile = _collect_device_profile()
        score = _device_profile_match_score(stored_profile, current_profile)
        if score >= DEVICE_MATCH_THRESHOLD:
            # Self-heal local binding on same machine after minor hardware/OS changes.
            state["local_device_id"] = current_device_id
            state["device_profile"] = current_profile
        else:
            return {
                "ok": False,
                "status": "device_mismatch",
                "message": "License is bound to another device.",
                "plan": plan_key,
                "plan_name": plan_name,
                "features": features,
            }

    # Binary tamper detection on packaged app.
    if getattr(sys, "frozen", False):
        expected = str(state.get("app_hash") or "").strip()
        current = _active_binary_hash()
        if expected and current and expected != current:
            return {
                "ok": False,
                "status": "app_tamper",
                "message": "Application integrity check failed.",
                "plan": plan_key,
                "plan_name": plan_name,
                "features": features,
            }

    exp = _parse_date(state.get("expires_on"))
    if exp is None:
        return {
            "ok": False,
            "status": "invalid_expiry",
            "message": "License expiry date invalid.",
            "plan": plan_key,
            "plan_name": plan_name,
            "features": features,
        }
    today = now.date()
    if exp < today:
        return {
            "ok": False,
            "status": "expired",
            "message": "License expired. Please renew.",
            "plan": plan_key,
            "plan_name": plan_name,
            "features": features,
            "expires_on": exp.strftime("%Y-%m-%d"),
            "days_left": -((today - exp).days),
        }

    policy = state.get("connectivity_policy") or {}
    require_online = bool(policy.get("require_online", False))
    max_offline_hours = int(policy.get("max_offline_hours") or 0)
    last_online = _parse_iso(state.get("last_online_check")) or _parse_iso(state.get("verified_at"))
    online = False
    if require_online:
        server = _resolve_server_url("")
        online = _internet_to_server(server)

    if require_online and not online:
        if last_online:
            elapsed = (now - last_online).total_seconds()
            if elapsed <= (max_offline_hours * 3600):
                require_online = False
            else:
                return {
                    "ok": False,
                    "status": "internet_required",
                    "message": "Internet connection required for this plan.",
                    "plan": plan_key,
                    "plan_name": plan_name,
                    "features": features,
                    "expires_on": exp.strftime("%Y-%m-%d"),
                    "days_left": (exp - today).days,
                }
        else:
            return {
                "ok": False,
                "status": "internet_required",
                "message": "Internet connection required for this plan.",
                "plan": plan_key,
                "plan_name": plan_name,
                "features": features,
                "expires_on": exp.strftime("%Y-%m-%d"),
                "days_left": (exp - today).days,
            }

    if require_online and (not online) and max_offline_hours > 0 and last_online:
        elapsed = (now - last_online).total_seconds()
        if elapsed > (max_offline_hours * 3600):
            return {
                "ok": False,
                "status": "offline_window_expired",
                "message": f"Offline limit exceeded ({max_offline_hours}h). Connect internet to continue.",
                "plan": plan_key,
                "plan_name": plan_name,
                "features": features,
                "expires_on": exp.strftime("%Y-%m-%d"),
                "days_left": (exp - today).days,
            }

    # Persist monotonic time anchor.
    state["last_seen_at"] = _iso_now()
    if require_online and online:
        state["last_online_check"] = _iso_now()
    _save_state(state)

    return {
        "ok": True,
        "status": "active",
        "message": "License active.",
        "plan": plan_key,
        "plan_name": plan_name,
        "features": features,
        "device_limit": int(state.get("device_limit") or 1),
        "expires_on": exp.strftime("%Y-%m-%d"),
        "days_left": (exp - today).days,
        "device_id": state.get("device_id", ""),
        "activation_mode": str(state.get("mode") or "server_validated"),
        "signature_alg": str(state.get("signature_alg") or ""),
        "verified_at": state.get("verified_at", ""),
        "last_online_check": state.get("last_online_check", ""),
        "license_key": state.get("license_key", ""),
    }


def _save_snapshot_from_state(state, server_url=""):
    plan_key = _normalized_plan_key(state.get("plan", "basic"))
    features = _merged_features_for_plan(plan_key, state.get("features"))
    upsert_license_snapshot(
        {
            "license_key": state.get("license_key", ""),
            "plan": plan_key,
            "plan_name": state.get("plan_name", PLAN_DEFAULTS[plan_key]["name"]),
            "device_limit": state.get("device_limit", 1),
            "features": features,
            "status": state.get("status", "active"),
            "device_id": state.get("device_id", ""),
            "expires_on": state.get("expires_on", ""),
            "verified_at": state.get("verified_at", _iso_now()),
            "token": "",
            "signature": state.get("signature", ""),
            "server_url": server_url,
        }
    )


def maybe_validate_online_silent(force=False):
    try:
        state = _read_state()
    except Exception:
        return {"ok": False, "status": "missing"}
    if not state:
        return {"ok": False, "status": "missing"}
    key = str(state.get("license_key") or "").strip()
    if not key:
        return {"ok": False, "status": "missing"}
    now = _now_utc()
    next_at = _parse_iso(state.get("silent_validate_after"))
    if (not force) and next_at and now < next_at:
        return {"ok": True, "status": "not_due"}
    server = _resolve_server_url("")
    if not _internet_to_server(server):
        state["silent_validate_after"] = (now + timedelta(hours=SILENT_VALIDATE_RETRY_HOURS)).strftime("%Y-%m-%dT%H:%M:%SZ")
        _save_state(state)
        return {"ok": False, "status": "offline"}
    result = validate_online(server_url=server)
    try:
        refreshed = _read_state()
    except Exception:
        refreshed = {}
    if refreshed:
        if result.get("ok"):
            days = secrets.randbelow(SILENT_VALIDATE_MAX_DAYS - SILENT_VALIDATE_MIN_DAYS + 1) + SILENT_VALIDATE_MIN_DAYS
            refreshed["silent_validate_after"] = (now + timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
        else:
            refreshed["silent_validate_after"] = (now + timedelta(hours=SILENT_VALIDATE_RETRY_HOURS)).strftime("%Y-%m-%dT%H:%M:%SZ")
        _save_state(refreshed)
    return result


def get_license_status():
    try:
        state = _read_state()
    except Exception:
        state = {}
    out = _status_from_state(state)
    try:
        save_license_cache(out.get("plan", "basic"), out.get("expires_on", ""), out.get("features", {}))
    except Exception:
        pass
    return out


def activate_license(license_text, server_url="", public_key=""):
    key = str(license_text or "").strip()
    if not key:
        return {"ok": False, "status": "invalid", "message": "License key is required."}

    attempts = get_license_action_attempts("activate", window_minutes=60)
    if attempts >= 10:
        return {"ok": False, "status": "rate_limited", "message": "Too many activation attempts. Try later."}

    server = _resolve_server_url(server_url)
    settings = load_settings()
    device_meta = collect_device_details(
        owner_name=settings.get("owner_name", ""),
        lab_region=settings.get("lab_region", ""),
        email=settings.get("license_email", ""),
    )
    payload = {
        "licenseKey": key,
        "deviceFingerprint": _server_device_fingerprint_from_state({}),
        "planCode": _extract_plan_code_from_key(key),
        "ownerName": device_meta.get("ownerName", ""),
        "ownerEmail": device_meta.get("ownerEmail", ""),
        "desktopName": device_meta.get("systemName", ""),
    }
    try:
        response = _request_license_api("/api/licenses/activate", payload, server)
        lic_payload, signature, sig_alg = _extract_license_blob(response)
        state = _to_state(lic_payload, signature, key, expected_device_id=_stable_device_id(), signature_alg=sig_alg)
        _save_state(state)
        _save_snapshot_from_state(state, server_url=server)
        append_license_event("activate", "success", f"{state.get('plan_name')} until {state.get('expires_on')}")
        save_settings({"license_server_url": server})
        out = _status_from_state(state)
        save_license_cache(out.get("plan", "basic"), out.get("expires_on", ""), out.get("features", {}))
        return out
    except Exception as exc:
        err_msg = str(exc or "")
        if _is_rebind_recoverable_error(err_msg):
            try:
                append_license_event("activate", "retry_validate", err_msg)
                response = _request_license_api("/api/licenses/validate", payload, server)
                lic_payload, signature, sig_alg = _extract_license_blob(response)
                state = _to_state(lic_payload, signature, key, expected_device_id=_stable_device_id(), signature_alg=sig_alg)
                _save_state(state)
                _save_snapshot_from_state(state, server_url=server)
                append_license_event("activate", "success", "Recovered via validate endpoint.")
                out = _status_from_state(state)
                save_license_cache(out.get("plan", "basic"), out.get("expires_on", ""), out.get("features", {}))
                return out
            except Exception as retry_exc:
                append_license_event("activate", "failed", f"{err_msg} | retry failed: {retry_exc}")
                return {"ok": False, "status": "activation_failed", "message": _friendly_error(retry_exc)}

        append_license_event("activate", "failed", err_msg)
        return {"ok": False, "status": "activation_failed", "message": _friendly_error(exc)}


def validate_online(server_url="", public_key=""):
    try:
        state = _read_state()
    except Exception:
        state = {}
    key = str(state.get("license_key") or "").strip()
    if not key:
        return {"ok": False, "status": "missing", "message": "No activated license found."}

    server = _resolve_server_url(server_url)
    settings = load_settings()
    device_meta = collect_device_details(
        owner_name=settings.get("owner_name", ""),
        lab_region=settings.get("lab_region", ""),
        email=settings.get("license_email", ""),
    )
    payload = {
        "licenseKey": key,
        "deviceFingerprint": _server_device_fingerprint_from_state(state),
        "planCode": _extract_plan_code_from_key(key),
        "ownerName": device_meta.get("ownerName", ""),
        "ownerEmail": device_meta.get("ownerEmail", ""),
        "desktopName": device_meta.get("systemName", ""),
    }
    try:
        response = _request_license_api("/api/licenses/validate", payload, server)
        lic_payload, signature, sig_alg = _extract_license_blob(response)
        new_state = _to_state(lic_payload, signature, key, expected_device_id=_stable_device_id(), signature_alg=sig_alg)
        # keep anti-rollback anchor if present
        if state.get("last_seen_at"):
            new_state["last_seen_at"] = state["last_seen_at"]
        _save_state(new_state)
        _save_snapshot_from_state(new_state, server_url=server)
        append_license_event("validate", "success", "Online validation successful.")
        out = _status_from_state(new_state)
        save_license_cache(out.get("plan", "basic"), out.get("expires_on", ""), out.get("features", {}))
        return out
    except Exception as exc:
        err_msg = str(exc or "")
        # Self-heal when server-side device was reset from admin panel.
        if _is_rebind_recoverable_error(err_msg):
            try:
                append_license_event("validate", "retry_activate", err_msg)
                response = _request_license_api("/api/licenses/activate", payload, server)
                lic_payload, signature, sig_alg = _extract_license_blob(response)
                new_state = _to_state(lic_payload, signature, key, expected_device_id=_stable_device_id(), signature_alg=sig_alg)
                if state.get("last_seen_at"):
                    new_state["last_seen_at"] = state["last_seen_at"]
                _save_state(new_state)
                _save_snapshot_from_state(new_state, server_url=server)
                append_license_event("validate", "success", "Auto-rebound via activate endpoint.")
                out = _status_from_state(new_state)
                save_license_cache(out.get("plan", "basic"), out.get("expires_on", ""), out.get("features", {}))
                return out
            except Exception as retry_exc:
                append_license_event("validate", "failed", f"{err_msg} | retry failed: {retry_exc}")
                return {"ok": False, "status": "validation_failed", "message": _friendly_error(retry_exc)}

        append_license_event("validate", "failed", err_msg)
        return {"ok": False, "status": "validation_failed", "message": _friendly_error(exc)}


def renew_online(duration_days=30, server_url="", public_key=""):
    try:
        state = _read_state()
    except Exception:
        state = {}
    key = str(state.get("license_key") or "").strip()
    if not key:
        return {"ok": False, "status": "missing", "message": "No activated license found."}
    try:
        days = int(duration_days or 30)
    except Exception:
        days = 30

    server = _resolve_server_url(server_url)
    payload = {
        "licenseKey": key,
        "deviceFingerprint": _server_device_fingerprint_from_state(state),
        "durationDays": days,
        "planCode": _extract_plan_code_from_key(key),
    }
    try:
        response = _request_license_api("/api/licenses/renew", payload, server)
        lic_payload, signature, sig_alg = _extract_license_blob(response)
        new_state = _to_state(lic_payload, signature, key, expected_device_id=_stable_device_id(), signature_alg=sig_alg)
        if state.get("last_seen_at"):
            new_state["last_seen_at"] = state["last_seen_at"]
        _save_state(new_state)
        _save_snapshot_from_state(new_state, server_url=server)
        append_license_event("renew", "success", f"Renewed for {days} days")
        out = _status_from_state(new_state)
        save_license_cache(out.get("plan", "basic"), out.get("expires_on", ""), out.get("features", {}))
        return out
    except Exception as exc:
        append_license_event("renew", "failed", str(exc))
        return {"ok": False, "status": "renew_failed", "message": _friendly_error(exc)}


def suspend_online(server_url=""):
    try:
        state = _read_state()
    except Exception:
        state = {}
    key = str(state.get("license_key") or "").strip()
    if not key:
        return {"ok": False, "status": "missing", "message": "No activated license found."}
    server = _resolve_server_url(server_url)
    payload = {
        "licenseKey": key,
        "deviceFingerprint": _server_device_fingerprint_from_state(state),
        "planCode": _extract_plan_code_from_key(key),
    }
    try:
        _request_license_api("/api/licenses/suspend", payload, server)
        state["status"] = "suspended"
        _save_state(state)
        _save_snapshot_from_state(state, server_url=server)
        append_license_event("suspend", "success", "Suspended")
        return {
            "ok": True,
            "status": "suspended",
            "message": "License suspended.",
            "plan": state.get("plan", "basic"),
            "plan_name": state.get("plan_name", "Basic"),
            "features": state.get("features", PLAN_DEFAULTS["basic"]["features"]),
        }
    except Exception as exc:
        append_license_event("suspend", "failed", str(exc))
        return {"ok": False, "status": "suspend_failed", "message": _friendly_error(exc)}


def _run_cmd(cmd):
    try:
        out = subprocess.check_output(cmd, shell=True, stderr=subprocess.DEVNULL, timeout=5)
        lines = [x.strip() for x in out.decode("utf-8", errors="ignore").splitlines() if x.strip()]
        return lines[1] if len(lines) >= 2 else (lines[0] if lines else "")
    except Exception:
        return ""


def collect_device_details(owner_name="", lab_region="", email=""):
    host = socket.gethostname() or ""
    try:
        ip = socket.gethostbyname(host) if host else ""
    except Exception:
        ip = ""
    mac_raw = uuid.getnode()
    mac = ":".join(f"{(mac_raw >> ele) & 0xFF:02x}" for ele in range(40, -8, -8))
    disk_id = _run_cmd("wmic diskdrive get SerialNumber")
    motherboard_id = _run_cmd("wmic baseboard get SerialNumber")
    cpu_id = _run_cmd("wmic cpu get ProcessorId")
    fp = _stable_device_id()
    return {
        "ownerName": str(owner_name or "").strip(),
        "ownerEmail": str(email or "").strip(),
        "labRegion": str(lab_region or "").strip(),
        "fingerprint": fp,
        "deviceFingerprint": fp,
        "diskId": disk_id,
        "motherboardId": motherboard_id,
        "cpuId": cpu_id,
        "macAddress": mac,
        "systemName": host,
        "osVersion": platform.platform(),
        "ipAddress": ip,
        "userAgent": f"UniquePathLabReportGenerator/1.0.0 ({platform.system()})",
        "isActive": True,
    }


def sync_device_details(owner_name="", lab_region="", email="", server_url=""):
    server = _resolve_server_url(server_url)
    payload = collect_device_details(owner_name=owner_name, lab_region=lab_region, email=email)
    state = {}
    try:
        state = _read_state()
        key = str(state.get("license_key") or "").strip()
        if key:
            payload["licenseKey"] = key
            payload["planCode"] = _extract_plan_code_from_key(key)
            payload["deviceFingerprint"] = _server_device_fingerprint_from_state(state)
            payload["fingerprint"] = payload["deviceFingerprint"]
    except Exception:
        pass
    payload["owner_name"] = payload["ownerName"]
    payload["owner_email"] = payload["ownerEmail"]
    payload["lab_region"] = payload["labRegion"]

    last_err = ""
    for path in ("/api/devices/register", "/api/devices", "/api/licenses/device-sync", "/api/licenses/validate"):
        try:
            _request_license_api(path, payload, server)
            append_license_event("device_sync", "success", f"Synced via {path}")
            return {"ok": True, "status": "synced", "message": f"Device synced via {path}", "payload": payload}
        except Exception as exc:
            last_err = str(exc)
    append_license_event("device_sync", "failed", last_err)
    return {"ok": False, "status": "sync_failed", "message": last_err or "Device sync failed.", "payload": payload}


def issue_license(plan="basic", duration_type="monthly", device_id=None, issued_by="developer"):
    # Disabled in production-hard mode.
    raise RuntimeError("Local license issuing is disabled. Use website/admin portal.")


def save_license_text(license_text):
    # Backward compatibility no-op.
    return False


def load_license_text():
    return ""


def validate_license_text(license_text):
    return {"ok": False, "status": "disabled", "message": "Direct license text validation disabled."}
