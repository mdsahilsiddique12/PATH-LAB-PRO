import json
import os
import queue
import re
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import secrets
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse
from datetime import datetime, timedelta
from pathlib import Path

from .auth import hash_password, require_role, setup_first_admin, users_count, verify_password
from .license import (
    get_license_status,
    activate_license,
    renew_online,
    suspend_online,
    validate_online,
    maybe_validate_online_silent,
    sync_device_details,
)
from .utils import (
    STATE_DIR,
    SETTINGS_FILE,
    PDF_DIR,
    ensure_dirs,
    next_lab_number,
    get_pdf_dir,
    get_lab_counter,
    load_settings,
    save_settings,
    set_lab_counter,
    load_recent_patients,
    save_recent_patients,
)
from .db import (
    init_db,
    insert_report,
    get_recent_reports,
    get_recent_reports_page,
    get_revenue_summary,
    get_revenue_intelligence,
    get_analytics_summary,
    get_app_setting,
    set_app_setting,
    get_report_dispatch_daily_counts,
    get_report_dispatch_recent,
    log_report_dispatch,
    update_drive_link,
    get_test_master_rows,
    save_test_master_rows,
    get_total_amount_for_tests,
    get_test_packs,
    save_test_pack,
    set_test_pack_active,
)


def create_backup_now(*args, **kwargs):
    from .backup import create_backup_now as _fn

    return _fn(*args, **kwargs)


def list_backups(*args, **kwargs):
    from .backup import list_backups as _fn

    return _fn(*args, **kwargs)


def restore_backup(*args, **kwargs):
    from .backup import restore_backup as _fn

    return _fn(*args, **kwargs)


def run_daily_backup_if_needed(*args, **kwargs):
    from .backup import run_daily_backup_if_needed as _fn

    return _fn(*args, **kwargs)


def authenticate_drive(*args, **kwargs):
    from .services.drive_service import authenticate_drive as _fn

    return _fn(*args, **kwargs)


def is_drive_enabled(*args, **kwargs):
    from .services.drive_service import is_drive_enabled as _fn

    return _fn(*args, **kwargs)


def has_credentials(*args, **kwargs):
    from .services.drive_service import has_credentials as _fn

    return _fn(*args, **kwargs)


def has_token(*args, **kwargs):
    from .services.drive_service import has_token as _fn

    return _fn(*args, **kwargs)


def enqueue_report(*args, **kwargs):
    from .services.drive_service import enqueue_report as _fn

    return _fn(*args, **kwargs)


def queued_count(*args, **kwargs):
    from .services.drive_service import queued_count as _fn

    return _fn(*args, **kwargs)


def process_queue_once(*args, **kwargs):
    from .services.drive_service import process_queue_once as _fn

    return _fn(*args, **kwargs)


def is_online(*args, **kwargs):
    from .services.drive_service import is_online as _fn

    return _fn(*args, **kwargs)


def upload_file_to_drive(*args, **kwargs):
    from .services.drive_service import upload_file_to_drive as _fn

    return _fn(*args, **kwargs)


def upload_report_async(*args, **kwargs):
    from .services.drive_service import upload_report_async as _fn

    return _fn(*args, **kwargs)


def upload_report_bundle_to_drive(*args, **kwargs):
    from .services.drive_service import upload_report_bundle_to_drive as _fn

    return _fn(*args, **kwargs)


def sync_reports_from_drive(*args, **kwargs):
    from .services.drive_service import sync_reports_from_drive as _fn

    return _fn(*args, **kwargs)


def append_whatsapp_activity(*args, **kwargs):
    from .whatsapp import append_activity as _fn

    return _fn(*args, **kwargs)


def get_report_status(*args, **kwargs):
    from .whatsapp import get_report_status as _fn

    return _fn(*args, **kwargs)


def get_pending_for_phone(*args, **kwargs):
    from .whatsapp import get_pending_for_phone as _fn

    return _fn(*args, **kwargs)


def has_open_session(*args, **kwargs):
    from .whatsapp import has_open_session as _fn

    return _fn(*args, **kwargs)


def is_whatsapp_config_complete(*args, **kwargs):
    from .whatsapp import is_config_complete as _fn

    return _fn(*args, **kwargs)


def list_open_sessions(*args, **kwargs):
    from .whatsapp import list_open_sessions as _fn

    return _fn(*args, **kwargs)


def load_whatsapp_activity(*args, **kwargs):
    from .whatsapp import load_activity as _fn

    return _fn(*args, **kwargs)


def list_report_statuses(*args, **kwargs):
    from .whatsapp import list_report_statuses as _fn

    return _fn(*args, **kwargs)


def load_pending_deliveries(*args, **kwargs):
    from .whatsapp import load_pending_deliveries as _fn

    return _fn(*args, **kwargs)


def normalize_phone(*args, **kwargs):
    from .whatsapp import normalize_phone as _fn

    return _fn(*args, **kwargs)


def queue_pending_delivery(*args, **kwargs):
    from .whatsapp import queue_pending_delivery as _fn

    return _fn(*args, **kwargs)


def record_inbound_message(*args, **kwargs):
    from .whatsapp import record_inbound_message as _fn

    return _fn(*args, **kwargs)


def remove_pending_delivery(*args, **kwargs):
    from .whatsapp import remove_pending_delivery as _fn

    return _fn(*args, **kwargs)


def send_document_message(*args, **kwargs):
    from .whatsapp import send_document_message as _fn

    return _fn(*args, **kwargs)


def send_text_message(*args, **kwargs):
    from .whatsapp import send_text_message as _fn

    return _fn(*args, **kwargs)


def upsert_report_status(*args, **kwargs):
    from .whatsapp import upsert_report_status as _fn

    return _fn(*args, **kwargs)

APP_DIR = Path.home() / "Documents" / "Path Lab Connect"
TEMPLATE_SRC = APP_DIR / "templates"
RUNTIME_ROOT = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]
PACKAGED_ROOT = Path(getattr(sys, "_MEIPASS", RUNTIME_ROOT))
TEMPLATE_DIR = RUNTIME_ROOT / "templates"
PACKAGED_TEMPLATE_DIR = PACKAGED_ROOT / "templates"
COLOURED_TEMPLATE_DIR = RUNTIME_ROOT / "coloured"
PACKAGED_COLOURED_DIR = PACKAGED_ROOT / "coloured"
UI_DIR = RUNTIME_ROOT / "app" / "ui"
if not UI_DIR.exists():
    UI_DIR = PACKAGED_ROOT / "app" / "ui"
ICON_PATH = UI_DIR / "assets" / "logo.ico"
BUNDLED_LIBREOFFICE_DIR = RUNTIME_ROOT / "vendor" / "libreoffice"
PACKAGED_LIBREOFFICE_DIR = PACKAGED_ROOT / "vendor" / "libreoffice"


def ensure_templates():
    TEMPLATE_DIR.mkdir(parents=True, exist_ok=True)
    COLOURED_TEMPLATE_DIR.mkdir(parents=True, exist_ok=True)
    has_base_templates = any(TEMPLATE_DIR.glob("*.docx"))
    if not has_base_templates:
        for source_dir in (TEMPLATE_SRC, PACKAGED_TEMPLATE_DIR):
            if not source_dir.exists():
                continue
            for item in source_dir.glob("*.docx"):
                dest = TEMPLATE_DIR / item.name
                if not dest.exists():
                    shutil.copy2(item, dest)
    has_coloured_templates = any(COLOURED_TEMPLATE_DIR.glob("*.docx"))
    if (not has_coloured_templates) and PACKAGED_COLOURED_DIR.exists():
        for item in PACKAGED_COLOURED_DIR.glob("*.docx"):
            dest = COLOURED_TEMPLATE_DIR / item.name
            if not dest.exists():
                shutil.copy2(item, dest)


def _resolve_template_name(test_label):
    mapping = {
        "BG": "BG.docx",
        "HB": "HB.docx",
        "RBS": "RBS.docx",
        "BG+HB+RBS": "BG+HB+RBS.docx",
        "CBC": "CBC.docx",
        "CBC+CRP+ESR": "CBC_CRP_ESR.docx",
        "CRP": "CRP.docx",
        "CRP+ESR": "CRP_ESR.docx",
        "ESR": "ESR.docx",
        "LFT": "LFT.docx",
        "KFT": "KFT.docx",
        "KFT+CL": "KFT+CL.docx",
        "ELECTROLYTE": "ELECTROLYTE.docx",
        "CALCIUM": "CALCIUM.docx",
        "TSH": "TSH.docx",
        "LIPID PROFILE": "LPD.docx",
        "PT/INR": "PT_INR.docx",
        "BT/CT": "BT_CT.docx",
        "UA": "UA.docx",
        "VRL": "VRL.docx",
        "VRL+HBS": "VRL_HBS.docx",
        "VRL+HB": "VRL_HBS.docx",
        "VRL+RBS": "VRL_RBS.docx",
        "VRL+RBS+HBS": "VRL_RBS_HBS.docx",
        "VRL+HB+RBS": "VRL_RBS_HBS.docx",
        "FAST": "FAST.docx",
        "PP": "PP.docx",
        "F+PP": "F_PP.docx",
        "FAST+PP": "F_PP.docx",
        "CREATININE": "CREATININE.docx",
        "ROUTINE": "ROUTINE.docx",
        "Dengue Panel": "DENGUE.docx",
        "Malaria Test": "MALARIA.docx",
        "Widal Test": "WIDAL.docx",
        "RA Factor": "RA.docx",
        "Iron Profile": "IRON_PROFILE.docx",
        "Vitamin B12": "VITAMIN_B.docx",
        "Vitamin D3": "VITAMIN_D.docx",
    }
    direct = mapping.get(test_label)
    if direct:
        return direct
    # Custom tests can provide absolute template paths stored in settings.
    custom_catalog = _get_custom_tests_catalog()
    if custom_catalog:
        direct_custom = custom_catalog.get(str(test_label))
        if not direct_custom:
            for _name, entry in custom_catalog.items():
                if str(_name).strip().lower() == str(test_label).strip().lower():
                    direct_custom = entry
                    break
        if isinstance(direct_custom, dict):
            candidate = str(direct_custom.get("template_path") or "").strip()
            if candidate:
                return candidate
    # Combination templates should work regardless of selection order.
    if "+" in str(test_label):
        parts = [p.strip() for p in str(test_label).split("+") if p.strip()]
        combo_key = "+".join(sorted(parts))
        for key, template in mapping.items():
            if "+" not in key:
                continue
            key_combo = "+".join(sorted([p.strip() for p in key.split("+") if p.strip()]))
            if key_combo == combo_key:
                return template
    return None


def _get_custom_tests_catalog():
    raw = (load_settings().get("custom_tests") or {})
    if not isinstance(raw, dict):
        return {}
    out = {}
    for key, value in raw.items():
        name = str(key or "").strip()
        if not name or not isinstance(value, dict):
            continue
        out[name] = value
    return out


_PH_RE = re.compile(r"\{\{\s*([A-Za-z0-9_ .-]+?)\s*\}\}")
_PATIENT_PLACEHOLDERS = {
    "NAME",
    "AGE_GENDER",
    "REFERRED",
    "REFERRED_BY",
    "REFFERED_BY",
    "COLLECTION",
    "COLLECTION_DATE",
    "REPORTING",
    "REPORTING_DATE",
    "LAB_NUMBER",
    "LAB NO.",
    "LAB NO",
    "COMMENTS",
    "COMMENT",
    "COMMENTS_TEXT",
}
WHATSAPP_SETUP_FILE = STATE_DIR / "whatsapp_setup.json"


def _normalize_placeholder_token(token):
    return str(token or "").strip().upper().replace("-", "_")


def _guess_field_label(line_text, token):
    raw = str(line_text or "")
    cleaned = raw.replace(f"{{{{{token}}}}}", " ")
    cleaned = cleaned.replace("{{", " ").replace("}}", " ")
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" :-\t")
    if cleaned:
        return cleaned[:64]
    return str(token or "").replace("_", " ").title()


def _looks_like_unit(text):
    t = str(text or "").strip()
    if not t:
        return False
    if "{{" in t or "}}" in t:
        return False
    return bool(re.search(r"(mg/dl|iu/ml|u/l|mmol|ng/ml|pg/ml|g/dl|cells|/ul|/Âµl)", t, re.I))


def _looks_like_ref(text):
    t = str(text or "").strip()
    if not t:
        return False
    if "{{" in t or "}}" in t:
        return False
    return bool(re.search(r"(<|>|-|to|\d)", t, re.I))


def _title_case_name(text):
    s = str(text or "").strip().replace("_", " ")
    s = re.sub(r"\s+", " ", s)
    if not s:
        return ""
    return " ".join([w if w.isupper() and len(w) <= 3 else w.capitalize() for w in s.split(" ")])


def _extract_placeholders_from_docx(template_path):
    from docx import Document  # type: ignore

    doc = Document(str(template_path))
    lines = []
    table_hints = {}
    for p in doc.paragraphs:
        t = str(p.text or "").strip()
        if t:
            lines.append(t)
    for table in doc.tables:
        for row in table.rows:
            cell_texts = []
            for cell in row.cells:
                ctext = " ".join([str(p.text or "").strip() for p in cell.paragraphs]).strip()
                cell_texts.append(ctext)
                if ctext:
                    lines.append(ctext)
            for idx, ctext in enumerate(cell_texts):
                if not ctext:
                    continue
                for m in _PH_RE.finditer(ctext):
                    token = _normalize_placeholder_token(m.group(1))
                    prev_text = ""
                    for j in range(idx - 1, -1, -1):
                        if str(cell_texts[j] or "").strip():
                            prev_text = str(cell_texts[j]).strip()
                            break
                    next_text = str(cell_texts[idx + 1]).strip() if idx + 1 < len(cell_texts) else ""
                    next2_text = str(cell_texts[idx + 2]).strip() if idx + 2 < len(cell_texts) else ""
                    hint = table_hints.get(token, {})
                    if prev_text and not hint.get("label"):
                        hint["label"] = prev_text
                    if not hint.get("unit"):
                        if _looks_like_unit(next_text):
                            hint["unit"] = next_text
                        elif _looks_like_unit(next2_text):
                            hint["unit"] = next2_text
                    if not hint.get("ref"):
                        if _looks_like_ref(next_text) and not _looks_like_unit(next_text):
                            hint["ref"] = next_text
                        elif _looks_like_ref(next2_text):
                            hint["ref"] = next2_text
                    table_hints[token] = hint

    placeholders = []
    seen = set()
    field_rows = []
    for line in lines:
        for m in _PH_RE.finditer(line):
            token = _normalize_placeholder_token(m.group(1))
            if not token:
                continue
            if token not in seen:
                seen.add(token)
                placeholders.append(token)
            if token in _PATIENT_PLACEHOLDERS:
                continue
            if token.endswith("_LR"):
                continue
            hint = table_hints.get(token, {})
            guessed_label = str(hint.get("label") or _guess_field_label(line, token)).strip()
            guessed_unit = str(hint.get("unit") or "").strip()
            guessed_ref = str(hint.get("ref") or "").strip()
            if _looks_like_unit(guessed_label):
                guessed_label = str(token or "").replace("_", " ").title()
            field_rows.append(
                {
                    "field_no": len(field_rows) + 1,
                    "label": guessed_label,
                    "placeholder": token,
                    "reference_placeholder": "",
                    "type": "result",
                    "unit": guessed_unit,
                    "ref": guessed_ref,
                }
            )

    # Pair obvious reference placeholders: XYZ + XYZ_LR
    indexed = {r["placeholder"]: r for r in field_rows}
    for p in placeholders:
        if p.endswith("_LR"):
            base = p[:-3]
            if base in indexed:
                indexed[base]["reference_placeholder"] = p

    patient_placeholders = [p for p in placeholders if p in _PATIENT_PLACEHOLDERS]
    result_placeholders = [p for p in placeholders if p not in _PATIENT_PLACEHOLDERS and not p.endswith("_LR")]
    heading_hint = ""
    for t in lines[:20]:
        tt = str(t or "").strip()
        if not tt:
            continue
        if "{{" in tt or "}}" in tt:
            continue
        if len(tt) > 2:
            heading_hint = tt
            break
    alias_seed = set()
    if heading_hint:
        alias_seed.add(_title_case_name(heading_hint))
    for row in field_rows:
        label = str(row.get("label") or "").strip()
        if label:
            alias_seed.add(_title_case_name(label))
    for p in result_placeholders:
        alias_seed.add(_title_case_name(str(p).replace("_", " ")))
    return {
        "placeholders": placeholders,
        "patient_placeholders": patient_placeholders,
        "result_placeholders": result_placeholders,
        "fields": field_rows,
        "heading_hint": heading_hint,
        "aliases_suggested": [a for a in alias_seed if a],
    }


class Api:
    def __init__(self, startup_marks=None, on_ui_ready=None, web_mode=False):
        self.web_mode = bool(web_mode or os.environ.get("PLP_WEB_MODE") == "1")
        self.current_pdf = None
        self.current_pdf_print = None
        self.current_docx = None
        self.current_preview_pdf = None
        self.current_colored_pdf = None
        self.current_report_bundle_dir = None
        self.current_lab_number = None
        self.test_defs = None
        self._session = {"token": None, "user": None, "session_id": None}
        self._lock = threading.Lock()
        self.startup_marks = startup_marks if isinstance(startup_marks, dict) else {}
        self.on_ui_ready = on_ui_ready
        self._drive_state = {
            "status": "idle",
            "message": "Drive ready.",
            "link": "",
            "file_path": "",
            "updated_at": self._now(),
        }
        self._drive_worker_started = False
        self._whatsapp_state = {
            "status": "idle",
            "message": "WhatsApp setup pending.",
            "updated_at": self._now(),
            "listener_running": False,
            "local_url": "",
        }
        self._whatsapp_server = None
        self._whatsapp_server_thread = None
        self._whatsapp_server_port = None
        self._artifact_queue = queue.Queue()
        self._artifact_worker_started = False
        self._preview_state = {
            "docx": {
                "status": "idle",
                "message": "Preview ready.",
                "progress": 0,
                "pdf_path": "",
                "updated_at": self._now(),
            },
            "colored": {
                "status": "idle",
                "message": "Coloured preview ready.",
                "progress": 0,
                "pdf_path": "",
                "updated_at": self._now(),
            },
        }
        self._last_report_context = {}
        self._start_artifact_worker()
        self._start_update_worker()
        threading.Thread(target=self._cleanup_old_preview_files, daemon=True).start()

    def _now(self):
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    def _start_artifact_worker(self):
        if self._artifact_worker_started:
            return
        self._artifact_worker_started = True
        threading.Thread(target=self._artifact_worker_loop, daemon=True).start()

    def _start_update_worker(self):
        try:
            threading.Thread(target=self._update_worker_loop, daemon=True).start()
        except Exception:
            pass

    def _update_worker_loop(self):
        # Silent background checker: no UI blocking, no forced install.
        while True:
            try:
                settings = load_settings()
                policy = str(settings.get("update_policy") or "auto").strip()
                if policy in {"auto", "manual"}:
                    from .updater import (
                        check_for_updates as _check_for_updates,
                        stage_update as _stage_update,
                        read_staged as _read_staged,
                        append_history as _append_history,
                        load_history as _load_history,
                    )
                    out = _check_for_updates(settings)
                    if out.get("ok") and out.get("available"):
                        manifest = out.get("manifest") or {}
                        remote_version = str(out.get("remote_version") or "").strip()
                        if policy == "auto":
                            staged = _read_staged() or {}
                            staged_ver = str(staged.get("version") or "").strip()
                            if staged_ver != remote_version:
                                stage_res = _stage_update(manifest)
                                if stage_res.get("ok"):
                                    _append_history(
                                        {
                                            "type": "downloaded",
                                            "version": remote_version,
                                            "notes": str(manifest.get("notes") or ""),
                                            "critical": bool(manifest.get("critical", False)),
                                            "time": self._now(),
                                            "source": str(out.get("source") or ""),
                                        }
                                    )
                        else:
                            # Manual download mode: only record that a release exists.
                            hist = _load_history()
                            last = hist[-1] if hist else {}
                            if (
                                str(last.get("type") or "") != "available"
                                or str(last.get("version") or "") != remote_version
                            ):
                                _append_history(
                                    {
                                        "type": "available",
                                        "version": remote_version,
                                        "notes": str(manifest.get("notes") or ""),
                                        "critical": bool(manifest.get("critical", False)),
                                        "time": self._now(),
                                        "source": str(out.get("source") or ""),
                                    }
                                )
            except Exception:
                pass
            # Check every 6 hours while app is running.
            time.sleep(6 * 60 * 60)

    def _artifact_worker_loop(self):
        while True:
            job = self._artifact_queue.get()
            try:
                self._process_post_generate_artifacts(job or {})
            except Exception as exc:
                print(f"[WARN] Artifact worker failed: {exc}")
            finally:
                try:
                    self._artifact_queue.task_done()
                except Exception:
                    pass

    def _report_bundle_dirs(self, docx_path: Path):
        base = Path(get_pdf_dir())
        bundle = base
        colored_dir = base / "coloured reports"
        preview_dir = base / "preview"
        return bundle, colored_dir, preview_dir

    def _ensure_report_bundle_dirs(self, docx_path: Path):
        bundle, colored_dir, preview_dir = self._report_bundle_dirs(docx_path)
        colored_dir.mkdir(parents=True, exist_ok=True)
        preview_dir.mkdir(parents=True, exist_ok=True)
        self.current_report_bundle_dir = str(bundle)
        return bundle, colored_dir, preview_dir

    def _find_colored_pdf_for_docx(self, docx_path: Path):
        try:
            _, colored_dir, _ = self._report_bundle_dirs(docx_path)
            if not colored_dir.exists():
                return None
            expected = colored_dir / f"{docx_path.stem}.coloured.pdf"
            if expected.exists():
                return str(expected)
            files = sorted(colored_dir.glob(f"{docx_path.stem}*.pdf"), key=lambda p: p.stat().st_mtime, reverse=True)
            return str(files[0]) if files else None
        except Exception:
            return None

    def _set_preview_state(self, mode, status, message="", progress=None, pdf_path=None):
        key = "colored" if str(mode or "").lower() == "colored" else "docx"
        with self._lock:
            current = dict(self._preview_state.get(key, {}))
            current["status"] = str(status or "idle")
            if message is not None and str(message).strip():
                current["message"] = str(message)
            if progress is not None:
                try:
                    current["progress"] = max(0, min(100, int(progress)))
                except Exception:
                    pass
            if pdf_path is not None:
                current["pdf_path"] = str(pdf_path or "")
            current["updated_at"] = self._now()
            self._preview_state[key] = current

    def _get_preview_state(self, mode):
        key = "colored" if str(mode or "").lower() == "colored" else "docx"
        with self._lock:
            state = dict(self._preview_state.get(key, {}))
        state.setdefault("status", "idle")
        state.setdefault("message", "")
        state.setdefault("progress", 0)
        state.setdefault("pdf_path", "")
        state.setdefault("updated_at", self._now())
        state["mode"] = key
        return state

    def _resolve_test_def(self, test_name):
        from .tests import TESTS, ALIASES

        name = str(test_name or "").strip()
        if not name:
            return None
        if name in TESTS:
            return TESTS[name]
        alias_key = name.replace("+", "_")
        canonical = ALIASES.get(alias_key)
        if canonical and canonical in TESTS:
            return TESTS[canonical]
        return TESTS.get(name)

    def _build_fast_pdf_from_defs(self, selected_tests, patient_record, values, pdf_output, use_color=False):
        from .pdf import PdfRenderer

        tests = list(selected_tests or [])
        if not tests:
            return False, "No tests selected for PDF preview."
        try:
            out_path = Path(pdf_output)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            renderer = PdfRenderer(str(out_path), use_color=bool(use_color))
            rendered = 0
            for test_name in tests:
                test_def = self._resolve_test_def(test_name)
                if not test_def:
                    continue
                renderer.draw_report(patient_record, test_def, values or {})
                rendered += 1
            if rendered == 0:
                return False, "No matching test definitions available for preview."
            renderer.save()
            return True, ""
        except Exception as e:
            return False, str(e)

    def _build_fast_preview_pdf(self, selected_tests, patient_record, values, source_docx_path="", use_color=False):
        docx_target = str(source_docx_path or self.current_docx or "").strip()
        if not docx_target:
            return None, "Generate a report first."
        docx_path = Path(docx_target)
        _, colored_dir, preview_dir = self._ensure_report_bundle_dirs(docx_path)
        if use_color:
            pdf_output = colored_dir / f"{docx_path.stem}.coloured.pdf"
        else:
            pdf_output = preview_dir / f"{docx_path.stem}.preview.pdf"
        ok, msg = self._build_fast_pdf_from_defs(
            selected_tests=selected_tests,
            patient_record=patient_record,
            values=values,
            pdf_output=pdf_output,
            use_color=use_color,
        )
        if not ok:
            return None, msg
        return str(pdf_output), ""

    def _resolve_share_target_path(self, path="", lab_number=""):
        target = str(path or "").strip()
        if target:
            p = Path(target)
            if p.suffix.lower() == ".docx":
                colored = self._find_colored_pdf_for_docx(p)
                if colored and Path(colored).exists():
                    return colored
            return target
        preferred = self.current_colored_pdf or self.current_docx or self.current_pdf_print or self.current_pdf
        return str(preferred or "")

    def _cleanup_old_preview_files(self, days=7):
        try:
            root = Path(get_pdf_dir())
            if not root.exists():
                return
            cutoff = datetime.now() - timedelta(days=int(days))
            preview_dir = root / "preview"
            if preview_dir.is_dir():
                for pdf in preview_dir.glob("*.pdf"):
                    try:
                        modified = datetime.fromtimestamp(pdf.stat().st_mtime)
                        if modified < cutoff:
                            pdf.unlink(missing_ok=True)
                    except Exception:
                        pass
        except Exception:
            pass

    def _find_libreoffice_executable(self):
        settings = load_settings()
        configured = str(settings.get("libreoffice_path") or "").strip()
        candidates = []
        if configured:
            candidates.append(configured)
            if configured.lower().endswith(".exe"):
                candidates.append(configured[:-4] + ".com")
        pf = str(Path(os.environ.get("ProgramFiles", "")) / "LibreOffice" / "program")
        pf86 = str(Path(os.environ.get("ProgramFiles(x86)", "")) / "LibreOffice" / "program")
        candidates.extend(
            [
                str(BUNDLED_LIBREOFFICE_DIR / "program" / "soffice.com"),
                str(BUNDLED_LIBREOFFICE_DIR / "program" / "soffice.exe"),
                str(BUNDLED_LIBREOFFICE_DIR / "program" / "soffice"),
                str(PACKAGED_LIBREOFFICE_DIR / "program" / "soffice.com"),
                str(PACKAGED_LIBREOFFICE_DIR / "program" / "soffice.exe"),
                str(PACKAGED_LIBREOFFICE_DIR / "program" / "soffice"),
                shutil.which("soffice.com"),
                shutil.which("soffice"),
                shutil.which("soffice.exe"),
                str(Path(pf) / "soffice.com"),
                str(Path(pf) / "soffice.exe"),
                str(Path(pf86) / "soffice.com"),
                str(Path(pf86) / "soffice.exe"),
            ]
        )
        for c in candidates:
            if not c:
                continue
            p = Path(str(c))
            if p.exists():
                return str(p)
        return None

    def _convert_docx_to_pdf_libreoffice(self, docx_path: Path, pdf_path: Path):
        soffice = self._find_libreoffice_executable()
        if not soffice:
            return False, "LibreOffice not found."
        # Reuse a stable profile to reduce first-conversion latency and avoid repeated bootstrap cost.
        profile_dir = STATE_DIR / "lo_profile_preview"
        try:
            profile_dir.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass
        last_err = ""
        for timeout_sec in (45, 75):
            work_dir = None
            try:
                work_dir = Path(tempfile.mkdtemp(prefix="upl_lo_"))
                source_docx = work_dir / docx_path.name
                shutil.copy2(docx_path, source_docx)
                user_profile_uri = "file:///" + str(profile_dir).replace("\\", "/")
                cmd = [
                    soffice,
                    f"-env:UserInstallation={user_profile_uri}",
                    "--headless",
                    "--nologo",
                    "--nofirststartwizard",
                    "--convert-to",
                    "pdf:writer_pdf_Export",
                    "--outdir",
                    str(work_dir),
                    str(source_docx),
                ]
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_sec)
                converted = work_dir / f"{source_docx.stem}.pdf"
                if (not converted.exists()) and str(soffice).lower().endswith(".exe"):
                    soffice_com = str(Path(soffice).with_suffix(".com"))
                    if Path(soffice_com).exists():
                        cmd[0] = soffice_com
                        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_sec)
                if proc.returncode == 0 and converted.exists():
                    pdf_path.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(converted), str(pdf_path))
                    return True, ""
                last_err = (proc.stderr or proc.stdout or "").strip() or "LibreOffice conversion failed."
            except subprocess.TimeoutExpired:
                last_err = f"LibreOffice conversion timed out ({timeout_sec}s)."
            except Exception as e:
                last_err = str(e)
            finally:
                try:
                    if work_dir and work_dir.exists():
                        shutil.rmtree(work_dir, ignore_errors=True)
                except Exception:
                    pass
        return False, last_err or "LibreOffice conversion failed."

    def _convert_docx_to_pdf(self, docx_path: Path, pdf_path: Path, allow_word_fallback=False):
        ok, msg = self._convert_docx_to_pdf_libreoffice(docx_path, pdf_path)
        if ok:
            return True, ""
        if not allow_word_fallback:
            return False, f"LibreOffice conversion failed: {msg}"
        try:
            import win32com.client  # type: ignore
        except Exception as e:
            return False, f"LibreOffice conversion failed ({msg}). Microsoft Word fallback unavailable: {e}"
        word = None
        doc = None
        try:
            pdf_path.parent.mkdir(parents=True, exist_ok=True)
            word = win32com.client.DispatchEx("Word.Application")
            word.Visible = False
            word.DisplayAlerts = 0
            doc = word.Documents.Open(str(docx_path), ReadOnly=True)
            doc.ExportAsFixedFormat(str(pdf_path), 17)
            return True, ""
        except Exception as e:
            return False, f"LibreOffice conversion failed ({msg}). Word fallback failed: {e}"
        finally:
            try:
                if doc:
                    doc.Close(False)
            except Exception:
                pass
            try:
                if word:
                    word.Quit()
            except Exception:
                pass

    def _build_colored_pdf(
        self,
        selected_tests,
        test_label,
        patient_record,
        values,
        test_comments,
        abnormal_keys,
        source_docx_path="",
        source_lab_number="",
    ):
        from .docx_gen import render_docx, merge_docx_fast, cleanup_file_with_retry

        docx_target = str(source_docx_path or self.current_docx or "").strip()
        if not docx_target:
            return None, ""
        docx_path = Path(docx_target)
        if not docx_path.exists():
            return None, "DOCX report not found for coloured conversion."
        _, colored_dir, _ = self._ensure_report_bundle_dirs(docx_path)

        template_name = _resolve_template_name(test_label)
        temp_docx_paths = []
        temp_merge_dir = None
        final_colored_docx = None
        try:
            if template_name and (COLOURED_TEMPLATE_DIR / template_name).exists():
                combined_comment = (test_comments.get(test_label) or "").strip()
                if not combined_comment:
                    non_empty = []
                    for tname in selected_tests:
                        t_comment = (test_comments.get(tname) or "").strip()
                        if t_comment:
                            non_empty.append(f"{tname}: {t_comment}")
                    combined_comment = "\n".join(non_empty).strip()
                colored_patient_record = dict(patient_record)
                colored_patient_record["comments"] = combined_comment or patient_record.get("comments", "***")
                colored_patient_record["abnormal_keys"] = sorted(abnormal_keys)
                final_colored_docx = colored_dir / f"{docx_path.stem}.coloured.docx"
                render_docx(COLOURED_TEMPLATE_DIR / template_name, final_colored_docx, colored_patient_record, values)
            else:
                # Fallback: render per-test coloured templates and merge if available.
                if len(selected_tests) > 1:
                    merge_lab = str(source_lab_number or self.current_lab_number or "job")
                    temp_merge_dir = colored_dir / f".merge_{merge_lab}_{int(time.time() * 1000)}"
                    temp_merge_dir.mkdir(parents=True, exist_ok=True)
                    render_base = temp_merge_dir
                else:
                    render_base = colored_dir
                for tname in selected_tests:
                    t_template = _resolve_template_name(tname)
                    if not t_template or not (COLOURED_TEMPLATE_DIR / t_template).exists():
                        continue
                    t_patient_record = dict(patient_record)
                    t_comment = (test_comments.get(tname) or "").strip()
                    t_patient_record["comments"] = t_comment or "***"
                    t_patient_record["abnormal_keys"] = sorted(abnormal_keys)
                    t_docx = render_base / f"{tname}.docx"
                    render_docx(COLOURED_TEMPLATE_DIR / t_template, t_docx, t_patient_record, values)
                    temp_docx_paths.append(str(t_docx))

                if len(temp_docx_paths) == 1:
                    final_colored_docx = Path(temp_docx_paths[0])
                elif len(temp_docx_paths) > 1:
                    merged_docx = colored_dir / f"{docx_path.stem}.coloured.docx"
                    merged_path, _engine = merge_docx_fast(temp_docx_paths, merged_docx, prefer_com=False)
                    final_colored_docx = Path(str(merged_path))
                else:
                    # No coloured templates available; use base DOCX as source for PDF conversion.
                    final_colored_docx = docx_path

            pdf_output = colored_dir / f"{docx_path.stem}.coloured.pdf"
            ok, msg = self._convert_docx_to_pdf(final_colored_docx, pdf_output, allow_word_fallback=True)
            if not ok:
                return None, f"Coloured PDF conversion failed: {msg}"
            if str(self.current_docx or "").strip() == str(docx_path):
                self.current_colored_pdf = str(pdf_output)
            return str(pdf_output), ""
        except Exception as e:
            return None, str(e)
        finally:
            try:
                if temp_merge_dir is not None:
                    shutil.rmtree(temp_merge_dir, ignore_errors=True)
            except Exception:
                pass
            try:
                from .docx_gen import cleanup_file_with_retry
                if final_colored_docx and final_colored_docx.exists() and str(final_colored_docx).endswith(".coloured.docx"):
                    cleanup_file_with_retry(final_colored_docx, retries=2, delay_sec=0.1)
            except Exception:
                pass

    def _process_post_generate_artifacts(self, job):
        selected_tests = job.get("selected_tests") or []
        test_label = job.get("test_label") or ""
        patient_record = job.get("patient_record") or {}
        values = job.get("values") or {}
        test_comments = job.get("test_comments") or {}
        abnormal_keys = job.get("abnormal_keys") or set()
        base_report_payload = job.get("base_report_payload") or {}
        drive_auto_allowed = bool(job.get("drive_auto_allowed"))
        docx_path = str(job.get("docx_path") or "")
        lab_number = str(job.get("lab_number") or "")
        preview_pdf_path = None
        colored_pdf_path = None

        self._set_preview_state("docx", "processing", "Preparing DOCX preview PDF...", progress=12)
        preview_err = ""
        preview_fast_fallback = False
        has_libreoffice = bool(self._find_libreoffice_executable())
        if docx_path and Path(docx_path).exists():
            ok_preview, p_path, p_msg = self._ensure_docx_preview_pdf(Path(docx_path))
            if ok_preview:
                preview_pdf_path = str(p_path)
            else:
                preview_err = p_msg or ""
        if (not preview_pdf_path) and (not has_libreoffice):
            preview_pdf_path, fast_preview_err = self._build_fast_preview_pdf(
                selected_tests=selected_tests,
                patient_record=patient_record,
                values=values,
                source_docx_path=docx_path,
                use_color=False,
            )
            if not preview_pdf_path:
                preview_err = fast_preview_err or preview_err
            else:
                preview_fast_fallback = True
        if preview_pdf_path:
            if str(self.current_docx or "").strip() == str(docx_path):
                self.current_preview_pdf = str(preview_pdf_path)
                self.current_pdf_print = str(preview_pdf_path)
            preview_ready_msg = "DOCX preview ready."
            if preview_fast_fallback:
                preview_ready_msg = "Preview ready (fast mode). Install LibreOffice for exact template layout."
            self._set_preview_state(
                "docx",
                "ready",
                preview_ready_msg,
                progress=100,
                pdf_path=str(preview_pdf_path),
            )
        else:
            self._set_preview_state(
                "docx",
                "error",
                f"DOCX preview failed: {preview_err or 'Unknown error'}",
                progress=100,
            )

        self._set_preview_state("colored", "processing", "Preparing coloured preview PDF...", progress=42)
        colored_fast_fallback = False
        colored_pdf_path, colored_err = self._build_colored_pdf(
            selected_tests=selected_tests,
            test_label=test_label,
            patient_record=patient_record,
            values=values,
            test_comments=test_comments,
            abnormal_keys=abnormal_keys,
            source_docx_path=docx_path,
            source_lab_number=lab_number,
        )
        if (not colored_pdf_path):
            colored_pdf_path, fast_colored_err = self._build_fast_preview_pdf(
                selected_tests=selected_tests,
                patient_record=patient_record,
                values=values,
                source_docx_path=docx_path,
                use_color=True,
            )
            if not colored_pdf_path:
                colored_err = fast_colored_err or colored_err
            else:
                colored_fast_fallback = True
        if colored_pdf_path:
            if str(self.current_docx or "").strip() == str(docx_path):
                self.current_colored_pdf = str(colored_pdf_path)
            self._mirror_report_to_default_dir(str(colored_pdf_path))
            colored_ready_msg = "Coloured preview ready."
            if colored_fast_fallback:
                colored_ready_msg = "Coloured preview ready (fast mode). Install LibreOffice for exact template layout."
            self._set_preview_state(
                "colored",
                "ready",
                colored_ready_msg,
                progress=100,
                pdf_path=str(colored_pdf_path),
            )
        else:
            self._set_preview_state(
                "colored",
                "error",
                f"Coloured preview failed: {colored_err or 'Unknown error'}",
                progress=100,
            )
        share_target = self._resolve_share_target_path(docx_path, lab_number)
        if not share_target and docx_path:
            share_target = docx_path

        # Auto WhatsApp dispatch should prefer colored PDF when available.
        if base_report_payload:
            payload = dict(base_report_payload)
            payload["file_path"] = share_target
            self._attempt_whatsapp_delivery(payload)

        # Auto Drive upload should start after share artifact is ready (uploads DOCX + PDF + .meta.json).
        if drive_auto_allowed and (share_target or docx_path):
            primary_p = Path(str(share_target or docx_path))
            if primary_p.exists() or (docx_path and Path(str(docx_path)).exists()):
                self._set_drive_state("uploading", "Uploading to Drive...", file_path=str(primary_p))
                meta_payload = dict(base_report_payload or {})
                meta_payload["source"] = "web" if self.web_mode else "desktop"
                def _bundle_worker():
                    try:
                        res_b = upload_report_bundle_to_drive(
                            docx_path=str(docx_path or ""),
                            colored_pdf_path=str(colored_pdf_path or ""),
                            metadata=meta_payload,
                        )
                        link = (res_b or {}).get("link") or ""
                        self._set_drive_state(
                            "uploaded", "Uploaded to Google Drive.", link=link, file_path=str(primary_p)
                        )
                        if lab_number and link:
                            try:
                                update_drive_link(lab_number, link)
                            except Exception:
                                pass
                    except Exception as exc:
                        enqueue_report(str(docx_path or primary_p))
                        self._set_drive_state("queued", f"Queued for Drive sync: {exc}", file_path=str(primary_p))
                threading.Thread(target=_bundle_worker, daemon=True).start()

        if str(self.current_docx or "").strip() == str(docx_path):
            if colored_pdf_path:
                self.current_colored_pdf = str(colored_pdf_path)
            elif preview_pdf_path:
                self.current_pdf_print = str(preview_pdf_path)
        self._cleanup_old_preview_files()

    def _start_post_generate_artifacts(
        self,
        selected_tests,
        test_label,
        patient_record,
        values,
        test_comments,
        abnormal_keys,
        base_report_payload,
        drive_auto_allowed=False,
        docx_path="",
        lab_number="",
    ):
        self._artifact_queue.put(
            {
                "selected_tests": selected_tests,
                "test_label": test_label,
                "patient_record": patient_record,
                "values": values,
                "test_comments": test_comments,
                "abnormal_keys": list(abnormal_keys or []),
                "base_report_payload": base_report_payload,
                "drive_auto_allowed": bool(drive_auto_allowed),
                "docx_path": str(docx_path or ""),
                "lab_number": str(lab_number or ""),
            }
        )

    def _db(self):
        from .utils import get_db_path

        return sqlite3.connect(get_db_path())

    def _default_reports_dir(self):
        return Path(PDF_DIR)

    def _mirror_report_to_default_dir(self, source_path):
        try:
            src = Path(str(source_path or "")).resolve()
            if not src.exists():
                return
            configured = Path(get_pdf_dir()).resolve()
            default_dir = self._default_reports_dir().resolve()
            if str(configured).lower() == str(default_dir).lower():
                return
            default_dir.mkdir(parents=True, exist_ok=True)
            dest = default_dir / src.name
            shutil.copy2(src, dest)
        except Exception:
            pass

    def _recovery_keys_dir(self):
        p = APP_DIR / "recovery_keys"
        p.mkdir(parents=True, exist_ok=True)
        return p

    def _issue_recovery_key(self, username, user_id=None):
        key_value = secrets.token_urlsafe(24)
        key_hash = hash_password(key_value)
        with self._db() as con:
            if user_id is None:
                con.execute(
                    "UPDATE users SET recovery_key_hash = ?, updated_at = ? WHERE username = ?",
                    (key_hash, self._now(), username),
                )
            else:
                con.execute(
                    "UPDATE users SET recovery_key_hash = ?, updated_at = ? WHERE id = ?",
                    (key_hash, self._now(), user_id),
                )
            con.commit()
        payload = {
            "username": username,
            "recovery_key": key_value,
            "issued_at": self._now(),
            "issued_by": (self._session.get("user") or {}).get("username", "system"),
            "app": "Path Lab Pro",
        }
        safe_username = "".join(ch for ch in username if ch.isalnum() or ch in ("_", "-", "."))
        if not safe_username:
            safe_username = "user"
        file_path = self._recovery_keys_dir() / f"{safe_username}_recovery_key.json"
        file_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return {"key": key_value, "path": str(file_path)}

    def _effective_auth_enabled(self, settings=None):
        cfg = settings if isinstance(settings, dict) else load_settings()
        auth_enabled = bool(cfg.get("auth_enabled", True))
        if self.web_mode and not bool(cfg.get("auth_enabled_user_set", False)):
            return False
        return auth_enabled

    def _effective_role(self, settings=None):
        user = self._session.get("user") or {}
        role = str(user.get("role") or "").strip().lower()
        if role:
            return role
        return "admin" if not self._effective_auth_enabled(settings) else "viewer"

    def _auth_required(self, min_role="viewer"):
        settings = load_settings()
        if not self._effective_auth_enabled(settings):
            return {"ok": True}
        lic = self._effective_license_status()
        user = self._session.get("user")
        if not user:
            return {"ok": False, "code": "UNAUTHORIZED", "message": "Login required."}
        if not require_role(user.get("role"), min_role):
            return {"ok": False, "code": "FORBIDDEN", "message": "Insufficient permission."}
        return {"ok": True}

    def _effective_license_status(self):
        lic = get_license_status()
        if isinstance(lic, dict) and lic.get("ok"):
            return lic
        # Unlicensed app mode: keep full app circuit active.
        return {
            "ok": True,
            "plan": "enterprise",
            "plan_name": "Unlicensed",
            "expires_on": "-",
            "days_left": "-",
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
            "message": "Running in unlicensed full-feature local mode.",
        }

    def _has_feature(self, feature_key):
        lic = self._effective_license_status()
        feats = (lic.get("features") if isinstance(lic, dict) else {}) or {}
        return bool(feats.get(feature_key, False))

    def _audit(self, action, detail=""):
        try:
            user_id = None
            if self._session.get("user"):
                user_id = self._session["user"].get("id")
            with self._db() as con:
                con.execute(
                    "INSERT INTO audit_log (user_id, action, detail, created_at) VALUES (?, ?, ?, ?)",
                    (user_id, action, detail or "", self._now()),
                )
                con.commit()
        except Exception:
            pass

    def _web_download_response(self, path, inline=False):
        from urllib.parse import quote
        target = Path(str(path or "")).expanduser()
        try:
            target = target.resolve()
        except Exception:
            pass
        if not target.exists():
            return {"ok": False, "message": f"File not found: {target}"}
        q_path = quote(str(target), safe="")
        inline_flag = "1" if inline else "0"
        return {
            "ok": True,
            "web_mode": True,
            "filename": target.name,
            "path": str(target),
            "download_url": f"/api/download?path={q_path}&inline=0",
            "preview_url": f"/api/download?path={q_path}&inline={inline_flag}",
            "message": f"Ready to download {target.name}.",
        }

    def _open_path(self, path):
        p = str(path or "")
        if not p:
            return {"ok": False, "message": "No path to open."}
        if self.web_mode:
            return self._web_download_response(p, inline=False)
        try:
            if sys.platform.startswith("win"):
                os.startfile(p)  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.run(["open", p], check=True)
            else:
                subprocess.run(["xdg-open", p], check=True)
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "message": str(e)}

    def _print_path(self, path):
        p = str(path or "")
        if not p:
            return {"ok": False, "message": "No report path."}
        try:
            if sys.platform.startswith("win"):
                try:
                    import win32api  # type: ignore
                    import win32print  # type: ignore
                    settings = load_settings()
                    configured = (settings.get("printer_name") or "").strip()
                    printer = configured or win32print.GetDefaultPrinter()
                    if printer:
                        win32api.ShellExecute(0, "printto", p, f'"{printer}"', ".", 0)
                    else:
                        os.startfile(p, "print")  # type: ignore[attr-defined]
                except Exception:
                    os.startfile(p, "print")  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.run(["lp", p], check=True)
            else:
                subprocess.run(["lp", p], check=True)
            return {"ok": True, "path": p}
        except Exception as e:
            return {"ok": False, "message": str(e), "path": p}

    def _ensure_fast_print_pdf(self):
        # Always print from base DOCX path (non-coloured), converted preview PDF.
        if self.current_docx and Path(str(self.current_docx)).exists():
            ok_pdf, tmp_pdf_path, tmp_msg = self._ensure_docx_preview_pdf(Path(str(self.current_docx)))
            if ok_pdf and tmp_pdf_path:
                self.current_preview_pdf = str(tmp_pdf_path)
                self.current_pdf_print = str(tmp_pdf_path)
                return str(tmp_pdf_path), ""
            return None, tmp_msg or "Unable to prepare DOCX print output."
        if self.current_pdf_print and Path(str(self.current_pdf_print)).exists():
            return str(self.current_pdf_print), ""

        ctx = dict(self._last_report_context or {})
        if not ctx:
            return None, "Generate a report first."
        selected_tests = ctx.get("selected_tests") or []
        patient_record = ctx.get("patient_record") or {}
        values = ctx.get("values") or {}
        docx_path = str(ctx.get("docx_path") or self.current_docx or "")
        pdf_path, err = self._build_fast_preview_pdf(
            selected_tests=selected_tests,
            patient_record=patient_record,
            values=values,
            source_docx_path=docx_path,
            use_color=False,
        )
        if not pdf_path:
            return None, err or "Unable to prepare print PDF."
        self.current_preview_pdf = str(pdf_path)
        self.current_pdf_print = str(pdf_path)
        self._set_preview_state("docx", "ready", "DOCX preview ready.", progress=100, pdf_path=str(pdf_path))
        return str(pdf_path), ""

    def _set_drive_state(self, status, message="", link="", file_path=""):
        with self._lock:
            self._drive_state = {
                "status": status,
                "message": message or "",
                "link": link or "",
                "file_path": file_path or "",
                "updated_at": self._now(),
            }

    def _set_whatsapp_state(self, status, message="", **extra):
        with self._lock:
            base = {
                "status": status,
                "message": message or "",
                "updated_at": self._now(),
                "listener_running": bool(
                    self._whatsapp_server is not None and self._whatsapp_server_thread is not None
                ),
                "local_url": self._whatsapp_listener_url(),
            }
            base.update(extra or {})
            self._whatsapp_state = base

    def _whatsapp_settings(self):
        settings = load_settings()
        for key in [
            "whatsapp_enabled",
            "whatsapp_auto_send",
            "whatsapp_access_token",
            "whatsapp_phone_number_id",
            "whatsapp_business_account_id",
            "whatsapp_webhook_port",
            "whatsapp_api_version",
            "whatsapp_default_country_code"
        ]:
            db_val = get_app_setting(key)
            if db_val is not None:
                if key in {"whatsapp_enabled", "whatsapp_auto_send"}:
                    settings[key] = db_val.lower() == "true"
                else:
                    settings[key] = db_val
        file_cfg = {}
        try:
            if WHATSAPP_SETUP_FILE.exists():
                file_cfg = json.loads(WHATSAPP_SETUP_FILE.read_text(encoding="utf-8"))
                if not isinstance(file_cfg, dict):
                    file_cfg = {}
        except Exception:
            file_cfg = {}
        try:
            port = int(
                settings.get("whatsapp_webhook_port")
                or file_cfg.get("whatsapp_webhook_port")
                or 8765
            )
        except Exception:
            port = 8765
        return {
            "enabled": bool(settings.get("whatsapp_enabled", file_cfg.get("whatsapp_enabled", False))),
            "auto_send": bool(settings.get("whatsapp_auto_send", file_cfg.get("whatsapp_auto_send", True))),
            "access_token": str(settings.get("whatsapp_access_token") or file_cfg.get("whatsapp_access_token") or "").strip(),
            "phone_number_id": str(settings.get("whatsapp_phone_number_id") or file_cfg.get("whatsapp_phone_number_id") or "").strip(),
            "business_account_id": str(settings.get("whatsapp_business_account_id") or file_cfg.get("whatsapp_business_account_id") or "").strip(),
            "verify_token": str(settings.get("whatsapp_verify_token") or file_cfg.get("whatsapp_verify_token") or "").strip(),
            "public_url": str(settings.get("whatsapp_webhook_public_url") or file_cfg.get("whatsapp_webhook_public_url") or "").strip().rstrip("/"),
            "port": port,
            "api_version": str(settings.get("whatsapp_api_version") or file_cfg.get("whatsapp_api_version") or "v23.0").strip() or "v23.0",
            "default_country_code": str(settings.get("whatsapp_default_country_code") or file_cfg.get("whatsapp_default_country_code") or "").strip(),
        }

    def _email_settings(self):
        settings = load_settings()
        try:
            port = int(settings.get("smtp_port") or 587)
        except Exception:
            port = 587
        return {
            "enabled": bool(settings.get("email_enabled", False)),
            "auto_send": bool(settings.get("email_auto_send", False)),
            "smtp_host": str(settings.get("smtp_host") or "smtp.gmail.com").strip() or "smtp.gmail.com",
            "smtp_port": port,
            "smtp_use_tls": bool(settings.get("smtp_use_tls", True)),
            "smtp_username": str(settings.get("smtp_username") or "").strip(),
            "smtp_password": str(settings.get("smtp_password") or "").strip(),
            "sender_name": str(settings.get("email_sender_name") or "Path Lab Pro").strip() or "Path Lab Pro",
        }

    def _whatsapp_listener_url(self, settings=None):
        cfg = settings or self._whatsapp_settings()
        port = int(cfg.get("port") or 8765)
        return f"http://127.0.0.1:{port}/whatsapp/webhook"

    def _ensure_whatsapp_listener(self):
        cfg = self._whatsapp_settings()
        if not cfg.get("enabled"):
            self._set_whatsapp_state("disabled", "WhatsApp auto-send is disabled in this app.")
            return {"ok": False, "message": "WhatsApp is disabled."}
        if not cfg.get("verify_token"):
            self._set_whatsapp_state("setup", "Set a verify token to start webhook listener.")
            return {"ok": False, "message": "Missing verify token."}
        port = int(cfg.get("port") or 8765)
        if self._whatsapp_server and self._whatsapp_server_port == port:
            return {"ok": True, "message": "Listener already running.", "local_url": self._whatsapp_listener_url(cfg)}
        if self._whatsapp_server:
            try:
                self._whatsapp_server.shutdown()
                self._whatsapp_server.server_close()
            except Exception:
                pass
            self._whatsapp_server = None
            self._whatsapp_server_thread = None
            self._whatsapp_server_port = None

        api_ref = self
        verify_token = cfg.get("verify_token")

        class WhatsAppWebhookHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                parsed = urlparse(self.path)
                if parsed.path != "/whatsapp/webhook":
                    self.send_response(404)
                    self.end_headers()
                    return
                query = parse_qs(parsed.query)
                mode = str((query.get("hub.mode") or [""])[0])
                challenge = str((query.get("hub.challenge") or [""])[0])
                token = str((query.get("hub.verify_token") or [""])[0])
                if mode == "subscribe" and token == verify_token:
                    self.send_response(200)
                    self.send_header("Content-Type", "text/plain; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(challenge.encode("utf-8"))
                    api_ref._set_whatsapp_state(
                        "verified",
                        "Webhook verified. WhatsApp listener is active.",
                        listener_running=True,
                    )
                    append_whatsapp_activity(
                        {
                            "direction": "system",
                            "status": "verified",
                            "detail": "Meta webhook verification completed.",
                        }
                    )
                    return
                self.send_response(403)
                self.end_headers()

            def do_POST(self):
                parsed = urlparse(self.path)
                if parsed.path != "/whatsapp/webhook":
                    self.send_response(404)
                    self.end_headers()
                    return
                length = int(self.headers.get("Content-Length", "0") or 0)
                raw = self.rfile.read(length) if length > 0 else b"{}"
                try:
                    payload = json.loads(raw.decode("utf-8"))
                except Exception:
                    payload = {}
                api_ref._handle_whatsapp_webhook(payload)
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"ok":true}')

            def log_message(self, fmt, *args):
                return

        try:
            server = ThreadingHTTPServer(("127.0.0.1", port), WhatsAppWebhookHandler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            self._whatsapp_server = server
            self._whatsapp_server_thread = thread
            self._whatsapp_server_port = port
            self._set_whatsapp_state(
                "listening",
                "Local webhook listener is running. Connect your public webhook URL in Meta.",
                listener_running=True,
            )
            return {"ok": True, "message": "Listener started.", "local_url": self._whatsapp_listener_url(cfg)}
        except Exception as exc:
            self._set_whatsapp_state("error", f"Listener failed: {exc}")
            return {"ok": False, "message": str(exc)}

    def _handle_whatsapp_webhook(self, payload):
        cfg = self._whatsapp_settings()
        default_code = cfg.get("default_country_code", "")
        changed = False
        for entry in payload.get("entry", []) or []:
            for change in (entry.get("changes") or []):
                value = change.get("value") or {}
                for message in (value.get("messages") or []):
                    source_phone = normalize_phone(message.get("from"), default_code)
                    if not source_phone:
                        continue
                    body = ""
                    if str(message.get("type") or "").lower() == "text":
                        body = str(((message.get("text") or {}).get("body")) or "").strip()
                    else:
                        body = str(message.get("type") or "message").strip()
                    record_inbound_message(source_phone, body)
                    append_whatsapp_activity(
                        {
                            "direction": "inbound",
                            "status": "received",
                            "phone": source_phone,
                            "detail": body or "Inbound message received.",
                        }
                    )
                    changed = True
                    self._process_pending_whatsapp_for_phone(source_phone)
                for status_row in (value.get("statuses") or []):
                    target_phone = normalize_phone(status_row.get("recipient_id"), default_code)
                    detail = str(status_row.get("status") or "").strip() or "status"
                    append_whatsapp_activity(
                        {
                            "direction": "outbound",
                            "status": detail,
                            "phone": target_phone,
                            "detail": f"Message {detail}.",
                        }
                    )
        if changed:
            self._set_whatsapp_state("ready", "Inbound WhatsApp session received.")

    def _deliver_whatsapp_report(self, report_item, from_pending=False):
        cfg = self._whatsapp_settings()
        phone = normalize_phone(
            (report_item or {}).get("phone"), cfg.get("default_country_code", "")
        )
        file_path = str((report_item or {}).get("file_path") or "").strip()
        lab_number = str((report_item or {}).get("lab_number") or "").strip()
        patient_name = str((report_item or {}).get("patient_name") or "").strip()
        if not phone or not file_path:
            return {"ok": False, "message": "Missing phone number or report path."}
        if not Path(file_path).exists():
            return {"ok": False, "message": "Report file not found for WhatsApp send."}
        current_status = get_report_status(lab_number)
        if str((current_status or {}).get("status") or "").lower() == "cancelled":
            self._set_whatsapp_state("cancelled", "WhatsApp send is cancelled for this report.")
            return {"ok": False, "message": "WhatsApp send is cancelled for this report."}
        intro = f"Hello {patient_name or 'Patient'}, your lab report is ready. Sending your report file now."
        caption = f"{patient_name or 'Patient'}, your lab report ({lab_number or 'report'}) is attached."
        self._set_whatsapp_state("sending", "Sending report on WhatsApp...")
        upsert_report_status(
            {
                "lab_number": lab_number,
                "patient_name": patient_name,
                "phone": phone,
                "file_path": file_path,
                "status": "sending",
                "detail": "Sending report document.",
            }
        )
        intro_result = send_text_message(
            phone,
            {
                "access_token": cfg.get("access_token"),
                "phone_number_id": cfg.get("phone_number_id"),
                "api_version": cfg.get("api_version"),
                "default_country_code": cfg.get("default_country_code"),
            },
            intro,
        )
        if not intro_result.get("ok"):
            upsert_report_status(
                {
                    "lab_number": lab_number,
                    "patient_name": patient_name,
                    "phone": phone,
                    "file_path": file_path,
                    "status": "unsent",
                    "detail": str(intro_result.get("message") or "WhatsApp intro message failed."),
                }
            )
            append_whatsapp_activity(
                {
                    "direction": "outbound",
                    "status": "failed",
                    "phone": phone,
                    "lab_number": lab_number,
                    "detail": str(intro_result.get("message") or "WhatsApp intro message failed."),
                }
            )
            self._set_whatsapp_state(
                "error",
                str(intro_result.get("message") or "WhatsApp intro message failed."),
            )
            return {
                "ok": False,
                "message": str(intro_result.get("message") or "WhatsApp intro message failed."),
            }
        current_status = get_report_status(lab_number)
        if str((current_status or {}).get("status") or "").lower() == "cancelled":
            self._set_whatsapp_state("cancelled", "WhatsApp send cancelled before document upload.")
            return {"ok": False, "message": "WhatsApp send cancelled before document upload."}
        result = send_document_message(
            file_path,
            phone,
            {
                "access_token": cfg.get("access_token"),
                "phone_number_id": cfg.get("phone_number_id"),
                "api_version": cfg.get("api_version"),
                "default_country_code": cfg.get("default_country_code"),
            },
            caption=caption,
        )
        if result.get("ok"):
            upsert_report_status(
                {
                    "lab_number": lab_number,
                    "patient_name": patient_name,
                    "phone": phone,
                    "file_path": file_path,
                    "status": "sent",
                    "detail": "Report PDF sent successfully.",
                    "message_id": result.get("message_id", ""),
                }
            )
            append_whatsapp_activity(
                {
                    "direction": "outbound",
                    "status": "sent",
                    "phone": phone,
                    "lab_number": lab_number,
                    "detail": f"Report PDF sent{(' from pending queue' if from_pending else '')}.",
                    "message_id": result.get("message_id", ""),
                }
            )
            self._set_whatsapp_state("sent", "Report sent on WhatsApp.")
            try:
                quota = self._dispatch_quota_state()
                actor = ((self._session.get("user") or {}).get("username") or "").strip()
                log_report_dispatch(
                    channel="whatsapp",
                    recipient=phone,
                    patient_name=patient_name,
                    lab_number=lab_number,
                    report_path=file_path,
                    status="sent",
                    detail="Report PDF sent successfully.",
                    plan_key=quota.get("plan_key", "basic"),
                    sent_by=actor,
                )
            except Exception:
                pass
            remove_pending_delivery(lab_number)
            return {"ok": True, "message": "Report sent on WhatsApp."}
        upsert_report_status(
            {
                "lab_number": lab_number,
                "patient_name": patient_name,
                "phone": phone,
                "file_path": file_path,
                "status": "unsent",
                "detail": str(result.get("message") or "WhatsApp send failed."),
            }
        )
        append_whatsapp_activity(
            {
                "direction": "outbound",
                "status": "failed",
                "phone": phone,
                "lab_number": lab_number,
                "detail": str(result.get("message") or "WhatsApp send failed."),
            }
        )
        self._set_whatsapp_state("error", str(result.get("message") or "WhatsApp send failed."))
        try:
            quota = self._dispatch_quota_state()
            actor = ((self._session.get("user") or {}).get("username") or "").strip()
            log_report_dispatch(
                channel="whatsapp",
                recipient=phone,
                patient_name=patient_name,
                lab_number=lab_number,
                report_path=file_path,
                status="failed",
                detail=str(result.get("message") or "WhatsApp send failed."),
                plan_key=quota.get("plan_key", "basic"),
                sent_by=actor,
            )
        except Exception:
            pass
        return {"ok": False, "message": str(result.get("message") or "WhatsApp send failed.")}

    def _start_whatsapp_send(self, report_item):
        item = dict(report_item or {})
        lab_number = str(item.get("lab_number") or "").strip()
        patient_name = str(item.get("patient_name") or "").strip()
        phone = str(item.get("phone") or "").strip()
        file_path = str(item.get("file_path") or "").strip()
        lic = get_license_status()
        quota = self._dispatch_quota_state(lic)
        limits = quota.get("limits") or {}
        counts = quota.get("counts") or {}
        wa_limit = limits.get("whatsapp")
        wa_sent = int(counts.get("whatsapp_sent") or 0)
        if wa_limit is not None and wa_sent >= int(wa_limit):
            msg = f"Daily WhatsApp limit reached ({wa_limit}/{wa_limit}) for Premium plan."
            self._set_whatsapp_state("blocked", msg)
            return {"ok": False, "code": "LIMIT_REACHED", "message": msg}
        upsert_report_status(
            {
                "lab_number": lab_number,
                "patient_name": patient_name,
                "phone": phone,
                "file_path": file_path,
                "status": "sending",
                "detail": "Send started.",
            }
        )

        def _worker():
            try:
                self._deliver_whatsapp_report(item, from_pending=False)
            except Exception as exc:
                upsert_report_status(
                    {
                        "lab_number": lab_number,
                        "patient_name": patient_name,
                        "phone": phone,
                        "file_path": file_path,
                        "status": "unsent",
                        "detail": str(exc),
                    }
                )
                append_whatsapp_activity(
                    {
                        "direction": "system",
                        "status": "failed",
                        "phone": phone,
                        "lab_number": lab_number,
                        "detail": str(exc),
                    }
                )
                self._set_whatsapp_state("error", str(exc))

        threading.Thread(target=_worker, daemon=True).start()
        return {"ok": True, "message": "WhatsApp send started.", "status": "sending"}

    def _process_pending_whatsapp_for_phone(self, phone):
        cfg = self._whatsapp_settings()
        matches = get_pending_for_phone(phone, cfg.get("default_country_code", ""))
        for item in matches:
            self._deliver_whatsapp_report(item, from_pending=True)

    def _attempt_whatsapp_delivery(self, report_payload):
        wa_enabled, _ = self._whatsapp_enabled_for_license()
        if not wa_enabled:
            return
        cfg = self._whatsapp_settings()
        if not cfg.get("enabled") or not cfg.get("auto_send"):
            return
        if not is_whatsapp_config_complete(cfg):
            self._set_whatsapp_state(
                "setup",
                "WhatsApp config is incomplete. Save access token and phone number ID.",
            )
            return
        phone = normalize_phone(
            (report_payload or {}).get("whatsapp_number"),
            cfg.get("default_country_code", ""),
        )
        if not phone:
            self._set_whatsapp_state("error", "No patient WhatsApp number found for this report.")
            return
        item = {
            "phone": phone,
            "patient_name": (report_payload or {}).get("name", ""),
            "lab_number": (report_payload or {}).get("lab_number", ""),
            "file_path": (report_payload or {}).get("file_path", ""),
            "default_country_code": cfg.get("default_country_code", ""),
        }
        self._start_whatsapp_send(item)
        return

    def send_report_path_to_whatsapp(self, path="", phone="", patient_name="", lab_number=""):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        wa_enabled, _ = self._whatsapp_enabled_for_license()
        if not wa_enabled:
            return {"ok": False, "code": "PLAN_LIMIT", "message": "WhatsApp is available in Premium and Enterprise plans."}
        cfg = self._whatsapp_settings()
        if not cfg.get("enabled"):
            self._set_whatsapp_state("disabled", "WhatsApp sending is disabled in the app.")
            return {"ok": False, "message": "WhatsApp sending is disabled in the app."}
        if not is_whatsapp_config_complete(cfg):
            self._set_whatsapp_state("setup", "Save access token and phone number ID first.")
            return {"ok": False, "message": "Save access token and phone number ID first."}
        target = self._resolve_share_target_path(path, lab_number)
        if not target or not Path(target).exists():
            return {"ok": False, "message": "Report file not found."}
        target_phone = normalize_phone(phone, cfg.get("default_country_code", ""))
        if not target_phone:
            return {"ok": False, "message": "No WhatsApp number saved for this patient."}
        return self._start_whatsapp_send(
            {
                "phone": target_phone,
                "patient_name": patient_name,
                "lab_number": lab_number,
                "file_path": target,
            }
        )

    def send_report_path_to_email(self, path="", email="", patient_name="", lab_number=""):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        email_enabled, lic = self._email_enabled_for_license()
        if not email_enabled:
            return {"ok": False, "code": "PLAN_LIMIT", "message": "Email dispatch is available in Premium and Enterprise plans."}
        quota = self._dispatch_quota_state(lic)
        email_limit = (quota.get("limits") or {}).get("email")
        email_sent = int((quota.get("counts") or {}).get("email_sent", 0))
        if email_limit is not None and email_sent >= int(email_limit):
            return {"ok": False, "code": "LIMIT_REACHED", "message": f"Daily email limit reached ({email_limit}/{email_limit})."}

        target = self._resolve_share_target_path(path, lab_number)
        if not target or not Path(target).exists():
            return {"ok": False, "message": "Report file not found."}
        recipient = str(email or "").strip()
        if "@" not in recipient:
            return {"ok": False, "message": "Valid email address is required."}
        cfg = self._email_settings()
        if not cfg.get("enabled"):
            return {"ok": False, "message": "Email dispatch is disabled in settings."}
        if not cfg.get("smtp_username") or not cfg.get("smtp_password"):
            return {"ok": False, "message": "SMTP username/app password missing in Email setup."}

        pdf_path = None
        try:
            from email.message import EmailMessage
            import mimetypes
            import smtplib

            src = Path(target)
            if src.suffix.lower() == ".docx":
                ok, p, msg = self._ensure_docx_preview_pdf(src)
                if not ok:
                    return {"ok": False, "message": msg or "Could not convert DOCX to PDF for email attachment."}
                pdf_path = Path(p)
            elif src.suffix.lower() == ".pdf":
                pdf_path = src
            else:
                return {"ok": False, "message": "Only DOCX/PDF report files are supported for email dispatch."}

            msg = EmailMessage()
            sender_name = str(cfg.get("sender_name") or "Path Lab Pro").strip()
            sender_email = str(cfg.get("smtp_username") or "").strip()
            msg["From"] = f"{sender_name} <{sender_email}>"
            msg["To"] = recipient
            msg["Subject"] = f"Your Lab Report - {sender_name}"
            msg.set_content(
                f"Dear {str(patient_name or 'Patient').strip() or 'Patient'},\n\n"
                f"Please find your lab report attached.\n"
                f"Lab No: {str(lab_number or '-').strip()}\n\n"
                "Regards,\n"
                f"{sender_name}"
            )

            mime, _ = mimetypes.guess_type(str(pdf_path))
            if not mime:
                mime = "application/pdf"
            maintype, subtype = mime.split("/", 1)
            with open(pdf_path, "rb") as f:
                msg.add_attachment(f.read(), maintype=maintype, subtype=subtype, filename=pdf_path.name)

            with smtplib.SMTP(str(cfg.get("smtp_host")), int(cfg.get("smtp_port") or 587), timeout=30) as server:
                if cfg.get("smtp_use_tls"):
                    server.starttls()
                server.login(str(cfg.get("smtp_username")), str(cfg.get("smtp_password")))
                server.send_message(msg)

            actor = ((self._session.get("user") or {}).get("username") or "").strip()
            log_report_dispatch(
                channel="email",
                recipient=recipient,
                patient_name=patient_name,
                lab_number=lab_number,
                report_path=str(pdf_path),
                status="sent",
                detail="Email sent with PDF attachment.",
                plan_key=quota.get("plan_key", "basic"),
                sent_by=actor,
            )
            return {"ok": True, "message": "Email sent successfully."}
        except Exception as e:
            try:
                actor = ((self._session.get("user") or {}).get("username") or "").strip()
                log_report_dispatch(
                    channel="email",
                    recipient=recipient,
                    patient_name=patient_name,
                    lab_number=lab_number,
                    report_path=str(pdf_path or target),
                    status="failed",
                    detail=str(e),
                    plan_key=quota.get("plan_key", "basic"),
                    sent_by=actor,
                )
            except Exception:
                pass
            return {"ok": False, "message": str(e)}

    def retry_whatsapp_send(self, lab_number=""):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        wa_enabled, _ = self._whatsapp_enabled_for_license()
        if not wa_enabled:
            return {"ok": False, "code": "PLAN_LIMIT", "message": "WhatsApp is available in Premium and Enterprise plans."}
        item = get_report_status(lab_number)
        if not item:
            return {"ok": False, "message": "WhatsApp send record not found."}
        status = str(item.get("status") or "").lower()
        if status == "sent":
            return {"ok": False, "message": "This report is already sent. Use resend instead."}
        if status == "cancelled":
            upsert_report_status({"lab_number": lab_number, "status": "unsent", "detail": "Cancelled send reopened for retry."})
            item = get_report_status(lab_number)
        return self._start_whatsapp_send(item)

    def resend_whatsapp_send(self, lab_number=""):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        wa_enabled, _ = self._whatsapp_enabled_for_license()
        if not wa_enabled:
            return {"ok": False, "code": "PLAN_LIMIT", "message": "WhatsApp is available in Premium and Enterprise plans."}
        item = get_report_status(lab_number)
        if not item:
            return {"ok": False, "message": "WhatsApp send record not found."}
        return self._start_whatsapp_send(item)

    def cancel_whatsapp_send(self, lab_number=""):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        wa_enabled, _ = self._whatsapp_enabled_for_license()
        if not wa_enabled:
            return {"ok": False, "code": "PLAN_LIMIT", "message": "WhatsApp is available in Premium and Enterprise plans."}
        item = get_report_status(lab_number)
        if not item:
            return {"ok": False, "message": "WhatsApp send record not found."}
        status = str(item.get("status") or "").lower()
        if status == "sent":
            return {"ok": False, "message": "Sent reports can only be resent, not cancelled."}
        updated = upsert_report_status(
            {
                "lab_number": lab_number,
                "status": "cancelled",
                "detail": "Send cancelled by user.",
            }
        )
        append_whatsapp_activity(
            {
                "direction": "system",
                "status": "cancelled",
                "phone": updated.get("phone", ""),
                "lab_number": lab_number,
                "detail": "Send cancelled by user.",
            }
        )
        self._set_whatsapp_state("cancelled", "WhatsApp send cancelled.")
        return {"ok": True, "message": "WhatsApp send cancelled."}

    def _drive_enabled_for_license(self):
        lic = self._effective_license_status()
        return is_drive_enabled(lic), lic

    def _whatsapp_enabled_for_license(self):
        lic = self._effective_license_status()
        feats = (lic.get("features") if isinstance(lic, dict) else {}) or {}
        return bool(feats.get("whatsapp_enabled", False)), lic

    def _email_enabled_for_license(self):
        lic = self._effective_license_status()
        feats = (lic.get("features") if isinstance(lic, dict) else {}) or {}
        return bool(feats.get("email_enabled", False)), lic

    def _dispatch_plan_key(self, lic=None):
        obj = lic if isinstance(lic, dict) else get_license_status()
        raw = str(obj.get("plan") or "").strip().lower()
        if raw in {"professional", "premium", "pro"}:
            return "professional"
        if raw == "enterprise":
            return "enterprise"
        return "basic"

    def _dispatch_limits(self, plan_key):
        p = str(plan_key or "basic").strip().lower()
        if p == "enterprise":
            return {"whatsapp": None, "email": None}
        if p == "professional":
            return {"whatsapp": 10, "email": 15}
        return {"whatsapp": 0, "email": 0}

    def _dispatch_quota_state(self, lic=None):
        plan_key = self._dispatch_plan_key(lic)
        limits = self._dispatch_limits(plan_key)
        counts = get_report_dispatch_daily_counts()
        return {
            "plan_key": plan_key,
            "limits": limits,
            "counts": counts,
            "whatsapp_remaining": None if limits["whatsapp"] is None else max(0, int(limits["whatsapp"] - counts.get("whatsapp_sent", 0))),
            "email_remaining": None if limits["email"] is None else max(0, int(limits["email"] - counts.get("email_sent", 0))),
        }

    def _is_enterprise_drive_auto(self, lic=None):
        settings = load_settings()
        return bool(settings.get("drive_auto_upload_enabled", True))

    def _start_drive_worker(self):
        if self._drive_worker_started:
            return
        self._drive_worker_started = True

        def _worker():
            while True:
                try:
                    enabled, _ = self._drive_enabled_for_license()
                    if enabled and is_online() and has_credentials():
                        def _ok(path, link):
                            self._set_drive_state("uploaded", "Uploaded from queue.", link=link, file_path=path)

                        def _err(path, msg):
                            self._set_drive_state("error", f"Queue upload error: {msg}", file_path=path)

                        process_queue_once(on_success=_ok, on_error=_err)
                    time.sleep(20)
                except Exception:
                    time.sleep(20)

        threading.Thread(target=_worker, daemon=True).start()

    def get_drive_status(self):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        self._start_drive_worker()
        enabled, lic = self._drive_enabled_for_license()
        queued = queued_count()
        creds_ok = has_credentials()
        report_target = self._resolve_share_target_path()
        report_ready = bool(report_target and Path(report_target).exists())
        token_ok = has_token()
        with self._lock:
            st = dict(self._drive_state)
        st["enabled"] = bool(enabled)
        st["plan"] = lic.get("plan", "basic")
        st["plan_name"] = lic.get("plan_name", "Basic")
        st["queued"] = queued
        st["has_credentials"] = creds_ok
        st["current_report_ready"] = report_ready
        st["is_authenticated"] = token_ok
        st["setup_complete"] = bool(enabled and creds_ok and token_ok)
        st["sync_mode"] = "auto" if self._is_enterprise_drive_auto(lic) else ("manual" if enabled else "disabled")
        if not enabled:
            st["message"] = "Drive upload is available in Premium / Enterprise."
        elif not creds_ok:
            st["message"] = "Missing credentials.json. Use Set Credentials File."
        return {"ok": True, **st}

    def connect_google_drive(self):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        enabled, _ = self._drive_enabled_for_license()
        if not enabled:
            self._set_drive_state("blocked", "Drive upload is available in Premium / Enterprise.")
            return {"ok": False, "message": "Drive upload is available in Premium / Enterprise."}
        if not has_credentials():
            self._set_drive_state("error", "Missing Google credentials.json")
            return {"ok": False, "message": "Missing credentials.json. Use Set Credentials File."}
        try:
            authenticate_drive()
            self._set_drive_state("ready", "Google Drive authenticated.")
            return {"ok": True, "message": "Google Drive authenticated."}
        except Exception as e:
            self._set_drive_state("error", str(e))
            return {"ok": False, "message": str(e)}

    def upload_current_report_to_drive(self):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        enabled, _ = self._drive_enabled_for_license()
        if not enabled:
            self._set_drive_state("blocked", "Drive upload is available in Premium / Enterprise.")
            return {"ok": False, "message": "Drive upload is available in Premium / Enterprise."}
        if not has_credentials():
            self._set_drive_state("error", "Missing Google credentials.json")
            return {"ok": False, "message": "Missing credentials.json. Use Set Credentials File."}
        target = self._resolve_share_target_path()
        if not target:
            return {"ok": False, "message": "Generate a report first."}
        p = Path(target)
        if not p.exists():
            return {"ok": False, "message": "Report file not found for upload."}
        self._set_drive_state("uploading", "Uploading to Drive...", file_path=str(p))

        def _ok(link):
            self._set_drive_state("uploaded", "Uploaded to Google Drive.", link=link, file_path=str(p))
            if self.current_lab_number:
                try:
                    update_drive_link(self.current_lab_number, link)
                except Exception:
                    pass

        def _err(msg):
            enqueue_report(str(p))
            self._set_drive_state("queued", f"Queued (offline). {msg}", file_path=str(p))

        upload_report_async(str(p), callback=_ok, error_callback=_err)
        return {"ok": True, "message": "Drive upload started."}

    def upload_report_path_to_drive(self, path="", lab_number=""):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        enabled, _ = self._drive_enabled_for_license()
        if not enabled:
            self._set_drive_state("blocked", "Drive upload is available in Premium / Enterprise.")
            return {"ok": False, "message": "Drive upload is available in Premium / Enterprise."}
        if not has_credentials():
            self._set_drive_state("error", "Missing Google credentials.json")
            return {"ok": False, "message": "Missing credentials.json. Use Set Credentials File."}
        target = self._resolve_share_target_path(path, lab_number)
        if not target:
            return {"ok": False, "message": "Missing report path."}
        p = Path(target)
        if not p.exists():
            return {"ok": False, "message": "Selected report file not found."}
        self._set_drive_state("uploading", "Uploading selected report to Drive...", file_path=str(p))
        if not is_online():
            enqueue_report(str(p))
            self._set_drive_state("queued", "Offline. Report queued for auto-upload.", file_path=str(p))
            return {"ok": False, "queued": True, "message": "Offline. Report queued for auto-upload."}
        try:
            link = upload_file_to_drive(str(p))
            self._set_drive_state("uploaded", "Selected report uploaded to Google Drive.", link=link, file_path=str(p))
            if lab_number:
                try:
                    update_drive_link(str(lab_number), link)
                except Exception:
                    pass
            return {"ok": True, "message": "Selected report uploaded to Google Drive.", "link": link, "file_path": str(p)}
        except Exception as e:
            msg = str(e)
            enqueue_report(str(p))
            self._set_drive_state("queued", f"Queued (offline). {msg}", file_path=str(p))
            return {"ok": False, "queued": True, "message": f"Queued for retry. {msg}"}

    def retry_drive_queue(self):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        enabled, _ = self._drive_enabled_for_license()
        if not enabled:
            self._set_drive_state("blocked", "Drive upload is available in Premium / Enterprise.")
            return {"ok": False, "message": "Drive upload is available in Premium / Enterprise."}
        if not has_credentials():
            self._set_drive_state("error", "Missing Google credentials.json")
            return {"ok": False, "message": "Missing credentials.json. Use Set Credentials File."}
        if not is_online():
            self._set_drive_state("queued", "Offline. Queue will auto-upload when online.")
            return {"ok": False, "message": "Offline. Retry when internet is available."}

        def _ok(path, link):
            self._set_drive_state("uploaded", "Uploaded from queue.", link=link, file_path=path)

        def _err(path, msg):
            self._set_drive_state("error", f"Queue upload error: {msg}", file_path=path)

        out = process_queue_once(on_success=_ok, on_error=_err)
        processed = out.get("processed", 0) if isinstance(out, dict) else 0
        if processed:
            return {"ok": True, "message": f"Processed {processed} queued report(s)."}
        return {"ok": True, "message": "No queued reports."}

    def sync_reports_from_drive_now(self):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        try:
            init_db()
            known_labs = set()
            with self._db() as con:
                rows = con.execute("SELECT lab_number FROM combined_reports").fetchall()
                known_labs = {str(r[0]).strip() for r in rows if r and r[0]}
            def _on_synced(meta):
                insert_report(meta)
                if meta.get("lab_number") and meta.get("drive_link"):
                    update_drive_link(meta["lab_number"], meta["drive_link"])
            res = sync_reports_from_drive(
                target_dir=get_pdf_dir(),
                known_lab_numbers=known_labs,
                on_report_synced=_on_synced,
                allow_interactive=False,
            )
            if res.get("ok") and res.get("downloaded"):
                self._set_drive_state("synced", res.get("message") or "Synced from Drive.")
            return res
        except Exception as e:
            return {"ok": False, "downloaded": 0, "message": f"Drive sync failed: {e}"}

    def choose_drive_credentials(self):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        if self.web_mode:
            return {"ok": False, "message": "Set GOOGLE_DRIVE_CREDENTIALS_JSON / GOOGLE_DRIVE_TOKEN_JSON or Service Account env var in web mode."}
        try:
            if not webview.windows:
                return {"ok": False, "message": "Window not ready."}
            window = webview.windows[0]
            picked = window.create_file_dialog(
                webview.OPEN_DIALOG,
                allow_multiple=False,
                file_types=("Google OAuth credentials (*.json)",),
            )
            if not picked:
                return {"ok": False, "message": "No file selected."}
            src = Path(picked[0])
            if not src.exists():
                return {"ok": False, "message": "Credentials file not found."}
            dest_dir = STATE_DIR / "config"
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest = dest_dir / "credentials.json"
            shutil.copy2(src, dest)
            self._set_drive_state("ready", "Credentials saved. Connect Google Drive to authenticate.")
            return {
                "ok": True,
                "message": f"Credentials saved to {dest}",
                "path": str(dest),
            }
        except Exception as e:
            return {"ok": False, "message": str(e)}

    def get_whatsapp_status(self):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        wa_enabled, _ = self._whatsapp_enabled_for_license()
        if not wa_enabled:
            return {"ok": False, "code": "PLAN_LIMIT", "message": "WhatsApp is available in Premium and Enterprise plans."}
        quota = self._dispatch_quota_state()
        cfg = self._whatsapp_settings()
        with self._lock:
            state = dict(self._whatsapp_state)
        activity = load_whatsapp_activity()
        reports = list_report_statuses(40)
        today_key = datetime.now().strftime("%Y-%m-%d")
        sent_today = 0
        failed_today = 0
        for row in activity:
            stamp = str((row or {}).get("time") or "")
            if not stamp.startswith(today_key):
                continue
            status = str((row or {}).get("status") or "").lower()
            if status == "sent":
                sent_today += 1
            elif status == "failed":
                failed_today += 1
        sent_today = int((quota.get("counts") or {}).get("whatsapp_sent", sent_today))
        config_complete = is_whatsapp_config_complete(cfg)
        setup_complete = bool(cfg.get("enabled") and config_complete)
        if not cfg.get("enabled"):
            state["message"] = "WhatsApp sending is disabled. Enable it and save your setup."
        elif not config_complete:
            state["message"] = "Complete access token and phone number ID."
        elif not activity:
            state["message"] = "Setup is ready. Generated reports will send the PDF to the saved patient number."
        return {
            "ok": True,
            **state,
            "enabled": bool(cfg.get("enabled")),
            "auto_send": bool(cfg.get("auto_send")),
            "config_complete": config_complete,
            "setup_complete": setup_complete,
            "listener_running": False,
            "local_url": "",
            "public_url": "",
            "open_sessions": [],
            "open_session_count": 1 if setup_complete else 0,
            "pending": [],
            "pending_count": failed_today,
            "reports": reports,
            "activity": activity[-16:][::-1],
            "sent_today": sent_today,
            "failed_today": failed_today,
            "quota": quota,
            "config": {
                "access_token": cfg.get("access_token", ""),
                "phone_number_id": cfg.get("phone_number_id", ""),
                "business_account_id": cfg.get("business_account_id", ""),
                "api_version": cfg.get("api_version", "v23.0"),
                "default_country_code": cfg.get("default_country_code", ""),
            },
        }

    def save_whatsapp_setup(self, payload):
        auth = self._auth_required("admin")
        if not auth.get("ok"):
            return auth
        wa_enabled, _ = self._whatsapp_enabled_for_license()
        if not wa_enabled:
            return {"ok": False, "code": "PLAN_LIMIT", "message": "WhatsApp is available in Premium and Enterprise plans."}
        data = payload or {}
        current = load_settings()
        try:
            webhook_port = int(data.get("port", current.get("whatsapp_webhook_port", 8765)) or 8765)
        except Exception:
            webhook_port = int(current.get("whatsapp_webhook_port", 8765) or 8765)
        has_enabled = "enabled" in data
        has_auto_send = "auto_send" in data
        updated = save_settings(
            {
                "whatsapp_enabled": bool(data.get("enabled")) if has_enabled else bool(current.get("whatsapp_enabled", False)),
                "whatsapp_auto_send": bool(data.get("auto_send")) if has_auto_send else bool(current.get("whatsapp_auto_send", True)),
                "whatsapp_access_token": str(
                    data.get("access_token") if str(data.get("access_token", "")).strip() else current.get("whatsapp_access_token", "")
                ).strip(),
                "whatsapp_phone_number_id": str(
                    data.get("phone_number_id") if str(data.get("phone_number_id", "")).strip() else current.get("whatsapp_phone_number_id", "")
                ).strip(),
                "whatsapp_business_account_id": str(
                    data.get("business_account_id") if str(data.get("business_account_id", "")).strip() else current.get("whatsapp_business_account_id", "")
                ).strip(),
                "whatsapp_webhook_port": webhook_port,
                "whatsapp_api_version": str(
                    data.get("api_version") if str(data.get("api_version", "")).strip() else current.get("whatsapp_api_version", "v23.0")
                ).strip()
                or "v23.0",
                "whatsapp_default_country_code": str(
                    data.get(
                        "default_country_code", ""
                    )
                ).strip() or str(current.get("whatsapp_default_country_code", "")).strip(),
            }
        )
        try:
            WHATSAPP_SETUP_FILE.parent.mkdir(parents=True, exist_ok=True)
            WHATSAPP_SETUP_FILE.write_text(
                json.dumps(
                    {
                        "whatsapp_enabled": updated.get("whatsapp_enabled", False),
                        "whatsapp_auto_send": updated.get("whatsapp_auto_send", True),
                        "whatsapp_access_token": updated.get("whatsapp_access_token", ""),
                        "whatsapp_phone_number_id": updated.get("whatsapp_phone_number_id", ""),
                        "whatsapp_business_account_id": updated.get("whatsapp_business_account_id", ""),
                        "whatsapp_verify_token": updated.get("whatsapp_verify_token", ""),
                        "whatsapp_webhook_public_url": updated.get("whatsapp_webhook_public_url", ""),
                        "whatsapp_webhook_port": updated.get("whatsapp_webhook_port", 8765),
                        "whatsapp_api_version": updated.get("whatsapp_api_version", "v23.0"),
                        "whatsapp_default_country_code": updated.get("whatsapp_default_country_code", ""),
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )
        except Exception:
            pass
        # Persist WhatsApp keys in SQLite for durability
        set_app_setting("whatsapp_enabled", str(updated.get("whatsapp_enabled", False)))
        set_app_setting("whatsapp_auto_send", str(updated.get("whatsapp_auto_send", True)))
        set_app_setting("whatsapp_access_token", updated.get("whatsapp_access_token", ""))
        set_app_setting("whatsapp_phone_number_id", updated.get("whatsapp_phone_number_id", ""))
        set_app_setting("whatsapp_business_account_id", updated.get("whatsapp_business_account_id", ""))
        set_app_setting("whatsapp_webhook_port", str(updated.get("whatsapp_webhook_port", 8765)))
        set_app_setting("whatsapp_api_version", updated.get("whatsapp_api_version", "v23.0"))
        set_app_setting("whatsapp_default_country_code", updated.get("whatsapp_default_country_code", ""))
        
        cfg = self._whatsapp_settings()
        self._audit("save_whatsapp_setup", cfg.get("phone_number_id", ""))
        return {
            "ok": True,
            "message": "WhatsApp setup saved.",
            "settings": updated,
            "status": self.get_whatsapp_status(),
        }

    def save_email_setup(self, payload):
        auth = self._auth_required("admin")
        if not auth.get("ok"):
            return auth
        email_enabled, _ = self._email_enabled_for_license()
        if not email_enabled:
            return {"ok": False, "code": "PLAN_LIMIT", "message": "Email dispatch is available in Premium and Enterprise plans."}
        data = payload or {}
        current = load_settings()
        try:
            smtp_port = int(data.get("smtp_port", current.get("smtp_port", 587)) or 587)
        except Exception:
            smtp_port = int(current.get("smtp_port", 587) or 587)
        updated = save_settings(
            {
                "email_enabled": bool(data.get("enabled", current.get("email_enabled", False))),
                "email_auto_send": bool(data.get("auto_send", current.get("email_auto_send", False))),
                "smtp_host": str(data.get("smtp_host") or current.get("smtp_host", "smtp.gmail.com")).strip() or "smtp.gmail.com",
                "smtp_port": smtp_port,
                "smtp_use_tls": bool(data.get("smtp_use_tls", current.get("smtp_use_tls", True))),
                "smtp_username": str(data.get("smtp_username") if str(data.get("smtp_username", "")).strip() else current.get("smtp_username", "")).strip(),
                "smtp_password": str(data.get("smtp_password") if str(data.get("smtp_password", "")).strip() else current.get("smtp_password", "")).strip(),
                "email_sender_name": str(data.get("sender_name") or current.get("email_sender_name", "Path Lab Pro")).strip() or "Path Lab Pro",
            }
        )
        self._audit("save_email_setup", str(updated.get("smtp_username") or ""))
        return {"ok": True, "message": "Email setup saved.", "settings": updated, "status": self.get_dispatch_center_status()}

    def get_dispatch_center_status(self):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        lic = get_license_status()
        quota = self._dispatch_quota_state(lic)
        wa_enabled, _ = self._whatsapp_enabled_for_license()
        email_enabled, _ = self._email_enabled_for_license()
        wa_status = self.get_whatsapp_status() if wa_enabled else {"ok": False, "message": "Locked"}
        email_cfg = self._email_settings()
        recent = get_report_dispatch_recent(60)
        return {
            "ok": True,
            "plan": self._dispatch_plan_key(lic),
            "quota": quota,
            "channels": {
                "whatsapp": {
                    "enabled": bool(wa_enabled),
                    "sent_today": int((quota.get("counts") or {}).get("whatsapp_sent", 0)),
                    "limit": (quota.get("limits") or {}).get("whatsapp"),
                    "remaining": quota.get("whatsapp_remaining"),
                    "status": wa_status.get("status") if isinstance(wa_status, dict) else "locked",
                    "message": wa_status.get("message") if isinstance(wa_status, dict) else "Locked",
                },
                "email": {
                    "enabled": bool(email_enabled),
                    "configured": bool(email_cfg.get("smtp_username") and email_cfg.get("smtp_password")),
                    "active": bool(email_cfg.get("enabled")),
                    "sent_today": int((quota.get("counts") or {}).get("email_sent", 0)),
                    "limit": (quota.get("limits") or {}).get("email"),
                    "remaining": quota.get("email_remaining"),
                },
            },
            "email_config": email_cfg,
            "recent_dispatch": recent,
        }

    def _post_save_report_async(self, report_payload, recent_item, temp_paths, send_whatsapp=True):
        def _worker():
            try:
                init_db()
                insert_report(report_payload)
            except Exception as err:
                print(f"[WARN] Background DB save failed: {err}")
            if send_whatsapp:
                try:
                    self._attempt_whatsapp_delivery(report_payload)
                except Exception as err:
                    print(f"[WARN] WhatsApp background send failed: {err}")
            try:
                recent = load_recent_patients()
                recent.append(recent_item)
                save_recent_patients(recent)
            except Exception as err:
                print(f"[WARN] Background recent save failed: {err}")
            try:
                from .docx_gen import cleanup_file_with_retry
                for path in temp_paths:
                    try:
                        if path and Path(path).exists():
                            cleanup_file_with_retry(path, retries=3, delay_sec=0.1)
                    except Exception:
                        pass
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True).start()

    def _load_test_defs(self):
        from .tests import TESTS, ALIASES

        defs = {}
        ensure_templates()
        cached = self._load_defs_cache()
        signature = self._templates_signature()
        if cached and cached.get("signature") == signature:
            return cached.get("defs", {})

        auto_keys = {"HB_PERCENT", "HB%", "%", "HB_100", "LAB_REF", "SE_CR_LR"}
        key_aliases = {
            "SE_CL": "CHLO",
            "PLATELET": "Platelet",
            "HAEMOGLOBIN": "Haemoglobin",
        }

        for test_name, test_def in TESTS.items():
            rows = []
            for section in test_def.sections:
                for label, key, ref in section.rows:
                    if not key:
                        continue
                    if key in auto_keys:
                        continue
                    ui_key = key_aliases.get(key, key)
                    ui_label = (label or ui_key).strip()
                    rows.append({"label": ui_label, "key": ui_key, "ref": ref or ""})
            defs[test_name] = {"name": test_name, "rows": rows}

        for alias_name, canonical_name in ALIASES.items():
            alias_key = alias_name.replace("_", "+")
            if canonical_name in defs:
                defs[alias_key] = defs[canonical_name]

        # Merge custom test catalog from settings into runtime definitions.
        for custom_name, item in _get_custom_tests_catalog().items():
            if not isinstance(item, dict):
                continue
            if not bool(item.get("active", True)):
                continue
            rows = []
            for field in (item.get("fields") or []):
                if not isinstance(field, dict):
                    continue
                key = str(field.get("placeholder") or "").strip()
                if not key:
                    continue
                label = str(field.get("label") or key).strip()
                ref = str(field.get("ref") or "").strip()
                rows.append({"label": label, "key": key, "ref": ref})
                ref_ph = str(field.get("reference_placeholder") or "").strip()
                if ref_ph and ref_ph not in auto_keys:
                    rows.append({"label": f"{label} Ref", "key": ref_ph, "ref": ""})
            defs[custom_name] = {
                "name": custom_name,
                "rows": rows,
                "aliases": item.get("aliases") if isinstance(item.get("aliases"), list) else [],
                "display_name": str(item.get("display_name") or custom_name).strip(),
                "category": str(item.get("category") or "").strip(),
                "sample_type": str(item.get("sample_type") or "").strip(),
            }

        self._save_defs_cache(signature, defs)
        return defs

    def _parse_ref_bounds(self, ref_text):
        t = str(ref_text or "").strip()
        if not t:
            return None, None
        nums = []
        cur = ""
        for ch in t:
            if ch.isdigit() or ch in ".-":
                cur += ch
            else:
                if cur not in ("", "-", ".", "-."):
                    try:
                        nums.append(float(cur))
                    except Exception:
                        pass
                cur = ""
        if cur not in ("", "-", ".", "-."):
            try:
                nums.append(float(cur))
            except Exception:
                pass
        if len(nums) >= 2:
            return nums[0], nums[1]
        if "<" in t and nums:
            return None, nums[0]
        if ">" in t and nums:
            return nums[0], None
        return None, None

    def _field_aliases(self, key):
        out = {str(key or "").strip()}
        k = str(key or "").strip()
        if k == "CHLO":
            out.add("SE_CL")
        if k == "SE_CL":
            out.add("CHLO")
        if k == "Platelet":
            out.add("PLATELET")
        if k == "PLATELET":
            out.add("Platelet")
        if k == "Haemoglobin":
            out.add("HAEMOGLOBIN")
        if k == "HAEMOGLOBIN":
            out.add("Haemoglobin")
        return {x for x in out if x}

    def _gender_limits_for_key(self, key, gender):
        k = str(key or "").strip()
        g = str(gender or "").strip().lower()
        if k == "SE_CR":
            if g == "female":
                return 0.6, 1.1
            return 0.7, 1.3
        if k == "URIC_ACID":
            if g == "female":
                return 2.4, 6.0
            return 3.4, 7.0
        return None, None

    def _get_test_field_limits_store(self):
        s = load_settings()
        store = s.get("test_field_limits")
        if isinstance(store, dict):
            return store
        return {}

    def _resolve_limits_for_selected(self, selected_tests):
        defs = self.get_test_defs()
        if isinstance(defs, dict) and defs.get("ok") is False:
            return {}
        field_store = self._get_test_field_limits_store()
        out = {}
        for t in (selected_tests or []):
            test_key = str(t or "").strip()
            tdef = (defs or {}).get(test_key) or {"rows": []}
            saved = field_store.get(test_key) if isinstance(field_store.get(test_key), dict) else {}
            for row in (tdef.get("rows") or []):
                rkey = str((row or {}).get("key") or "").strip()
                if not rkey:
                    continue
                user_entry = saved.get(rkey) if isinstance(saved.get(rkey), dict) else {}
                lo = user_entry.get("lower_limit")
                hi = user_entry.get("upper_limit")
                if lo in ("", None) and hi in ("", None):
                    lo, hi = self._parse_ref_bounds((row or {}).get("ref") or "")
                try:
                    lo = None if lo in ("", None) else float(lo)
                except Exception:
                    lo = None
                try:
                    hi = None if hi in ("", None) else float(hi)
                except Exception:
                    hi = None
                for alias_key in self._field_aliases(rkey):
                    if alias_key not in out:
                        out[alias_key] = {"lower_limit": lo, "upper_limit": hi}
        return out

    def _templates_signature(self):
        items = []
        for p in sorted(TEMPLATE_DIR.glob("*.docx")):
            try:
                st = p.stat()
                items.append(f"{p.name}:{int(st.st_mtime)}:{st.st_size}")
            except Exception:
                items.append(p.name)
        try:
            custom_catalog = _get_custom_tests_catalog()
            items.append(
                "custom_tests:" + json.dumps(custom_catalog, sort_keys=True, ensure_ascii=False)
            )
        except Exception:
            items.append("custom_tests:err")
        items.append("defs_schema:v5")
        return "|".join(items)

    def _load_defs_cache(self):
        cache_file = STATE_DIR / "test_defs_cache.json"
        try:
            if not cache_file.exists():
                return None
            return json.loads(cache_file.read_text(encoding="utf-8"))
        except Exception:
            return None

    def _save_defs_cache(self, signature, defs):
        cache_file = STATE_DIR / "test_defs_cache.json"
        try:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(
                json.dumps({"signature": signature, "defs": defs}, ensure_ascii=False),
                encoding="utf-8",
            )
        except Exception:
            pass

    def get_recent(self):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        recent = load_recent_patients()
        names = sorted({r.get("name", "") for r in recent if r.get("name")})
        doctors = sorted({r.get("doctor", "") for r in recent if r.get("doctor")})
        return {"names": names, "doctors": doctors}

    def get_recent_reports(self):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        init_db()
        return get_recent_reports_page(1, 10)

    def get_recent_reports_page(self, page=1, page_size=10):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        init_db()
        return get_recent_reports_page(page, page_size)

    def get_revenue(self):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        init_db()
        return get_revenue_summary(24)

    def get_revenue_intelligence(
        self,
        range_key="30d",
        start_date="",
        end_date="",
        test_search="",
        test_sort="revenue_desc",
        test_page=1,
        test_page_size=10,
    ):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        if not self._has_feature("advanced_analytics"):
            return {"ok": False, "code": "PLAN_LIMIT", "message": "Advanced analytics is not available in current plan."}
        init_db()
        user = self._session.get("user") or {}
        role = str(user.get("role") or "viewer").lower()
        username = str(user.get("username") or "").strip()
        data = get_revenue_intelligence(
            range_key=range_key,
            start_date=start_date,
            end_date=end_date,
            role=role,
            username=username,
            test_search=test_search,
            test_sort=test_sort,
            test_page=test_page,
            test_page_size=test_page_size,
        )
        if not self._has_feature("auto_sync_enabled"):
            data["forecast"] = None
        return {"ok": True, "data": data}

    def _export_revenue_csv(self, file_path, data):
        import csv

        p = Path(file_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Metric", "Value"])
            k = data.get("kpis", {})
            w.writerow(["All Time Revenue", k.get("all_time_revenue", 0)])
            w.writerow(["Selected Revenue", k.get("selected_revenue", 0)])
            w.writerow(["Growth", (k.get("growth") or {}).get("label", "0%")])
            w.writerow(["Highest Earning Test", k.get("highest_earning_test", "-")])
            w.writerow(["Top Technician", k.get("top_technician", "-")])
            w.writerow(["Dominant Payment Mode", k.get("dominant_payment_mode", "-")])
            w.writerow([])
            w.writerow(["By Test"])
            w.writerow(["Test Name", "Count", "Total Revenue", "% Contribution", "Trend"])
            for row in ((data.get("by_test") or {}).get("rows") or []):
                w.writerow(
                    [
                        row.get("test_name", ""),
                        row.get("count", 0),
                        row.get("total_revenue", 0),
                        row.get("contribution_pct", 0),
                        ((row.get("trend") or {}).get("label", "0%")),
                    ]
                )
            w.writerow([])
            w.writerow(["By Payment Mode"])
            w.writerow(["Mode", "Revenue", "Percentage"])
            for row in (data.get("by_payment_mode") or []):
                w.writerow([row.get("mode", ""), row.get("total_revenue", 0), row.get("pct", 0)])

    def export_revenue_csv(self, range_key="30d", start_date="", end_date=""):
        auth = self._auth_required("admin")
        if not auth.get("ok"):
            return auth
        if not self._has_feature("export_enabled"):
            return {"ok": False, "code": "PLAN_LIMIT", "message": "Export is not available in current plan."}
        data_res = self.get_revenue_intelligence(range_key, start_date, end_date)
        if not data_res.get("ok"):
            return data_res
        data = data_res.get("data") or {}
        default_name = f"Revenue_Analytics_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        if self.web_mode:
            try:
                dest = Path(get_pdf_dir()) / default_name
                dest.parent.mkdir(parents=True, exist_ok=True)
                self._export_revenue_csv(str(dest), data)
                return self._web_download_response(str(dest), inline=False)
            except Exception as e:
                return {"ok": False, "message": str(e)}
        try:
            import webview
            if not webview.windows:
                return {"ok": False, "message": "Window not ready."}
            window = webview.windows[0]
            picked = window.create_file_dialog(
                webview.SAVE_DIALOG,
                save_filename=default_name,
                file_types=("CSV (*.csv)",),
            )
            if not picked or len(picked) == 0:
                return {"ok": False, "message": "Export cancelled."}
            path = picked[0]
            self._export_revenue_csv(path, data)
            return {"ok": True, "path": path}
        except Exception as e:
            return {"ok": False, "message": str(e)}

    def export_revenue_excel(self, range_key="30d", start_date="", end_date=""):
        auth = self._auth_required("admin")
        if not auth.get("ok"):
            return auth
        if not self._has_feature("export_enabled"):
            return {"ok": False, "code": "PLAN_LIMIT", "message": "Export is not available in current plan."}
        data_res = self.get_revenue_intelligence(range_key, start_date, end_date)
        if not data_res.get("ok"):
            return data_res
        data = data_res.get("data") or {}
        default_name = f"Revenue_Analytics_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xls"
        if self.web_mode:
            try:
                dest = Path(get_pdf_dir()) / default_name
                dest.parent.mkdir(parents=True, exist_ok=True)
                with open(dest, "w", encoding="utf-8") as f:
                    f.write("Metric\tValue\n")
                    k = data.get("kpis", {})
                    f.write(f"All Time Revenue\t{k.get('all_time_revenue', 0)}\n")
                    f.write(f"Selected Revenue\t{k.get('selected_revenue', 0)}\n")
                    f.write(f"Growth\t{(k.get('growth') or {}).get('label', '0%')}\n")
                    f.write(f"Highest Earning Test\t{k.get('highest_earning_test', '-')}\n")
                    f.write(f"Top Technician\t{k.get('top_technician', '-')}\n")
                    f.write(f"Dominant Payment Mode\t{k.get('dominant_payment_mode', '-')}\n")
                return self._web_download_response(str(dest), inline=False)
            except Exception as e:
                return {"ok": False, "message": str(e)}
        try:
            import webview
            if not webview.windows:
                return {"ok": False, "message": "Window not ready."}
            window = webview.windows[0]
            picked = window.create_file_dialog(
                webview.SAVE_DIALOG,
                save_filename=default_name,
                file_types=("Excel (*.xls)",),
            )
            if not picked or len(picked) == 0:
                return {"ok": False, "message": "Export cancelled."}
            path = picked[0]
            # Excel-compatible tab-separated export without heavy dependencies.
            p = Path(path)
            p.parent.mkdir(parents=True, exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write("Metric\tValue\n")
                k = data.get("kpis", {})
                f.write(f"All Time Revenue\t{k.get('all_time_revenue', 0)}\n")
                f.write(f"Selected Revenue\t{k.get('selected_revenue', 0)}\n")
                f.write(f"Growth\t{(k.get('growth') or {}).get('label', '0%')}\n")
                f.write(f"Highest Earning Test\t{k.get('highest_earning_test', '-')}\n")
                f.write(f"Top Technician\t{k.get('top_technician', '-')}\n")
                f.write(f"Dominant Payment Mode\t{k.get('dominant_payment_mode', '-')}\n")
            return {"ok": True, "path": path}
        except Exception as e:
            return {"ok": False, "message": str(e)}

    def auth_bootstrap_if_needed(self):
        init_db()
        settings = load_settings()
        count = users_count()
        needs_setup = bool(count == 0)
        return {
            "ok": True,
            "needs_setup": needs_setup,
            "users_count": count,
            "onboarding_completed": bool(settings.get("onboarding_completed", False)),
            "setup_wizard_force_run": bool(settings.get("setup_wizard_force_run", False)),
        }

    def get_onboarding_status(self):
        init_db()
        settings = load_settings()
        count = users_count()
        auth_enabled = self._effective_auth_enabled(settings)
        skip_ob = (
            os.environ.get("PLP_SKIP_ONBOARDING", "").strip().lower() in {"1", "true", "yes"}
            or (self.web_mode and not auth_enabled)
        )
        needs_onboarding = False if skip_ob else bool(count == 0)
        return {
            "ok": True,
            "needs_onboarding": needs_onboarding,
            "onboarding_completed": bool(settings.get("onboarding_completed", False)),
            "onboarding_version": int(settings.get("onboarding_version", 1) or 1),
            "users_count": count,
        }

    def get_login_options(self):
        init_db()
        settings = load_settings()
        count = users_count()
        lic = self._effective_license_status()
        theme_db = get_app_setting("theme")
        theme = str(theme_db or settings.get("theme") or "pastel_classic").strip() or "pastel_classic"
        auth_enabled = self._effective_auth_enabled(settings)
        skip_ob = (
            os.environ.get("PLP_SKIP_ONBOARDING", "").strip().lower() in {"1", "true", "yes"}
            or (self.web_mode and not auth_enabled)
        )
        needs_onboarding = False if skip_ob else bool(count == 0)
        recovery_configured = bool((settings.get("admin_recovery_hash") or "").strip())
        return {
            "ok": True,
            "needs_onboarding": needs_onboarding,
            "allow_setup_admin": count == 0,
            "allow_recover_admin": count > 0,
            "recovery_configured": recovery_configured,
            "users_count": count,
            "license": lic,
            "auth_enabled": auth_enabled,
            "theme": theme,
        }

    def get_license_status(self):
        return {"ok": True, "license": self._effective_license_status()}

    def activate_license(self, license_text, server_url="", public_key=""):
        res = activate_license(license_text)
        return {"ok": bool(res.get("ok")), "license": res, "message": res.get("message", "")}

    def validate_license_online(self, server_url="", public_key=""):
        res = validate_online()
        return {"ok": bool(res.get("ok")), "license": res, "message": res.get("message", "")}

    def renew_license_online(self, duration_days=30, server_url="", public_key=""):
        res = renew_online(duration_days=duration_days)
        return {"ok": bool(res.get("ok")), "license": res, "message": res.get("message", "")}

    def suspend_license_online(self, server_url=""):
        auth = self._auth_required("admin")
        if not auth.get("ok"):
            return auth
        res = suspend_online(server_url=server_url)
        return {"ok": bool(res.get("ok")), "license": res, "message": res.get("message", "")}

    def admin_generate_dev_license(self, plan="basic", duration_type="monthly"):
        auth = self._auth_required("admin")
        if not auth.get("ok"):
            return auth
        return {
            "ok": False,
            "message": "Developer/offline license generation is disabled in hardened mode.",
        }

    def save_onboarding_clinic(self, payload):
        payload = payload or {}
        save_settings(
            {
                "clinic_name": (payload.get("clinic_name") or "").strip(),
                "clinic_address": (payload.get("clinic_address") or "").strip(),
                "clinic_phone": (payload.get("clinic_phone") or "").strip(),
                "owner_name": (payload.get("owner_name") or "").strip(),
                "license_email": (payload.get("license_email") or "").strip(),
                "lab_region": (payload.get("lab_region") or "").strip(),
            }
        )
        return {"ok": True}

    def sync_device_on_start(self, owner_name="", lab_region="", server_url=""):
        settings = load_settings()
        owner = (owner_name or settings.get("owner_name") or "").strip()
        region = (lab_region or settings.get("lab_region") or "").strip()
        email = (settings.get("license_email") or "").strip()
        if not self.web_mode and has_credentials() and has_token():
            threading.Thread(target=self.sync_reports_from_drive_now, daemon=True).start()
        return sync_device_details(owner_name=owner, lab_region=region, email=email)

    def get_test_master_setup(self):
        init_db()
        return {"ok": True, "rows": get_test_master_rows()}

    def save_test_master_setup(self, rows):
        init_db()
        save_test_master_rows(rows or [])
        save_settings({"test_master_initialized": True})
        return {"ok": True}

    def choose_docx_template_file(self):
        auth = self._auth_required("admin")
        if not auth.get("ok"):
            return auth
        if self.web_mode:
            return {"ok": False, "message": "Desktop file picker is not available in browser mode."}
        try:
            import webview  # local import to avoid NameError in some runtime paths
            if not webview.windows:
                return {"ok": False, "message": "Window not ready."}
            window = webview.windows[0]
            picked = window.create_file_dialog(
                webview.OPEN_DIALOG,
                allow_multiple=False,
                file_types=("Word Template (*.docx)",),
            )
            if picked and len(picked) > 0:
                return {"ok": True, "path": picked[0]}
            return {"ok": False, "message": "No template selected."}
        except Exception as e:
            return {"ok": False, "message": str(e)}

    def choose_docx_colored_template_file(self):
        auth = self._auth_required("admin")
        if not auth.get("ok"):
            return auth
        if self.web_mode:
            return {"ok": False, "message": "Desktop file picker is not available in browser mode."}
        try:
            import webview
            if not webview.windows:
                return {"ok": False, "message": "Window not ready."}
            window = webview.windows[0]
            picked = window.create_file_dialog(
                webview.OPEN_DIALOG,
                allow_multiple=False,
                file_types=("Word Template (*.docx)",),
            )
            if picked and len(picked) > 0:
                return {"ok": True, "path": picked[0]}
            return {"ok": False, "message": "No colored template selected."}
        except Exception as e:
            return {"ok": False, "message": str(e)}

    def scan_custom_test_template(self, template_path):
        auth = self._auth_required("admin")
        if not auth.get("ok"):
            return auth
        path_text = str(template_path or "").strip()
        if not path_text:
            return {"ok": False, "message": "Template path required."}
        tpath = Path(path_text)
        if not tpath.exists() or tpath.suffix.lower() != ".docx":
            return {"ok": False, "message": "Valid .docx template path required."}
        try:
            extracted = _extract_placeholders_from_docx(tpath)
            inferred_name = tpath.stem.replace("_", " ").strip()
            return {
                "ok": True,
                "name_hint": inferred_name,
                "template_path": str(tpath),
                **extracted,
            }
        except Exception as e:
            return {"ok": False, "message": f"Template scan failed: {e}"}

    def get_custom_tests(self):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        catalog = _get_custom_tests_catalog()
        items = []
        for name, item in sorted(catalog.items(), key=lambda kv: kv[0].lower()):
            fields = item.get("fields") if isinstance(item, dict) else []
            aliases = item.get("aliases") if isinstance(item, dict) else []
            items.append(
                {
                    "main_name": name,
                    "display_name": (item.get("display_name") if isinstance(item, dict) else "") or name,
                    "category": (item.get("category") if isinstance(item, dict) else "") or "",
                    "sample_type": (item.get("sample_type") if isinstance(item, dict) else "") or "",
                    "units": (item.get("units") if isinstance(item, dict) else "") or "",
                    "template_path": (item.get("template_path") if isinstance(item, dict) else "") or "",
                    "colored_template_path": (item.get("colored_template_path") if isinstance(item, dict) else "") or "",
                    "template_mode": (item.get("template_mode") if isinstance(item, dict) else "plain") or "plain",
                    "status": (item.get("status") if isinstance(item, dict) else "draft") or "draft",
                    "active": bool((item.get("active") if isinstance(item, dict) else True)),
                    "aliases": aliases if isinstance(aliases, list) else [],
                    "fields": fields if isinstance(fields, list) else [],
                }
            )
        return {"ok": True, "tests": items}

    def save_custom_test(self, payload):
        auth = self._auth_required("admin")
        if not auth.get("ok"):
            return auth
        data = payload or {}
        main_name = str(data.get("main_name") or "").strip()
        if not main_name:
            return {"ok": False, "message": "Main test name is required."}
        template_path = str(data.get("template_path") or "").strip()
        if not template_path:
            return {"ok": False, "message": "Template path is required."}
        tpath = Path(template_path)
        if not tpath.exists() or tpath.suffix.lower() != ".docx":
            return {"ok": False, "message": "Template must be an existing .docx file."}
        fields = data.get("fields") or []
        if not isinstance(fields, list) or not fields:
            return {"ok": False, "message": "At least one result field is required."}
        normalized_fields = []
        seen_placeholders = set()
        for idx, row in enumerate(fields, start=1):
            if not isinstance(row, dict):
                continue
            ph = _normalize_placeholder_token(row.get("placeholder"))
            if not ph:
                continue
            if ph in _PATIENT_PLACEHOLDERS:
                continue
            if ph in seen_placeholders:
                return {"ok": False, "message": f"Duplicate placeholder: {ph}"}
            seen_placeholders.add(ph)
            ref_placeholder = _normalize_placeholder_token(row.get("reference_placeholder"))
            normalized_fields.append(
                {
                    "field_no": idx,
                    "label": str(row.get("label") or ph).strip(),
                    "placeholder": ph,
                    "reference_placeholder": ref_placeholder,
                    "type": "result",
                    "unit": str(row.get("unit") or data.get("units") or "").strip(),
                    "ref": str(row.get("ref") or "").strip(),
                }
            )
        if not normalized_fields:
            return {"ok": False, "message": "No valid result placeholders found."}
        aliases = data.get("aliases") or []
        if isinstance(aliases, str):
            aliases = [a.strip() for a in re.split(r"[,\n]", aliases) if a.strip()]
        if not isinstance(aliases, list):
            aliases = []
        alias_set = {str(a).strip() for a in aliases if str(a).strip()}
        alias_set.add(main_name)
        alias_set.add(str(data.get("display_name") or main_name).strip())
        for f in normalized_fields:
            lbl = str(f.get("label") or "").strip()
            if lbl:
                alias_set.add(lbl)
            ph = str(f.get("placeholder") or "").strip()
            if ph:
                alias_set.add(ph)
                alias_set.add(ph.replace("_", " "))
        aliases = sorted([a for a in alias_set if a], key=lambda x: x.lower())

        template_mode = str(data.get("template_mode") or "plain").strip().lower() or "plain"
        colored_template_path = str(data.get("colored_template_path") or "").strip()
        if template_mode in ("colored", "both"):
            if colored_template_path:
                cp = Path(colored_template_path)
                if (not cp.exists()) or cp.suffix.lower() != ".docx":
                    return {"ok": False, "message": "Colored template path must be a valid .docx file."}
            elif template_mode == "both":
                # For both-mode allow empty colored path but keep clear status.
                pass

        settings = load_settings()
        catalog = settings.get("custom_tests")
        if not isinstance(catalog, dict):
            catalog = {}
        catalog[main_name] = {
            "main_name": main_name,
            "display_name": str(data.get("display_name") or main_name).strip(),
            "category": str(data.get("category") or "").strip(),
            "sample_type": str(data.get("sample_type") or "").strip(),
            "units": str(data.get("units") or "").strip(),
            "template_path": str(tpath),
            "colored_template_path": colored_template_path,
            "template_mode": template_mode,
            "status": str(data.get("status") or "draft").strip().lower() or "draft",
            "active": bool(data.get("active", True)),
            "aliases": aliases,
            "fields": normalized_fields,
        }
        save_settings({"custom_tests": catalog})
        self.test_defs = None
        self._audit("save_custom_test", main_name)
        return {"ok": True, "message": f"Custom test '{main_name}' saved."}

    def delete_custom_test(self, main_name):
        auth = self._auth_required("admin")
        if not auth.get("ok"):
            return auth
        key = str(main_name or "").strip()
        if not key:
            return {"ok": False, "message": "Test name required."}
        settings = load_settings()
        catalog = settings.get("custom_tests")
        if not isinstance(catalog, dict) or key not in catalog:
            return {"ok": False, "message": "Custom test not found."}
        catalog.pop(key, None)
        save_settings({"custom_tests": catalog})
        self.test_defs = None
        self._audit("delete_custom_test", key)
        return {"ok": True, "message": f"Custom test '{key}' deleted."}

    def setup_first_admin(self, username, password, recovery_secret):
        init_db()
        res = setup_first_admin(username, password)
        if not res.get("ok"):
            return res
        secret = (recovery_secret or "").strip()
        if len(secret) < 4:
            return {"ok": False, "message": "Recovery secret must be at least 4 characters."}
        save_settings({"admin_recovery_hash": hash_password(secret)})
        key_meta = self._issue_recovery_key(res.get("username", "admin"))
        save_settings({"onboarding_completed": True, "setup_wizard_force_run": False})
        self._audit("setup_first_admin", res.get("username", "admin"))
        return {"ok": True, "username": res.get("username"), "recovery_key_file": key_meta.get("path")}

    def complete_onboarding(self):
        save_settings({"onboarding_completed": True, "setup_wizard_force_run": False})
        return {"ok": True}

    def run_setup_wizard_again(self):
        auth = self._auth_required("admin")
        if not auth.get("ok"):
            return auth
        self._audit("run_setup_wizard_again_blocked", "wizard is first-run only")
        return {"ok": False, "message": "Setup wizard is first-run only. It runs only when no users exist in DB."}

    def get_test_master(self):
        auth = self._auth_required("admin")
        if not auth.get("ok"):
            return auth
        init_db()
        return {"ok": True, "rows": get_test_master_rows()}

    def save_test_master(self, rows):
        auth = self._auth_required("admin")
        if not auth.get("ok"):
            return auth
        init_db()
        save_test_master_rows(rows or [])
        self._audit("save_test_master", f"rows={len(rows or [])}")
        return {"ok": True}

    def get_test_packs(self, include_inactive=False):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        init_db()
        role = (auth.get("user") or {}).get("role") or ""
        include_all = bool(include_inactive) and role == "admin"
        packs = get_test_packs(include_inactive=include_all)
        return {"ok": True, "packs": packs}

    def save_test_pack(self, payload):
        auth = self._auth_required("admin")
        if not auth.get("ok"):
            return auth
        try:
            init_db()
            pack_id = save_test_pack(payload or {})
            self._audit("save_test_pack", f"pack_id={pack_id}")
            return {"ok": True, "id": pack_id}
        except Exception as e:
            return {"ok": False, "message": str(e)}

    def disable_test_pack(self, pack_id):
        auth = self._auth_required("admin")
        if not auth.get("ok"):
            return auth
        try:
            init_db()
            set_test_pack_active(pack_id, False)
            self._audit("disable_test_pack", f"pack_id={pack_id}")
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "message": str(e)}

    def get_test_master_profiles(self):
        auth = self._auth_required("admin")
        if not auth.get("ok"):
            return auth
        defs = self.get_test_defs()
        if isinstance(defs, dict) and defs.get("ok") is False:
            return defs
        names = []
        for k in sorted((defs or {}).keys()):
            if "+" in str(k):
                continue
            names.append(k)
        rates = {r.get("test_key"): r for r in get_test_master_rows()}
        out = []
        for n in names:
            out.append(
                {
                    "test_name": n,
                    "rate": float((rates.get(n) or {}).get("rate") or 0.0),
                }
            )
        return {"ok": True, "profiles": out}

    def get_test_master_profile(self, test_name):
        auth = self._auth_required("admin")
        if not auth.get("ok"):
            return auth
        tname = str(test_name or "").strip()
        if not tname:
            return {"ok": False, "message": "Test name required."}
        defs = self.get_test_defs()
        if isinstance(defs, dict) and defs.get("ok") is False:
            return defs
        tdef = (defs or {}).get(tname) or {"rows": []}
        field_store = self._get_test_field_limits_store()
        saved = field_store.get(tname) if isinstance(field_store.get(tname), dict) else {}
        fields = []
        for row in (tdef.get("rows") or []):
            key = str((row or {}).get("key") or "").strip()
            if not key:
                continue
            default_lo, default_hi = self._parse_ref_bounds((row or {}).get("ref") or "")
            user_entry = saved.get(key) if isinstance(saved.get(key), dict) else {}
            fields.append(
                {
                    "label": (row or {}).get("label") or key,
                    "key": key,
                    "lower_limit": user_entry.get("lower_limit", default_lo),
                    "upper_limit": user_entry.get("upper_limit", default_hi),
                }
            )
        rates = {r.get("test_key"): r for r in get_test_master_rows()}
        rate = float((rates.get(tname) or {}).get("rate") or 0.0)
        return {"ok": True, "test_name": tname, "rate": rate, "fields": fields}

    def save_test_master_profile(self, test_name, rate, fields):
        auth = self._auth_required("admin")
        if not auth.get("ok"):
            return auth
        tname = str(test_name or "").strip()
        if not tname:
            return {"ok": False, "message": "Test name required."}
        try:
            rate_val = float(rate or 0)
        except Exception:
            rate_val = 0.0

        # Save profile-level rate in existing master table.
        rows = get_test_master_rows()
        rows_by_key = {r.get("test_key"): dict(r) for r in rows}
        existing = rows_by_key.get(tname) or {"test_key": tname, "test_name": tname}
        existing["rate"] = rate_val
        rows_by_key[tname] = existing
        save_test_master_rows(list(rows_by_key.values()))

        # Save per-field limits in settings.
        store = self._get_test_field_limits_store()
        test_bucket = {}
        for item in (fields or []):
            key = str((item or {}).get("key") or "").strip()
            if not key:
                continue
            lo = (item or {}).get("lower_limit")
            hi = (item or {}).get("upper_limit")
            try:
                lo = None if lo in ("", None) else float(lo)
            except Exception:
                lo = None
            try:
                hi = None if hi in ("", None) else float(hi)
            except Exception:
                hi = None
            test_bucket[key] = {
                "label": (item or {}).get("label") or key,
                "lower_limit": lo,
                "upper_limit": hi,
            }
        store[tname] = test_bucket
        save_settings({"test_field_limits": store})
        self._audit("save_test_master_profile", f"{tname} fields={len(test_bucket)} rate={rate_val}")
        return {"ok": True}

    def recover_admin_access(self, recovery_secret, new_password):
        init_db()
        provided = (recovery_secret or "").strip()
        expected_hash = (load_settings().get("admin_recovery_hash") or "").strip()
        if not expected_hash:
            return {"ok": False, "message": "Recovery secret not configured."}
        if not verify_password(provided, expected_hash):
            return {"ok": False, "message": "Invalid recovery secret."}
        new_password = (new_password or "").strip()
        if len(new_password) < 6:
            return {"ok": False, "message": "New password must be at least 6 characters."}
        with self._db() as con:
            cur = con.cursor()
            cur.execute("SELECT id FROM users WHERE username = 'admin' LIMIT 1")
            row = cur.fetchone()
            if row:
                cur.execute(
                    """
                    UPDATE users
                    SET password_hash = ?, must_change_password = 1, is_active = 1, updated_at = ?
                    WHERE id = ?
                    """,
                    (hash_password(new_password), self._now(), row[0]),
                )
            else:
                cur.execute(
                    """
                    INSERT INTO users (username, password_hash, role, is_active, must_change_password, created_at, updated_at)
                    VALUES ('admin', ?, 'admin', 1, 1, ?, ?)
                    """,
                    (hash_password(new_password), self._now(), self._now()),
                )
            con.commit()
        self._audit("recover_admin_access", "Admin password reset from login screen")
        return {
            "ok": True,
            "username": "admin",
            "message": "Admin password reset.",
        }

    def _extract_recovery_secret(self, key_content):
        text = (key_content or "").strip()
        if not text:
            return ""
        try:
            obj = json.loads(text)
            if isinstance(obj, dict):
                for key in ("recovery_secret", "secret", "key", "recovery_key"):
                    val = obj.get(key)
                    if isinstance(val, str) and val.strip():
                        return val.strip()
        except Exception:
            pass
        for line in text.splitlines():
            raw = line.strip()
            if not raw:
                continue
            for sep in (":", "="):
                if sep in raw:
                    k, v = raw.split(sep, 1)
                    name = k.strip().lower()
                    if name in ("recovery_secret", "secret", "key", "recovery_key"):
                        return v.strip()
        return text

    def recover_admin_with_key(self, key_content, new_password):
        return self.recover_user_with_key(key_content, new_password, "admin")

    def recover_user_with_key(self, key_content, new_password, username=""):
        init_db()
        secret = self._extract_recovery_secret(key_content)
        target_user = (username or "").strip()
        if not secret:
            return {"ok": False, "message": "Recovery key content is empty or invalid."}
        if len((new_password or "").strip()) < 6:
            return {"ok": False, "message": "New password must be at least 6 characters."}
        parsed_username = ""
        try:
            obj = json.loads((key_content or "").strip())
            if isinstance(obj, dict):
                parsed_username = str(obj.get("username") or "").strip()
        except Exception:
            parsed_username = ""
        if not target_user:
            target_user = parsed_username
        if not target_user:
            return {"ok": False, "message": "Username required in recovery key or form."}

        with self._db() as con:
            cur = con.cursor()
            cur.execute(
                "SELECT id, username, recovery_key_hash FROM users WHERE username = ? LIMIT 1",
                (target_user,),
            )
            row = cur.fetchone()
            if not row:
                return {"ok": False, "message": "User not found for provided recovery key."}
            rec_hash = row[2] or ""
            if not rec_hash or not verify_password(secret, rec_hash):
                return {"ok": False, "message": "Invalid recovery key."}
            cur.execute(
                "UPDATE users SET password_hash = ?, must_change_password = 1, is_active = 1, updated_at = ? WHERE id = ?",
                (hash_password((new_password or "").strip()), self._now(), row[0]),
            )
            con.commit()
        self._audit("recover_user_with_key", f"user={target_user}")
        return {"ok": True, "username": target_user, "message": "Password reset successful."}

    def choose_recovery_key_file(self):
        if self.web_mode:
            return {"ok": False, "message": "Paste the recovery key content directly in browser mode."}
        try:
            if not webview.windows:
                return {"ok": False, "message": "Window not ready."}
            window = webview.windows[0]
            picked = window.create_file_dialog(
                webview.OPEN_DIALOG,
                file_types=("Recovery Key (*.txt;*.key;*.json)", "All Files (*.*)"),
            )
            if not picked or len(picked) == 0:
                return {"ok": False, "message": "No file selected."}
            p = Path(picked[0])
            content = p.read_text(encoding="utf-8", errors="ignore")
            return {"ok": True, "path": str(p), "key_content": content}
        except Exception as e:
            return {"ok": False, "message": str(e)}

    def login(self, username, password):
        init_db()
        u = (username or "").strip()
        p = password or ""
        if not u or not p:
            return {"ok": False, "message": "Username and password required."}
        with self._db() as con:
            cur = con.cursor()
            cur.execute(
                """
                SELECT id, username, password_hash, role, is_active, must_change_password
                FROM users WHERE username = ?
                """,
                (u,),
            )
            row = cur.fetchone()
            if not row:
                return {"ok": False, "message": "Invalid credentials."}
            if int(row[4] or 0) != 1:
                return {"ok": False, "message": "User is inactive."}
            if not verify_password(p, row[2]):
                return {"ok": False, "message": "Invalid credentials."}
            token = secrets.token_urlsafe(24)
            cur.execute(
                """
                INSERT INTO auth_sessions (user_id, login_at, last_seen_at, is_active)
                VALUES (?, ?, ?, 1)
                """,
                (row[0], self._now(), self._now()),
            )
            session_id = cur.lastrowid
            con.commit()
        user = {
            "id": row[0],
            "username": row[1],
            "role": row[3],
            "must_change_password": bool(row[5]),
        }
        with self._lock:
            self._session = {"token": token, "user": user, "session_id": session_id}
        self._audit("login", f"{u} logged in")
        return {"ok": True, "token": token, "user": user}

    def logout(self):
        with self._lock:
            session_id = self._session.get("session_id")
            user = self._session.get("user")
            self._session = {"token": None, "user": None, "session_id": None}
        if session_id:
            try:
                with self._db() as con:
                    con.execute(
                        """
                        UPDATE auth_sessions
                        SET logout_at = ?, is_active = 0
                        WHERE id = ?
                        """,
                        (self._now(), session_id),
                    )
                    con.commit()
            except Exception:
                pass
        if user:
            self._audit("logout", f"{user.get('username')} logged out")
        return {"ok": True}

    def get_current_user(self):
        return {"ok": True, "user": self._session.get("user")}

    def change_password(self, current_password, new_password):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        user = self._session["user"]
        if not new_password or len(new_password) < 6:
            return {"ok": False, "message": "New password must be at least 6 characters."}
        with self._db() as con:
            cur = con.cursor()
            cur.execute("SELECT password_hash FROM users WHERE id = ?", (user["id"],))
            row = cur.fetchone()
            if not row or not verify_password(current_password or "", row[0]):
                return {"ok": False, "message": "Current password is incorrect."}
            cur.execute(
                "UPDATE users SET password_hash = ?, must_change_password = 0, updated_at = ? WHERE id = ?",
                (hash_password(new_password), self._now(), user["id"]),
            )
            con.commit()
        user["must_change_password"] = False
        self._audit("change_password", user.get("username", ""))
        return {"ok": True}

    def change_admin_recovery_secret(self, current_password, new_secret):
        auth = self._auth_required("admin")
        if not auth.get("ok"):
            return auth
        user = self._session["user"]
        current_password = (current_password or "").strip()
        new_secret = (new_secret or "").strip()
        if len(new_secret) < 6:
            return {"ok": False, "message": "Recovery secret must be at least 6 characters."}
        with self._db() as con:
            cur = con.cursor()
            cur.execute("SELECT password_hash FROM users WHERE id = ?", (user["id"],))
            row = cur.fetchone()
            if not row or not verify_password(current_password, row[0]):
                return {"ok": False, "message": "Current password is incorrect."}
        save_settings({"admin_recovery_hash": hash_password(new_secret)})
        self._audit("change_admin_recovery_secret", user.get("username", ""))
        return {"ok": True}

    def admin_list_users(self):
        auth = self._auth_required("admin")
        if not auth.get("ok"):
            return auth
        if not self._has_feature("multi_user_enabled"):
            return {"ok": False, "code": "PLAN_LIMIT", "message": "Multi-user is not available in current plan."}
        with self._db() as con:
            cur = con.cursor()
            cur.execute(
                "SELECT id, username, role, is_active, must_change_password, created_at FROM users ORDER BY username"
            )
            users = [
                {
                    "id": r[0],
                    "username": r[1],
                    "role": r[2],
                    "is_active": bool(r[3]),
                    "must_change_password": bool(r[4]),
                    "created_at": r[5] or "",
                }
                for r in cur.fetchall()
            ]
        return {"ok": True, "users": users}

    def admin_create_user(self, payload):
        auth = self._auth_required("admin")
        if not auth.get("ok"):
            return auth
        if not self._has_feature("multi_user_enabled"):
            return {"ok": False, "code": "PLAN_LIMIT", "message": "Multi-user is not available in current plan."}
        payload = payload or {}
        username = (payload.get("username") or "").strip()
        role = (payload.get("role") or "viewer").strip().lower()
        password = payload.get("password") or ""
        if not username or not password:
            return {"ok": False, "message": "Username and password required."}
        if role not in {"admin", "technician", "viewer"}:
            return {"ok": False, "message": "Invalid role."}
        lic = get_license_status()
        plan_key = self._dispatch_plan_key(lic)
        tech_limit = None
        if plan_key == "professional":
            tech_limit = 1
        elif plan_key == "enterprise":
            tech_limit = 6
        if role == "technician" and tech_limit is not None:
            with self._db() as con:
                cur = con.cursor()
                cur.execute("SELECT COUNT(*) FROM users WHERE role = 'technician'")
                tech_count = int((cur.fetchone() or [0])[0] or 0)
            if tech_count >= tech_limit:
                return {"ok": False, "code": "PLAN_LIMIT", "message": f"Technician user limit reached for current plan ({tech_limit})."}
        try:
            with self._db() as con:
                cur = con.cursor()
                cur.execute(
                    """
                    INSERT INTO users (username, password_hash, role, is_active, must_change_password, created_at, updated_at)
                    VALUES (?, ?, ?, 1, 1, ?, ?)
                    """,
                    (username, hash_password(password), role, self._now(), self._now()),
                )
                user_id = cur.lastrowid
                con.commit()
        except sqlite3.IntegrityError:
            return {"ok": False, "message": "Username already exists."}
        key_meta = self._issue_recovery_key(username, user_id=user_id)
        self._audit("admin_create_user", username)
        return {"ok": True, "recovery_key_file": key_meta.get("path")}

    def admin_update_user_role(self, user_id, role):
        auth = self._auth_required("admin")
        if not auth.get("ok"):
            return auth
        if not self._has_feature("multi_user_enabled"):
            return {"ok": False, "code": "PLAN_LIMIT", "message": "Multi-user is not available in current plan."}
        role = (role or "").strip().lower()
        if role not in {"admin", "technician", "viewer"}:
            return {"ok": False, "message": "Invalid role."}
        with self._db() as con:
            con.execute("UPDATE users SET role = ?, updated_at = ? WHERE id = ?", (role, self._now(), user_id))
            con.commit()
        self._audit("admin_update_role", f"user={user_id}, role={role}")
        return {"ok": True}

    def admin_update_username(self, user_id, username):
        auth = self._auth_required("admin")
        if not auth.get("ok"):
            return auth
        if not self._has_feature("multi_user_enabled"):
            return {"ok": False, "code": "PLAN_LIMIT", "message": "Multi-user is not available in current plan."}
        username = (username or "").strip()
        if not username:
            return {"ok": False, "message": "Username is required."}
        try:
            with self._db() as con:
                con.execute(
                    "UPDATE users SET username = ?, updated_at = ? WHERE id = ?",
                    (username, self._now(), user_id),
                )
                con.commit()
        except sqlite3.IntegrityError:
            return {"ok": False, "message": "Username already exists."}
        self._audit("admin_update_username", f"user={user_id}, username={username}")
        return {"ok": True}

    def admin_toggle_user_active(self, user_id, is_active):
        auth = self._auth_required("admin")
        if not auth.get("ok"):
            return auth
        if not self._has_feature("multi_user_enabled"):
            return {"ok": False, "code": "PLAN_LIMIT", "message": "Multi-user is not available in current plan."}
        val = 1 if is_active else 0
        with self._db() as con:
            con.execute("UPDATE users SET is_active = ?, updated_at = ? WHERE id = ?", (val, self._now(), user_id))
            con.commit()
        self._audit("admin_toggle_user", f"user={user_id}, active={val}")
        return {"ok": True}

    def admin_reset_password(self, user_id, new_password):
        auth = self._auth_required("admin")
        if not auth.get("ok"):
            return auth
        if not self._has_feature("multi_user_enabled"):
            return {"ok": False, "code": "PLAN_LIMIT", "message": "Multi-user is not available in current plan."}
        new_password = (new_password or "").strip()
        if len(new_password) < 6:
            return {"ok": False, "message": "Password must be at least 6 characters."}
        with self._db() as con:
            cur = con.cursor()
            cur.execute("SELECT username FROM users WHERE id = ? LIMIT 1", (user_id,))
            row = cur.fetchone()
            if not row:
                return {"ok": False, "message": "User not found."}
            username = row[0]
            cur.execute(
                "UPDATE users SET password_hash = ?, must_change_password = 1, updated_at = ? WHERE id = ?",
                (hash_password(new_password), self._now(), user_id),
            )
            con.commit()
        key_meta = self._issue_recovery_key(username, user_id=user_id)
        self._audit("admin_reset_password", f"user={user_id}")
        return {"ok": True, "recovery_key_file": key_meta.get("path")}

    def admin_regenerate_recovery_key(self, user_id):
        auth = self._auth_required("admin")
        if not auth.get("ok"):
            return auth
        if not self._has_feature("multi_user_enabled"):
            return {"ok": False, "code": "PLAN_LIMIT", "message": "Multi-user is not available in current plan."}
        with self._db() as con:
            cur = con.cursor()
            cur.execute("SELECT username FROM users WHERE id = ? LIMIT 1", (user_id,))
            row = cur.fetchone()
            if not row:
                return {"ok": False, "message": "User not found."}
            username = row[0]
        key_meta = self._issue_recovery_key(username, user_id=user_id)
        self._audit("admin_regenerate_recovery_key", f"user={user_id}")
        return {"ok": True, "recovery_key_file": key_meta.get("path")}

    def get_settings(self):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        settings = load_settings()
        theme_db = get_app_setting("theme")
        if theme_db:
            settings["theme"] = theme_db
        settings["lab_counter"] = get_lab_counter()
        settings["printers"] = []
        settings["printer_connected"] = False
        settings["app_version"] = "1.0.1"
        return settings

    def get_update_status(self):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        from .updater import read_staged as _read_staged, load_history as _load_history, get_version_catalog as _get_version_catalog

        s = load_settings()
        source = str(s.get("update_source") or "manifest").strip().lower()
        staged = _read_staged()
        history = _load_history()
        catalog = _get_version_catalog(s)
        return {
            "ok": True,
            "current_version": "1.0.1",
            "policy": str(s.get("update_policy") or "auto"),
            "source": source,
            "source_label": "Admin Manifest" if source == "manifest" else "GitHub Releases",
            "github_owner": str(s.get("update_github_owner") or ""),
            "github_repo": str(s.get("update_github_repo") or ""),
            "github_asset": str(s.get("update_github_asset") or ""),
            "manifest_url": str(s.get("update_manifest_url") or ""),
            "public_key_path": str(s.get("update_public_key_path") or ""),
            "channel": str(s.get("update_channel") or "stable"),
            "auto_install": bool(s.get("update_auto_install", False)),
            "staged": staged,
            "history": history[-30:][::-1],
            "catalog": (catalog.get("catalog") if isinstance(catalog, dict) else []) or [],
        }

    def save_update_settings(self, payload):
        auth = self._auth_required("admin")
        if not auth.get("ok"):
            return auth
        data = payload or {}
        current = load_settings()
        policy = str(data.get("policy") or "auto").strip()
        if policy not in {"auto", "manual"}:
            policy = "auto"
        source = str(data.get("source") or current.get("update_source") or "manifest").strip().lower()
        if source not in {"manifest", "github"}:
            source = "manifest"
        manifest_url = str(data.get("manifest_url") or current.get("update_manifest_url") or "").strip()
        if source == "manifest" and not manifest_url:
            manifest_url = "https://adminlabupl.onrender.com/api/update-manifest"
        updated = save_settings(
            {
                "update_policy": policy,
                "update_source": source,
                "update_github_owner": str(data.get("github_owner") or current.get("update_github_owner") or "").strip(),
                "update_github_repo": str(data.get("github_repo") or current.get("update_github_repo") or "").strip(),
                "update_github_asset": str(data.get("github_asset") or current.get("update_github_asset") or "").strip(),
                "update_manifest_url": manifest_url,
                "update_public_key_path": str(data.get("public_key_path") or current.get("update_public_key_path") or "").strip(),
                "update_channel": str(data.get("channel") or current.get("update_channel") or "stable").strip() or "stable",
                "update_auto_install": bool(
                    data.get("auto_install", current.get("update_auto_install", False))
                ),
            }
        )
        self._audit("save_update_settings", policy)
        return {"ok": True, "settings": updated}

    def check_updates_now(self):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        from .updater import check_for_updates as _check_for_updates

        s = load_settings()
        return _check_for_updates(s)

    def download_update_now(self):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        chk = self.check_updates_now()
        if not chk.get("ok"):
            return chk
        if not chk.get("available"):
            return {"ok": True, "message": "No update available."}
        from .updater import stage_update as _stage_update

        staged = _stage_update(chk.get("manifest") or {})
        if not staged.get("ok"):
            return staged
        return {
            "ok": True,
            "message": f"Update {chk.get('remote_version')} downloaded and staged.",
            "staged": staged.get("staged"),
        }

    def get_version_catalog(self):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        from .updater import get_version_catalog as _get_version_catalog

        out = _get_version_catalog(load_settings())
        if not out.get("ok"):
            return out
        return {"ok": True, "catalog": out.get("catalog") or []}

    def install_selected_version(self, version):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        target_version = str(version or "").strip()
        if not target_version:
            return {"ok": False, "message": "No version selected."}
        from .updater import get_version_catalog as _get_version_catalog, stage_update as _stage_update

        catalog_out = _get_version_catalog(load_settings())
        if not catalog_out.get("ok"):
            return catalog_out
        catalog = catalog_out.get("catalog") or []
        match = None
        for item in catalog:
            if str((item or {}).get("version") or "").strip() == target_version:
                match = item
                break
        if not match:
            return {"ok": False, "message": f"Version {target_version} was not found in the release catalog."}
        pkg = str((match or {}).get("package_url") or "").strip()
        if not pkg:
            return {"ok": False, "message": "This version does not expose a downloadable package."}
        staged = _stage_update(match)
        if not staged.get("ok"):
            return staged
        
        # Apply update immediately
        from .updater import apply_staged_update as _apply_staged_update
        import sys
        if getattr(sys, "frozen", False):
            install_root = Path(sys.executable).resolve().parent
        else:
            install_root = Path(__file__).resolve().parents[1]
            
        apply_out = _apply_staged_update(install_root, settings=load_settings())
        if apply_out.get("ok") and apply_out.get("applied"):
            return {
                "ok": True,
                "message": f"Version {target_version} has been successfully installed and the app is restarting...",
                "staged": staged.get("staged"),
            }
        
        return {
            "ok": True,
            "message": f"Version {target_version} staged safely for the next restart.",
            "staged": staged.get("staged"),
        }

    def open_version_browser(self):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        try:
            threading.Thread(target=_launch_version_browser_window, args=(self,), daemon=True).start()
            return {"ok": True, "message": "Version browser opened."}
        except Exception as exc:
            return {"ok": False, "message": f"Unable to open version browser: {exc}"}

    def apply_staged_update_now(self):
        auth = self._auth_required("admin")
        if not auth.get("ok"):
            return auth
        from .updater import apply_staged_update as _apply_staged_update
        import sys
        if getattr(sys, "frozen", False):
            install_root = Path(sys.executable).resolve().parent
        else:
            install_root = Path(__file__).resolve().parents[1]

        out = _apply_staged_update(install_root, settings=load_settings())
        if out.get("ok") and out.get("applied"):
            out["message"] = f"Update {out.get('version')} applied. Please restart the app."
        return out

    def save_settings(self, payload):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        payload = payload or {}
        current = load_settings()
        role = self._effective_role(current)
        if role == "admin":
            allowed = {
                "clinic_name",
                "clinic_address",
                "clinic_phone",
                "owner_name",
                "license_email",
                "license_public_key_path",
                "lab_region",
                "printer_name",
                "output_dir",
                "archive_dir",
                "db_path",
                "lab_prefix",
                "theme",
                "auth_enabled",
                "backup_enabled",
                "drive_auto_upload_enabled",
                "backup_retention_days",
                "backup_dir",
                "session_timeout_min",
                "test_field_limits",
                "email_enabled",
                "email_auto_send",
                "smtp_host",
                "smtp_port",
                "smtp_use_tls",
                "smtp_username",
                "smtp_password",
                "email_sender_name",
            }
        elif role == "technician":
            allowed = {"printer_name", "theme", "clinic_name", "clinic_address", "clinic_phone"}
        else:
            allowed = {"printer_name", "theme"}
        filtered = {k: v for k, v in payload.items() if k in allowed}
        updated = save_settings(
            {
                "clinic_name": filtered.get("clinic_name", current.get("clinic_name", "")),
                "clinic_address": filtered.get("clinic_address", current.get("clinic_address", "")),
                "clinic_phone": filtered.get("clinic_phone", current.get("clinic_phone", "")),
                "owner_name": filtered.get("owner_name", current.get("owner_name", "")),
                "license_email": filtered.get("license_email", current.get("license_email", "")),
                "license_public_key_path": filtered.get("license_public_key_path", current.get("license_public_key_path", "")),
                "lab_region": filtered.get("lab_region", current.get("lab_region", "")),
                "printer_name": filtered.get("printer_name", current.get("printer_name", "")),
                "output_dir": (filtered.get("output_dir") or current.get("output_dir", "")),
                "archive_dir": (filtered.get("archive_dir") or current.get("archive_dir", "")),
                "db_path": (filtered.get("db_path") or current.get("db_path", "")),
                "lab_prefix": (filtered.get("lab_prefix") or current.get("lab_prefix", "UPL")),
                "theme": (filtered.get("theme") or current.get("theme", "pastel_classic")),
                "auth_enabled": bool(filtered.get("auth_enabled", current.get("auth_enabled", True))),
                "auth_enabled_user_set": bool(current.get("auth_enabled_user_set", False)) or ("auth_enabled" in filtered),
                "backup_enabled": bool(filtered.get("backup_enabled", current.get("backup_enabled", True))),
                "drive_auto_upload_enabled": bool(filtered.get("drive_auto_upload_enabled", current.get("drive_auto_upload_enabled", True))),
                "backup_retention_days": int(
                    filtered.get("backup_retention_days", current.get("backup_retention_days", 30))
                ),
                "backup_dir": (filtered.get("backup_dir") or current.get("backup_dir", "")),
                "session_timeout_min": int(
                    filtered.get("session_timeout_min", current.get("session_timeout_min", 30))
                ),
                "test_field_limits": filtered.get(
                    "test_field_limits", current.get("test_field_limits", {})
                ),
                "email_enabled": bool(filtered.get("email_enabled", current.get("email_enabled", False))),
                "email_auto_send": bool(filtered.get("email_auto_send", current.get("email_auto_send", False))),
                "smtp_host": str(filtered.get("smtp_host") or current.get("smtp_host", "smtp.gmail.com")).strip() or "smtp.gmail.com",
                "smtp_port": int(filtered.get("smtp_port", current.get("smtp_port", 587)) or 587),
                "smtp_use_tls": bool(filtered.get("smtp_use_tls", current.get("smtp_use_tls", True))),
                "smtp_username": str(filtered.get("smtp_username") or current.get("smtp_username", "")).strip(),
                "smtp_password": str(filtered.get("smtp_password") or current.get("smtp_password", "")).strip(),
                "email_sender_name": str(filtered.get("email_sender_name") or current.get("email_sender_name", "Path Lab Pro")).strip() or "Path Lab Pro",
            }
        )
        if "theme" in filtered:
            try:
                set_app_setting("theme", updated.get("theme"))
            except Exception:
                pass
        if role == "admin" and "lab_counter" in payload:
            set_lab_counter(payload.get("lab_counter", 0))
        return {"ok": True, "settings": updated, "lab_counter": get_lab_counter()}

    def backup_now(self):
        auth = self._auth_required("admin")
        if not auth.get("ok"):
            return auth
        try:
            path = create_backup_now()
            self._audit("backup_now", path)
            return {"ok": True, "path": path}
        except Exception as e:
            return {"ok": False, "message": str(e)}

    def list_backups(self):
        auth = self._auth_required("admin")
        if not auth.get("ok"):
            return auth
        return {"ok": True, "items": list_backups()}

    def restore_backup(self, backup_name):
        auth = self._auth_required("admin")
        if not auth.get("ok"):
            return auth
        try:
            res = restore_backup(backup_name or "")
            if res.get("ok"):
                self._audit("restore_backup", backup_name or "")
            return res
        except Exception as e:
            return {"ok": False, "message": str(e)}

    def get_analytics(self, range_key="30d"):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        if not self._has_feature("advanced_analytics"):
            return {"ok": False, "code": "PLAN_LIMIT", "message": "Advanced analytics is not available in current plan."}
        role = self._effective_role()
        username = (self._session.get("user") or {}).get("username") or ""
        rk = str(range_key or "30d").lower()
        if rk == "90d":
            start = (datetime.now() - timedelta(days=89)).strftime("%Y-%m-%d")
            end = datetime.now().strftime("%Y-%m-%d")
            data = get_revenue_intelligence(
                range_key="custom",
                start_date=start,
                end_date=end,
                role=role,
                username=username,
                test_page=1,
                test_page_size=5,
            )
        else:
            map_key = {"7d": "7d", "30d": "30d", "365d": "this_year"}
            data = get_revenue_intelligence(
                range_key=map_key.get(rk, "30d"),
                role=role,
                username=username,
                test_page=1,
                test_page_size=5,
            )
        if not self._has_feature("auto_sync_enabled"):
            data["forecast"] = None
        trend = data.get("overview", {}).get("trend", [])
        return {
            "ok": True,
            "data": {
                "total_patients": data.get("overview", {}).get("report_count", 0),
                "total_revenue": data.get("kpis", {}).get("selected_revenue", 0),
                "avg_revenue_per_day": data.get("overview", {}).get("avg_revenue_per_day", 0),
                "most_performed_test": data.get("kpis", {}).get("highest_earning_test", "-"),
                "daily_patient_trend": [{"date": x.get("date"), "count": 0} for x in trend],
                "monthly_revenue": trend,
                "top_tests": data.get("by_test", {}).get("rows", []),
                "payment_mode": data.get("by_payment_mode", []),
                "by_technician": data.get("by_technician", []),
                "forecast": data.get("forecast"),
                "growth": (data.get("kpis", {}).get("growth") or {}),
                "daily_counts": data.get("overview", {}).get("daily_counts", []),
                "by_time": data.get("overview", {}).get("by_time", {}),
                "peak_day": data.get("overview", {}).get("peak_day", "-"),
                "total_tests": data.get("overview", {}).get("total_tests", 0),
                "unique_patients": data.get("overview", {}).get("unique_patients", 0),
                "avg_rev_per_patient": data.get("overview", {}).get("avg_rev_per_patient", 0),
                "patient_stats": data.get("patient_stats", {}),
                "activity": data.get("activity", {}),
            },
        }

    def get_abnormal_preview(self, payload):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        payload = payload or {}
        selected_tests = payload.get("tests", []) or []
        values = payload.get("values", {}) or {}
        patient = payload.get("patient", {}) or {}
        gender = (patient.get("gender") if isinstance(patient, dict) else "") or ""
        limits = self._resolve_limits_for_selected(selected_tests)
        out = {}
        for key, val in (values or {}).items():
            k = str(key or "").strip()
            if not k:
                continue
            entry = limits.get(k) or {}
            lo = entry.get("lower_limit")
            hi = entry.get("upper_limit")
            g_lo, g_hi = self._gender_limits_for_key(k, gender)
            if g_lo is not None or g_hi is not None:
                lo, hi = g_lo, g_hi
            try:
                v = float(str(val or "").strip())
            except Exception:
                out[k] = False
                continue
            abnormal = False
            try:
                if lo is not None and v < float(lo):
                    abnormal = True
                if hi is not None and v > float(hi):
                    abnormal = True
            except Exception:
                abnormal = False
            out[k] = abnormal
        return {"ok": True, "abnormal": out}

    def get_printers(self):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        try:
            import win32print  # type: ignore

            printers = win32print.EnumPrinters(
                win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
            )
            names = [p[2] for p in printers if len(p) > 2]
            return {"ok": True, "printers": names}
        except Exception as e:
            return {"ok": False, "printers": [], "message": str(e)}

    def test_printer(self, printer_name):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        name = (printer_name or "").strip()
        if not name:
            return {"ok": False, "message": "No printer selected."}
        try:
            import win32print  # type: ignore

            printers = win32print.EnumPrinters(
                win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
            )
            names = [p[2] for p in printers if len(p) > 2]
            if name not in names:
                return {"ok": False, "message": "Selected printer is not connected."}
            win32print.SetDefaultPrinter(name)
            return {"ok": True, "message": f"Printer ready: {name}"}
        except Exception as e:
            return {"ok": False, "message": str(e)}

    def choose_folder(self):
        auth = self._auth_required("admin")
        if not auth.get("ok"):
            return auth
        if self.web_mode:
            return {"ok": False, "message": "Desktop folder picker is not available in browser mode."}
        try:
            import webview
            if not webview.windows:
                return {"ok": False, "message": "Window not ready."}
            window = webview.windows[0]
            picked = window.create_file_dialog(webview.FOLDER_DIALOG)
            if picked and len(picked) > 0:
                return {"ok": True, "path": picked[0]}
            return {"ok": False, "message": "No folder selected."}
        except Exception as e:
            return {"ok": False, "message": str(e)}

    def choose_db_file(self):
        auth = self._auth_required("admin")
        if not auth.get("ok"):
            return auth
        if self.web_mode:
            return {"ok": False, "message": "Desktop file picker is not available in browser mode."}
        try:
            import webview
            if not webview.windows:
                return {"ok": False, "message": "Window not ready."}
            window = webview.windows[0]
            picked = window.create_file_dialog(
                webview.SAVE_DIALOG,
                save_filename="combined_reports.sqlite3",
                file_types=("SQLite DB (*.sqlite3;*.db)",),
            )
            if picked and len(picked) > 0:
                return {"ok": True, "path": picked[0]}
            return {"ok": False, "message": "No file selected."}
        except Exception as e:
            return {"ok": False, "message": str(e)}

    def get_test_defs(self):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        if self.test_defs is None:
            self.test_defs = self._load_test_defs()
        return self.test_defs

    def _ensure_docx_preview_pdf(self, docx_path: Path):
        if not docx_path or not docx_path.exists():
            return False, None, "Report file not found."
        _, _, preview_dir = self._ensure_report_bundle_dirs(docx_path)
        preview_path = preview_dir / f"{docx_path.stem}.preview.pdf"
        try:
            if preview_path.exists() and preview_path.stat().st_mtime >= docx_path.stat().st_mtime:
                return True, str(preview_path), None
        except Exception:
            pass
        ok, msg = self._convert_docx_to_pdf(docx_path, preview_path, allow_word_fallback=True)
        if ok:
            threading.Thread(target=self._cleanup_old_preview_files, daemon=True).start()
            return True, str(preview_path), None
        return False, None, f"Preview conversion failed: {msg}"

    def get_report_preview(self, mode="docx"):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        if not self._has_feature("preview_enabled"):
            return {"ok": False, "code": "PLAN_LIMIT", "message": "Preview is available only in Premium and Enterprise plans."}
        view_mode = str(mode or "docx").strip().lower()
        pdf_path = None
        if view_mode == "colored":
            state = self._get_preview_state("colored")
            target = state.get("pdf_path") or self.current_colored_pdf
            if not target and self.current_docx:
                target = self._find_colored_pdf_for_docx(Path(self.current_docx))
            if not target:
                return {
                    "ok": False,
                    "code": "PREVIEW_PROCESSING",
                    "message": state.get("message") or "Coloured preview is processing.",
                    "progress": state.get("progress", 0),
                    "status": state.get("status", "processing"),
                }
            p = Path(str(target))
            if not p.exists():
                return {
                    "ok": False,
                    "code": "PREVIEW_PROCESSING",
                    "message": "Coloured preview is still processing.",
                    "progress": state.get("progress", 0),
                    "status": state.get("status", "processing"),
                }
            pdf_path = str(p)
        else:
            state = self._get_preview_state("docx")
            target = state.get("pdf_path") or self.current_preview_pdf
            if not target and self.current_docx:
                docx_path = Path(self.current_docx)
                _, _, preview_dir = self._ensure_report_bundle_dirs(docx_path)
                candidate = preview_dir / f"{docx_path.stem}.preview.pdf"
                if candidate.exists():
                    target = str(candidate)
            if not target:
                return {
                    "ok": False,
                    "code": "PREVIEW_PROCESSING",
                    "message": state.get("message") or "Preview is processing.",
                    "progress": state.get("progress", 0),
                    "status": state.get("status", "processing"),
                }
            p = Path(str(target))
            if not p.exists():
                return {
                    "ok": False,
                    "code": "PREVIEW_PROCESSING",
                    "message": "Preview is still processing.",
                    "progress": state.get("progress", 0),
                    "status": state.get("status", "processing"),
                }
            pdf_path = str(p)
        self.current_preview_pdf = pdf_path
        pdf_data = ""
        try:
            import base64
            with open(pdf_path, "rb") as f:
                pdf_data = "data:application/pdf;base64," + base64.b64encode(f.read()).decode("ascii")
        except Exception:
            pdf_data = ""
        return {"ok": True, "pdf": pdf_path, "pdf_data": pdf_data, "mode": view_mode}

    def get_report_preview_status(self, mode="docx"):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        if not self._has_feature("preview_enabled"):
            return {"ok": False, "code": "PLAN_LIMIT", "message": "Preview is available only in Premium and Enterprise plans."}
        view_mode = str(mode or "docx").strip().lower()
        state = self._get_preview_state(view_mode)
        path = str(state.get("pdf_path") or "").strip()
        if path and Path(path).exists():
            state["status"] = "ready"
            state["progress"] = 100
            return {"ok": True, **state}
        if view_mode == "colored":
            target = self.current_colored_pdf
            if not target and self.current_docx:
                target = self._find_colored_pdf_for_docx(Path(self.current_docx))
            if target and Path(str(target)).exists():
                self._set_preview_state("colored", "ready", "Coloured preview ready.", progress=100, pdf_path=str(target))
                latest = self._get_preview_state("colored")
                return {"ok": True, **latest}
        else:
            if self.current_preview_pdf and Path(str(self.current_preview_pdf)).exists():
                self._set_preview_state("docx", "ready", "DOCX preview ready.", progress=100, pdf_path=str(self.current_preview_pdf))
                latest = self._get_preview_state("docx")
                return {"ok": True, **latest}
        return {"ok": True, **state}

    def generate_report(self, payload):
        auth = self._auth_required("technician")
        if not auth.get("ok"):
            return auth
        import time

        ensure_dirs()
        from .docx_gen import render_docx, merge_docx_fast

        patient = payload.get("patient", {})
        values = payload.get("values", {})
        selected_tests = payload.get("tests", [])
        test_comments = patient.get("test_comments", {}) or {}
        if not isinstance(test_comments, dict):
            test_comments = {}
        start_ts = time.perf_counter()

        lab_number = next_lab_number()
        if self.web_mode:
            lab_number = f"WEB-{lab_number}"
        self.current_lab_number = lab_number

        age_gender = f"{patient.get('age','')} {patient.get('age_unit','')} {patient.get('gender','')}".strip()
        if patient.get("age") and patient.get("gender"):
            age_gender = f"{patient.get('age')} YRS / {patient.get('gender')}"
        patient_record = {
            "name": patient.get("name", "").strip(),
            "age_gender": age_gender,
            "referred_by": patient.get("doctor", "").strip(),
            "collection_date": patient.get("collection_date", "").strip(),
            "reporting_date": patient.get("reporting_date", "").strip(),
            "lab_number": lab_number,
            "gender": patient.get("gender", "").strip(),
            "comments": patient.get("comments", "").strip() or "***",
        }

        if not selected_tests:
            return {"ok": False, "message": "Select at least one test."}

        combo_name = "+".join(selected_tests)
        test_label = combo_name

        # Auto-calc HB% globally if HB present
        try:
            hb_val = float(values.get("HB", "").strip())
            values["HB_PERCENT"] = f"{(hb_val / 14) * 100:.1f}"
            values["HB%"] = values["HB_PERCENT"]
            values.setdefault("HB_100", "14")
        except Exception:
            pass

        limits = self._resolve_limits_for_selected(selected_tests)
        abnormal_keys = set()
        for k, val in (values or {}).items():
            key = str(k or "").strip()
            if not key:
                continue
            entry = limits.get(key) or {}
            lo = entry.get("lower_limit")
            hi = entry.get("upper_limit")
            g_lo, g_hi = self._gender_limits_for_key(key, patient.get("gender", ""))
            if g_lo is not None or g_hi is not None:
                lo, hi = g_lo, g_hi
            try:
                v = float(str(val or "").strip())
            except Exception:
                continue
            try:
                if lo is not None and v < float(lo):
                    abnormal_keys.update(self._field_aliases(key))
                    continue
                if hi is not None and v > float(hi):
                    abnormal_keys.update(self._field_aliases(key))
            except Exception:
                continue

        pdf_dir = get_pdf_dir()
        self.current_pdf = None
        self.current_pdf_print = None
        self.current_preview_pdf = None
        self.current_colored_pdf = None
        self.current_report_bundle_dir = None
        self._set_preview_state("docx", "queued", "Preview queued...", progress=3, pdf_path="")
        self._set_preview_state("colored", "queued", "Coloured preview queued...", progress=3, pdf_path="")

        ensure_templates()
        template_name = _resolve_template_name(test_label)
        docx_paths = []
        render_ms = 0.0
        merge_ms = 0.0
        merge_engine = "none"
        temp_to_delete = []
        temp_merge_dir = None
        try:
            if template_name and (TEMPLATE_DIR / template_name).exists():
                # Combined template exists
                docx_name = f"{patient_record['name'].replace(' ', '_')}_{lab_number}_{test_label}.docx"
                docx_path = pdf_dir / docx_name
                combined_comment = (test_comments.get(test_label) or "").strip()
                if not combined_comment:
                    non_empty = []
                    for tname in selected_tests:
                        t_comment = (test_comments.get(tname) or "").strip()
                        if t_comment:
                            non_empty.append(f"{tname}: {t_comment}")
                    combined_comment = "\n".join(non_empty).strip()
                combined_patient_record = dict(patient_record)
                combined_patient_record["comments"] = combined_comment or patient_record.get("comments", "***")
                combined_patient_record["abnormal_keys"] = sorted(abnormal_keys)
                step_start = time.perf_counter()
                try:
                    saved_docx = render_docx(TEMPLATE_DIR / template_name, docx_path, combined_patient_record, values)
                except PermissionError:
                    return {
                        "ok": False,
                        "message": f"Cannot write report file at '{docx_path}'. Close open report files or change Output Folder in Settings.",
                    }
                except Exception as e:
                    return {"ok": False, "message": f"Generate failed: {e}"}
                render_ms += (time.perf_counter() - step_start) * 1000.0
                docx_paths = [str(Path(saved_docx).resolve())]
                merge_engine = "combined_template"
            else:
                # For multi-test generation, render to temp files and only save the final combined DOCX.
                if len(selected_tests) > 1:
                    temp_merge_dir = pdf_dir / f".upl_merge_{lab_number}_{int(time.time() * 1000)}"
                    temp_merge_dir.mkdir(parents=True, exist_ok=True)
                    render_base = temp_merge_dir
                else:
                    render_base = pdf_dir
                for tname in selected_tests:
                    t_template = _resolve_template_name(tname)
                    if t_template and (TEMPLATE_DIR / t_template).exists():
                        if len(selected_tests) > 1:
                            t_docx = render_base / f"{tname}.docx"
                        else:
                            t_docx = render_base / f"{patient_record['name'].replace(' ', '_')}_{lab_number}_{tname}.docx"
                        t_patient_record = dict(patient_record)
                        t_comment = (test_comments.get(tname) or "").strip()
                        t_patient_record["comments"] = t_comment or "***"
                        t_patient_record["abnormal_keys"] = sorted(abnormal_keys)
                        step_start = time.perf_counter()
                        try:
                            saved_t_docx = render_docx(TEMPLATE_DIR / t_template, t_docx, t_patient_record, values)
                        except PermissionError:
                            return {
                                "ok": False,
                                "message": f"Cannot write report file at '{t_docx}'. Close open report files or change Output Folder in Settings.",
                            }
                        except Exception as e:
                            return {"ok": False, "message": f"Generate failed: {e}"}
                        render_ms += (time.perf_counter() - step_start) * 1000.0
                        docx_paths.append(str(Path(saved_t_docx).resolve()))

            if docx_paths:
                if len(docx_paths) == 1:
                    self.current_docx = docx_paths[0]
                else:
                    merged_name = f"{patient_record['name'].replace(' ', '_')}_{lab_number}.docx"
                    merged_path = pdf_dir / merged_name
                    step_start = time.perf_counter()
                    try:
                        self.current_docx, merge_engine = merge_docx_fast(
                            docx_paths, merged_path, prefer_com=False
                        )
                    except PermissionError:
                        return {
                            "ok": False,
                            "message": f"Cannot write combined report at '{merged_path}'. Close open report files and retry.",
                        }
                    except Exception as e:
                        return {"ok": False, "message": f"Merge failed: {e}"}
            if self.current_docx:
                self.current_docx = str(Path(self.current_docx).resolve())
                self._mirror_report_to_default_dir(self.current_docx)
                if len(docx_paths) > 1:
                    merge_ms = (time.perf_counter() - step_start) * 1000.0
        finally:
            if temp_merge_dir is not None:
                try:
                    shutil.rmtree(temp_merge_dir, ignore_errors=True)
                except Exception:
                    pass

        if not self.current_docx:
            missing_templates = []
            for tname in selected_tests:
                t_template = _resolve_template_name(tname)
                if not t_template or not (TEMPLATE_DIR / t_template).exists():
                    missing_templates.append(tname)
            if missing_templates:
                missing_text = ", ".join(missing_templates)
                return {
                    "ok": False,
                    "message": (
                        "Template not found for selected test(s): "
                        f"{missing_text}. Add DOCX template(s) in templates folder and retry."
                    ),
                }
            return {"ok": False, "message": "Report file generation failed."}

        # Prepare shared artifact folders up-front; heavy artifact generation runs in background.
        self._ensure_report_bundle_dirs(Path(self.current_docx))
        self._last_report_context = {
            "selected_tests": list(selected_tests or []),
            "patient_record": dict(patient_record or {}),
            "values": dict(values or {}),
            "test_comments": dict(test_comments or {}),
            "abnormal_keys": list(abnormal_keys or []),
            "docx_path": str(self.current_docx or ""),
            "lab_number": str(lab_number or ""),
            "test_label": str(test_label or ""),
        }
        share_target = str(self.current_docx or "")

        custom_amount = payload.get("amount")
        total_amount = get_total_amount_for_tests(selected_tests)
        if custom_amount is not None:
            try:
                total_amount = float(custom_amount)
            except Exception:
                pass
        report_payload = {
            "lab_number": lab_number,
            "name": patient_record["name"],
            "age": patient.get("age", ""),
            "age_unit": patient.get("age_unit", ""),
            "gender": patient.get("gender", ""),
            "referred_by": patient.get("doctor", ""),
            "collection_date": patient_record["collection_date"],
            "reporting_date": patient_record["reporting_date"],
            "tests": ",".join(selected_tests),
            "file_path": share_target,
            "amount": total_amount,
            "date_added": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "paymentmode": patient.get("payment_mode") or "NA",
            "generated_by": (self._session.get("user") or {}).get("username", ""),
            "whatsapp_number": patient.get("whatsapp", ""),
            "patient_email": patient.get("patient_email", ""),
        }
        self._post_save_report_async(
            report_payload=report_payload,
            recent_item={"name": patient_record["name"], "doctor": patient_record["referred_by"]},
            temp_paths=temp_to_delete,
            send_whatsapp=False,
        )
        self._audit("generate_report", f"{lab_number} | {','.join(selected_tests)}")

        drive_auto = False
        drive_mode = "disabled"
        drive_msg = ""
        enabled, lic = self._drive_enabled_for_license()
        auto_allowed = self._is_enterprise_drive_auto(lic) or (self.web_mode and has_credentials() and has_token())
        if self.web_mode and has_credentials() and has_token():
            enabled = True
        if enabled:
            drive_mode = "auto" if auto_allowed else "manual"
        if enabled and auto_allowed:
            drive_auto = True
            drive_msg = " Drive: auto-upload will start after coloured PDF is ready."
        elif enabled and self.current_docx and not auto_allowed:
            drive_msg = " Drive: manual upload only (Premium)."

        whatsapp_msg = ""
        wa_cfg = self._whatsapp_settings()
        if wa_cfg.get("enabled") and str(patient.get("whatsapp") or "").strip():
            whatsapp_msg = " WhatsApp: send will start after coloured PDF is ready."

        # Post-generation artifact pipeline (non-blocking): coloured PDF + auto dispatch.
        self._start_post_generate_artifacts(
            selected_tests=selected_tests,
            test_label=test_label,
            patient_record=patient_record,
            values=values,
            test_comments=test_comments,
            abnormal_keys=abnormal_keys,
            base_report_payload=report_payload,
            drive_auto_allowed=bool(enabled and auto_allowed),
            docx_path=self.current_docx,
            lab_number=lab_number,
        )

        total_ms = (time.perf_counter() - start_ts) * 1000.0
        threading.Thread(target=self._cleanup_old_preview_files, daemon=True).start()
        return {
            "ok": True,
            "message": (
                f"Report generated. Render: {render_ms:.1f} ms | "
                f"Merge: {merge_ms:.1f} ms ({merge_engine}) | "
                f"Total: {total_ms:.1f} ms | DB save: background."
                f" Coloured PDF: processing in background."
                f"{drive_msg}{whatsapp_msg}"
            ),
            "docx": self.current_docx,
            "docx_path": self.current_docx,
            "colored_pdf": self.current_colored_pdf,
            "render_ms": round(render_ms, 1),
            "merge_ms": round(merge_ms, 1),
            "total_ms": round(total_ms, 1),
            "merge_engine": merge_engine,
            "db_save_pending": True,
            "amount": total_amount,
            "drive_auto_started": drive_auto,
            "drive_mode": drive_mode,
        }

    def _resolve_docx_path_for_print(self, explicit_path=""):
        candidates = []
        explicit = str(explicit_path or "").strip()
        if explicit:
            candidates.append(explicit)
        else:
            if self.current_docx:
                candidates.append(str(self.current_docx).strip())
            ctx_docx = str((self._last_report_context or {}).get("docx_path") or "").strip()
            if ctx_docx:
                candidates.append(ctx_docx)
        search_dirs = [Path(get_pdf_dir()), self._default_reports_dir()]
        for raw_c in candidates:
            if not raw_c:
                continue
            cp = Path(raw_c).expanduser()
            try:
                resolved = cp.resolve()
            except Exception:
                resolved = cp
            if resolved.exists() and resolved.is_file():
                return str(resolved)
            for d in search_dirs:
                try:
                    alt = (d / cp.name).resolve()
                    if alt.exists() and alt.is_file():
                        return str(alt)
                except Exception:
                    pass
        if not explicit and self.current_lab_number:
            lab = str(self.current_lab_number).strip()
            matches = []
            for d in search_dirs:
                try:
                    if d.exists():
                        matches.extend(d.glob(f"*_{lab}*.docx"))
                except Exception:
                    pass
            matches = [m for m in matches if m.is_file()]
            if matches:
                matches.sort(key=lambda m: m.stat().st_mtime, reverse=True)
                return str(matches[0].resolve())
        return ""

    def print_report(self):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        if self.web_mode:
            docx_target = self._resolve_docx_path_for_print()
            pdf_path, _err = self._ensure_fast_print_pdf()
            if pdf_path and Path(pdf_path).exists():
                resp = self._web_download_response(pdf_path, inline=True)
                resp["print_url"] = resp.get("preview_url", "")
                if docx_target:
                    resp["docx_download_url"] = self._web_download_response(docx_target, inline=False).get("download_url", "")
                resp["message"] = "Opening printable report in your browser..."
                return resp
            if docx_target:
                resp = self._web_download_response(docx_target, inline=False)
                resp["message"] = "Downloading DOCX report for printing..."
                return resp
            return {"ok": False, "message": "Generate a report first."}
        docx_target = self._resolve_docx_path_for_print()
        if not docx_target:
            return {
                "ok": False,
                "message": "No generated DOCX report found. Please generate a report first.",
            }
        self.current_docx = docx_target
        from .printing import print_docx
        settings = load_settings()
        configured = (settings.get("printer_name") or "").strip()
        out = print_docx(
            docx_target,
            printer_name=configured,
            libreoffice_exe=self._find_libreoffice_executable(),
        )
        if out.get("ok"):
            self._audit("print_report", f"{docx_target} -> {out.get('printer', '')}")
        return out

    def open_reports_folder(self):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        if self.web_mode:
            return {"ok": False, "message": "Reports are saved on the server and synced to Google Drive. Use Recent Patients or Open Report to download."}
        try:
            folder = get_pdf_dir()
            folder.mkdir(parents=True, exist_ok=True)
            return self._open_path(str(folder))
        except Exception as e:
            return {
                "ok": False,
                "message": (
                    f"Unable to open output folder from Settings. "
                    f"Please verify path permissions and existence. Details: {e}"
                ),
            }

    def open_report(self):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        target = self._resolve_share_target_path() or self.current_docx
        if not target:
            return {"ok": False, "message": "No report generated."}
        return self._open_path(target)

    def open_report_variant(self, mode="docx"):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        mode_key = str(mode or "docx").strip().lower()
        if mode_key == "colored_pdf":
            target = self.current_colored_pdf
            if target and Path(str(target)).exists():
                return self._open_path(str(target))
            return {"ok": False, "message": "Coloured PDF not ready yet."}
        target = self.current_docx or self._resolve_share_target_path()
        if not target:
            return {"ok": False, "message": "No DOCX report generated yet."}
        if not Path(str(target)).exists():
            return {"ok": False, "message": "DOCX report file not found."}
        return self._open_path(str(target))

    def open_report_path(self, path):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        if not path:
            return {"ok": False, "message": "No report path."}
        return self._open_path(path)

    def print_report_path(self, path):
        auth = self._auth_required("viewer")
        if not auth.get("ok"):
            return auth
        raw_target = (path or "").strip()
        if not raw_target:
            return {"ok": False, "message": "No report path."}
        if self.web_mode:
            resolved_docx = self._resolve_docx_path_for_print(raw_target)
            target_file = resolved_docx or raw_target
            p_target = Path(target_file)
            if p_target.suffix.lower() == ".docx" and p_target.exists():
                ok_pdf, tmp_pdf, _ = self._ensure_docx_preview_pdf(p_target)
                if ok_pdf and tmp_pdf and Path(tmp_pdf).exists():
                    resp = self._web_download_response(str(tmp_pdf), inline=True)
                    resp["print_url"] = resp.get("preview_url", "")
                    resp["message"] = "Opening printable report in your browser..."
                    return resp
            if Path(target_file).exists():
                resp = self._web_download_response(target_file, inline=(Path(target_file).suffix.lower() == ".pdf"))
                resp["print_url"] = resp.get("preview_url", "")
                return resp
            return {"ok": False, "message": "Report file not found on server."}
        resolved_docx = self._resolve_docx_path_for_print(raw_target)
        if resolved_docx and Path(resolved_docx).suffix.lower() == ".docx":
            from .printing import print_docx
            settings = load_settings()
            configured = (settings.get("printer_name") or "").strip()
            out = print_docx(
                resolved_docx,
                printer_name=configured,
                libreoffice_exe=self._find_libreoffice_executable(),
            )
            if out.get("ok"):
                self._audit("print_report_path", f"{resolved_docx} -> {out.get('printer', '')}")
            return out
        target_path = Path(raw_target)
        if not target_path.exists():
            return {"ok": False, "message": f"Report file not found at '{raw_target}'."}
        out = self._print_path(str(target_path.resolve()))
        if out.get("ok"):
            out["message"] = f"Sent '{target_path.name}' to printer."
        return out

    def notify_ui_ready(self):
        self.startup_marks["ui_ready"] = time.perf_counter()
        start_ts = self.startup_marks.get("process_start", self.startup_marks["ui_ready"])

        metrics = {
            "process_start_ms": 0.0,
            "splash_shown_ms": round(
                (self.startup_marks.get("splash_shown", start_ts) - start_ts) * 1000.0, 1
            ),
            "backend_loaded_ms": round(
                (self.startup_marks.get("backend_loaded", start_ts) - start_ts) * 1000.0, 1
            ),
            "window_created_ms": round(
                (self.startup_marks.get("window_created", start_ts) - start_ts) * 1000.0, 1
            ),
            "ui_ready_ms": round((self.startup_marks["ui_ready"] - start_ts) * 1000.0, 1),
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        try:
            STATE_DIR.mkdir(parents=True, exist_ok=True)
            (STATE_DIR / "startup_metrics.json").write_text(
                json.dumps(metrics, indent=2), encoding="utf-8"
            )
        except Exception:
            pass

        if callable(self.on_ui_ready):
            try:
                self.on_ui_ready(metrics)
            except Exception:
                pass

        print(f"Startup total: {metrics['ui_ready_ms']} ms")
        return {"ok": True, "metrics": metrics}


def run_web_app(startup_marks=None, on_window_created=None, on_ui_ready=None):
    if startup_marks is None:
        startup_marks = {"process_start": time.perf_counter()}
    ensure_dirs()
    startup_marks["core_initialized"] = time.perf_counter()
    index = (UI_DIR / "index.html").as_uri()
    api = Api(startup_marks=startup_marks, on_ui_ready=on_ui_ready)
    import webview

    kwargs = {}
    if ICON_PATH.exists():
        kwargs["icon"] = str(ICON_PATH)
    try:
        window = webview.create_window(
            "Path Lab Pro",
            index,
            width=1280,
            height=720,
            resizable=True,
            min_size=(1024, 640),
            js_api=api,
            **kwargs,
        )
    except TypeError:
        # pywebview versions like 5.1 do not support the "icon" argument.
        window = webview.create_window(
            "Path Lab Pro",
            index,
            width=1280,
            height=720,
            resizable=True,
            min_size=(1024, 640),
            js_api=api,
        )

    startup_marks["window_created"] = time.perf_counter()
    if callable(on_window_created):
        try:
            on_window_created()
        except Exception:
            pass

    def _warmup():
        try:
            ensure_dirs()
            init_db()
        except Exception:
            pass

    def _deferred_maintenance():
        # Delay heavy work until after UI is visible to improve startup responsiveness.
        time.sleep(18)
        try:
            run_daily_backup_if_needed()
            try:
                maybe_validate_online_silent(force=False)
            except Exception:
                pass
            try:
                ensure_templates()
            except Exception:
                pass
            try:
                api._load_test_defs()
            except Exception:
                pass
            try:
                from .docx_gen import _template_bytes

                for template_file in TEMPLATE_DIR.glob("*.docx"):
                    try:
                        _template_bytes(template_file)
                    except Exception:
                        pass
            except Exception:
                pass
        except Exception:
            pass

    def _start_background_tasks():
        threading.Thread(target=_warmup, daemon=True).start()
        threading.Thread(target=_deferred_maintenance, daemon=True).start()

    start_kwargs = {"func": _start_background_tasks}
    try:
        webview.start(gui="edgechromium", **start_kwargs)
    except Exception:
        webview.start(**start_kwargs)


def _version_browser_html():
    return r"""
<!doctype html>
<html>
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <style>
    :root{
      --bg:#edf2fb;
      --panel:rgba(255,255,255,.78);
      --panel-2:rgba(255,255,255,.94);
      --text:#20304a;
      --muted:#65748a;
      --accent:#2e7cf6;
      --accent-2:#7c5cff;
      --good:#20b26c;
      --warn:#e08a15;
      --shadow:0 24px 60px rgba(35,58,100,.16);
      --soft:0 10px 28px rgba(35,58,100,.08);
      --radius:30px;
      --line:rgba(93,120,170,.14);
    }
    *{box-sizing:border-box}
    body{
      margin:0;
      font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
      color:var(--text);
      background:
        radial-gradient(circle at 14% 14%, rgba(46,124,246,.16), transparent 24%),
        radial-gradient(circle at 90% 0%, rgba(124,92,255,.14), transparent 22%),
        radial-gradient(circle at 80% 86%, rgba(21,181,209,.10), transparent 18%),
        linear-gradient(180deg, #f8fbff 0%, #e9eef8 100%);
      min-height:100vh;
    }
    .shell{padding:22px; max-width:1440px; margin:0 auto;}
    .hero{
      position:relative;
      overflow:hidden;
      background:linear-gradient(135deg, rgba(255,255,255,.92), rgba(245,249,255,.72));
      border:1px solid rgba(255,255,255,.82);
      border-radius:36px;
      box-shadow:var(--shadow);
      padding:24px;
      display:flex;
      align-items:flex-start;
      justify-content:space-between;
      gap:20px;
      backdrop-filter: blur(20px);
    }
    .hero:before,.hero:after{
      content:"";
      position:absolute;
      border-radius:999px;
      filter:blur(18px);
      pointer-events:none;
      opacity:.6;
    }
    .hero:before{
      width:220px;height:220px;
      right:-48px;top:-40px;
      background:radial-gradient(circle, rgba(124,92,255,.26) 0%, rgba(124,92,255,0) 68%);
    }
    .hero:after{
      width:260px;height:260px;
      left:-86px;bottom:-108px;
      background:radial-gradient(circle, rgba(46,124,246,.20) 0%, rgba(46,124,246,0) 68%);
    }
    .hero-copy,.hero-side{position:relative; z-index:1}
    .hero-side{
      width:min(360px,100%);
      min-width:300px;
      display:grid;
      gap:12px;
    }
    .glass-card{
      background:rgba(255,255,255,.82);
      border:1px solid var(--line);
      border-radius:24px;
      box-shadow:var(--soft);
      backdrop-filter:blur(14px);
      padding:16px;
    }
    .glass-card-title{
      display:flex; align-items:center; justify-content:space-between; gap:12px;
      font-size:12px; font-weight:900; text-transform:uppercase; letter-spacing:.16em;
      color:var(--muted);
    }
    .glass-card-big{
      margin-top:12px;
      font-size:20px;
      font-weight:800;
      letter-spacing:-.03em;
      line-height:1.2;
    }
    .glass-card small{display:block; margin-top:6px; color:var(--muted); line-height:1.45}
    .eyebrow{
      display:inline-flex;
      align-items:center;
      gap:8px;
      padding:7px 12px;
      border-radius:999px;
      background:rgba(46,124,246,.09);
      border:1px solid rgba(46,124,246,.14);
      color:var(--accent);
      font-size:11px;
      font-weight:800;
      letter-spacing:.14em;
      text-transform:uppercase;
    }
    .eyebrow i{
      width:8px;height:8px;border-radius:50%;
      background:linear-gradient(135deg,var(--accent),var(--accent-2));
      display:inline-block;
      box-shadow:0 0 0 4px rgba(46,124,246,.10);
    }
    .hero h1{margin:12px 0 10px;font-size:34px;letter-spacing:-.05em;line-height:1.05}
    .hero p{margin:0;color:var(--muted);max-width:72ch;line-height:1.6}
    .subgrid{display:grid; grid-template-columns:repeat(4, minmax(0, 1fr)); gap:10px; margin-top:16px; max-width:860px}
    .metric{
      background:rgba(255,255,255,.72);
      border:1px solid var(--line);
      border-radius:22px;
      padding:14px 14px 12px;
      box-shadow:var(--soft);
      backdrop-filter: blur(12px);
    }
    .metric-label{
      color:var(--muted);
      text-transform:uppercase;
      font-size:10px;
      letter-spacing:.18em;
      font-weight:800;
    }
    .metric-value{
      margin-top:8px;
      font-size:18px;
      font-weight:800;
      letter-spacing:-.02em;
    }
    .chip-row{display:flex; gap:10px; flex-wrap:wrap; margin-top:14px}
    .chip{
      padding:9px 12px; border-radius:999px; font-size:12px; font-weight:800;
      background:rgba(46,124,246,.10); color:var(--accent); border:1px solid rgba(46,124,246,.14);
    }
    .chip.good{background:rgba(32,178,108,.10); color:var(--good); border-color:rgba(32,178,108,.16);}
    .chip.warn{background:rgba(224,138,21,.10); color:var(--warn); border-color:rgba(224,138,21,.16);}
    .grid{display:grid; grid-template-columns: 370px 1fr; gap:18px; margin-top:18px;}
    .panel{
      background:var(--panel);
      border:1px solid rgba(255,255,255,.82);
      border-radius:var(--radius);
      box-shadow:var(--soft);
      backdrop-filter: blur(18px);
      overflow:hidden;
    }
    .panel-head{
      padding:18px 18px 12px;
      font-weight:900;
      font-size:18px;
      letter-spacing:-.03em;
      display:flex;
      justify-content:space-between;
      align-items:center;
    }
    .panel-head span{
      color:var(--muted);
      font-size:12px;
      font-weight:800;
      text-transform:uppercase;
      letter-spacing:.14em;
    }
    .search{
      margin:0 18px 16px;
      display:flex;
      gap:10px;
    }
    .search input{
      width:100%;
      border:1px solid rgba(46,124,246,.14);
      background:rgba(255,255,255,.92);
      border-radius:18px;
      padding:14px 16px;
      outline:none;
      font-size:14px;
      box-shadow:inset 0 1px 0 rgba(255,255,255,.78);
    }
    .list{padding:0 12px 12px; display:grid; gap:10px; max-height: calc(100vh - 260px); overflow:auto;}
    .version-card{
      border-radius:22px;
      padding:14px;
      background:linear-gradient(180deg, rgba(255,255,255,.98), rgba(247,250,255,.94));
      border:1px solid rgba(46,124,246,.08);
      box-shadow:0 8px 18px rgba(35,58,100,.07);
      cursor:pointer;
      transition:transform .16s ease, box-shadow .16s ease, border-color .16s ease;
    }
    .version-card:hover{transform:translateY(-1px); box-shadow:0 14px 26px rgba(35,58,100,.11); border-color:rgba(46,124,246,.18);}
    .version-card.active{border-color:rgba(46,124,246,.34); box-shadow:0 16px 32px rgba(46,124,246,.12); background:linear-gradient(180deg, rgba(239,246,255,.98), rgba(252,253,255,.96));}
    .card-top{display:flex; align-items:flex-start; justify-content:space-between; gap:12px; margin-bottom:10px;}
    .ver{font-size:16px; font-weight:900; letter-spacing:-.02em}
    .date{font-size:12px; color:var(--muted); margin-top:4px}
    .pill-row{display:flex; gap:6px; flex-wrap:wrap; margin-top:10px}
    .badge{
      font-size:11px; font-weight:900; letter-spacing:.04em; text-transform:uppercase;
      padding:6px 10px; border-radius:999px;
      background:rgba(32,178,108,.10); color:var(--good);
      border:1px solid rgba(32,178,108,.12);
    }
    .badge.warn{background:rgba(224,138,21,.10); color:var(--warn); border-color:rgba(224,138,21,.12);}
    .badge.info{background:rgba(46,124,246,.10); color:var(--accent); border-color:rgba(46,124,246,.12);}
    .excerpt{color:var(--muted); font-size:13px; line-height:1.55}
    .detail{padding:18px;}
    .hero-detail{
      border-radius:28px;
      padding:22px;
      background:
        radial-gradient(circle at 15% 15%, rgba(46,124,246,.18), transparent 26%),
        radial-gradient(circle at 92% 0%, rgba(124,92,255,.14), transparent 24%),
        linear-gradient(135deg, rgba(255,255,255,.92), rgba(242,247,255,.90));
      border:1px solid rgba(46,124,246,.14);
      margin-bottom:16px;
      box-shadow:0 18px 30px rgba(35,58,100,.08);
    }
    .hero-detail h2{margin:0 0 8px; font-size:26px; letter-spacing:-.04em;}
    .hero-detail .meta{color:var(--muted); font-size:13px; display:flex; gap:10px; flex-wrap:wrap; align-items:center}
    .meta-chip{
      padding:7px 10px;
      border-radius:999px;
      background:rgba(255,255,255,.8);
      border:1px solid var(--line);
      color:var(--muted);
      font-size:12px;
      font-weight:700;
    }
    .hero-actions{display:flex; gap:10px; flex-wrap:wrap; margin-top:16px}
    .cards{display:grid; gap:12px; grid-template-columns:repeat(auto-fit, minmax(225px, 1fr));}
    .note-card{
      border-radius:24px;
      padding:14px;
      background:linear-gradient(180deg, rgba(255,255,255,.94), rgba(246,250,255,.94));
      border:1px solid rgba(46,124,246,.09);
      box-shadow:0 10px 20px rgba(35,58,100,.06);
    }
    .note-title{font-size:12px; font-weight:900; color:var(--accent); text-transform:uppercase; letter-spacing:.10em; margin-bottom:10px;}
    .note-card ul{margin:0; padding-left:18px; color:var(--text); line-height:1.55}
    .note-card li{margin:6px 0}
    .lead{font-size:14px; line-height:1.6; color:var(--text); white-space:pre-wrap;}
    .actions{display:flex; gap:10px; flex-wrap:wrap; margin-top:16px}
    button{
      border:0;
      border-radius:16px;
      padding:12px 16px;
      font-weight:900;
      cursor:pointer;
      transition:transform .14s ease, box-shadow .14s ease;
    }
    button:hover{transform:translateY(-1px);}
    .primary{background:linear-gradient(135deg, var(--accent), var(--accent-2)); color:#fff; box-shadow:0 12px 22px rgba(46,124,246,.24);}
    .ghost{background:rgba(255,255,255,.9); color:var(--text); border:1px solid rgba(46,124,246,.12);}
    .status{
      margin-top:12px;
      color:var(--muted);
      font-size:13px;
      padding:10px 12px;
      border-radius:14px;
      background:rgba(255,255,255,.66);
      border:1px solid rgba(255,255,255,.72);
    }
    .empty{padding:22px; color:var(--muted); text-align:center}
    .footer-note{margin-top:14px; color:var(--muted); font-size:12px; line-height:1.5}
    @media (max-width: 1120px){
      .grid{grid-template-columns:1fr}
      .hero{flex-direction:column}
      .hero-side{width:100%; min-width:0}
      .subgrid{grid-template-columns:repeat(2, minmax(0, 1fr))}
    }
    @media (max-width: 720px){
      .shell{padding:14px}
      .hero h1{font-size:28px}
      .subgrid{grid-template-columns:1fr}
      .panel-head{font-size:17px}
    }
  </style>
</head>
<body>
  <div class="shell">
    <div class="hero">
      <div class="hero-copy">
        <div class="eyebrow"><i></i> Version Studio</div>
        <h1>Version Browser</h1>
        <p>Browse release history in a premium, app-like window. Compare changes, inspect notes as cards, and stage a selected version safely for the next restart. Nothing is applied while the app is running.</p>
        <div class="chip-row">
          <div class="chip good">Safe rollback</div>
          <div class="chip">Background sync</div>
          <div class="chip warn">Low bandwidth</div>
          <div class="chip">Signed updates</div>
        </div>
        <div class="subgrid">
          <div class="metric"><div class="metric-label">Catalog</div><div class="metric-value" id="metric-catalog">0 versions</div></div>
          <div class="metric"><div class="metric-label">Latest</div><div class="metric-value" id="metric-latest">Waiting</div></div>
          <div class="metric"><div class="metric-label">Source</div><div class="metric-value" id="metric-source">Manifest</div></div>
          <div class="metric"><div class="metric-label">Status</div><div class="metric-value" id="metric-status">Idle</div></div>
        </div>
      </div>
      <div class="hero-side">
        <div class="glass-card">
          <div class="glass-card-title"><span>Current Build</span><span class="chip good" id="browser-source-chip">Live</span></div>
          <div class="glass-card-big" id="browser-current">Current version</div>
          <small id="browser-current-sub">Select a release to inspect details.</small>
        </div>
        <div class="glass-card">
          <div class="glass-card-title"><span>Safe Action</span><span class="chip">Next restart</span></div>
          <div class="glass-card-big" style="font-size:18px;">Install only stages files. Nothing replaces the app until restart.</div>
          <small>That keeps the UI responsive and protects active work on weak systems.</small>
        </div>
      </div>
    </div>
    <div class="grid">
      <div class="panel">
        <div class="panel-head"><span>Library</span><div>Available Versions</div></div>
        <div class="search">
          <input id="version-search" placeholder="Search versions, notes, settings..." />
        </div>
        <div class="list" id="version-list"><div class="empty">Loading versions...</div></div>
      </div>
      <div class="panel">
        <div class="panel-head"><span>Inspector</span><div>Release Details</div></div>
        <div class="detail" id="version-detail">
          <div class="empty">Select a version to inspect it.</div>
        </div>
      </div>
    </div>
  </div>
  <script>
    let catalog = [];
    let selected = "";

    function esc(v){ return String(v ?? "").replace(/[&<>"']/g, (m)=>({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[m])); }
    function arr(v){ return Array.isArray(v) ? v : []; }
    function fmtMeta(v){ return String(v || "").trim().replace("T", " ").replace("Z", ""); }
    function updateMetrics(meta){
      const total = catalog.length;
      const latest = catalog[0] || null;
      const metricCatalog = document.getElementById("metric-catalog");
      const metricLatest = document.getElementById("metric-latest");
      const metricSource = document.getElementById("metric-source");
      const metricStatus = document.getElementById("metric-status");
      if (metricCatalog) metricCatalog.textContent = `${total} version${total === 1 ? "" : "s"}`;
      if (metricLatest) metricLatest.textContent = latest ? latest.version : "None";
      if (metricSource) metricSource.textContent = (meta && meta.source_label) ? meta.source_label : "Manifest";
      if (metricStatus) metricStatus.textContent = (meta && meta.current_version) ? `v${meta.current_version}` : "Idle";
    }
    function renderList(filter=""){
      const list = document.getElementById("version-list");
      const q = String(filter || "").trim().toLowerCase();
      const items = catalog.filter((r) => {
        const hay = [r.version, r.title, r.notes, ...(r.changes||[]), ...(r.new_features||[]), ...(r.removed||[]), ...(r.settings_changes||[])].join(" ").toLowerCase();
        return !q || hay.includes(q);
      });
      if (!items.length){
        list.innerHTML = '<div class="empty">No versions match your search.</div>';
        renderDetail(null);
        return;
      }
      list.innerHTML = items.map((r) => {
        const badge = (r.version === selected) ? 'badge warn' : (r.published ? 'badge' : 'badge info');
        return `
          <div class="version-card ${r.version === selected ? "active" : ""}" data-version="${esc(r.version)}">
            <div class="card-top">
              <div>
                <div class="ver">${esc(r.version)}${r.title ? ` - ${esc(r.title)}` : ""}</div>
                <div class="date">${esc(fmtMeta(r.published_at || ""))}</div>
              </div>
              <div class="${badge}">${r.version === selected ? "Selected" : "Open"}</div>
            </div>
            <div class="excerpt">${esc((r.notes || "").split(/\n+/)[0] || "Tap to view details.")}</div>
            <div class="pill-row">
              ${r.new_features && r.new_features.length ? '<div class="badge info">Features</div>' : ''}
              ${r.settings_changes && r.settings_changes.length ? '<div class="badge info">Settings</div>' : ''}
              ${r.removed && r.removed.length ? '<div class="badge warn">Removed</div>' : ''}
            </div>
          </div>`;
      }).join("");
      list.querySelectorAll(".version-card").forEach((el) => {
        el.addEventListener("click", () => {
          selected = el.dataset.version || "";
          renderList(document.getElementById("version-search").value);
          const found = catalog.find((x) => x.version === selected) || null;
          renderDetail(found);
        });
      });
      if (!selected || !items.some((x) => x.version === selected)) selected = items[0].version;
      const found = catalog.find((x) => x.version === selected) || items[0];
      renderDetail(found);
    }

    function renderDetail(r){
      const el = document.getElementById("version-detail");
      if (!r){
        el.innerHTML = '<div class="empty">Select a version to inspect it.</div>';
        return;
      }
      const sections = [
        ["Release Notes", r.notes],
        ["New Features", arr(r.new_features)],
        ["Removed or Replaced", arr(r.removed)],
        ["Settings Changes", arr(r.settings_changes)],
        ["All Changes", arr(r.changes)]
      ].filter(([, v]) => Array.isArray(v) ? v.length : String(v || "").trim());
      el.innerHTML = `
        <div class="hero-detail">
          <h2>${esc(r.version)}${r.title ? ` - ${esc(r.title)}` : ""}</h2>
          <div class="meta">
            <span class="meta-chip">${esc(fmtMeta(r.published_at || "")) || "No publish time"}</span>
            ${r.published_at ? '<span class="meta-chip">Published</span>' : '<span class="meta-chip">Draft or imported</span>'}
            ${r.removed && r.removed.length ? '<span class="meta-chip">Review removals</span>' : ''}
          </div>
          <div class="hero-actions">
            <button class="primary" id="install-selected">Install Selected Version</button>
            <button class="ghost" id="refresh-catalog">Refresh</button>
          </div>
          <div class="status" id="browser-status">This stages the version safely for the next restart.</div>
        </div>
        <div class="cards">
          ${sections.map(([name, value]) => {
            const body = Array.isArray(value) ? `<ul>${value.map((x)=>`<li>${esc(x)}</li>`).join("")}</ul>` : `<div class="excerpt">${esc(value)}</div>`;
            return `<div class="note-card"><div class="note-title">${esc(name)}</div>${body}</div>`;
          }).join("")}
        </div>`;
      document.getElementById("install-selected").onclick = async () => {
        const status = document.getElementById("browser-status");
        status.textContent = "Staging version...";
        try {
          const out = await window.pywebview.api.install_selected_version(r.version);
          status.textContent = (out && out.message) || "Staged.";
          await refresh();
        } catch (e) {
          status.textContent = String(e || "Failed.");
        }
      };
      document.getElementById("refresh-catalog").onclick = refresh;
    }

    async function refresh(){
      const status = document.getElementById("browser-current");
      const sub = document.getElementById("browser-current-sub");
      const sourceChip = document.getElementById("browser-source-chip");
      const out = await window.pywebview.api.get_version_catalog();
      catalog = (out && out.catalog) ? out.catalog : [];
      const app = await window.pywebview.api.get_update_status();
      if (app && app.current_version) {
        status.textContent = "Current v" + app.current_version;
        if (sub) {
          sub.textContent = app.manifest_url ? `Sync source: ${app.source_label || "Manifest"} | ${app.manifest_url}` : `Sync source: ${app.source_label || "Manifest"}`;
        }
        if (sourceChip && app.source_label) {
          sourceChip.textContent = app.source_label;
        }
      }
      updateMetrics(app || {});
      renderList(document.getElementById("version-search").value);
    }

    document.getElementById("version-search").addEventListener("input", (e) => renderList(e.target.value));
    window.addEventListener("pywebviewready", refresh);
    if (window.pywebview && window.pywebview.api) refresh();
  </script>
</body>
</html>
"""


def _launch_version_browser_window(api):
    try:
        import webview

        try:
            webview.create_window(
                "Path Lab Pro Version Browser",
                html=_version_browser_html(),
                width=1180,
                height=760,
                min_size=(920, 620),
                resizable=True,
                js_api=api,
            )
        except TypeError:
            webview.create_window(
                "Path Lab Pro Version Browser",
                html=_version_browser_html(),
                width=1180,
                height=760,
                min_size=(920, 620),
                resizable=True,
                js_api=api,
            )
    except Exception:
        pass

