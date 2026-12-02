import base64
import hashlib
import json
import shutil
import threading
import urllib.request
import urllib.parse
import zipfile
from datetime import datetime
from pathlib import Path

from .utils import STATE_DIR

UPDATES_DIR = STATE_DIR / "updates"
HISTORY_FILE = UPDATES_DIR / "update_history.json"
STAGED_DIR = UPDATES_DIR / "staged"
BACKUP_DIR = UPDATES_DIR / "backup_previous_version"
CHECK_CACHE_FILE = UPDATES_DIR / "last_check.json"
DEFAULT_MANIFEST_URL = ""
APP_VERSION = "1.0.1"
DEFAULT_GITHUB_OWNER = "mdsahilsiddique12"
DEFAULT_GITHUB_REPO = "pathlabpro-updates"
DEFAULT_GITHUB_ASSET = "PathLabPro_update.zip"
_LOCK = threading.RLock()


def _ensure_dirs():
    UPDATES_DIR.mkdir(parents=True, exist_ok=True)
    STAGED_DIR.mkdir(parents=True, exist_ok=True)
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)


def current_version():
    return APP_VERSION


def load_history():
    _ensure_dirs()
    try:
        data = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return data
    except Exception:
        pass
    return []


def append_history(event):
    _ensure_dirs()
    with _LOCK:
        rows = load_history()
        rows.append(event)
        rows = rows[-200:]
        HISTORY_FILE.write_text(json.dumps(rows, indent=2), encoding="utf-8")


def _parse_ver(v):
    out = []
    for p in str(v or "0").strip().replace("v", "").split("."):
        try:
            out.append(int(p))
        except Exception:
            out.append(0)
    while len(out) < 3:
        out.append(0)
    return tuple(out[:3])


def is_newer(remote, local=None):
    return _parse_ver(remote) > _parse_ver(local or current_version())


def fetch_manifest(url, timeout=8):
    if not str(url or "").strip():
        return {"ok": False, "message": "Manifest URL not configured."}
    try:
        req = urllib.request.Request(str(url).strip(), headers={"User-Agent": "PathLabPro-Updater/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="ignore")
        data = json.loads(raw)
        if not isinstance(data, dict):
            return {"ok": False, "message": "Invalid manifest format."}
        return {"ok": True, "manifest": data}
    except Exception as e:
        return {"ok": False, "message": f"Manifest fetch failed: {e}"}


def _fetch_json(url, timeout=10):
    req = urllib.request.Request(
        str(url).strip(),
        headers={
            "User-Agent": "PathLabPro-Updater/1.0",
            "Accept": "application/vnd.github+json",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="ignore")
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("Invalid JSON response.")
    return data


def _parse_release_notes(body):
    lines = [str(x).strip() for x in str(body or "").splitlines()]
    out = {
        "notes": [],
        "changes": [],
        "new_features": [],
        "removed": [],
        "settings_changes": [],
    }
    section = "notes"
    for line in lines:
        low = line.lower()
        if low.startswith("##") or low.startswith("#"):
            if any(k in low for k in ["feature", "new"]):
                section = "new_features"
            elif any(k in low for k in ["remove", "deprecated", "replace"]):
                section = "removed"
            elif any(k in low for k in ["setting", "config", "option"]):
                section = "settings_changes"
            else:
                section = "changes"
            continue
        if not line:
            continue
        item = line.lstrip("-* ").strip()
        if not item:
            continue
        out.setdefault(section, []).append(item)
    out["notes"] = "\n".join(out["notes"]) if out["notes"] else ""
    return out


def fetch_manifest_from_github(owner, repo, asset_name="", timeout=10):
    o = urllib.parse.quote(str(owner or "").strip())
    r = urllib.parse.quote(str(repo or "").strip())
    if not o or not r:
        return {"ok": False, "message": "GitHub owner/repo not configured."}
    try:
        data = _fetch_json(f"https://api.github.com/repos/{o}/{r}/releases/latest", timeout=timeout)
        tag = str(data.get("tag_name") or "").strip()
        version = tag[1:] if tag.lower().startswith("v") else tag
        notes = str(data.get("body") or "").strip()
        parsed = _parse_release_notes(notes)
        assets = data.get("assets") if isinstance(data.get("assets"), list) else []
        chosen = None
        wanted = str(asset_name or "").strip().lower()
        for asset in assets:
            name = str((asset or {}).get("name") or "")
            if wanted and name.lower() == wanted:
                chosen = asset
                break
        if chosen is None:
            for asset in assets:
                name = str((asset or {}).get("name") or "").lower()
                if name.endswith(".zip"):
                    chosen = asset
                    break
        if chosen is None:
            return {"ok": False, "message": "No ZIP asset found in latest GitHub release."}
        digest = str(chosen.get("digest") or "").strip()
        sha256 = ""
        if digest.lower().startswith("sha256:"):
            sha256 = digest.split(":", 1)[1].strip().lower()
        manifest = {
            "version": version,
            "notes": notes,
            "changes": parsed.get("changes") or [],
            "new_features": parsed.get("new_features") or [],
            "removed": parsed.get("removed") or [],
            "settings_changes": parsed.get("settings_changes") or [],
            "critical": False,
            "package_url": str(chosen.get("browser_download_url") or "").strip(),
            "sha256": sha256,
            "source": f"github:{o}/{r}",
        }
        if not manifest["version"] or not manifest["package_url"]:
            return {"ok": False, "message": "Latest release is missing tag or download URL."}
        return {"ok": True, "manifest": manifest}
    except Exception as e:
        return {"ok": False, "message": f"GitHub release fetch failed: {e}"}


def fetch_release_catalog_from_github(owner, repo, timeout=10, limit=15):
    o = urllib.parse.quote(str(owner or "").strip())
    r = urllib.parse.quote(str(repo or "").strip())
    if not o or not r:
        return {"ok": False, "message": "GitHub owner/repo not configured."}
    try:
        data = _fetch_json(f"https://api.github.com/repos/{o}/{r}/releases?per_page={int(limit)}", timeout=timeout)
        if not isinstance(data, list):
            return {"ok": False, "message": "Invalid releases response."}
        out = []
        for rel in data:
            if not isinstance(rel, dict):
                continue
            tag = str(rel.get("tag_name") or "").strip()
            ver = tag[1:] if tag.lower().startswith("v") else tag
            if not ver:
                continue
            assets = rel.get("assets") if isinstance(rel.get("assets"), list) else []
            chosen = None
            for asset in assets:
                name = str((asset or {}).get("name") or "").lower()
                if name.endswith(".zip"):
                    chosen = asset
                    break
            out.append(
                {
                    "version": ver,
                    "title": str(rel.get("name") or "").strip(),
                    "notes": str(rel.get("body") or "").strip(),
                    "published_at": str(rel.get("published_at") or "").strip(),
                    "package_url": str((chosen or {}).get("browser_download_url") or "").strip(),
                    "sha256": str((chosen or {}).get("digest") or "").strip().replace("sha256:", "").lower(),
                    **_parse_release_notes(rel.get("body") or ""),
                }
            )
        return {"ok": True, "catalog": out}
    except Exception as e:
        return {"ok": False, "message": f"GitHub releases fetch failed: {e}"}


def check_for_updates(settings):
    s = settings if isinstance(settings, dict) else {}
    src = str(s.get("update_source") or "github").strip().lower()
    if src == "manifest":
        url = str(s.get("update_manifest_url") or "").strip()
        out = fetch_manifest(url)
    else:
        owner = str(s.get("update_github_owner") or DEFAULT_GITHUB_OWNER).strip()
        repo = str(s.get("update_github_repo") or DEFAULT_GITHUB_REPO).strip()
        asset = str(s.get("update_github_asset") or DEFAULT_GITHUB_ASSET).strip()
        out = fetch_manifest_from_github(owner, repo, asset_name=asset)
    if not out.get("ok"):
        return out
    manifest = out.get("manifest") or {}
    remote_version = str(manifest.get("version") or "").strip()
    return {
        "ok": True,
        "available": bool(remote_version and is_newer(remote_version, current_version())),
        "current_version": current_version(),
        "remote_version": remote_version,
        "critical": bool(manifest.get("critical", False)),
        "notes": str(manifest.get("notes") or ""),
        "manifest": manifest,
        "source": str(manifest.get("source") or src),
    }


def get_version_catalog(settings):
    s = settings if isinstance(settings, dict) else {}
    src = str(s.get("update_source") or "github").strip().lower()
    if src == "manifest":
        url = str(s.get("update_manifest_url") or "").strip()
        out = fetch_manifest(url)
        if not out.get("ok"):
            return {"ok": False, "message": out.get("message", "Manifest fetch failed.")}
        manifest = out.get("manifest") or {}
        history = manifest.get("history")
        if isinstance(history, list):
            clean = [h for h in history if isinstance(h, dict) and str(h.get("version") or "").strip()]
            return {"ok": True, "catalog": clean}
        current = str(manifest.get("version") or "").strip()
        if current:
            return {
                "ok": True,
                "catalog": [
                    {
                        "version": current,
                        "title": str(manifest.get("title") or "").strip(),
                        "notes": str(manifest.get("notes") or "").strip(),
                        "changes": manifest.get("changes") if isinstance(manifest.get("changes"), list) else [],
                        "new_features": manifest.get("new_features") if isinstance(manifest.get("new_features"), list) else [],
                        "removed": manifest.get("removed") if isinstance(manifest.get("removed"), list) else [],
                        "settings_changes": manifest.get("settings_changes") if isinstance(manifest.get("settings_changes"), list) else [],
                    }
                ],
            }
        return {"ok": True, "catalog": []}
    owner = str(s.get("update_github_owner") or DEFAULT_GITHUB_OWNER).strip()
    repo = str(s.get("update_github_repo") or DEFAULT_GITHUB_REPO).strip()
    return fetch_release_catalog_from_github(owner, repo)


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(1024 * 1024)
            if not b:
                break
            h.update(b)
    return h.hexdigest().lower()


def _verify_manifest_signature(manifest, settings):
    signature_b64 = str((manifest or {}).get("signature") or "").strip()
    if not signature_b64:
        return {"ok": True, "message": "No signature in manifest (skipped)."}
    key_path = str((settings or {}).get("update_public_key_path") or "").strip()
    if not key_path:
        return {"ok": False, "message": "Manifest is signed but no update public key is configured."}
    try:
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import padding
    except Exception:
        return {"ok": False, "message": "Cryptography package not available for signature verification."}
    try:
        canonical = dict(manifest)
        canonical.pop("signature", None)
        payload = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
        sig = base64.b64decode(signature_b64)
        pub = serialization.load_pem_public_key(Path(key_path).read_bytes())
        pub.verify(sig, payload, padding.PKCS1v15(), hashes.SHA256())
        return {"ok": True, "message": "Signature verified."}
    except Exception as exc:
        return {"ok": False, "message": f"Signature verification failed: {exc}"}


def stage_update(manifest):
    _ensure_dirs()
    version = str((manifest or {}).get("version") or "").strip()
    files = (manifest or {}).get("files")
    if isinstance(files, list) and files:
        stage_root = STAGED_DIR / version
        if stage_root.exists():
            shutil.rmtree(stage_root, ignore_errors=True)
        stage_root.mkdir(parents=True, exist_ok=True)
        staged_files = []
        for entry in files:
            rel = str((entry or {}).get("path") or "").strip().replace("\\", "/")
            url = str((entry or {}).get("url") or "").strip()
            expected = str((entry or {}).get("sha256") or "").strip().lower()
            if not rel or not url:
                return {"ok": False, "message": "Manifest file item missing path/url."}
            dst = stage_root / Path(rel)
            dst.parent.mkdir(parents=True, exist_ok=True)
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "PathLabPro-Updater/1.0"})
                with urllib.request.urlopen(req, timeout=30) as resp, open(dst, "wb") as out:
                    shutil.copyfileobj(resp, out)
            except Exception as e:
                return {"ok": False, "message": f"Delta download failed for {rel}: {e}"}
            if expected and _sha256(dst) != expected:
                return {"ok": False, "message": f"Checksum mismatch for {rel}."}
            staged_files.append({"path": rel, "file": str(dst), "sha256": expected})
        staged = {
            "version": version,
            "mode": "delta_files",
            "files": staged_files,
            "notes": str((manifest or {}).get("notes") or ""),
            "critical": bool((manifest or {}).get("critical")),
            "staged_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "manifest": manifest,
        }
    else:
        pkg_url = str((manifest or {}).get("package_url") or "").strip()
        if not version or not pkg_url:
            return {"ok": False, "message": "Manifest missing version/package_url."}
        target = STAGED_DIR / f"PathLabPro_{version}.zip"
        try:
            req = urllib.request.Request(pkg_url, headers={"User-Agent": "PathLabPro-Updater/1.0"})
            with urllib.request.urlopen(req, timeout=30) as resp, open(target, "wb") as out:
                shutil.copyfileobj(resp, out)
        except Exception as e:
            return {"ok": False, "message": f"Download failed: {e}"}
        expected = str((manifest or {}).get("sha256") or "").strip().lower()
        if expected:
            got = _sha256(target)
            if got != expected:
                try:
                    target.unlink(missing_ok=True)
                except Exception:
                    pass
                return {"ok": False, "message": "Checksum mismatch."}
        staged = {
            "version": version,
            "mode": "package_zip",
            "file": str(target),
            "notes": str((manifest or {}).get("notes") or ""),
            "critical": bool((manifest or {}).get("critical")),
            "staged_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "manifest": manifest,
        }
    CHECK_CACHE_FILE.write_text(json.dumps(staged, indent=2), encoding="utf-8")
    append_history({"type": "downloaded", **staged})
    return {"ok": True, "staged": staged}


def read_staged():
    _ensure_dirs()
    try:
        data = json.loads(CHECK_CACHE_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return {}


def _backup_file(root, rel_path):
    src = Path(root) / Path(rel_path)
    if not src.exists():
        return None
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    bkp = BACKUP_DIR / stamp / Path(rel_path)
    bkp.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, bkp)
    return str(bkp)


def _safe_rel_path(p):
    rel = Path(str(p or "").replace("\\", "/"))
    if rel.is_absolute() or ".." in rel.parts:
        raise ValueError(f"Unsafe update path: {p}")
    return rel


import sys
import subprocess
import os


def apply_staged_update(install_root, settings=None):
    _ensure_dirs()
    staged = read_staged()
    if not staged:
        return {"ok": True, "applied": False, "message": "No staged update."}

    manifest = staged.get("manifest") if isinstance(staged.get("manifest"), dict) else {}
    sig = _verify_manifest_signature(manifest, settings or {})
    if not sig.get("ok"):
        append_history({"type": "failed", "version": staged.get("version"), "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "reason": sig.get("message", "Signature check failed")})
        return {"ok": False, "applied": False, "message": sig.get("message", "Signature check failed")}

    root = Path(install_root).resolve()
    mode = str(staged.get("mode") or "package_zip")
    
    # Detached updater for Windows frozen executable (onedir) to overcome file locking
    if getattr(sys, "frozen", False) and mode == "package_zip":
        try:
            staged_file = Path(staged.get("file")).resolve()
            bat_path = STAGED_DIR / "update_runner.bat"
            pid = os.getpid()
            
            script_content = f"""@echo off
setlocal enabledelayedexpansion

:wait_loop
tasklist /FI "PID eq {pid}" 2>NUL | find /I "{pid}" >NUL
if "%ERRORLEVEL%"=="0" (
    timeout /t 1 /nobreak >nul
    goto wait_loop
)

timeout /t 1 /nobreak >nul

set "temp_extract=%temp%\\upl_extract_{pid}"
if exist "!temp_extract!" rmdir /s /q "!temp_extract!"
mkdir "!temp_extract!"

powershell -Command "Expand-Archive -Path '{staged_file}' -DestinationPath '!temp_extract!' -Force"

powershell -Command "if (Test-Path '!temp_extract!\\PathLabPro') {{ Copy-Item -Path '!temp_extract!\\PathLabPro\\*' -Destination '{root}' -Recurse -Force }} else {{ Copy-Item -Path '!temp_extract!\\*' -Destination '{root}' -Recurse -Force }}"

rmdir /s /q "!temp_extract!"

start "" "{root}\\PathLabPro.exe"

del "%~f0"
"""
            bat_path.write_text(script_content, encoding="utf-8")
            
            append_history({"type": "applied", "version": staged.get("version"), "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "mode": mode})
            try:
                CHECK_CACHE_FILE.unlink(missing_ok=True)
            except Exception:
                pass
                
            subprocess.Popen([str(bat_path)], creationflags=0x00000008, shell=True)
            os._exit(0)
        except Exception as exc:
            append_history({"type": "failed", "version": staged.get("version"), "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "reason": f"Detached launcher failed: {exc}"})
            return {"ok": False, "applied": False, "message": f"Detached launcher failed: {exc}"}

    root = Path(install_root).resolve()
    mode = str(staged.get("mode") or "package_zip")
    try:
        if mode == "delta_files":
            for item in staged.get("files") or []:
                rel = _safe_rel_path(item.get("path"))
                src = Path(item.get("file") or "")
                if not src.exists():
                    return {"ok": False, "applied": False, "message": f"Staged file missing: {src}"}
                _backup_file(root, rel)
                dst = root / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
        else:
            zip_path = Path(str(staged.get("file") or ""))
            if not zip_path.exists():
                return {"ok": False, "applied": False, "message": "Staged ZIP not found."}
            unpack = STAGED_DIR / "_apply_zip"
            if unpack.exists():
                shutil.rmtree(unpack, ignore_errors=True)
            unpack.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(zip_path, "r") as zf:
                zf.extractall(unpack)
            for file in unpack.rglob("*"):
                if not file.is_file():
                    continue
                rel = _safe_rel_path(file.relative_to(unpack))
                _backup_file(root, rel)
                dst = root / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(file, dst)

        append_history({"type": "applied", "version": staged.get("version"), "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "mode": mode})
        try:
            CHECK_CACHE_FILE.unlink(missing_ok=True)
        except Exception:
            pass
        return {"ok": True, "applied": True, "version": staged.get("version"), "message": "Staged update applied successfully."}
    except Exception as exc:
        append_history({"type": "failed", "version": staged.get("version"), "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "reason": str(exc)})
        return {"ok": False, "applied": False, "message": f"Apply failed: {exc}"}
