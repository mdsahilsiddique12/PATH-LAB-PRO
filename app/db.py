import hashlib
import json
import sqlite3
from datetime import datetime, timedelta
from .utils import ensure_dirs, get_db_path
from .tests import TESTS


def init_db():
    ensure_dirs()
    with sqlite3.connect(get_db_path()) as con:
        cur = con.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS combined_reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                lab_number TEXT UNIQUE,
                name TEXT,
                age TEXT,
                age_unit TEXT,
                gender TEXT,
                referred_by TEXT,
                collection_date TEXT,
                reporting_date TEXT,
                tests TEXT,
                file_path TEXT,
                whatsapp_number TEXT,
                patient_email TEXT,
                drive_link TEXT,
                amount REAL,
                date_added TEXT,
                paymentmode TEXT
            )
            """
        )
        cur.execute(
            "CREATE INDEX IF NOT EXISTS idx_lab_number ON combined_reports(lab_number)"
        )
        cur.execute("CREATE INDEX IF NOT EXISTS idx_name ON combined_reports(name)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_date_added ON combined_reports(date_added)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_tests ON combined_reports(tests)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_paymentmode ON combined_reports(paymentmode)")
        cur.execute("PRAGMA table_info(combined_reports)")
        report_cols = {r[1] for r in cur.fetchall()}
        if "drive_link" not in report_cols:
            cur.execute("ALTER TABLE combined_reports ADD COLUMN drive_link TEXT")
        if "whatsapp_number" not in report_cols:
            cur.execute("ALTER TABLE combined_reports ADD COLUMN whatsapp_number TEXT")
        if "patient_email" not in report_cols:
            cur.execute("ALTER TABLE combined_reports ADD COLUMN patient_email TEXT")
        if "generated_by" not in report_cols:
            cur.execute("ALTER TABLE combined_reports ADD COLUMN generated_by TEXT")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_generated_by ON combined_reports(generated_by)")
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'viewer',
                is_active INTEGER NOT NULL DEFAULT 1,
                must_change_password INTEGER NOT NULL DEFAULT 0,
                created_at TEXT,
                updated_at TEXT
            )
            """
        )
        cur.execute("CREATE INDEX IF NOT EXISTS idx_users_username ON users(username)")
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS "Report Dispatch Center" (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dispatch_id TEXT UNIQUE NOT NULL,
                channel TEXT NOT NULL,
                recipient TEXT,
                patient_name TEXT,
                lab_number TEXT,
                report_path TEXT,
                status TEXT NOT NULL,
                detail TEXT,
                plan_key TEXT,
                sent_by TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        cur.execute('CREATE INDEX IF NOT EXISTS idx_rdc_channel_date ON "Report Dispatch Center"(channel, created_at)')
        cur.execute('CREATE INDEX IF NOT EXISTS idx_rdc_lab ON "Report Dispatch Center"(lab_number)')
        cur.execute("PRAGMA table_info(users)")
        user_cols = {r[1] for r in cur.fetchall()}
        if "recovery_key_hash" not in user_cols:
            cur.execute("ALTER TABLE users ADD COLUMN recovery_key_hash TEXT")
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS auth_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                login_at TEXT NOT NULL,
                logout_at TEXT,
                last_seen_at TEXT,
                is_active INTEGER NOT NULL DEFAULT 1,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                action TEXT NOT NULL,
                detail TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS report_metrics_daily (
                date_key TEXT PRIMARY KEY,
                patients_count INTEGER NOT NULL DEFAULT 0,
                revenue_total REAL NOT NULL DEFAULT 0,
                top_test_snapshot TEXT DEFAULT ''
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS license_actions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                action TEXT NOT NULL,
                status TEXT NOT NULL,
                detail TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        cur.execute("CREATE INDEX IF NOT EXISTS idx_license_actions_created_at ON license_actions(created_at)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_license_actions_action ON license_actions(action)")
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS license_plans (
                plan_key TEXT PRIMARY KEY,
                plan_name TEXT NOT NULL,
                device_limit INTEGER NOT NULL DEFAULT 1,
                features_json TEXT NOT NULL DEFAULT '{}',
                is_active INTEGER NOT NULL DEFAULT 1,
                updated_at TEXT NOT NULL
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS license_devices (
                device_fingerprint TEXT PRIMARY KEY,
                first_seen TEXT NOT NULL,
                last_seen TEXT NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 1
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS license_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                license_key_hash TEXT UNIQUE NOT NULL,
                status TEXT NOT NULL,
                expires_at TEXT,
                signature TEXT,
                user_external_id TEXT,
                plan_key TEXT,
                device_fingerprint TEXT,
                activation_date TEXT,
                last_validated TEXT,
                server_url TEXT,
                token TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        cur.execute("CREATE INDEX IF NOT EXISTS idx_license_records_status ON license_records(status)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_license_records_plan_key ON license_records(plan_key)")
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS license_activity_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                action TEXT NOT NULL,
                detail TEXT,
                ip_address TEXT,
                user_agent TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        cur.execute("CREATE INDEX IF NOT EXISTS idx_license_activity_created_at ON license_activity_logs(created_at)")
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS test_master_individual (
                test_key TEXT PRIMARY KEY,
                test_name TEXT NOT NULL,
                lower_limit REAL,
                upper_limit REAL,
                rate REAL NOT NULL DEFAULT 0,
                unit TEXT,
                is_user_modified INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS test_packs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL,
                description TEXT,
                price REAL NOT NULL DEFAULT 0,
                auto_price INTEGER NOT NULL DEFAULT 1,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT,
                updated_at TEXT
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS test_pack_tests (
                pack_id INTEGER NOT NULL,
                test_key TEXT NOT NULL,
                PRIMARY KEY (pack_id, test_key),
                FOREIGN KEY (pack_id) REFERENCES test_packs(id)
            )
            """
        )
        cur.execute("CREATE INDEX IF NOT EXISTS idx_test_packs_name ON test_packs(name)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_pack_tests_pack ON test_pack_tests(pack_id)")
        seed_test_master_defaults_if_missing(cur)
        con.commit()


def append_license_event(action, status, detail=""):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with sqlite3.connect(get_db_path()) as con:
        cur = con.cursor()
        cur.execute(
            "INSERT INTO license_actions (action, status, detail, created_at) VALUES (?, ?, ?, ?)",
            (str(action or "").strip(), str(status or "").strip(), str(detail or "").strip(), ts),
        )
        cur.execute(
            "INSERT INTO license_activity_logs (action, detail, ip_address, user_agent, created_at) VALUES (?, ?, ?, ?, ?)",
            (str(action or "").strip(), str(detail or "").strip(), "", "", ts),
        )
        con.commit()


def get_license_action_attempts(action, window_minutes=60):
    try:
        minutes = max(1, int(window_minutes or 60))
    except Exception:
        minutes = 60
    cutoff = (datetime.now() - timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M:%S")
    with sqlite3.connect(get_db_path()) as con:
        cur = con.cursor()
        cur.execute(
            "SELECT COUNT(*) FROM license_actions WHERE action = ? AND created_at >= ?",
            (str(action or "").strip(), cutoff),
        )
        row = cur.fetchone()
        return int((row or [0])[0] or 0)


def upsert_license_snapshot(snapshot):
    snap = snapshot or {}
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    plan_key = str(snap.get("plan") or "basic").strip().lower()
    plan_name = str(snap.get("plan_name") or plan_key.title()).strip()
    device_limit = int(snap.get("device_limit") or 1)
    features = snap.get("features") or {}
    device = str(snap.get("device_id") or "").strip()
    license_key = str(snap.get("license_key") or "").strip()
    token = str(snap.get("token") or "").strip()
    sig = str(snap.get("signature") or "").strip()
    if not sig and token:
        parts = token.split(".")
        if len(parts) == 3:
            sig = parts[2]
    key_hash = ""
    if license_key:
        key_hash = hashlib.sha256(license_key.encode("utf-8")).hexdigest()
    status = str(snap.get("status") or "pending").strip().lower()
    expires_at = str(snap.get("expires_on") or "").strip()
    activated_at = str(snap.get("verified_at") or now).strip()
    user_external_id = str(snap.get("user_id") or "").strip()
    server_url = str(snap.get("server_url") or "").strip()

    with sqlite3.connect(get_db_path()) as con:
        cur = con.cursor()
        cur.execute(
            """
            INSERT INTO license_plans (plan_key, plan_name, device_limit, features_json, is_active, updated_at)
            VALUES (?, ?, ?, ?, 1, ?)
            ON CONFLICT(plan_key) DO UPDATE SET
              plan_name=excluded.plan_name,
              device_limit=excluded.device_limit,
              features_json=excluded.features_json,
              updated_at=excluded.updated_at
            """,
            (plan_key, plan_name, device_limit, json.dumps(features), now),
        )
        if device:
            cur.execute(
                """
                INSERT INTO license_devices (device_fingerprint, first_seen, last_seen, is_active)
                VALUES (?, ?, ?, 1)
                ON CONFLICT(device_fingerprint) DO UPDATE SET
                  last_seen=excluded.last_seen,
                  is_active=1
                """,
                (device, now, now),
            )
        if key_hash:
            cur.execute(
                """
                INSERT INTO license_records (
                    license_key_hash, status, expires_at, signature, user_external_id, plan_key,
                    device_fingerprint, activation_date, last_validated, server_url, token, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(license_key_hash) DO UPDATE SET
                    status=excluded.status,
                    expires_at=excluded.expires_at,
                    signature=excluded.signature,
                    user_external_id=excluded.user_external_id,
                    plan_key=excluded.plan_key,
                    device_fingerprint=excluded.device_fingerprint,
                    activation_date=excluded.activation_date,
                    last_validated=excluded.last_validated,
                    server_url=excluded.server_url,
                    token=excluded.token,
                    updated_at=excluded.updated_at
                """,
                (
                    key_hash,
                    status,
                    expires_at,
                    sig,
                    user_external_id,
                    plan_key,
                    device,
                    activated_at,
                    now,
                    server_url,
                    token,
                    now,
                    now,
                ),
            )
        con.commit()


def insert_report(data):
    with sqlite3.connect(get_db_path()) as con:
        cur = con.cursor()
        cur.execute(
            """
            INSERT OR REPLACE INTO combined_reports (
                lab_number, name, age, age_unit, gender, referred_by,
                collection_date, reporting_date, tests, file_path, whatsapp_number, patient_email,
                amount, date_added, paymentmode, generated_by
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data.get("lab_number"),
                data.get("name"),
                data.get("age"),
                data.get("age_unit"),
                data.get("gender"),
                data.get("referred_by"),
                data.get("collection_date"),
                data.get("reporting_date"),
                data.get("tests"),
                data.get("file_path"),
                data.get("whatsapp_number"),
                data.get("patient_email"),
                data.get("amount"),
                data.get("date_added"),
                data.get("paymentmode"),
                data.get("generated_by"),
            ),
        )
        # Month-wise table
        month_table = _ensure_month_table(cur)
        combined_id = cur.execute(
            "SELECT id FROM combined_reports WHERE lab_number = ?",
            (data.get("lab_number"),),
        ).fetchone()
        combined_id = combined_id[0] if combined_id else None
        cur.execute(
            f"""
            INSERT OR REPLACE INTO {month_table} (
                lab_no, name, amount, date, paymentmode, link_to_combined_report_id
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                data.get("lab_number"),
                data.get("name"),
                data.get("amount"),
                data.get("date_added"),
                data.get("paymentmode"),
                combined_id,
            ),
        )
        con.commit()


def update_drive_link(lab_number, link):
    with sqlite3.connect(get_db_path()) as con:
        cur = con.cursor()
        cur.execute(
            "UPDATE combined_reports SET drive_link=? WHERE lab_number=?",
            (link, lab_number),
        )
        con.commit()


def get_summary():
    with sqlite3.connect(get_db_path()) as con:
        cur = con.cursor()
        cur.execute("SELECT COUNT(*), COALESCE(SUM(CAST(amount AS REAL)), 0) FROM combined_reports")
        count, total = cur.fetchone()
        return count or 0, total or 0.0


def get_recent_reports(limit=50):
    with sqlite3.connect(get_db_path()) as con:
        cur = con.cursor()
        cur.execute(
            """
            SELECT lab_number, name, reporting_date, tests, file_path, drive_link, whatsapp_number, patient_email
            FROM combined_reports
            ORDER BY id DESC
            LIMIT ?
            """,
            (int(limit),),
        )
        rows = cur.fetchall()
    items = []
    for row in rows:
        items.append(
            {
                "lab_number": row[0] or "",
                "name": row[1] or "",
                "date": row[2] or "",
                "tests": row[3] or "",
                "file_path": row[4] or "",
                "drive_link": row[5] or "",
                "whatsapp_number": row[6] or "",
                "patient_email": row[7] or "",
            }
        )
    return items


def get_recent_reports_page(page=1, page_size=10):
    page = max(1, int(page or 1))
    page_size = max(1, min(200, int(page_size or 10)))
    offset = (page - 1) * page_size
    with sqlite3.connect(get_db_path()) as con:
        cur = con.cursor()
        cur.execute("SELECT COUNT(*) FROM combined_reports")
        total_rows = int(cur.fetchone()[0] or 0)
        total_pages = max(1, (total_rows + page_size - 1) // page_size)
        if page > total_pages:
            page = total_pages
            offset = (page - 1) * page_size
        cur.execute(
            """
            SELECT lab_number, name, reporting_date, tests, file_path, drive_link, whatsapp_number, patient_email
            FROM combined_reports
            ORDER BY id DESC
            LIMIT ? OFFSET ?
            """,
            (page_size, offset),
        )
        rows = cur.fetchall()
    items = []
    for row in rows:
        items.append(
            {
                "lab_number": row[0] or "",
                "name": row[1] or "",
                "date": row[2] or "",
                "tests": row[3] or "",
                "file_path": row[4] or "",
                "drive_link": row[5] or "",
                "whatsapp_number": row[6] or "",
                "patient_email": row[7] or "",
            }
        )
    return {
        "rows": items,
        "page": page,
        "page_size": page_size,
        "total_rows": total_rows,
        "total_pages": total_pages,
    }


def get_revenue_summary(limit=12):
    month_tables = []
    with sqlite3.connect(get_db_path()) as con:
        cur = con.cursor()
        cur.execute(
            """
            SELECT name FROM sqlite_master
            WHERE type='table' AND name LIKE '%_REPORTS'
            ORDER BY name DESC
            """
        )
        month_tables = [r[0] for r in cur.fetchall()]
        month_tables = month_tables[: int(limit)]
        month_rows = []
        for table in month_tables:
            amount_col = _pick_amount_column(cur, table)
            cur.execute(
                f"SELECT COUNT(*), COALESCE(SUM(CAST({amount_col} AS REAL)), 0) FROM {table}"
            )
            count, total = cur.fetchone()
            month_name = _table_to_month_label(table)
            month_rows.append({"month": month_name, "count": count or 0, "total": total or 0.0})
    total_count, total_amount = get_summary()
    return {"total_count": total_count, "total_amount": total_amount, "months": month_rows}


def get_app_setting(key):
    k = str(key or "").strip()
    if not k:
        return None
    init_db()
    with sqlite3.connect(get_db_path()) as con:
        cur = con.cursor()
        cur.execute("SELECT value FROM app_settings WHERE key = ?", (k,))
        row = cur.fetchone()
        return row[0] if row else None


def set_app_setting(key, value):
    k = str(key or "").strip()
    if not k:
        return
    init_db()
    v = "" if value is None else str(value)
    with sqlite3.connect(get_db_path()) as con:
        cur = con.cursor()
        cur.execute(
            "INSERT INTO app_settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (k, v),
        )


def log_report_dispatch(
    channel,
    recipient="",
    patient_name="",
    lab_number="",
    report_path="",
    status="sent",
    detail="",
    plan_key="basic",
    sent_by="",
):
    init_db()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    seed = f"{channel}|{recipient}|{lab_number}|{report_path}|{now}"
    dispatch_id = hashlib.sha1(seed.encode("utf-8")).hexdigest()
    with sqlite3.connect(get_db_path()) as con:
        cur = con.cursor()
        cur.execute(
            """
            INSERT INTO "Report Dispatch Center" (
                dispatch_id, channel, recipient, patient_name, lab_number, report_path,
                status, detail, plan_key, sent_by, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                dispatch_id,
                str(channel or "").strip().lower(),
                str(recipient or "").strip(),
                str(patient_name or "").strip(),
                str(lab_number or "").strip(),
                str(report_path or "").strip(),
                str(status or "sent").strip().lower(),
                str(detail or "").strip(),
                str(plan_key or "basic").strip().lower(),
                str(sent_by or "").strip(),
                now,
                now,
            ),
        )
    return {"ok": True, "dispatch_id": dispatch_id}


def get_report_dispatch_daily_counts(date_key=None):
    init_db()
    day = str(date_key or datetime.now().strftime("%Y-%m-%d")).strip()
    out = {"whatsapp_sent": 0, "email_sent": 0, "total_sent": 0}
    with sqlite3.connect(get_db_path()) as con:
        cur = con.cursor()
        cur.execute(
            """
            SELECT channel, COUNT(*)
            FROM "Report Dispatch Center"
            WHERE date(created_at)=date(?) AND status='sent'
            GROUP BY channel
            """,
            (day,),
        )
        for ch, cnt in cur.fetchall():
            key = str(ch or "").strip().lower()
            if key == "whatsapp":
                out["whatsapp_sent"] = int(cnt or 0)
            elif key == "email":
                out["email_sent"] = int(cnt or 0)
        out["total_sent"] = out["whatsapp_sent"] + out["email_sent"]
    return out


def get_report_dispatch_recent(limit=80):
    init_db()
    n = max(1, min(300, int(limit or 80)))
    rows = []
    with sqlite3.connect(get_db_path()) as con:
        cur = con.cursor()
        cur.execute(
            """
            SELECT dispatch_id, channel, recipient, patient_name, lab_number, report_path,
                   status, detail, plan_key, sent_by, created_at, updated_at
            FROM "Report Dispatch Center"
            ORDER BY datetime(updated_at) DESC, id DESC
            LIMIT ?
            """,
            (n,),
        )
        for r in cur.fetchall():
            rows.append(
                {
                    "dispatch_id": r[0],
                    "channel": r[1],
                    "recipient": r[2],
                    "patient_name": r[3],
                    "lab_number": r[4],
                    "report_path": r[5],
                    "status": r[6],
                    "detail": r[7],
                    "plan_key": r[8],
                    "sent_by": r[9],
                    "created_at": r[10],
                    "updated_at": r[11],
                }
            )
    return rows


def _table_to_month_label(table_name):
    # Input format: FEBRUARY_2026_REPORTS
    try:
        parts = str(table_name).split("_")
        if len(parts) >= 3:
            month = parts[0].capitalize()
            year = parts[1]
            return f"{month} {year}"
    except Exception:
        pass
    return str(table_name)


def get_analytics_summary(days=30):
    days = max(1, int(days or 30))
    with sqlite3.connect(get_db_path()) as con:
        cur = con.cursor()
        cur.execute(
            """
            SELECT COUNT(*), COALESCE(SUM(CAST(amount AS REAL)), 0)
            FROM combined_reports
            WHERE date(date_added) >= date('now', ?)
            """,
            (f"-{days} day",),
        )
        total_patients, total_revenue = cur.fetchone()
        total_patients = int(total_patients or 0)
        total_revenue = float(total_revenue or 0.0)
        avg_revenue_per_day = round(total_revenue / days, 2)

        cur.execute(
            """
            SELECT date(date_added) as d, COUNT(*) as c
            FROM combined_reports
            WHERE date(date_added) >= date('now', ?)
            GROUP BY d
            ORDER BY d
            """,
            (f"-{days} day",),
        )
        daily = [{"date": r[0], "count": int(r[1] or 0)} for r in cur.fetchall()]

        cur.execute(
            """
            SELECT substr(date_added,1,7) as m, COALESCE(SUM(CAST(amount AS REAL)),0) as t
            FROM combined_reports
            WHERE date(date_added) >= date('now', ?)
            GROUP BY m
            ORDER BY m
            """,
            (f"-{days} day",),
        )
        monthly = [{"month": r[0], "total": float(r[1] or 0.0)} for r in cur.fetchall()]

        cur.execute(
            """
            SELECT tests FROM combined_reports
            WHERE date(date_added) >= date('now', ?)
            """,
            (f"-{days} day",),
        )
        counter = {}
        for row in cur.fetchall():
            tests = [t.strip() for t in str(row[0] or "").split(",") if t.strip()]
            for t in tests:
                counter[t] = counter.get(t, 0) + 1
        top_tests = sorted(counter.items(), key=lambda x: x[1], reverse=True)[:5]
        most_performed_test = top_tests[0][0] if top_tests else "-"
        top_tests_out = [{"test": t, "count": c} for t, c in top_tests]

    return {
        "days": days,
        "total_patients": total_patients,
        "total_revenue": round(total_revenue, 2),
        "avg_revenue_per_day": avg_revenue_per_day,
        "most_performed_test": most_performed_test,
        "daily_patient_trend": daily,
        "monthly_revenue": monthly,
        "top_tests": top_tests_out,
    }


_REVENUE_INTEL_CACHE = {}


def _parse_iso_date(v):
    s = str(v or "").strip()
    if not s:
        return None
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except Exception:
        return None


def _resolve_range(range_key="30d", start_date=None, end_date=None):
    today = datetime.now().date()
    key = str(range_key or "30d").strip().lower()
    if key == "custom":
        s = _parse_iso_date(start_date)
        e = _parse_iso_date(end_date)
        if not s or not e:
            e = today
            s = e - timedelta(days=29)
    elif key == "7d":
        e = today
        s = e - timedelta(days=6)
    elif key == "this_month":
        e = today
        s = e.replace(day=1)
    elif key == "this_year":
        e = today
        s = e.replace(month=1, day=1)
    else:
        e = today
        s = e - timedelta(days=29)
        key = "30d"
    if s > e:
        s, e = e, s
    span = (e - s).days + 1
    prev_end = s - timedelta(days=1)
    prev_start = prev_end - timedelta(days=span - 1)
    return {
        "range_key": key,
        "start": s,
        "end": e,
        "prev_start": prev_start,
        "prev_end": prev_end,
        "days": span,
    }


def _fetch_reports(cur, start_d, end_d, role="viewer", username=None):
    clauses = ["date(date_added) >= ? AND date(date_added) <= ?"]
    params = [start_d.strftime("%Y-%m-%d"), end_d.strftime("%Y-%m-%d")]
    role = (role or "viewer").lower()
    if role == "technician":
        clauses.append("COALESCE(generated_by,'') = ?")
        params.append((username or "").strip())
    sql = (
        "SELECT date(date_added), COALESCE(CAST(amount AS REAL),0), "
        "COALESCE(tests,''), COALESCE(paymentmode,''), COALESCE(generated_by,'') "
        "FROM combined_reports WHERE " + " AND ".join(clauses)
    )
    cur.execute(sql, tuple(params))
    return cur.fetchall()


def _aggregate_tests(rows):
    test_agg = {}
    for d, amount, tests, _, _ in rows:
        tokens = [t.strip() for t in str(tests or "").split(",") if t.strip()]
        if not tokens:
            continue
        share = float(amount or 0.0) / max(1, len(tokens))
        for t in tokens:
            entry = test_agg.setdefault(t, {"count": 0, "revenue": 0.0})
            entry["count"] += 1
            entry["revenue"] += share
    return test_agg


def _aggregate_technicians(rows):
    tech = {}
    for _, amount, _, _, generated_by in rows:
        name = str(generated_by or "").strip() or "Unknown"
        entry = tech.setdefault(name, {"reports": 0, "revenue": 0.0})
        entry["reports"] += 1
        entry["revenue"] += float(amount or 0.0)
    return tech


def _daily_revenue_series(start_d, end_d, rows):
    by_day = {}
    for d, amount, _, _, _ in rows:
        by_day[d] = by_day.get(d, 0.0) + float(amount or 0.0)
    out = []
    cur = start_d
    while cur <= end_d:
        k = cur.strftime("%Y-%m-%d")
        out.append({"date": k, "total": round(by_day.get(k, 0.0), 2)})
        cur += timedelta(days=1)
    return out


def _daily_count_series(start_d, end_d, rows):
    by_day = {}
    for d, _, _, _, _ in rows:
        by_day[d] = by_day.get(d, 0) + 1
    out = []
    cur = start_d
    while cur <= end_d:
        k = cur.strftime("%Y-%m-%d")
        out.append({"date": k, "count": int(by_day.get(k, 0))})
        cur += timedelta(days=1)
    return out


def _growth_payload(current_total, previous_total):
    current_total = float(current_total or 0.0)
    previous_total = float(previous_total or 0.0)
    if previous_total <= 0.0:
        if current_total > 0.0:
            return {"label": "New Growth Period", "value": None, "direction": "up"}
        return {"label": "0.00%", "value": 0.0, "direction": "flat"}
    pct = ((current_total - previous_total) / previous_total) * 100.0
    if pct > 0:
        direction = "up"
    elif pct < 0:
        direction = "down"
    else:
        direction = "flat"
    return {"label": f"{pct:.2f}%", "value": round(pct, 2), "direction": direction}


def _build_role_clause(role, username):
    clauses = []
    params = []
    if role == "technician":
        clauses.append("generated_by = ?")
        params.append(str(username or "").strip())
    return clauses, params


def _parse_age_value(value):
    txt = str(value or "").strip()
    num = ""
    for ch in txt:
        if ch.isdigit():
            num += ch
        elif num:
            break
    if not num:
        return None
    try:
        return int(num)
    except Exception:
        return None


def _age_bucket(age_val):
    if age_val is None:
        return None
    if age_val <= 18:
        return "0-18"
    if age_val <= 35:
        return "19-35"
    if age_val <= 55:
        return "36-55"
    return "56+"


def _forecast_next(daily_series):
    points = [float(x.get("total") or 0.0) for x in (daily_series or [])]
    if len(points) < 2:
        return None
    n = min(7, len(points) - 1)
    deltas = []
    for i in range(-n, 0):
        deltas.append(points[i] - points[i - 1])
    slope = sum(deltas) / max(1, len(deltas))
    projected = max(0.0, points[-1] + slope)
    return round(projected, 2)


def get_revenue_intelligence(
    range_key="30d",
    start_date=None,
    end_date=None,
    role="viewer",
    username=None,
    test_search="",
    test_sort="revenue_desc",
    test_page=1,
    test_page_size=10,
):
    bounds = _resolve_range(range_key, start_date, end_date)
    test_page = max(1, int(test_page or 1))
    test_page_size = max(1, min(200, int(test_page_size or 10)))
    role = (role or "viewer").lower()
    username = (username or "").strip()

    with sqlite3.connect(get_db_path()) as con:
        cur = con.cursor()
        cur.execute("SELECT COUNT(*), COALESCE(MAX(date_added),'') FROM combined_reports")
        total_rows_all, max_date_all = cur.fetchone()
        total_rows_all = int(total_rows_all or 0)
        data_sig = f"{total_rows_all}|{max_date_all}"
        cache_key = (
            role,
            username,
            bounds["range_key"],
            bounds["start"].strftime("%Y-%m-%d"),
            bounds["end"].strftime("%Y-%m-%d"),
            str(test_search or "").lower().strip(),
            str(test_sort or "revenue_desc"),
            test_page,
            test_page_size,
            data_sig,
        )
        if total_rows_all > 10000 and cache_key in _REVENUE_INTEL_CACHE:
            return _REVENUE_INTEL_CACHE[cache_key]

        rows = _fetch_reports(cur, bounds["start"], bounds["end"], role=role, username=username)
        prev_rows = _fetch_reports(cur, bounds["prev_start"], bounds["prev_end"], role=role, username=username)

        start_s = bounds["start"].strftime("%Y-%m-%d")
        end_s = bounds["end"].strftime("%Y-%m-%d")
        role_clauses, role_params = _build_role_clause(role, username)
        base_where = "date(date_added) >= ? AND date(date_added) <= ?"
        where = base_where + (" AND " + " AND ".join(role_clauses) if role_clauses else "")
        base_params = [start_s, end_s] + role_params

        cur.execute(f"SELECT name, COUNT(*) FROM combined_reports WHERE {where} GROUP BY name", tuple(base_params))
        new_patients = 0
        returning_patients = 0
        unique_patients = 0
        for name, cnt in cur.fetchall():
            if not str(name or "").strip():
                continue
            unique_patients += 1
            if int(cnt or 0) > 1:
                returning_patients += 1
            else:
                new_patients += 1

        cur.execute(f"SELECT age FROM combined_reports WHERE {where}", tuple(base_params))
        age_groups = {"0-18": 0, "19-35": 0, "36-55": 0, "56+": 0}
        for (age_raw,) in cur.fetchall():
            age_val = _parse_age_value(age_raw)
            bucket = _age_bucket(age_val)
            if bucket:
                age_groups[bucket] = age_groups.get(bucket, 0) + 1

        cur.execute(
            f"SELECT date(date_added), strftime('%H', date_added), COUNT(*) FROM combined_reports WHERE {where} GROUP BY date(date_added), strftime('%H', date_added)",
            tuple(base_params),
        )
        heatmap_rows = [
            {"date": d or "", "hour": int(h or 0), "count": int(c or 0)}
            for d, h, c in cur.fetchall()
        ]

        cur.execute(
            f"SELECT strftime('%H', date_added), COUNT(*) FROM combined_reports WHERE {where} GROUP BY strftime('%H', date_added)",
            tuple(base_params),
        )
        hourly_counts = {int(h or 0): int(c or 0) for h, c in cur.fetchall()}

    total_revenue = round(sum(float(r[1] or 0.0) for r in rows), 2)
    total_reports = len(rows)
    avg_per_day = round(total_revenue / max(1, bounds["days"]), 2)
    prev_total = round(sum(float(r[1] or 0.0) for r in prev_rows), 2)
    growth = _growth_payload(total_revenue, prev_total)

    daily_revenue = _daily_revenue_series(bounds["start"], bounds["end"], rows)
    daily_counts = _daily_count_series(bounds["start"], bounds["end"], rows)
    prev_daily = _daily_revenue_series(bounds["prev_start"], bounds["prev_end"], prev_rows)

    test_curr = _aggregate_tests(rows)
    test_prev = _aggregate_tests(prev_rows)
    by_test_rows = []
    for test_name, agg in test_curr.items():
        prev_rev = float((test_prev.get(test_name) or {}).get("revenue") or 0.0)
        trend = _growth_payload(float(agg["revenue"]), prev_rev)
        contrib = (float(agg["revenue"]) / total_revenue * 100.0) if total_revenue > 0 else 0.0
        by_test_rows.append(
            {
                "test_name": test_name,
                "count": int(agg["count"]),
                "total_revenue": round(float(agg["revenue"]), 2),
                "contribution_pct": round(contrib, 2),
                "trend": trend,
            }
        )

    search = str(test_search or "").strip().lower()
    if search:
        by_test_rows = [r for r in by_test_rows if search in r["test_name"].lower()]

    sort_key = str(test_sort or "revenue_desc").strip().lower()
    reverse = sort_key.endswith("_desc")
    if sort_key.startswith("name_"):
        by_test_rows.sort(key=lambda x: x["test_name"].lower(), reverse=reverse)
    elif sort_key.startswith("count_"):
        by_test_rows.sort(key=lambda x: x["count"], reverse=reverse)
    elif sort_key.startswith("contribution_"):
        by_test_rows.sort(key=lambda x: x["contribution_pct"], reverse=reverse)
    elif sort_key.startswith("trend_"):
        by_test_rows.sort(key=lambda x: (x["trend"]["value"] if x["trend"]["value"] is not None else 10**9), reverse=reverse)
    else:
        by_test_rows.sort(key=lambda x: x["total_revenue"], reverse=reverse)

    bt_total = len(by_test_rows)
    bt_pages = max(1, (bt_total + test_page_size - 1) // test_page_size)
    if test_page > bt_pages:
        test_page = bt_pages
    bt_offset = (test_page - 1) * test_page_size
    by_test_page = by_test_rows[bt_offset : bt_offset + test_page_size]

    tech_rows = []
    if role != "viewer":
        tech_agg = _aggregate_technicians(rows)
        ordered = sorted(tech_agg.items(), key=lambda x: x[1]["revenue"], reverse=True)
        for idx, (name, agg) in enumerate(ordered, start=1):
            contrib = (agg["revenue"] / total_revenue * 100.0) if total_revenue > 0 else 0.0
            badge = "Gold" if idx == 1 else ("Silver" if idx == 2 else ("Bronze" if idx == 3 else f"#{idx}"))
            tech_rows.append(
                {
                    "technician": name,
                    "reports": int(agg["reports"]),
                    "total_revenue": round(float(agg["revenue"]), 2),
                    "contribution_pct": round(contrib, 2),
                    "rank_badge": badge,
                }
            )
        if role == "technician":
            tech_rows = [r for r in tech_rows if r["technician"] == (username or "").strip()]

    payment_agg = {}
    for _, amount, _, payment_mode, _ in rows:
        name = str(payment_mode or "").strip() or "NA"
        payment_agg[name] = payment_agg.get(name, 0.0) + float(amount or 0.0)
    by_payment = []
    for name, amt in sorted(payment_agg.items(), key=lambda x: x[1], reverse=True):
        pct = (amt / total_revenue * 100.0) if total_revenue > 0 else 0.0
        by_payment.append({"mode": name, "total_revenue": round(amt, 2), "pct": round(pct, 2)})

    top_test = by_test_rows[0]["test_name"] if by_test_rows else "-"
    top_tech = tech_rows[0]["technician"] if tech_rows else "-"
    dominant_payment = by_payment[0]["mode"] if by_payment else "-"
    all_time_count, all_time_revenue = get_summary()

    total_tests_done = sum(int(x.get("count") or 0) for x in test_curr.values())
    avg_rev_per_patient = round(total_revenue / unique_patients, 2) if unique_patients > 0 else 0.0
    top3 = [x["test_name"] for x in by_test_rows[:3]]
    weekday_totals = {}
    for d, amount, _, _, _ in rows:
        try:
            wk = datetime.strptime(d, "%Y-%m-%d").strftime("%A")
        except Exception:
            wk = "Unknown"
        weekday_totals[wk] = weekday_totals.get(wk, 0.0) + float(amount or 0.0)
    peak_weekday = "-"
    if weekday_totals:
        peak_weekday = sorted(weekday_totals.items(), key=lambda x: x[1], reverse=True)[0][0]

    by_time = {"Morning": 0, "Afternoon": 0, "Evening": 0, "Night": 0}
    for hour, count in hourly_counts.items():
        if 6 <= hour <= 11:
            by_time["Morning"] += count
        elif 12 <= hour <= 16:
            by_time["Afternoon"] += count
        elif 17 <= hour <= 21:
            by_time["Evening"] += count
        else:
            by_time["Night"] += count

    insights = []
    if role == "admin":
        growth_text = growth["label"]
        if growth["value"] is not None:
            if growth["value"] >= 0:
                insights.append({"severity": "good", "icon": "up", "text": f"Revenue increased by {growth_text} compared to previous period."})
            else:
                insights.append({"severity": "warn", "icon": "down", "text": f"Revenue decreased by {growth_text} compared to previous period."})
        else:
            insights.append({"severity": "good", "icon": "spark", "text": "Revenue is in a new growth period."})
        if top_test != "-":
            test_share = by_test_rows[0]["contribution_pct"] if by_test_rows else 0.0
            insights.append({"severity": "info", "icon": "test", "text": f"{top_test} contributes {test_share:.2f}% of selected-period revenue."})
        if top_tech != "-":
            insights.append({"severity": "info", "icon": "user", "text": f"{top_tech} is top technician by revenue contribution."})
        if peak_weekday != "-":
            insights.append({"severity": "info", "icon": "calendar", "text": f"{peak_weekday} is the peak revenue day."})
        if dominant_payment != "-":
            insights.append({"severity": "info", "icon": "pay", "text": f"{dominant_payment} is the most used payment mode."})

    forecast = None
    if role == "admin":
        projected = _forecast_next(daily_revenue)
        if projected is not None:
            next_date = (bounds["end"] + timedelta(days=1)).strftime("%Y-%m-%d")
            forecast = {"date": next_date, "value": projected, "label": "Projected"}

    out = {
        "range": {
            "key": bounds["range_key"],
            "start": bounds["start"].strftime("%Y-%m-%d"),
            "end": bounds["end"].strftime("%Y-%m-%d"),
            "days": bounds["days"],
            "previous_start": bounds["prev_start"].strftime("%Y-%m-%d"),
            "previous_end": bounds["prev_end"].strftime("%Y-%m-%d"),
        },
        "kpis": {
            "all_time_revenue": round(float(all_time_revenue or 0.0), 2),
            "selected_revenue": round(total_revenue, 2),
            "growth": growth,
            "highest_earning_test": top_test,
            "top_technician": top_tech if role == "admin" else (username if role == "technician" else "-"),
            "dominant_payment_mode": dominant_payment,
            "all_time_reports": int(all_time_count or 0),
            "selected_reports": int(total_reports),
        },
        "overview": {
            "trend": daily_revenue,
            "daily_counts": daily_counts,
            "previous_trend": prev_daily,
            "report_count": int(total_reports),
            "avg_revenue_per_day": avg_per_day,
            "top3_tests": top3,
            "total_tests": int(total_tests_done),
            "unique_patients": int(unique_patients),
            "avg_rev_per_patient": avg_rev_per_patient,
            "peak_day": peak_weekday,
            "by_time": by_time,
        },
        "by_test": {
            "rows": by_test_page,
            "page": test_page,
            "page_size": test_page_size,
            "total_rows": bt_total,
            "total_pages": bt_pages,
        },
        "by_technician": tech_rows,
        "by_payment_mode": by_payment,
        "insights": insights,
        "forecast": forecast,
        "role": role,
        "patient_stats": {
            "unique": int(unique_patients),
            "new": int(new_patients),
            "returning": int(returning_patients),
            "avg_visits": round(total_reports / unique_patients, 2) if unique_patients > 0 else 0.0,
            "age_groups": age_groups,
        },
        "activity": {
            "hourly": [{"hour": h, "count": hourly_counts.get(h, 0)} for h in range(24)],
            "heatmap": heatmap_rows,
        },
    }

    if total_rows_all > 10000:
        _REVENUE_INTEL_CACHE[cache_key] = out
    return out


def _ensure_month_table(cur):
    dt = datetime.now()
    month_name = dt.strftime("%B").upper()
    table = f"{month_name}_{dt.year}_REPORTS"
    cur.execute(
        f"""
        CREATE TABLE IF NOT EXISTS {table} (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            lab_no TEXT NOT NULL,
            name TEXT NOT NULL,
            amount REAL DEFAULT 0,
            date TEXT NOT NULL,
            paymentmode TEXT NOT NULL,
            link_to_combined_report_id INTEGER,
            FOREIGN KEY (link_to_combined_report_id) REFERENCES combined_reports(id)
        )
        """
    )
    return table


def _pick_amount_column(cur, table):
    cur.execute(f"PRAGMA table_info({table})")
    cols = [row[1] for row in cur.fetchall()]
    for candidate in ("amount", "Amount", "total_amount", "fees", "price"):
        if candidate in cols:
            return candidate
    return "0"


def _parse_default_range(ref_text):
    t = str(ref_text or "").strip()
    if not t:
        return None, None
    nums = []
    token = ""
    for ch in t:
        if ch.isdigit() or ch in ".-":
            token += ch
        else:
            if token not in ("", "-", "."):
                try:
                    nums.append(float(token))
                except Exception:
                    pass
            token = ""
    if token not in ("", "-", "."):
        try:
            nums.append(float(token))
        except Exception:
            pass
    if len(nums) >= 2:
        return nums[0], nums[1]
    if "<" in t and nums:
        return None, nums[0]
    if ">" in t and nums:
        return nums[0], None
    return None, None


def _extract_default_unit(ref_text):
    t = str(ref_text or "").strip()
    if not t:
        return ""
    # Keep suffix after last numeric token as rough unit.
    split_idx = 0
    for i, ch in enumerate(t):
        if ch.isdigit():
            split_idx = i
    if split_idx == 0:
        return ""
    return t[split_idx + 1 :].strip(" -")


def seed_test_master_defaults_if_missing(cur=None):
    own_conn = False
    if cur is None:
        own_conn = True
        con = sqlite3.connect(get_db_path())
        cur = con.cursor()
    try:
        for test_key, test_def in TESTS.items():
            # Individual-only seed: skip combined keys with '+'
            if "+" in test_key:
                continue
            lower = None
            upper = None
            unit = ""
            for section in test_def.sections:
                for _, key, ref in section.rows:
                    if not key or not ref:
                        continue
                    lo, hi = _parse_default_range(ref)
                    if lower is None and lo is not None:
                        lower = lo
                    if upper is None and hi is not None:
                        upper = hi
                    if not unit:
                        unit = _extract_default_unit(ref)
            cur.execute(
                """
                INSERT OR IGNORE INTO test_master_individual
                (test_key, test_name, lower_limit, upper_limit, rate, unit, is_user_modified, updated_at)
                VALUES (?, ?, ?, ?, 0, ?, 0, ?)
                """,
                (
                    test_key,
                    test_def.name,
                    lower,
                    upper,
                    unit,
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                ),
            )
        if own_conn:
            con.commit()
    finally:
        if own_conn:
            con.close()


def get_test_master_rows():
    with sqlite3.connect(get_db_path()) as con:
        cur = con.cursor()
        cur.execute(
            """
            SELECT test_key, test_name, lower_limit, upper_limit, rate, unit, is_user_modified, updated_at
            FROM test_master_individual
            ORDER BY test_name
            """
        )
        rows = cur.fetchall()
    return [
        {
            "test_key": r[0],
            "test_name": r[1],
            "lower_limit": r[2],
            "upper_limit": r[3],
            "rate": float(r[4] or 0),
            "unit": r[5] or "",
            "is_user_modified": bool(r[6]),
            "updated_at": r[7] or "",
        }
        for r in rows
    ]


def save_test_master_rows(rows):
    rows = rows or []
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with sqlite3.connect(get_db_path()) as con:
        cur = con.cursor()
        for row in rows:
            key = (row.get("test_key") or "").strip()
            if not key:
                continue
            cur.execute(
                """
                INSERT INTO test_master_individual
                (test_key, test_name, lower_limit, upper_limit, rate, unit, is_user_modified, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, 1, ?)
                ON CONFLICT(test_key) DO UPDATE SET
                    test_name=excluded.test_name,
                    lower_limit=excluded.lower_limit,
                    upper_limit=excluded.upper_limit,
                    rate=excluded.rate,
                    unit=excluded.unit,
                    is_user_modified=1,
                    updated_at=excluded.updated_at
                """,
                (
                    key,
                    row.get("test_name") or key,
                    row.get("lower_limit"),
                    row.get("upper_limit"),
                    float(row.get("rate") or 0),
                    row.get("unit") or "",
                    now,
                ),
            )
        con.commit()


def get_test_packs(include_inactive=False):
    with sqlite3.connect(get_db_path()) as con:
        cur = con.cursor()
        query = """
            SELECT id, name, description, price, auto_price, is_active, created_at, updated_at
            FROM test_packs
        """
        if not include_inactive:
            query += " WHERE is_active = 1"
        query += " ORDER BY name"
        cur.execute(query)
        rows = cur.fetchall()
        if not rows:
            return []
        pack_ids = [r[0] for r in rows]
        placeholders = ",".join(["?"] * len(pack_ids))
        cur.execute(
            f"SELECT pack_id, test_key FROM test_pack_tests WHERE pack_id IN ({placeholders})",
            pack_ids,
        )
        test_rows = cur.fetchall()
    tests_by_pack = {}
    for pid, key in (test_rows or []):
        tests_by_pack.setdefault(pid, []).append(key)
    return [
        {
            "id": r[0],
            "name": r[1],
            "description": r[2] or "",
            "price": float(r[3] or 0),
            "auto_price": bool(r[4]),
            "is_active": bool(r[5]),
            "created_at": r[6] or "",
            "updated_at": r[7] or "",
            "tests": tests_by_pack.get(r[0], []),
        }
        for r in rows
    ]


def save_test_pack(pack):
    pack = pack or {}
    pack_id = pack.get("id")
    name = str(pack.get("name") or "").strip()
    if not name:
        raise ValueError("Pack name required.")
    description = str(pack.get("description") or "").strip()
    price = float(pack.get("price") or 0)
    auto_price = 1 if pack.get("auto_price", True) else 0
    is_active = 1 if pack.get("is_active", True) else 0
    tests = [str(t or "").strip() for t in (pack.get("tests") or []) if str(t or "").strip()]
    # De-duplicate while preserving order
    seen = set()
    tests = [t for t in tests if not (t in seen or seen.add(t))]
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    with sqlite3.connect(get_db_path()) as con:
        cur = con.cursor()
        if pack_id:
            cur.execute(
                """
                UPDATE test_packs
                SET name = ?, description = ?, price = ?, auto_price = ?, is_active = ?, updated_at = ?
                WHERE id = ?
                """,
                (name, description, price, auto_price, is_active, now, pack_id),
            )
        else:
            cur.execute(
                """
                INSERT INTO test_packs (name, description, price, auto_price, is_active, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (name, description, price, auto_price, is_active, now, now),
            )
            pack_id = cur.lastrowid
        cur.execute("DELETE FROM test_pack_tests WHERE pack_id = ?", (pack_id,))
        for test_key in tests:
            cur.execute(
                "INSERT OR IGNORE INTO test_pack_tests (pack_id, test_key) VALUES (?, ?)",
                (pack_id, test_key),
            )
        con.commit()
    return pack_id


def set_test_pack_active(pack_id, active):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with sqlite3.connect(get_db_path()) as con:
        cur = con.cursor()
        cur.execute(
            "UPDATE test_packs SET is_active = ?, updated_at = ? WHERE id = ?",
            (1 if active else 0, now, int(pack_id)),
        )
        con.commit()


_COMBO_RATE_ALIASES = {
    "HBS": "HB",
    "F": "FAST",
}


def _lookup_rate_for_part(cur, part_key):
    key = str(part_key or "").strip()
    if not key:
        return 0.0
    cur.execute("SELECT COALESCE(rate,0) FROM test_master_individual WHERE test_key = ?", (key,))
    row = cur.fetchone()
    if row is not None:
        return float(row[0] or 0.0)
    alias = _COMBO_RATE_ALIASES.get(key.upper())
    if alias:
        cur.execute("SELECT COALESCE(rate,0) FROM test_master_individual WHERE test_key = ?", (alias,))
        alias_row = cur.fetchone()
        if alias_row is not None:
            return float(alias_row[0] or 0.0)
    return 0.0


def get_total_amount_for_tests(test_keys):
    test_keys = [str(t or "").strip() for t in (test_keys or []) if str(t or "").strip()]
    if not test_keys:
        return 0.0
    with sqlite3.connect(get_db_path()) as con:
        cur = con.cursor()
        total = 0.0
        for key in test_keys:
            if "+" in key:
                parts = [p.strip() for p in key.split("+") if p.strip()]
                for part in parts:
                    total += _lookup_rate_for_part(cur, part)
            else:
                total += _lookup_rate_for_part(cur, key)
    return round(total, 2)
