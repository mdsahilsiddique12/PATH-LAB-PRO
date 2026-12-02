import os
import sqlite3
import zipfile
from datetime import datetime
from pathlib import Path

from .utils import COUNTER_FILE, SETTINGS_FILE, get_backup_dir, get_db_path, load_settings


def _backup_name(dt=None):
    dt = dt or datetime.now()
    return f"backup_{dt.strftime('%Y_%m_%d')}.zip"


def list_backups():
    folder = get_backup_dir()
    folder.mkdir(parents=True, exist_ok=True)
    items = []
    for p in sorted(folder.glob("backup_*.zip"), reverse=True):
        st = p.stat()
        items.append(
            {
                "name": p.name,
                "path": str(p),
                "size": st.st_size,
                "modified": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
            }
        )
    return items


def create_backup_now():
    settings = load_settings()
    folder = get_backup_dir()
    folder.mkdir(parents=True, exist_ok=True)
    backup_file = folder / _backup_name()
    db_path = get_db_path()
    with zipfile.ZipFile(backup_file, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        if db_path.exists():
            zf.write(db_path, arcname="combined_reports.sqlite3")
        if SETTINGS_FILE.exists():
            zf.write(SETTINGS_FILE, arcname="settings.json")
        if COUNTER_FILE.exists():
            zf.write(COUNTER_FILE, arcname="lab_counter.txt")
    prune_backups(int(settings.get("backup_retention_days") or 30))
    return str(backup_file)


def prune_backups(retention_days=30):
    items = list_backups()
    for item in items[retention_days:]:
        try:
            Path(item["path"]).unlink(missing_ok=True)
        except Exception:
            pass


def run_daily_backup_if_needed():
    settings = load_settings()
    if not settings.get("backup_enabled", True):
        return {"ok": True, "skipped": "disabled"}
    folder = get_backup_dir()
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / _backup_name()
    if target.exists():
        return {"ok": True, "skipped": "already_done"}
    path = create_backup_now()
    return {"ok": True, "path": path}


def restore_backup(backup_name):
    folder = get_backup_dir()
    zip_path = folder / backup_name
    if not zip_path.exists():
        return {"ok": False, "message": "Backup not found."}
    db_path = get_db_path()
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = set(zf.namelist())
        if "combined_reports.sqlite3" in names:
            db_path.parent.mkdir(parents=True, exist_ok=True)
            data = zf.read("combined_reports.sqlite3")
            db_path.write_bytes(data)
            # Quick integrity check
            with sqlite3.connect(db_path) as con:
                con.execute("PRAGMA integrity_check").fetchone()
        if "settings.json" in names:
            SETTINGS_FILE.write_bytes(zf.read("settings.json"))
        if "lab_counter.txt" in names:
            COUNTER_FILE.write_bytes(zf.read("lab_counter.txt"))
    return {"ok": True, "message": "Backup restored. Please restart the app."}

