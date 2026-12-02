import hashlib
import hmac
import secrets
import sqlite3
from datetime import datetime

from .utils import get_db_path


ROLE_RANK = {"viewer": 1, "technician": 2, "admin": 3}


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def hash_password(password, salt_hex=None, iterations=120_000):
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"pbkdf2_sha256${iterations}${salt.hex()}${key.hex()}"


def verify_password(password, stored_hash):
    try:
        algo, iters, salt_hex, digest_hex = (stored_hash or "").split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        check = hash_password(password, salt_hex=salt_hex, iterations=int(iters))
        return hmac.compare_digest(check, stored_hash)
    except Exception:
        return False


def bootstrap_admin_if_needed():
    with sqlite3.connect(get_db_path()) as con:
        cur = con.cursor()
        cur.execute("SELECT COUNT(*) FROM users")
        count = int(cur.fetchone()[0] or 0)
        if count > 0:
            return {"created": False}
        temp_password = secrets.token_urlsafe(8)
        cur.execute(
            """
            INSERT INTO users (username, password_hash, role, is_active, must_change_password, created_at, updated_at)
            VALUES (?, ?, 'admin', 1, 1, ?, ?)
            """,
            ("admin", hash_password(temp_password), _now(), _now()),
        )
        con.commit()
        return {"created": True, "username": "admin", "temp_password": temp_password}


def users_count():
    with sqlite3.connect(get_db_path()) as con:
        cur = con.cursor()
        cur.execute("SELECT COUNT(*) FROM users")
        return int(cur.fetchone()[0] or 0)


def setup_first_admin(username, password):
    u = (username or "").strip()
    p = password or ""
    if not u or not p:
        return {"ok": False, "message": "Username and password are required."}
    if len(p) < 6:
        return {"ok": False, "message": "Password must be at least 6 characters."}
    with sqlite3.connect(get_db_path()) as con:
        cur = con.cursor()
        cur.execute("SELECT COUNT(*) FROM users")
        count = int(cur.fetchone()[0] or 0)
        if count > 0:
            return {"ok": False, "message": "Users already exist. Setup is only for first run."}
        cur.execute(
            """
            INSERT INTO users (username, password_hash, role, is_active, must_change_password, created_at, updated_at)
            VALUES (?, ?, 'admin', 1, 0, ?, ?)
            """,
            (u, hash_password(p), _now(), _now()),
        )
        con.commit()
    return {"ok": True, "username": u}


def require_role(user_role, min_role):
    return ROLE_RANK.get((user_role or "").lower(), 0) >= ROLE_RANK.get(min_role, 999)
